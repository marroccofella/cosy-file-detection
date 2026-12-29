"""Metadata-only, shallow inventory. No media, prompts or paths leave the device."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat
import threading

UID = r"(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})"
PREFIX = r"^\s*\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z[ \t]+"
START = re.compile(PREFIX + r"Job\.run: starting\s+(" + UID + r")(?![\w-])", re.I)
DONE = re.compile(PREFIX + r"promptus_job\.update_progress: reporting progress=100\b")
ERROR = re.compile(PREFIX + UID + r""": got Event\(type=['"]?execution_(error|interrupted)\b""", re.I)
NAME = re.compile(r"(?<![\w.-])cosy_(" + UID + r")_\d+(?:_\d+_?|_file|_image)?(?:\.[a-z0-9]+)?(?![\w.-])", re.I)
SKIP = stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE
LIMIT = 32 * 1024 * 1024
scan_lock = threading.Lock()


def regular(path):
    info = path.lstat()
    if stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & SKIP:
        return info


def log_names(folder):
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
            names = set()
            failed = done = False

            def record():
                for name in names:
                    prior = found.get(name, (True, False))
                    found[name] = (done and prior[0], failed or prior[1])

            for raw in bounded_lines(path, info.st_size):
                line = raw.decode("utf-8", "replace")
                if match := START.match(line):
                    record()
                    names.clear()
                    uid = match[1].lower()
                    failed = done = False
                    totals["starts"] += 1
                elif uid and not failed and ERROR.match(line):
                    failed = True
                    totals["errors"] += 1
                    totals["mixed"] += int(done)
                elif uid and not done and DONE.match(line):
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


def live_inventory(output, log_folder=None):
    logs = log_folder or Path(os.environ["APPDATA"]) / "promptusai/logs/servers"
    with scan_lock:
        references, checked, skipped, totals = log_names(logs)
        rows = []
        errors = 0
        missing = []
        for kind, folder in (("output", output), ("input", output.parent / "input")):
            try:
                try:
                    folder.lstat()
                except FileNotFoundError:
                    missing.append(kind)
                    continue
                if folder.resolve() != folder:
                    raise OSError
                for path in folder.iterdir():
                    if not path.name.casefold().startswith("cosy_"):
                        continue
                    try:
                        info = regular(path)
                    except OSError:
                        errors += 1
                        continue
                    if info is None:
                        continue
                    segment = references.get(path.name.casefold())
                    rows.append(dict(name=path.name, kind=kind,
                                     size=info.st_size, date=datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
                                     referenced=segment is not None, marked=bool(segment and segment[0]),
                                     error=bool(segment and segment[1])))
            except OSError:
                errors += 1
        return dict(items=rows, missing=missing, checked=checked, audit=totals,
                    skipped=skipped, errors=errors, scanned=datetime.now(timezone.utc).isoformat())
