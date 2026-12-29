"""Local delivery audit. No production API or credentials required."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

from live_inventory import UID, live_inventory

ASSETS = Path(__file__).resolve().parent
OUTPUT = re.compile(r"cosy_" + UID + r"_\d+_\d+_?\.(?:png|jpe?g|webp|mp4|mov|webm|wav|flac|mp3)", re.I | re.ASCII)
if os.name == "nt":
    import win_remove


class Inventory:
    def __init__(self, root, logs, allow=False):
        # Resolve caller-selected roots once. Never follow redirects under them.
        self.root, self.logs = root.resolve(), logs.resolve()
        self.enabled = allow and os.name == "nt" and not str(self.root).startswith("\\\\")
        self.targets = {}

    def scan(self):
        self.targets.clear()
        data = live_inventory(self.root / "output", self.logs)
        data["enabled"] = self.enabled
        for row in data["items"]:
            if not row["referenced"]:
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
        self.send_header("Content-Type", mime + "; charset=utf-8")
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
        if name in ("site.css", "theme.css", "search.js", "site.js", "local.js"):
            mime = "text/css" if name.endswith(".css") else "text/javascript"
            return self.reply((ASSETS / name).read_bytes(), mime=mime)
        self.reply({}, 404)

    def do_POST(self):
        if (not self.valid() or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if self.path == self.server.prefix + "scan" and payload == {}:
                return self.reply(self.server.inventory.scan())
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
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()
    if not args.comfy_root and not os.getenv("LOCALAPPDATA"):
        parser.error("Specify --comfy-root for your ComfyUI installation.")
    root = args.comfy_root or Path(os.environ["LOCALAPPDATA"]) / "PromptusAI/cosy/comfyui/ComfyUI"
    logs = args.logs or Path(os.getenv("APPDATA") or Path.home()) / "promptusai/logs/servers"
    if not root.is_dir() or not any((root / f).is_dir() for f in ("input", "output")):
        parser.error("ComfyUI folders unavailable. Specify --comfy-root or use index.html.")
    with Local(Inventory(root.absolute(), logs.absolute(), args.cleanup)) as server:
        url = "http://" + server.host + server.prefix
        print("Local session only. Keep this URL private. Press Ctrl+C to stop.\n" + url, flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
