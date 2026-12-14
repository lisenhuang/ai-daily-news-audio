#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if (( $# > 1 )); then
    echo "Usage: ./publish.sh [YYYY-MM-DD]" >&2
    exit 2
fi

day=${1-$(TZ=Pacific/Auckland date +%F)}
python3 - "$day" <<'PY'
import sys
from datetime import date
try:
    if date.fromisoformat(sys.argv[1]).isoformat() != sys.argv[1]:
        raise ValueError
except ValueError:
    sys.exit("Expected a valid date in YYYY-MM-DD format")
PY

source_dir="${NEWS_SOURCE_DIR:-$HOME/workspace/goals/daily-ai-news-audio-briefing}"
ssh_cmd=("$HOME/workspace/bin/ssh-sg")
if [[ -n ${NEWS_SSH_CMD:-} ]]; then
    read -r -a ssh_cmd <<< "$NEWS_SSH_CMD"
fi
episode="episodes/$day"
audio="$source_dir/files/ai-news-$day.mp3"
headlines="$source_dir/hidden_files/headlines-$day.md"
script="$source_dir/hidden_files/script-$day.txt"
for file in "$audio" "$headlines" "$script"; do
    if [[ ! -s "$file" ]]; then
        echo "Missing or empty input: $file" >&2
        exit 1
    fi
done

mkdir -p "$episode"
copy_changed() {
    if ! cmp -s "$1" "$2"; then
        cp -- "$1" "$2"
    fi
}
copy_changed "$audio" "$episode/audio.mp3"
copy_changed "$headlines" "$episode/headlines.md"
copy_changed "$script" "$episode/script.txt"

python3 -B - "$episode" <<'PY'
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from backend import headlines

folder = Path(sys.argv[1])
# Retain the privacy check across all local episodes.
for episode in folder.parent.glob("????-??-??"):
    for name in ("script.txt", "headlines.md"):
        path = episode / name
        if re.search(r"\b(Ethan|Lisen)\b", path.read_text(encoding="utf-8"), re.IGNORECASE):
            sys.exit(f"Privacy check failed: personal name found in {path}. Publishing stopped.")

duration = subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "format=duration",
    "-of", "default=noprint_wrappers=1:nokey=1", str(folder / "audio.mp3")
], text=True)
meta = folder / "meta.json"
if meta.exists():
    metadata = json.loads(meta.read_text(encoding="utf-8"))
else:
    day = date.fromisoformat(folder.name)
    first = headlines((folder / "headlines.md").read_text(encoding="utf-8"))[0]["text"]
    metadata = {
        "date": day.isoformat(),
        "title": f"AI Daily News — {day:%A} {day.day} {day:%B %Y}",
        "summary": first if len(first) <= 180 else first[:179].rstrip() + "…",
    }
metadata["duration_seconds"] = round(float(duration))
meta.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY

files=(meta.json headlines.md script.txt audio.mp3)
timings="$episode/timings.json"
if [[ ! -s "$timings" || "$episode/audio.mp3" -nt "$timings" || "$episode/script.txt" -nt "$timings" ]]; then
    if ! "$HOME/workspace/whisper-venv/bin/python" align_timings.py "$episode"; then
        echo "Warning: alignment failed for $day. Publishing with a plain transcript." >&2
        timings=""
    fi
fi

if [[ -s "$timings" ]]; then
    files+=(timings.json)
fi

# Upload only this episode. Clear any stale alignment before a plain re-import.
remote="/opt/ai-daily-news/incoming/$day"
tar -czf - -C "$episode" "${files[@]}" | "${ssh_cmd[@]}" "
    set -eu
    mkdir -p '$remote'
    rm -f '$remote/timings.json'
    tar -xzf - -C '$remote'
    docker exec ai-daily-news python3 backend.py import-episode '/incoming/$day'
"

curl -fsS "https://news.9l.nz/api/episodes/$day" | python3 -c '
import json, sys
if json.load(sys.stdin).get("date") != sys.argv[1]:
    sys.exit("Published episode date mismatch")
' "$day"
curl -fsS -o /dev/null https://news.9l.nz/
printf 'Published https://news.9l.nz/episodes/%s/\n' "$day"
