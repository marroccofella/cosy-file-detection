"""Inventory and bounded CWorker event correlation. Raw log text stays out of the UI."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat
import threading

UID = r"(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})"
PREFIX = r"^\s*\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z[ \t]+"
START = re.compile(PREFIX + r"Job\.run: starting\s+(" + UID + r")(?![\w-])", re.I)
PROGRESS = re.compile(PREFIX + r"promptus_job\.update_progress: reporting progress=(\d{1,3})\b")
OUTPUTS = re.compile(PREFIX + r"promptus_job\.update_outputs:\s*(\d{1,6})\b")
OOM = re.compile(r"out.of.memory|outofmemoryerror|\bCUDA OOM\b", re.I)
ERROR = re.compile(PREFIX + UID + r""": got Event\(type=['"]?execution_(error|interrupted)\b""", re.I)
NAME = re.compile(r"(?<![\w.-])cosy_(" + UID + r")_\d+(?:_\d+_?|_file|_image)?(?:\.[a-z0-9]+)?(?![\w.-])", re.I)
SKIP = stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE
LIMIT = 32 * 1024 * 1024
scan_lock = threading.Lock()


def regular(path):
    info = path.lstat()
    if stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & SKIP:
        return info


def log_names(folder, attempts):
    found = {}
    totals = dict(starts=0, completedMarkers=0, errors=0, mixed=0)
    scanned = skipped = 0
    try:
        if folder.resolve() != folder:
            raise OSError
        logs = sorted((p for p in folder.iterdir() if re.fullmatch(r"cworker(?:\.\d{1,5})?\.log", p.name, re.I)),
                      key=lambda p: int(p.name.split(".")[1]) if p.name.count(".") == 2 else -1)
    except OSError:
        return found, 0, 1, totals
    for path in logs[:12]:
        try:
            info = regular(path)
            if not info or info.st_size > LIMIT:
                skipped += 1
                continue
            uid = None
            event = None
            names = set()
            failed = done = False

            def record():
                if event is None:
                    return
                event["done"] = done
                event["index"] = len(attempts)
                attempts.append(event)
                for name in names:
                    found.setdefault(name, []).append(event["index"])

            for number, raw in enumerate(bounded_lines(path, info.st_size), 1):
                line = raw.decode("utf-8", "replace")
                if match := START.match(line):
                    record()
                    names.clear()
                    uid = match[1].lower()
                    event = dict(start=line.split()[0], queue=uid[:10], log=path.name, line=number,
                                 declared=0, error="", oom=False, last=None, drops=0, files=0)
                    failed = done = False
                    totals["starts"] += 1
                elif uid and (error := ERROR.match(line)):
                    event["error"] = error[1].lower()
                    event["oom"] |= bool(OOM.search(line))
                    if not failed:
                        totals["errors"] += 1
                        totals["mixed"] += int(done)
                    failed = True
                elif uid and (decl := OUTPUTS.match(line)):
                    event["declared"] += int(decl[1])
                elif uid and (progress := PROGRESS.match(line)):
                    value = int(progress[1])
                    if value <= 100:
                        event["drops"] += int(event["last"] is not None and value < event["last"])
                        event["last"] = value
                    if value == 100 and not done:
                        done = True
                        totals["completedMarkers"] += 1
                        totals["mixed"] += int(failed)
                if uid and "_" in line:
                    for name in NAME.finditer(line):
                        if name[1].lower() == uid:
                            names.add(name[0].casefold())
            record()
            scanned += 1
        except OSError:
            skipped += 1
    return found, scanned, skipped + max(0, len(logs) - 12), totals


def bounded_lines(path, remaining):
    with path.open("rb") as stream:
        while remaining > 0:
            raw = stream.readline(remaining)
            if not raw:
                raise OSError("Log rotated during scan")
            remaining -= len(raw)
            yield raw


MEDIA = set("png jpg jpeg webp gif bmp avif tif tiff mp4 m4v mov webm mkv avi wav mp3 flac ogg m4a aac opus".split())
SCRATCH = re.compile(r"cosy_" + UID + r"_\d+(?:_(?:image|audio|file|sample))?", re.I | re.ASCII)


def scratch_files(output, rows):
    """Only metadata of direct, queue-shaped scratch files in a standard layout."""
    root = output.parent
    worker = root.parent.parent
    if (root.name.lower(), root.parent.name.lower(), worker.name.lower()) != ("comfyui", "comfyui", "cosy"):
        return 0
    errors = 0
    for folder in (worker, worker / "temp_output", root / "temp"):
        try:
            if not folder.exists():
                continue
            if folder.resolve() != folder or getattr(folder.lstat(), "st_file_attributes", 0) & SKIP:
                continue
            for path in folder.iterdir():
                if not SCRATCH.fullmatch(path.name):
                    continue
                try:
                    info = regular(path)
                    if info:
                        rows.append(dict(name=path.name, kind="scratch", folder=folder.name, nested=True, cosy=True,
                                         size=info.st_size, date=datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
                                         links=[], referenced=False, marked=False, error=False))
                except OSError:
                    errors += 1
        except OSError:
            errors += 1
    return errors


def live_inventory(output, log_folder=None, gallery=False, previews=None):
    logs = log_folder or Path(os.environ["APPDATA"]) / "promptusai/logs/servers"
    with scan_lock:
        attempts = []
        references, checked, skipped, totals = log_names(logs, attempts)
        rows = []
        errors = 0
        missing = []
        folders = [("output", output), ("input", output.parent / "input")]
        # Expand only real subdirectories of the selected roots. A nested
        # output may share a basename with a top-level file. Never conflate them.
        for kind, folder in folders:
            try:
                try:
                    base = folder.lstat()
                except FileNotFoundError:
                    missing.append(kind)
                    continue
                if not stat.S_ISDIR(base.st_mode) or getattr(base, "st_file_attributes", 0) & SKIP or folder.resolve() != folder:
                    raise OSError
                nested = folder not in (output, output.parent / "input")
                for path in folder.iterdir():
                    cosy = path.name.casefold().startswith("cosy_")
                    supported = path.suffix[1:].lower() in MEDIA
                    if not cosy and not gallery:
                        continue
                    try:
                        info = path.lstat()
                    except OSError:
                        errors += 1
                        continue
                    if getattr(info, "st_file_attributes", 0) & SKIP:
                        continue
                    if gallery and stat.S_ISDIR(info.st_mode):
                        group = "archive" if path.name.casefold().startswith("cosy_review_") else kind
                        folders.append((group, path))
                        continue
                    if not stat.S_ISREG(info.st_mode) or not (cosy or supported):
                        continue
                    links = [] if nested else references.get(path.name.casefold(), [])
                    for i in links:
                        attempts[i]["files"] += 1
                    row = dict(name=path.name, kind=kind, folder=folder.relative_to(output.parent).as_posix(),
                                     nested=nested, cosy=cosy,
                                     size=info.st_size, date=datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
                                     links=links, referenced=bool(links), marked=bool(links) and all(attempts[i]["done"] for i in links),
                                     error=any(attempts[i]["error"] for i in links))
                    if previews is not None and info.st_nlink == 1 and info.st_ino and (supported or not path.suffix):
                        row["preview"] = previews(path, info)
                    rows.append(row)
            except OSError:
                errors += 1
        if gallery:
            errors += scratch_files(output, rows)
        return dict(items=rows, attempts=attempts, missing=missing, checked=checked, audit=totals,
                    skipped=skipped, errors=errors, scanned=datetime.now(timezone.utc).isoformat())
