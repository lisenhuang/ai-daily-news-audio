# AI Daily News Audio

[Listen to the latest briefing](https://news.9l.nz) · [Subscribe via RSS](https://news.9l.nz/feed.xml)

Follow the transcript as Muse reads the news. Tap any word to jump to that point in the audio.

| At a glance | Details |
| --- | --- |
| Schedule | Daily at 5am New Zealand time |
| Voice | Muse’s pinned New Zealand-accent voice model |
| Site | Static HTML, CSS and JavaScript served by nginx |
| Icons | Orange waveform for browser tabs and phone home screens |

## 🎙️ How Muse makes the daily briefing

```text
5am NZ time
    |
    v
Gather the past 24 hours of AI news and check sources
    |
    v
Write a 15+ minute script, headlines and source links
    |
    v
Narrate the script -> Align each word with the audio
    |
    v
Publish -> Verify the page, audio and word timings
    |
    v
Share headlines, sources and the episode link in chat
```

Pinning the narration model keeps the briefing consistent even when Muse’s conversational voice changes. This repository contains the site and publishing pipeline. The voice model is closed source and has no public API.

## 📱 Add to Home Screen

Open [news.9l.nz](https://news.9l.nz) and choose **Add to Home Screen** from the iOS share sheet or Android browser menu.

To refresh the favicon and home-screen icons, run `python3 make_icons.py` with Pillow installed, then rebuild. The regular build copies the icons and `site.webmanifest` without needing Pillow.

## 🛠️ Build and preview

Use Python 3.9+ with system time zone data. Each `episodes/YYYY-MM-DD/` needs `headlines.md`, `script.txt`, `meta.json` and an `audio.mp3` supplied separately. Git excludes audio. Optional `timings.json` enables highlighting, auto-scroll and seeking.

```sh
python3 build.py
python3 -m http.server 8000 -d public
```

The build replaces `public/`. Preview at [localhost:8000](http://localhost:8000/).

## 🚀 Publish

Review all text and audio for personal information before publishing. The script stops if it finds a blocked name in any episode’s headlines or script.

- Install `ffprobe` and `curl`. For word timings, install `faster-whisper` in the publishing environment.
- Set `NEWS_SOURCE_DIR` to the folder holding `files/ai-news-YYYY-MM-DD.mp3`, `hidden_files/headlines-YYYY-MM-DD.md` and `hidden_files/script-YYYY-MM-DD.txt`.
- Set `NEWS_SSH_CMD` to your SSH wrapper. Run `./publish.sh [YYYY-MM-DD]` to import, build, upload and verify. The date defaults to today in New Zealand.
