#!/usr/bin/env python3
"""Generate the static site, using Pillow only when binary icons are missing."""
import json
import math
import os
import random
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, time
from email.utils import format_datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
BINARY_ICONS = (
    "favicon.ico", "favicon-16x16.png", "favicon-32x32.png",
    "apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png",
)
SITE = "AI Daily News Audio"
ORIGIN = "https://news.9l.nz"
NZ = ZoneInfo("Pacific/Auckland")


def headlines(markdown):
    for line in markdown.splitlines():
        if not line.lstrip().startswith("- "):
            continue
        text, _, sources = line.lstrip()[2:].rpartition(" — ")
        if not text:
            raise ValueError(f"Missing headline or source separator: {line}")
        links = []
        for url in re.split(r"\s+;\s+", sources.strip()):
            parsed = urlsplit(url)
            if parsed.scheme not in ("https", "http") or not parsed.hostname:
                raise ValueError(f"Invalid headline source: {url}")
            links.append((url, parsed.hostname.removeprefix("www.")))
        yield text.strip(), links


@dataclass
class Episode:
    folder: Path
    day: date
    title: str
    seconds: int
    summary: str

    @classmethod
    def read(cls, folder):
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        day = date.fromisoformat(meta["date"])
        if day.isoformat() != folder.name:
            raise ValueError(f"Episode date does not match {folder.name}")
        return cls(folder, day, meta["title"], round(meta["duration_seconds"]), meta["summary"])

    @property
    def url(self):
        return f"/episodes/{self.day.isoformat()}/"

    @property
    def label(self):
        return f"{self.day:%A}, {self.day.day} {self.day:%B %Y}"

    @property
    def duration(self):
        mins, secs = divmod(self.seconds, 60)
        return f"{mins}:{secs:02d}"


ICONS = {
    "logo": '<path stroke-width="3" d="M2 10v4m5-9v14M12 2v20m5-15v10m5-7v4"/>',
    "rss": '<circle cx="5" cy="19" r="1.8" fill="currentColor" stroke="none"/><path d="M4 11a9 9 0 0 1 9 9M4 4a16 16 0 0 1 16 16"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    "external": '<path d="M5 19 19 5M6 5h13v13"/>',
    "search": '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
    "play": '<path fill="currentColor" stroke="none" d="M6 4Q6 2 8 3L21 11Q22.5 12 21 13L8 21Q6 22 6 20Z"/>',
    "pause": '<path stroke-width="5" stroke-linecap="butt" d="M8 4v16M16 4v16"/>',
    "forward": '<path d="M12 1l3 3-3 3M15 4h-3a9 9 0 1 0 8.1 5"/>',
    "volume": '<path d="M3 9h4l5-5v16l-5-5H3zM16 9q3 3 0 6M19 5q6 7 0 14"/>',
    "muted": '<path d="M3 9h4l5-5v16l-5-5H3zM16 10l5 5m0-5-5 5"/>',
    "download": '<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
}


def icon(name):
    return (f'<svg class="icon icon-{name}" width="20" height="20" viewBox="0 0 24 24" '
            'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def page(title, description, path, content):
    current = 'aria-current="page"' if path == "/" else ""
    return f"""<!doctype html>
<html lang="en-NZ">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <meta name="description" content="{escape(description)}">
  <meta name="theme-color" content="#0c0d12">
  <link rel="icon" href="/favicon.ico" sizes="48x48">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">
  <link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png">
  <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
  <link rel="manifest" href="/site.webmanifest">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-title" content="AI Daily News">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <link rel="canonical" href="{ORIGIN}{path}">
  <link rel="alternate" type="application/rss+xml" title="{SITE}" href="/feed.xml">
  <link rel="stylesheet" href="/style.css">
  <script defer src="/player.js"></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header><div class="wrap mast">
  <a class="brand" href="/">{icon('logo')}{SITE}</a>
  <nav aria-label="Main">
    <a href="/" {current}>Latest</a>
    <a href="/#archive">Archive</a>
    <a class="rss" href="/feed.xml">{icon('rss')}RSS<span> feed</span></a>
  </nav>
</div></header>
<main class="wrap" id="main">{content}</main>
<footer><div class="wrap">
  <span>New episode daily at 5am NZ time</span>
  <a href="/feed.xml">{icon('rss')}RSS feed</a>
</div></footer>
</body>
</html>
"""


def player(ep):
    mp3 = ep.url + "audio.mp3"
    return f"""
<div class="player">
  <audio controls preload="metadata" src="{mp3}" aria-label="{escape(ep.title)}">
    <a href="{mp3}">Download the MP3</a>
  </audio>
  <div class="controls" hidden>
    <button class="toggle" aria-label="Play">{icon('play')}{icon('pause')}</button>
    <button class="jump back" aria-label="Back 15 seconds">{icon('forward')}<span>15</span></button>
    <button class="jump" aria-label="Forward 15 seconds">{icon('forward')}<span>15</span></button>
    <div class="timeline">
      <span class="elapsed">0:00</span>
      <div class="wave">
        <input type="range" aria-label="Seek" min="0" max="{ep.seconds}" value="0" step="0.1">
      </div>
      <span class="duration">{ep.duration}</span>
    </div>
    <button class="speed" aria-label="Playback speed, 1x">1x</button>
    <button class="sound" aria-label="Mute">{icon('volume')}{icon('muted')}</button>
    <a class="download" href="{mp3}" aria-label="Download MP3" title="Download MP3"
       download="ai-news-{ep.day}.mp3">{icon('download')}</a>
  </div>
</div>"""


def hero(ep, latest=False):
    # Date-based episode titles get a consistent display. Retain custom titles.
    normal = f"{ep.day:%A} {ep.day.day} {ep.day:%B %Y}"
    heading = escape(ep.title)
    date_line = f'<time datetime="{ep.day}">{ep.label}</time>'
    if ep.title.removeprefix("AI Daily News — ").replace(",", "") == normal:
        heading = date_line.replace(", ", ",<br>")
        date_line = ""
    link = (f'<a class="details" href="{ep.url}">Headlines &amp; transcript {icon("arrow")}</a>'
            if latest else '<div class="details"><a href="#headlines">Headlines</a><a href="#transcript">Transcript</a></div>')
    return f"""
<article class="hero" id="latest">
  <div class="cover">
    <div class="info">
      <span class="eyebrow">{'Latest episode' if latest else 'Daily briefing'}</span>
      <span class="length">{icon('clock')}{max(1, round(ep.seconds / 60))} min</span>
    </div>
    <h1>{heading}</h1>
    {date_line}
    <p>{escape(ep.summary)}</p>
    {link}
  </div>
  {player(ep)}
</article>"""


def archive_item(ep):
    return f"""
<li><a class="episode" href="{ep.url}">
  <span class="thumbnail">{icon('play')}</span>
  <div><h3><time datetime="{ep.day}">{ep.label}</time></h3>
    <p>{escape(ep.summary)}</p></div>
  <span class="length">{icon('clock')}{ep.duration}</span>{icon('arrow')}
</a></li>"""


def home(episodes):
    content = hero(episodes[0], latest=True) if episodes else "<h1>AI Daily News Audio</h1>"
    content += f"""
<section id="archive">
  <div class="archive-heading">
    <h2>Episode archive</h2>
    <label class="search" hidden>{icon('search')}
      <input type="search" aria-label="Search episodes" placeholder="Search episodes">
    </label>
  </div>
  <ul>{''.join(map(archive_item, episodes))}</ul>
  <p class="empty" role="status" {'hidden' if episodes else ''}>No episodes found.</p>
</section>"""
    return page(SITE, "A daily audio briefing on AI news, with sources and full transcripts.", "/", content)


def load_timings(ep, tokens):
    path = ep.folder / "timings.json"
    if not path.is_file() or os.getenv("OMIT_TIMINGS_FOR") == ep.folder.name:
        return None
    try:
        words = json.loads(path.read_text(encoding="utf-8"))["words"]
        if [word["w"] for word in words] != tokens:
            raise ValueError("words do not match script")
        previous = 0
        for word in words:
            start, end = word["s"], word["e"]
            if not (previous <= start <= end and math.isfinite(end)):
                raise ValueError("invalid time range")
            previous = start
        return words
    except (ValueError, TypeError, KeyError) as error:
        print(f"Warning: ignoring {path}: {error}", file=sys.stderr)
        return None


def transcript(ep, dest):
    script = (ep.folder / "script.txt").read_text(encoding="utf-8").strip()
    words = load_timings(ep, script.split())
    if words:
        shutil.copyfile(ep.folder / "timings.json", dest / "timings.json")
        timings = iter(words)

    def render_word(match):
        word = next(timings)
        return (f'<span data-start="{word["s"]}" data-end="{word["e"]}">'
                f'{escape(match.group())}</span>')

    paragraphs = []
    for para in re.split(r"\n\s*\n", script):
        body = re.sub(r"\S+", render_word, para) if words else escape(para)
        paragraphs.append(f"<p>{body}</p>")
    return "\n".join(paragraphs)


def episode_page(ep, older, newer, dest):
    items = []
    for title, links in headlines((ep.folder / "headlines.md").read_text(encoding="utf-8")):
        sources = "".join(f'<a href="{escape(url)}">{escape(domain)} {icon("external")}</a>'
                          for url, domain in links)
        items.append(f'<li>{escape(title)}<div class="sources">{sources}</div></li>')

    nav = ""
    if older:
        nav += f'<a rel="prev" href="{older.url}">{icon("arrow")} Previous episode</a>'
    if newer:
        nav += f'<a rel="next" href="{newer.url}">Next episode {icon("arrow")}</a>'
    content = hero(ep) + f"""
<div class="reading">
  <section id="headlines"><h2>Headlines</h2>
    <ol>{''.join(items)}</ol>
  </section>
  <section id="transcript">
    <h2>Full transcript</h2>
    <div class="follow" hidden>
      <span>Select a word to seek</span>
      <button aria-pressed="true">Auto-scroll</button>
    </div>
    {transcript(ep, dest)}
  </section>
  <nav class="neighbours" aria-label="Episodes">
    {nav or '<a href="/#archive">All episodes</a>'}
  </nav>
</div>"""
    return page(f"{ep.title} | {SITE}", ep.summary, ep.url, content)


def feed(episodes):
    rss = ET.Element("rss", version="2.0", **{"xmlns:atom": "http://www.w3.org/2005/Atom"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = SITE
    ET.SubElement(channel, "link").text = ORIGIN + "/"
    ET.SubElement(channel, "description").text = "Daily AI news briefing at 5am New Zealand time."
    ET.SubElement(channel, "language").text = "en-NZ"
    ET.SubElement(channel, "atom:link", href=ORIGIN + "/feed.xml", rel="self", type="application/rss+xml")
    for ep in episodes:
        item = ET.SubElement(channel, "item")
        url = ORIGIN + ep.url
        ET.SubElement(item, "title").text = ep.title
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid", isPermaLink="true").text = url
        ET.SubElement(item, "description").text = ep.summary
        published = datetime.combine(ep.day, time(5), tzinfo=NZ)
        ET.SubElement(item, "pubDate").text = format_datetime(published)
        ET.SubElement(item, "enclosure", url=url + "audio.mp3", type="audio/mpeg",
                      length=str((ep.folder / "audio.mp3").stat().st_size))
    ET.indent(rss)
    ET.ElementTree(rss).write(PUBLIC / "feed.xml", encoding="utf-8", xml_declaration=True)


def build():
    if PUBLIC.is_symlink():
        raise RuntimeError("Refusing to rebuild through a public/ symlink")
    if any(not (ROOT / name).is_file() for name in BINARY_ICONS):
        try:
            import make_icons
        except ModuleNotFoundError as exc:
            if exc.name != "PIL":
                raise
            raise RuntimeError(
                "Generating missing icons requires Pillow. Install it with 'pip install Pillow' "
                "or run 'python3 make_icons.py' in an environment with Pillow installed."
            ) from exc
        make_icons.main()

    if PUBLIC.exists():
        shutil.rmtree(PUBLIC)
    PUBLIC.mkdir()
    for name in ("style.css", "player.js", "site.webmanifest", "favicon.svg", *BINARY_ICONS):
        shutil.copyfile(ROOT / name, PUBLIC / name)
    (PUBLIC / "sunrise.svg").write_text(sunrise(), encoding="utf-8")
    (PUBLIC / "wave.svg").write_text(waveform(), encoding="utf-8")
    folders = sorted((ROOT / "episodes").glob("????-??-??"), reverse=True)
    episodes = [Episode.read(folder) for folder in folders if folder.is_dir()]
    for i, ep in enumerate(episodes):
        dest = PUBLIC / "episodes" / ep.folder.name
        dest.mkdir(parents=True)
        shutil.copyfile(ep.folder / "audio.mp3", dest / "audio.mp3")
        older = episodes[i + 1] if i + 1 < len(episodes) else None
        newer = episodes[i - 1] if i else None
        (dest / "index.html").write_text(episode_page(ep, older, newer, dest), encoding="utf-8")
    (PUBLIC / "index.html").write_text(home(episodes), encoding="utf-8")
    missing = """<section class="missing"><span class="eyebrow">404</span>
    <h1>Page not found</h1><a class="details" href="/">Listen to the latest episode</a></section>"""
    (PUBLIC / "404.html").write_text(page(f"Page not found | {SITE}", "Page not found", "/404.html", missing), encoding="utf-8")
    feed(episodes)
    # The nginx container may run as a different user from the publisher.
    PUBLIC.chmod(0o755)
    for path in PUBLIC.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)
    print(f"Built {len(episodes)} episode(s) in {PUBLIC}")


def waveform():
    rng = random.Random(5)
    bars = []
    for x in range(2, 402, 4):
        envelope = 0.32 + 0.68 * abs(math.sin(x * .072) * math.cos(x * .043))
        height = round(2 + 18 * envelope * rng.uniform(.2, 1))
        bars.append(f"M{x} {22-height}v{height*2}")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="44">'
            f'<path stroke="white" stroke-width="2.5" stroke-linecap="round" d="{"".join(bars)}"/></svg>')


def sunrise():
    """Draw the cover as layers of sound waves against a dawn sky."""
    rng = random.Random(14)
    svg = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">
<defs>
  <radialGradient id="sky" cx="67%" cy="64%" r="65%" gradientTransform="translate(0 -.38) scale(1 1.6)">
    <stop stop-color="#ff8643"/><stop offset=".23" stop-color="#be4934"/>
    <stop offset=".46" stop-color="#612d35"/><stop offset=".72" stop-color="#2c202c"/>
    <stop offset="1" stop-color="#17171f"/>
  </radialGradient>
  <linearGradient id="sun" x2="0" y2="1">
    <stop stop-color="#ffedb2"/><stop offset=".5" stop-color="#ffb265"/>
    <stop offset="1" stop-color="#ff6836"/>
  </linearGradient>
  <filter id="grain">
    <feTurbulence type="fractalNoise" baseFrequency=".7" numOctaves="3" stitchTiles="stitch"/>
  </filter>
</defs>
<path fill="url(#sky)" d="M0 0h800v400H0z"/>''']
    for _ in range(200):
        x, y = rng.randrange(800), rng.randrange(265)
        svg.append(f'<circle cx="{x}" cy="{y}" r="{rng.choice([.5,.7,1])}" fill="#fff4dd" opacity="{rng.uniform(.2,.9):.2f}"/>')
    svg.append('<circle cx="536" cy="184" r="107" fill="url(#sun)"/>')

    # Each row is a Bezier ridge and the lower contour it gradually blends into.
    layers = [
        ("#8f3535", "#ffb064", [285, 120,320, 211,126, 357,192, 522,265, 563,119, 697,171, 738,186, 758,169, 800,151]),
        ("#612637", "#ff8546", [207, 170,203, 226,313, 388,230, 543,151, 596,309, 740,203, 772,178, 790,180, 800,181]),
        ("#421f31", "#ff7843", [317, 152,355, 268,140, 438,242, 603,341, 642,91, 779,162, 790,168, 794,171, 800,174]),
        ("#281929", "#ff7140", [319, 200,134, 293,354, 475,284, 600,236, 675,326, 769,229, 779,219, 793,211, 800,207]),
        ("#191622", "#ed5b39", [270, 174,358, 259,184, 447,297, 582,378, 684,213, 768,276, 778,284, 791,292, 800,298]),
        ("#15151d", "#bf4940", [385, 271,384, 349,267, 512,341, 639,398, 710,309, 771,325, 784,328, 795,328, 800,328]),
    ]
    for fill, stroke, ridge in layers:
        svg.append(f'<path d="M0 {ridge[0]}C{" ".join(map(str, ridge[1:]))}V410H0Z" fill="{fill}"/>')
        for i in range(34):
            t = i / 34
            curve = [round(v + (460 - v) * t**1.25, 1) if j % 2 == 0 else v
                     for j, v in enumerate(ridge)]
            svg.append(f'<path d="M0 {curve[0]}C{" ".join(map(str, curve[1:]))}" fill="none" '
                       f'stroke="{stroke}" stroke-width=".9" opacity="{.93*(1-t)**2:.2f}"/>')
    svg.append('<path filter="url(#grain)" opacity=".1" d="M0 0h800v400H0z"/></svg>')
    return "\n".join(svg)


if __name__ == "__main__":
    build()
