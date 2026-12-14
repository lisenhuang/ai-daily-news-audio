#!/usr/bin/env python3
"""Serve AI Daily News and import individual episodes into SQLite."""
import argparse
import base64
import hmac
import json
import math
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import date, datetime, time
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DATA_DIR", "./data"))
AUDIO = DATA / "audio"
SITE = "AI Daily News Audio"
ORIGIN = "https://news.9l.nz"
MAX_IMPORT = 128 * 1024 * 1024
DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
ICONS = (
    "favicon.ico", "favicon-16x16.png", "favicon-32x32.png",
    "apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png",
)
ASSETS = {
    "/style.css": "web/style.css", "/app.js": "web/app.js",
    "/sunrise.svg": "web/sunrise.svg", "/wave.svg": "web/wave.svg",
    "/favicon.svg": "favicon.svg", "/site.webmanifest": "site.webmanifest",
    **{"/" + name: name for name in ICONS},
}
TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
    ".webmanifest": "application/manifest+json", ".ico": "image/x-icon", ".png": "image/png",
}


def connect():
    db = sqlite3.connect(DATA / "news.db", timeout=15)
    db.row_factory = sqlite3.Row
    return db


def setup():
    AUDIO.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS episodes (
                date TEXT PRIMARY KEY NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL,
                headlines_json TEXT NOT NULL,
                script TEXT NOT NULL,
                timings_json TEXT,
                audio_filename TEXT NOT NULL,
                audio_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def validate_day(day):
    if not isinstance(day, str) or not re.fullmatch(DAY, day):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(day)


def headlines(markdown):
    items = []
    for line in markdown.splitlines():
        if not line.lstrip().startswith("- "):
            continue
        text, _, sources = line.lstrip()[2:].rpartition(" — ")
        if not text.strip():
            raise ValueError("Expected a headline followed by an em dash and source URLs")
        links = []
        for url in re.split(r"\s+;\s+", sources.strip()):
            parsed = urlsplit(url)
            if parsed.scheme not in ("https", "http") or not parsed.hostname:
                raise ValueError("Invalid headline source")
            links.append({"url": url, "host": parsed.hostname.removeprefix("www.")})
        items.append({"text": text.strip(), "sources": links})
    if not items:
        raise ValueError("No headlines found")
    return items


def validate_timings(timings, script):
    if timings is None:
        return None
    words = timings.get("words") if isinstance(timings, dict) else None
    tokens = script.split()
    if not isinstance(words, list) or len(words) != len(tokens):
        raise ValueError("Timing count does not match script")
    previous = 0
    for word, token in zip(words, tokens):
        if not isinstance(word, dict) or word.get("w") != token:
            raise ValueError("Timing words do not match script")
        start, end = word.get("s"), word.get("e")
        if not all(type(t) in (int, float) and math.isfinite(t) for t in (start, end)):
            raise ValueError("Invalid word time")
        if not previous <= start <= end:
            raise ValueError("Invalid word time range")
        previous = start
    return json.dumps({"words": words}, allow_nan=False)


def import_episode(fields, audio):
    day = fields["date"]
    validate_day(day)
    for name in ("title", "summary", "headlines_md", "script"):
        if not isinstance(fields[name], str) or not fields[name].strip():
            raise ValueError(f"Expected non-empty {name}")
    duration = fields["duration_seconds"]
    if type(duration) not in (int, float) or not 0 < round(duration) < 2**63:
        raise ValueError("Invalid duration")
    stories = json.dumps(headlines(fields["headlines_md"]))
    timings = validate_timings(fields.get("timings"), fields["script"])
    target = AUDIO / f"{day}.mp3"
    # Stage the MP3 on the same filesystem. Existing streams keep their open file.
    with tempfile.TemporaryDirectory(dir=AUDIO) as staging:
        staged = Path(staging) / "new.mp3"
        previous = Path(staging) / "previous.mp3"
        with staged.open("wb") as out:
            shutil.copyfileobj(audio, out)
            size = out.tell()
        if not size:
            raise ValueError("Empty audio")
        with closing(connect()) as db:
            # Serialize both CLI and HTTP imports, including the file replacement.
            db.execute("BEGIN EXCLUSIVE")
            db.execute("""
                INSERT INTO episodes (date, title, summary, duration_seconds, headlines_json,
                                      script, timings_json, audio_filename, audio_bytes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(date) DO UPDATE SET
                    title=excluded.title, summary=excluded.summary,
                    duration_seconds=excluded.duration_seconds, headlines_json=excluded.headlines_json,
                    script=excluded.script, timings_json=excluded.timings_json,
                    audio_filename=excluded.audio_filename, audio_bytes=excluded.audio_bytes,
                    updated_at=CURRENT_TIMESTAMP
            """, (day, fields["title"], fields["summary"], round(duration), stories,
                  fields["script"], timings, target.name, size))
            if target.exists():
                os.link(target, previous)
            staged.replace(target)
            try:
                db.commit()
            except sqlite3.Error:
                if previous.exists():
                    previous.replace(target)
                else:
                    target.unlink()
                raise
    return day


def import_folder(folder):
    fields = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if fields["date"] != folder.name:
        raise ValueError("Episode folder must match metadata date")
    fields["headlines_md"] = (folder / "headlines.md").read_text(encoding="utf-8")
    fields["script"] = (folder / "script.txt").read_text(encoding="utf-8")
    timings = folder / "timings.json"
    fields["timings"] = json.loads(timings.read_text(encoding="utf-8")) if timings.exists() else None
    with (folder / "audio.mp3").open("rb") as audio:
        return import_episode(fields, audio)


def audio_url(day):
    return f"/api/episodes/{day}/audio.mp3"


def episode_list():
    with closing(connect()) as db:
        rows = db.execute("""
            SELECT date, title, summary, duration_seconds FROM episodes ORDER BY date DESC
        """)
        return [dict(row, audio_url=audio_url(row["date"])) for row in rows]


def detail(day):
    with closing(connect()) as db:
        row = db.execute("SELECT * FROM episodes WHERE date = ?", (day,)).fetchone()
    if row is None:
        return None
    return {
        "date": day, "title": row["title"], "summary": row["summary"],
        "duration_seconds": row["duration_seconds"], "audio_url": audio_url(day),
        "headlines": json.loads(row["headlines_json"]), "script": row["script"],
        "timings": json.loads(row["timings_json"])["words"] if row["timings_json"] else None,
    }


def feed():
    nz = ZoneInfo("Pacific/Auckland")
    rss = ET.Element("rss", version="2.0", **{"xmlns:atom": "http://www.w3.org/2005/Atom"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = SITE
    ET.SubElement(channel, "link").text = ORIGIN + "/"
    ET.SubElement(channel, "description").text = "Daily AI news briefing at 5am New Zealand time."
    ET.SubElement(channel, "language").text = "en-NZ"
    ET.SubElement(channel, "atom:link", href=ORIGIN + "/feed.xml", rel="self", type="application/rss+xml")
    with closing(connect()) as db:
        rows = db.execute("SELECT date, title, summary, audio_bytes FROM episodes ORDER BY date DESC")
        for row in rows:
            day = row["date"]
            url = f"{ORIGIN}/episodes/{day}/"
            item = ET.SubElement(channel, "item")
            ET.SubElement(item, "title").text = row["title"]
            ET.SubElement(item, "link").text = url
            ET.SubElement(item, "guid", isPermaLink="true").text = url
            ET.SubElement(item, "description").text = row["summary"]
            published = datetime.combine(date.fromisoformat(day), time(5), tzinfo=nz)
            ET.SubElement(item, "pubDate").text = format_datetime(published)
            ET.SubElement(item, "enclosure", url=ORIGIN + audio_url(day), type="audio/mpeg",
                          length=str(row["audio_bytes"]))
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def byte_range(header, size):
    """Parse a single inclusive range, including open-ended and suffix requests."""
    match = re.fullmatch(r"bytes=([0-9]*)-([0-9]*)", header.strip(), re.I)
    if not match or not any(match.groups()):
        raise ValueError
    left, right = match.groups()
    if left:
        start = int(left)
        end = min(int(right), size - 1) if right else size - 1
    else:
        start, end = max(0, size - int(right)), size - 1
    if start > end:
        raise ValueError
    return start, end


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Keep raw requests, query strings and credentials out of logs.
        pass

    def headers_for(self, status, mime, size, headers):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()

    def respond(self, body, mime, status=200, **headers):
        self.headers_for(status, mime, len(body), headers)
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, value, status=200, **headers):
        self.respond(json.dumps(value).encode(), "application/json", status, **headers)

    def audio(self, day):
        with closing(connect()) as db:
            row = db.execute("SELECT audio_filename FROM episodes WHERE date = ?", (day,)).fetchone()
        if row is None:
            return self.json({"error": "Episode not found"}, 404)
        try:
            stream = (AUDIO / row["audio_filename"]).open("rb")
        except FileNotFoundError:
            return self.json({"error": "Audio not found"}, 404)
        with stream:
            size = os.fstat(stream.fileno()).st_size
            start, end, status = 0, size - 1, 200
            headers = {"Accept-Ranges": "bytes"}
            if "Range" in self.headers:
                try:
                    start, end = byte_range(self.headers["Range"], size)
                except ValueError:
                    headers["Content-Range"] = f"bytes */{size}"
                    return self.respond(b"", "audio/mpeg", 416, **headers)
                status = 206
                headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            remaining = end - start + 1
            self.headers_for(status, "audio/mpeg", remaining, headers)
            if self.command == "HEAD":
                return
            stream.seek(start)
            while remaining:
                chunk = stream.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def route(self):
        path = self.path.partition("?")[0]
        if path == "/api/health":
            with closing(connect()) as db:
                count = db.execute("SELECT count(*) FROM episodes").fetchone()[0]
            return self.json({"ok": True, "episodes": count})
        if path == "/api/episodes":
            return self.json(episode_list())
        match = re.fullmatch(rf"/api/episodes/({DAY})(/audio\.mp3)?", path)
        if match:
            day = match[1]
            if match[2]:
                return self.audio(day)
            episode = detail(day)
            if episode is None:
                return self.json({"error": "Episode not found"}, 404)
            return self.json(episode)
        if path == "/feed.xml":
            return self.respond(feed(), "application/rss+xml; charset=utf-8")
        if path == "/" or re.fullmatch(rf"/episodes/{DAY}/", path):
            asset = ROOT / "web/index.html"
        elif path in ASSETS:
            asset = ROOT / ASSETS[path]
        elif path.startswith("/api/"):
            return self.json({"error": "Not found"}, 404)
        else:
            return self.respond(b"Page not found", "text/plain", 404)
        if not asset.is_file():
            return self.respond(b"File not found", "text/plain", 404)
        self.respond(asset.read_bytes(), TYPES[asset.suffix])

    def do_GET(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError):
            pass  # Browsers cancel the previous range request when seeking.

    do_HEAD = do_GET

    def do_POST(self):
        if self.path.partition("?")[0] != "/api/admin/import":
            return self.json({"error": "Not found"}, 404)
        token = os.environ.get("NEWS_ADMIN_TOKEN")
        if not token:
            return self.json({"error": "Import disabled"}, 503)
        auth = self.headers.get("Authorization", "").encode("latin-1")
        if not hmac.compare_digest(auth, f"Bearer {token}".encode()):
            return self.json({"error": "Unauthorized"}, 401, **{"WWW-Authenticate": "Bearer"})
        if self.headers.get_content_type() != "application/json":
            return self.json({"error": "Expected application/json"}, 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0:
                return self.json({"error": "Missing request body"}, 400)
            if size > MAX_IMPORT:
                return self.json({"error": "Import too large"}, 413)
            fields = json.loads(self.rfile.read(size))
            audio = base64.b64decode(fields.pop("audio_base64"), validate=True)
            day = import_episode(fields, BytesIO(audio))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            return self.json({"error": "Invalid episode data"}, 400)
        except (OSError, sqlite3.Error):
            return self.json({"error": "Could not store episode"}, 500)
        self.json({"ok": True, "date": day})


def serve():
    if not all((ROOT / name).is_file() for name in ICONS):
        try:
            import make_icons
            make_icons.main()
        except ModuleNotFoundError as exc:
            if exc.name != "PIL":
                raise
            print("Missing binary icons. Run make_icons.py on a host with Pillow.", file=sys.stderr)
    port = int(os.environ.get("PORT", "8080"))
    with ThreadingHTTPServer(("", port), Handler) as server:
        print(f"Listening on port {port}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve")
    commands.add_parser("list")
    commands.add_parser("import-episode").add_argument("folder", type=Path)
    args = parser.parse_args()
    setup()
    if args.command == "serve":
        serve()
    elif args.command == "list":
        for ep in episode_list():
            print(ep["date"], ep["title"], sep="\t")
    else:
        try:
            day = import_folder(args.folder)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, OverflowError) as exc:
            parser.error(str(exc))
        print(f"Imported {day}")


if __name__ == "__main__":
    main()
