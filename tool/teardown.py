#!/usr/bin/env python3
"""Teardown: watch and skeleton many videos of one format in a row.

Each video goes through the full watch (ai_watch_video.py) and the skeleton
(skeleton.py build). Videos already done are skipped, so a stopped run picks up
where it left off. Then Claude fills each video's vision.json (skeleton.py
check must pass for every one) and format.py learn merges them into one
format profile.

  python3 tool/teardown.py <list.txt> --out <folder> [--level word]

list.txt: one video per line, a link or a file path, optionally followed by
notes after a space and '#', for example:
  https://www.tiktok.com/@a/video/123  # 10.9M views, 77k followers, 3 days
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).parent


def slug_for(src: str) -> str:
    m = re.search(r"/(?:video|photo|shorts)/([\w-]+)", src) or re.search(r"[?&]v=([\w-]+)", src)
    if m:
        return m.group(1)
    return re.sub(r"[^\w-]+", "-", Path(src).stem)[:60] or "video"


def stats(src: str) -> dict:
    """Public numbers for a link (views, likes, comments, shares, creator), when yt-dlp can read them."""
    if not re.match(r"https?://", src):
        return {}
    r = subprocess.run(["yt-dlp", "-j", "--skip-download", src], capture_output=True, text=True, timeout=120)
    if r.returncode or not r.stdout.strip():
        return {}
    j = json.loads(r.stdout.splitlines()[0])
    keep = ("view_count", "like_count", "comment_count", "repost_count", "duration", "uploader", "channel",
            "channel_follower_count", "timestamp", "title", "webpage_url")
    return {k: j.get(k) for k in keep if j.get(k) is not None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("list")
    ap.add_argument("--out", required=True)
    ap.add_argument("--level", default="word")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    items = []
    for line in Path(a.list).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        src, _, note = line.partition(" #")
        items.append((src.strip(), note.strip()))
    done = []
    for n, (src, note) in enumerate(items, 1):
        d = out / slug_for(src)
        print(f"[{n}/{len(items)}] {src}", flush=True)
        if (d / "skeleton" / "skeleton.json").exists():
            print("      already torn down, skipped", flush=True)
            done.append(d)
            continue
        d.mkdir(parents=True, exist_ok=True)
        info = stats(src)
        info["note"] = note
        info["source"] = src
        (d / "stats.json").write_text(json.dumps(info, indent=1, ensure_ascii=False))
        r = subprocess.run([sys.executable, str(TOOL / "ai_watch_video.py"), src, "--outdir", str(d),
                            "--level", a.level, "--max-height", "1920"], capture_output=True, text=True)
        if r.returncode:
            print(f"      WATCH FAILED: {r.stdout[-400:]}{r.stderr[-400:]}", flush=True)
            continue
        video = next((p for p in d.glob("*") if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")), None)
        video = video or (Path(src) if Path(src).exists() else None)
        if not video:
            print("      no video file found after the watch", flush=True)
            continue
        r = subprocess.run([sys.executable, str(TOOL / "skeleton.py"), "build", str(video), str(d)],
                           capture_output=True, text=True)
        if r.returncode:
            print(f"      SKELETON FAILED: {r.stderr[-600:]}", flush=True)
            continue
        print(f"      done -> {d}/skeleton/SKELETON.md", flush=True)
        done.append(d)
    (out / "teardown.json").write_text(json.dumps({"videos": [str(p) for p in done]}, indent=1))
    print(f"\n{len(done)} of {len(items)} torn down. Next: fill every vision.json (skeleton.py check), "
          f"then: python3 tool/format.py learn {out} --name <format name>")


if __name__ == "__main__":
    sys.exit(main())
