"""Local delivery audit. No production API or credentials required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

from live_inventory import UID, live_inventory, regular

ASSETS = Path(__file__).resolve().parent
NEXUS_COMPARISON = {"candidate-receipt", "candidate-no-receipt", "no-candidate"}
OUTPUT = re.compile(r"cosy_" + UID + r"_\d+_\d+_?\.(?:png|jpe?g|webp|mp4|mov|webm|wav|flac|mp3)", re.I | re.ASCII)
if os.name == "nt":
    import win_remove


def read_evidence(source):
    """Index operator-provided audit facts. Only the current output folder is ever hashed."""
    if not source:
        return {}
    info = regular(source)
    if not info or info.st_size > 16 * 1024 * 1024:
        raise ValueError
    records = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(records, list):
        raise ValueError
    result = {}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("path"), str):
            raise ValueError
        path = Path(record["path"])
        if (not path.is_absolute() or str(path).startswith(("\\\\", "//")) or type(record.get("size")) is not int
                or not isinstance(record.get("sha256"), str) or not re.fullmatch("[a-f0-9]{64}", record["sha256"])
                or type(record.get("remote")) is not bool or type(record.get("receipt")) is not bool):
            raise ValueError
        comparison = record.get("nexusComparison")
        if comparison is not None and (not isinstance(comparison, str) or comparison not in NEXUS_COMPARISON):
            raise ValueError
        path = path.resolve()
        if path in result:
            raise ValueError
        result[path] = record
    return result


class Inventory:
    def __init__(self, root, logs, allow=False, evidence=None):
        # Resolve caller-selected roots once. Never follow redirects under them.
        self.root, self.logs = root.resolve(), logs.resolve()
        self.enabled = allow and os.name == "nt" and not str(self.root).startswith("\\\\")
        self.targets = {}
        self.previews = {}
        self.audit_loaded = evidence is not None
        self.evidence = read_evidence(evidence)

    def provenance(self, row):
        if row["nested"] or row["kind"] != "output":
            return
        path = self.root / "output" / row["name"]
        record = self.evidence.get(path)
        if not record or not (record["remote"] or record.get("nexusComparison")):
            return
        row["auditHold"] = True
        key = row.get("preview")
        if row["size"] != record["size"] or key not in self.previews:
            return
        try:
            actual = self.media(key, digest_only=True)
        except (ValueError, OSError):
            return
        if actual != record["sha256"]:
            return
        if record["remote"]:
            row.update(remote=True, receipt=record["receipt"])
        if record.get("nexusComparison"):
            row["nexusComparison"] = record["nexusComparison"]

    def register(self, path, info):
        token = secrets.token_hex(16)
        self.previews[token] = (path, info)
        return token

    def media(self, token, digest_only=False):
        # Accept only an opaque scan ID. Never interpret browser data as a path.
        if not isinstance(token, str) or token not in self.previews:
            raise ValueError
        path, snapshot = self.previews[token]
        def valid(info):
            return (info and info.st_nlink == 1 and os.path.samestat(snapshot, info)
                    and info.st_mtime_ns == snapshot.st_mtime_ns and info.st_size == snapshot.st_size)
        if not 0 < snapshot.st_size <= 128 * 1024 * 1024:
            raise ValueError
        if path.resolve(strict=True) != path or not valid(regular(path)):
            raise ValueError
        with path.open("rb") as stream:
            if not valid(os.fstat(stream.fileno())):
                raise ValueError
            if digest_only:
                remaining = snapshot.st_size
                digest = hashlib.sha256()
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError
                    digest.update(chunk)
                    remaining -= len(chunk)
                content = digest.hexdigest()
            else:
                content = stream.read(snapshot.st_size)
                if len(content) != snapshot.st_size:
                    raise ValueError
            if not valid(os.fstat(stream.fileno())):
                raise ValueError
            return content

    def scan(self, gallery=False):
        self.targets.clear()
        self.previews.clear()
        data = live_inventory(self.root / "output", self.logs, gallery, self.register if gallery else None)
        data["enabled"] = self.enabled
        data["hasAudit"] = self.audit_loaded
        stats = dict(records=len(self.evidence), matched=0, compared=0, mismatch=0, other=len(self.evidence))
        for row in data["items"]:
            self.provenance(row)
            if row.get("remote"):
                stats["matched"] += 1
            if row.get("nexusComparison"):
                stats["compared"] += 1
            if row.get("remote") or row.get("nexusComparison"):
                stats["other"] -= 1
            # A comparison alone never establishes a remote requester or permits deletion.
            if row.get("auditHold") and not (row.get("remote") or row.get("nexusComparison")):
                stats["mismatch"] += 1
                stats["other"] -= 1
                row["reason"] = "Audit mismatch · protected"
            elif row.get("remote") and not row["receipt"]:
                row["reason"] = "No receipt in audit · protected"
            elif self.audit_loaded and not row.get("remote") and row["kind"] == "output" and row["cosy"]:
                row["reason"] = "No verified requester · protected"
            elif row["nested"] or row["kind"] == "archive" or not row["cosy"]:
                row["reason"] = "Browse only"
            elif not row["referenced"]:
                row["reason"] = "No log reference"
            elif row["error"]:
                row["reason"] = "Error or interruption in segment"
            elif not row["marked"]:
                row["reason"] = "No 100% marker in segment"
            elif not self.enabled:
                row["reason"] = "Read-only"
            elif row["kind"] != "output" or not OUTPUT.fullmatch(row["name"]) or not row["size"]:
                row["reason"] = "Outside cleanup scope"
            if "reason" in row:
                continue
            path = self.root / "output" / row["name"]
            try:
                with win_remove.checked(path) as (_, key):
                    modified = key[-2] / 10000000 - 11644473600
                    if key[-1] != row["size"] or time.time() - modified < 86400:
                        row["reason"] = "Recent or changed"
                        continue
                    row["id"] = secrets.token_hex(16)
                    self.targets[row["id"]] = (path, key)
            except OSError:
                row["reason"] = "Locked, linked or unavailable"
        data["auditStats"] = stats
        return data

    def review(self, ids):
        if not self.enabled or not isinstance(ids, list) or not 1 <= len(ids) <= 12:
            raise ValueError
        if not all(isinstance(i, str) and i in self.targets for i in ids) or len(set(ids)) != len(ids):
            raise ValueError
        entries = [self.targets[i] for i in ids]
        self.targets.clear()
        if not win_remove.confirm(entries):
            return {"cancelled": True}
        gone = 0
        for path, key in entries:
            try:
                win_remove.remove(path, key)
                gone += 1
            except OSError:
                continue
        return {"gone": gone, "unverified": len(entries) - gone}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, value, status=200, mime="application/json"):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Type", mime if mime == "application/octet-stream" else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return self.headers.get("Host") == self.server.host and self.path.startswith(self.server.prefix)

    def do_GET(self):
        if not self.valid():
            return self.reply({}, 404)
        name = self.path[len(self.server.prefix):]
        if name == "":
            html = (ASSETS / "index.html").read_text(encoding="utf-8")
            html = html.replace("default-src 'none';", "default-src 'none'; connect-src 'self';")
            html = html.replace("</head>", '<script defer src="local.js"></script></head>')
            return self.reply(html.encode(), mime="text/html")
        if name in ("site.css", "theme.css", "search.js", "site.js", "local.js", "gallery.js", "gallery.css"):
            mime = "text/css" if name.endswith(".css") else "text/javascript"
            return self.reply((ASSETS / name).read_bytes(), mime=mime)
        self.reply({}, 404)

    def do_POST(self):
        if (not self.valid() or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("Content-Type") != "application/json"):
            # On Windows, closing with unread bytes can reset the connection
            # before the client receives 403. Discard only bounded, framed bodies.
            size = self.headers.get("Content-Length", "")
            if (re.fullmatch(r"[0-9]{1,4}", size) and int(size) <= 2048
                    and "Transfer-Encoding" not in self.headers):
                self.rfile.read(int(size))
            return self.reply({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if self.path == self.server.prefix + "scan" and payload == {}:
                return self.reply(self.server.inventory.scan())
            if self.path == self.server.prefix + "gallery" and payload == {}:
                return self.reply(self.server.inventory.scan(gallery=True))
            if self.path == self.server.prefix + "preview":
                content = self.server.inventory.media(payload)
                try:
                    self.reply(content, mime="application/octet-stream")
                except OSError:
                    # A scrolled-away tile can disconnect mid-response.
                    self.close_connection = True
                return
            if self.path == self.server.prefix + "review":
                return self.reply(self.server.inventory.review(payload))
        except (ValueError, RecursionError, OSError):
            pass
        self.reply({}, 400)


class Local(HTTPServer):
    def __init__(self, inventory):
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.prefix = "/" + secrets.token_hex(24) + "/"
        self.inventory = inventory

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(4)
        return sock, addr

    def handle_error(self, request, client_address):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--comfy-root", type=Path)
    parser.add_argument("--logs", type=Path)
    parser.add_argument("--audit-file", type=Path, default=os.getenv("COSY_AUDIT_FILE") or None)
    parser.add_argument("--cleanup", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not args.comfy_root and not os.getenv("LOCALAPPDATA"):
        parser.error("Specify --comfy-root for your ComfyUI installation.")
    root = args.comfy_root or Path(os.environ["LOCALAPPDATA"]) / "PromptusAI/cosy/comfyui/ComfyUI"
    logs = args.logs or Path(os.getenv("APPDATA") or Path.home()) / "promptusai/logs/servers"
    if not root.is_dir() or not any((root / f).is_dir() for f in ("input", "output")):
        parser.error("ComfyUI folders unavailable. Specify --comfy-root or use index.html.")
    try:
        inventory = Inventory(root.absolute(), logs.absolute(), args.cleanup, args.audit_file)
    except (OSError, ValueError):
        parser.error("Cannot load installation or private audit. Check the local paths and evidence schema.")
    with Local(inventory) as server:
        url = "http://" + server.host + server.prefix
        print("Local session only. Keep this URL private. Press Ctrl+C to stop.\n" + url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
