import http.client
import json
import os
from pathlib import Path
import tempfile
import shutil
import subprocess
import threading
import time
import unittest
from unittest.mock import patch

from local_app import Inventory, Local

JOB = "a" * 32
NAME = f"cosy_{JOB}_1_00001_.png"
STAMP = "2025-02-01T12:00:00Z "


class Audit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for d in ("output", "input", "logs"):
            (self.root / d).mkdir()
        self.path = self.root / "output" / NAME
        self.path.write_bytes(b"synthetic data")
        self.age()
        self.log = self.root / "logs/cworker.log"
        self.log.write_text("\n".join(STAMP + s for s in [
            f"Job.run: starting {JOB}", f"filename={NAME} hidden-fixture",
            f"{JOB}: got Event(type='execution_error')",
            "promptus_job.update_progress: reporting progress=100",
            "promptus_job.update_progress: reporting progress=100",
        ]))
        self.tool = Inventory(self.root, self.log.parent, True)

    def age(self):
        old = time.time() - 90000
        os.utime(self.path, (old, old))

    def test_local_evidence(self):
        (self.root / "input" / f"cosy_{JOB}_1_file").write_bytes(b"x")
        (self.root / "output/personal.png").touch()
        data = self.tool.scan()
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual(sum(r["referenced"] for r in data["items"]), 1)
        self.assertEqual(data["audit"], dict(starts=1, mixed=1, completedMarkers=1, errors=1))
        self.assertNotIn("hidden-fixture", json.dumps(data))
        self.assertNotIn(str(self.root), str(data))
        self.assertFalse(self.tool.targets)

    def test_wrong_segment_and_missing_logs(self):
        self.log.write_text(STAMP + "Job.run: starting " + "b"*32 + "\n" + NAME)
        self.assertFalse(self.tool.scan()["items"][0]["referenced"])
        self.log.unlink()
        self.assertEqual(self.tool.scan()["checked"], 0)
        self.assertFalse(self.tool.targets)

    def success(self):
        self.log.write_text(self.log.read_text().replace("execution_error", "execution_success"))

    def test_incomplete_and_missing_input(self):
        (self.root / "input").rmdir()
        self.log.write_text(STAMP + f"Job.run: starting {JOB}\n" + NAME)
        data = Inventory(self.root / "output" / "..", self.log.parent, True).scan()
        self.assertEqual(data["missing"], ["input"])
        self.assertEqual(data["errors"], 0)
        self.assertFalse(data["items"][0].get("id"))
        self.assertFalse(data["items"][0]["marked"])

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_fresh_and_hardlink(self):
        self.success()
        self.path.touch()
        self.tool.scan()
        self.assertFalse(self.tool.targets)
        self.age()
        os.link(self.path, self.root / "alias.png")
        self.tool.scan()
        self.assertFalse(self.tool.targets)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_confirmation_stale_and_replay(self):
        self.success()
        self.tool.scan()
        ids = list(self.tool.targets)
        self.assertEqual(len(ids), 1)
        with self.assertRaises(ValueError):
            self.tool.review(ids * 2)
        with patch("win_remove.confirm", return_value=False):
            self.assertTrue(self.tool.review(ids)["cancelled"])
        self.assertTrue(self.path.exists())
        self.tool.scan()
        with self.assertRaises(ValueError):
            self.tool.review(ids)
        self.path.write_bytes(b"new")
        with patch("win_remove.confirm", return_value=True):
            self.assertEqual(self.tool.review(list(self.tool.targets))["unverified"], 1)
        self.assertEqual(self.path.read_bytes(), b"new")

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_batch_only_disposable_files(self):
        self.success()
        extra = self.path.with_name(NAME.replace("00001", "00002"))
        extra.write_bytes(b"x")
        os.utime(extra, (1e9, 1e9))
        with self.log.open("a") as f:
            f.write("\n" + extra.name)
        other = self.path.with_name("cosy_private.png")
        other.touch()
        self.tool.scan()
        with patch("win_remove.confirm", return_value=True):
            self.assertEqual(self.tool.review(list(self.tool.targets)), dict(gone=2, unverified=0))
        self.assertEqual(list(self.path.parent.iterdir()), [other])

    def test_gallery_isolation(self):
        self.success()
        archive = self.path.parent / "cosy_review_fixture"
        archive.mkdir()
        (archive / NAME).write_bytes(b"archive")
        (self.root / "output" / "personal.png").write_bytes(b"local")
        rows = self.tool.scan(gallery=True)["items"]
        self.assertEqual(len(rows), 3)
        self.assertEqual({self.tool.media(r["preview"]) for r in rows}, {b"archive", b"local", b"synthetic data"})
        self.assertFalse(any("id" in r for r in rows if not r["cosy"] or r["kind"] == "archive"))
        with self.assertRaises(ValueError):
            self.tool.review([rows[0]["preview"]])

    def test_preview_rejects_invalid_stale_and_replaced_files(self):
        old = self.tool.scan(gallery=True)["items"][0]["preview"]
        token = self.tool.scan(gallery=True)["items"][0]["preview"]
        self.path.write_bytes(b"changed")
        for key in [token, old, "../output/file", {}, None]:
            with self.assertRaises(ValueError):
                self.tool.media(key)
        os.link(self.path, self.root / "other.png")
        self.assertNotIn("preview", self.tool.scan(gallery=True)["items"][0])

    def test_nested_names_cannot_target_top_level_files(self):
        self.success()
        folder = self.path.parent / "audio" / "session"
        folder.mkdir(parents=True)
        (folder / NAME).write_bytes(b"nested synthetic")
        (folder / "preview.flac").touch()
        rows = self.tool.scan(gallery=True)["items"]
        nested = [r for r in rows if r["nested"]]
        self.assertEqual(len(nested), 2)
        self.assertFalse(any(r["referenced"] or "id" in r for r in nested))
        self.assertEqual(self.tool.media(next(r["preview"] for r in nested if r["cosy"])), b"nested synthetic")

    @unittest.skipUnless(shutil.which("node"), "Node needed for gallery test")
    def test_gallery_navigation(self):
        # Keyboard focus can leave a disabled dialog button at the end of a collection.
        subprocess.run(["node", "-e", """
            const assert = require("node:assert/strict");
            const nodes = new Map();
            global.el = id => {
                if (!nodes.has(id)) nodes.set(id, {children: [], setAttribute(){}, replaceChildren(){},
                    addEventListener(k,fn){this["on"+k]=fn}, showModal(){this.open=true}});
                return nodes.get(id);
            };
            global.document = el("document");
            global.window = {};
            global.ResizeObserver = class {observe(){}};
            global.byteLabel = String;
            global.labels = {};
            global.matches = [{name:"a"}, {name:"b"}];
            require("./gallery.js");
            el("forward").onclick();
            assert.equal(el("viewer-title").textContent,"b");
            document.onkeydown({target:{},key:"ArrowLeft"});
            assert.equal(el("viewer-title").textContent,"a");
        """], check=True, cwd=Path(__file__).resolve().parent.parent)

    def test_loopback(self):
        with Local(self.tool) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def request(method, path, origin="", body=None, host=server.host):
                conn = http.client.HTTPConnection(server.host, timeout=5)
                conn.request(method, path, body, {"Origin": origin, "Host": host, "Content-Type": "application/json"})
                res = conn.getresponse()
                out = res.status, res.read()
                conn.close()
                return out
            try:
                url, origin = server.prefix, "http://" + server.host
                html = request("GET", url)[1]
                self.assertIn(b"local.js", html)
                self.assertIn(b"connect-src 'self'", html)
                self.assertEqual(request("GET", "/")[0], 404)
                self.assertEqual(request("GET", url+"../README.md")[0], 404)
                self.assertEqual(request("GET", url, host="other")[0], 404)
                self.assertEqual(request("POST", url+"scan", "https://example.org", "{}")[0], 403)
                self.assertEqual(request("POST", url+"scan", origin, "{}")[0], 200)
                row = json.loads(request("POST", url+"gallery", origin, "{}")[1])["items"][0]
                key = json.dumps(row["preview"])
                self.assertEqual(request("GET", url+"preview")[0], 404)
                self.assertEqual(request("POST", url+"preview", "https://example.org", key)[0], 403)
                self.assertEqual(request("POST", url+"preview", origin, key), (200, b"synthetic data"))
                self.assertEqual(request("POST", url+"review", origin, '["../target"]')[0], 400)
            finally:
                server.shutdown()
                thread.join()
