# 🎙️ AI Daily News Audio

[Listen to the latest briefing](https://news.9l.nz/) · [Subscribe via RSS](https://news.9l.nz/feed.xml) · [Listen on Spotify](https://open.spotify.com/show/73G5Qdi5TtlIVzpGBDATEK)

Muse reads the news using a pinned New Zealand-accent voice model. The narration stays consistent when Muse’s conversational voice changes. The model is closed source and has no public API.

## 🕔 Every day at 5am New Zealand time

Muse checks the past 24 hours of AI news, verifies sources, writes the headlines and a 15+ minute script, then narrates the briefing. The publisher aligns words to the recording, imports the episode and verifies the site before sharing the link.

## 🗄️ Architecture

```text
Browser or podcast app
        |
        v
Docker / Python ThreadingHTTPServer
        |---- web/                    HTML, CSS and JavaScript
        |---- /data/news.db           SQLite metadata, sources and transcripts
        |---- /data/audio/            One MP3 per date
        ^
        |     backend.py import-episode
        |
Publisher -- SSH + tar --> /incoming/YYYY-MM-DD/ (read-only mount)
```

| Method | Path | Response |
| --- | --- | --- |
| GET | `/api/health` | Service status and episode count |
| GET | `/api/episodes` | Episode summaries, newest first |
| GET | `/api/episodes/YYYY-MM-DD` | Headlines, sources, script, timed words or null, and audio URL |
| GET, HEAD | `/api/episodes/YYYY-MM-DD/audio.mp3` | MP3 with byte ranges for seeking |
| GET | `/feed.xml` | RSS feed with MP3 enclosures |
| POST | `/api/admin/import` | Authenticated JSON import or replacement by date |

## 🛠️ Local development

Use Python 3.9+ with system time zone data. The backend uses the standard library. Episodes live outside version control, with text and metadata in SQLite and MP3s in `data/audio/`.

Stage `meta.json`, `headlines.md`, `script.txt` and `audio.mp3` in `incoming/YYYY-MM-DD/`. Write each headline as `- Text — https://example.org/story ; https://example.com/news`. Optional `timings.json` enables word highlighting, tap-to-seek and auto-scroll.

```sh
python3 backend.py import-episode incoming/2026-12-14
python3 backend.py list
python3 backend.py serve
```

Open [localhost:8080](http://localhost:8080/). Override `DATA_DIR` (default `./data`) or `PORT` (default `8080`) as needed. Run `python3 -m unittest` to test the API with a temporary database.

### 📱 Browser and home-screen icons

The orange waveform appears in browser tabs and when you choose **Add to Home Screen** on iOS or Android. If the ignored PNG and ICO files are missing, run `python3 make_icons.py` with Pillow on the build host before building Docker. Local startup also regenerates missing icons when Pillow is available. The image copies the generated files and needs no Pillow installation.

## 🚀 Deploy and publish

1. Place the application and generated icons in `/opt/ai-daily-news` on the server. Run `docker compose up -d --build`. Point the HTTPS proxy at local port `18890`. Back up `data/`, including both SQLite and the audio directory.
2. To migrate existing episodes, copy each complete dated folder into `incoming/` and run `docker exec ai-daily-news python3 backend.py import-episode /incoming/YYYY-MM-DD` for each date.
3. On the publisher, install `ffprobe` and `curl`, set `NEWS_SSH_CMD` to the SSH wrapper, and point `NEWS_SOURCE_DIR` at the folder containing `files/ai-news-YYYY-MM-DD.mp3`, `hidden_files/headlines-YYYY-MM-DD.md` and `hidden_files/script-YYYY-MM-DD.txt`. Optional word alignment uses `faster-whisper` in the publisher’s separate environment.
4. Review the text and audio for personal information. Run `./publish.sh [YYYY-MM-DD]` (defaults to today in New Zealand). It checks headlines and scripts for blocked names, measures duration, refreshes timings as needed and uploads just that episode over SSH. If alignment fails, the transcript stays readable without highlighting. The script runs the container import and checks the episode API and homepage.

### 🔐 Optional HTTP import

SSH publishing works with HTTP import disabled. To enable it, set `NEWS_ADMIN_TOKEN` on the server through the environment or a private `.env` file and recreate the container. **Never commit the token.** An unset or empty token returns HTTP 503.

Send `Authorization: Bearer <token>` over HTTPS with `Content-Type: application/json`. Include `date`, `title`, `summary`, `duration_seconds`, `headlines_md`, `script`, `audio_base64` and optionally `timings` as an object containing a `words` array of `{w, s, e}` entries. The request limit is 128 MiB including Base64. Review content before direct imports because the publishing script runs the privacy check.
