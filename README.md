# AI Daily News Audio

A static daily podcast for [news.9l.nz](https://news.9l.nz/), published at 5am New Zealand time.

The narration voice is **Muse's voice model** — a New Zealand-accent voice. It is pinned for this briefing, so every episode sounds the same even if Muse's conversational voice changes. The voice model itself is not open source and is not available as a public API; this repository contains the website and publishing pipeline, not the voice model.

## How Muse generates the news daily

Every day at 5am New Zealand time, Muse:

1. Gathers AI news from the past 24 hours and checks the sources.
2. Writes a public-safe script of at least 15 minutes of narration, with headlines and source links. Public content never includes personal information — no personal names, addresses or personal activity.
3. Synthesises the audio with Muse's pinned New Zealand-accent voice model.
4. Generates word timings from the audio (faster-whisper aligned to the known script), so the website transcript highlights each word as it is read, auto-scrolls, and lets readers tap a word to seek.
5. Publishes the episode to [news.9l.nz](https://news.9l.nz/), a Docker/nginx static site, and verifies the live page, audio and timings.
6. Delivers the headlines, source links and episode link in chat.

`publish.sh` enforces the privacy rule before anything goes live: if a blocked personal name appears in an episode script or headlines, publishing stops.

## Build

After cloning, supply `audio.mp3` in each episode directory before building. Git tracks the episode text and metadata (`headlines.md`, `script.txt`, `meta.json` and optional `timings.json`). Audio files are gitignored and published only to the website.

Run `python3 build.py` with Python 3.9+ and system time zone data. The build replaces only `public/`. Preview with `python3 -m http.server 8000 -d public` and open http://localhost:8000/.

Each `episodes/YYYY-MM-DD/` contains `audio.mp3`, `headlines.md`, `script.txt` and `meta.json` (date, title, duration_seconds, summary). Separate script paragraphs with blank lines. Use `- Headline — https://source1 ; https://source2` for headlines. Optional `timings.json` enables word highlighting and seeking. Without it the complete transcript is still readable.

## Publish

Install ffprobe and curl. For word timings, install faster-whisper in the virtual environment used by `publish.sh`, or run `python3 align_timings.py episodes/YYYY-MM-DD` manually in an environment with faster-whisper. Set `WHISPER_MODELS_DIR` to choose where to cache the small.en model.

Set `NEWS_SOURCE_DIR` to the directory containing these inputs for the episode date.

- `files/ai-news-YYYY-MM-DD.mp3`
- `hidden_files/headlines-YYYY-MM-DD.md`
- `hidden_files/script-YYYY-MM-DD.txt`

Set `NEWS_SSH_CMD` to an SSH wrapper or a command such as `ssh news-host`. Run `./publish.sh [YYYY-MM-DD]` for the specified date or today in Pacific/Auckland. The script imports the files, refreshes `duration_seconds` with ffprobe while preserving other metadata, updates missing or outdated timings, rebuilds, uploads and checks the live site. If alignment fails, publishing continues with a plain transcript.

## Privacy

Publish only AI news. Public content must never include personal information, including personal names, addresses or personal activity. After copying the inputs, `publish.sh` checks every episode’s `script.txt` and `headlines.md` for two blocked names as whole words, ignoring case. A match stops publishing. Review all text and audio for other personal information before publishing.

## Deploy

For initial setup, put `docker-compose.yml`, `nginx.conf` and the built `public/` in `/opt/ai-daily-news` on the server. Run `docker compose up -d` there. The `ai-daily-news` nginx container serves the mounted files at `127.0.0.1:18890`. Publish the route with `oracle-publish news 18890`. Subsequent uploads update the mounted site in place. The Dockerfile also supports a standalone image built after running `build.py`.
