"""Exercise the real HTTP handler without binding a network port."""
import base64
import json
import os
import secrets
import tempfile
import unittest
import xml.etree.ElementTree as ET
from http.client import HTTPResponse
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import backend


def request(path, method="GET", headers=None, body=None):
    body = body.encode() if body else b""
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", f"Content-Length: {len(body)}"]
    lines.extend(f"{name}: {value}" for name, value in (headers or {}).items())
    incoming = BytesIO(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
    outgoing = BytesIO()
    connection = SimpleNamespace(makefile=lambda *args: incoming, sendall=outgoing.write)
    backend.Handler(connection, ("localhost", 0), None)
    outgoing.seek(0)
    with HTTPResponse(SimpleNamespace(makefile=lambda *args: outgoing), method=method) as response:
        response.begin()
        return response.status, response.headers, response.read()


class BackendTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        data = Path(directory.name)
        paths = patch.multiple(backend, DATA=data, AUDIO=data / "audio")
        paths.start()
        self.addCleanup(paths.stop)
        self.token = secrets.token_hex()
        env = patch.dict(os.environ, NEWS_ADMIN_TOKEN=self.token)
        env.start()
        self.addCleanup(env.stop)
        backend.setup()
        self.fields = {
            "date": "2026-01-07", "title": "One & two", "summary": "Summary <test>",
            "duration_seconds": 10, "script": "Hello world",
            "headlines_md": "- News — https://www.example.com/a ; https://example.org/b",
            "audio_base64": base64.b64encode(b"0123456789").decode(),
        }
        self.path = "/api/episodes/" + self.fields["date"]

    def post(self, status=200, **changes):
        headers = {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"}
        result = request("/api/admin/import", "POST", headers, json.dumps({**self.fields, **changes}))
        self.assertEqual(result[0], status)

    def test_admin(self):
        os.environ["NEWS_ADMIN_TOKEN"] = ""
        self.post(503)
        os.environ["NEWS_ADMIN_TOKEN"] = secrets.token_hex()
        self.post(401)
        os.environ["NEWS_ADMIN_TOKEN"] = self.token
        self.post(400, date="2026-02-29")
        self.post(400, date="20260101")
        self.post(400, audio_base64="??")
        self.post(400, headlines_md="- Test — javascript:alert(1)")
        self.post(400, timings={"words": []})
        self.assertEqual(json.loads(request("/api/health")[2]), {"ok": True, "episodes": 0})
        self.assertEqual(list(backend.AUDIO.iterdir()), [])
        self.assertEqual(request(self.path)[0], 404)

    def test_upsert(self):
        words = [{"w": "Hello", "s": 0, "e": 1}, {"w": "world", "s": 1, "e": 2}]
        self.post(timings={"words": words})
        detail = json.loads(request(self.path)[2])
        self.assertEqual(detail["timings"], words)
        self.assertEqual([s["host"] for s in detail["headlines"][0]["sources"]],
                         ["example.com", "example.org"])
        self.post(audio_base64="YWJj", title="Changed")
        self.post(date="2026-07-01")
        self.assertIsNone(json.loads(request(self.path)[2])["timings"])
        self.assertEqual(request(self.path + "/audio.mp3")[2], b"abc")
        episodes = json.loads(request("/api/episodes")[2])
        self.assertEqual([ep["title"] for ep in episodes], ["One & two", "Changed"])
        items = ET.fromstring(request("/feed.xml")[2]).findall("channel/item")
        self.assertEqual(items[0].findtext("description"), "Summary <test>")
        self.assertTrue(items[0].findtext("pubDate").endswith("+1200"))
        self.assertTrue(items[1].findtext("pubDate").endswith("+1300"))
        self.assertEqual(items[1].find("enclosure").get("length"), "3")

    def test_stream(self):
        self.post()
        url = self.path + "/audio.mp3"
        for value, expected in [("2-5", b"2345"), ("7-", b"789"), ("-2", b"89"), ("9-99", b"9")]:
            status, headers, data = request(url, headers={"Range": "bytes=" + value})
            self.assertEqual((status, data), (206, expected))
            self.assertEqual(int(headers["Content-Length"]), len(expected))
        status, headers, data = request(url, "HEAD", {"Range": "bytes=2-4"})
        self.assertEqual((status, headers["Content-Range"], data), (206, "bytes 2-4/10", b""))
        for value in ("-0", "10-", "5-3", "-"):
            status, headers, _ = request(url, headers={"Range": "bytes=" + value})
            self.assertEqual((status, headers["Content-Range"]), (416, "bytes */10"))

    def test_assets(self):
        self.assertEqual(request("/")[2], request("/episodes/2026-01-07/")[2])
        for path in ("/style.css", "/app.js", "/sunrise.svg", "/wave.svg", "/favicon.svg"):
            self.assertEqual(request(path)[0], 200)
        self.assertEqual(request("/site.webmanifest")[1]["Content-Type"], "application/manifest+json")
        for path in ("/../backend.py", "/.env", "/data/news.db", "/api/missing"):
            self.assertEqual(request(path)[0], 404)


if __name__ == "__main__":
    unittest.main()
