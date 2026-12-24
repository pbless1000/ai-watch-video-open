#!/usr/bin/env python3
"""
AI Watch Video: step-by-step menu for your own computer.

Start it by double-clicking "Start AI Watch Video" (Windows: .bat, Mac:
.command) after running the installer once. Everything is chosen by typing a
number and pressing Enter; a file picker opens when you need to choose a video.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
if (HERE / "bin").is_dir():  # helper programs the installer put next to the tool
    os.environ["PATH"] = str(HERE / "bin") + os.pathsep + os.environ.get("PATH", "")
TOOL = HERE / "ai_watch_video.py"
WATCHED = HERE.parent / "watched"
SETTINGS_FILE = HERE / "menu_settings.json"
DEFAULTS = {"browser": "", "whisper_model": "auto", "chapter_minutes": 10, "proxy": ""}
LEVEL_ORDER = ["word", "scene", "sentence", "frame"]
LEVEL_TEXT = {
    "word": "Word (recommended): word-to-frame alignment, every word matched to the exact picture",
    "scene": "Scene: quick skim, key pictures per shot (less precise)",
    "sentence": "Sentence: pictures matched to whole sentences",
    "frame": "Frame: every frame checked, largest speech model (slowest, most detailed)",
}
BROWSERS = ["chrome", "edge", "firefox", "safari", "brave", "opera", "vivaldi"]


# ---------------------------------------------------------------- helpers
def load_settings() -> dict:
    try:
        return {**DEFAULTS, **json.loads(SETTINGS_FILE.read_text())}
    except Exception:
        return dict(DEFAULTS)


def save_settings(s: dict) -> None:
    SETTINGS_FILE.write_text(json.dumps(s, indent=1))


def say(text: str = "") -> None:
    print(text, flush=True)


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return "0"


def choose(title: str, options: list[str], allow_back: bool = True) -> int:
    """Show a numbered list; return the chosen index (0-based), or -1 for back."""
    while True:
        say()
        say(title)
        for i, o in enumerate(options, 1):
            say(f"  {i}. {o}")
        if allow_back:
            say("  0. Back")
        a = ask("Type a number and press Enter: ")
        if allow_back and a == "0":
            return -1
        if a.isdigit() and 1 <= int(a) <= len(options):
            return int(a) - 1
        say("That isn't one of the numbers above. Please try again.")


def pause() -> None:
    ask("\nPress Enter to go back to the menu...")


def open_folder(path: Path) -> None:
    try:
        if platform.system() == "Windows":
            os.startfile(path)  # noqa: S606 (opens File Explorer)
        elif platform.system() == "Darwin":
            subprocess.run(["open", str(path)], check=False)
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except Exception:
        say(f"Couldn't open it automatically. It's here: {path}")


def pick_file() -> str:
    """Open a file picker; fall back to typing or dragging a path in."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(
            title="Choose a video",
            filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm *.avi *.m4v"), ("All files", "*.*")])
        root.destroy()
        if path:
            return path
    except Exception:
        pass
    say("Type the video's location, or drag the video file into this window, then press Enter.")
    return ask("Video file: ").strip().strip('"').strip("'")


def slug_for(name: str) -> str:
    keep = "".join(c.lower() if c.isalnum() else "-" for c in name)[:50].strip("-")
    while "--" in keep:
        keep = keep.replace("--", "-")
    return f"{date.today().isoformat()}-{keep or 'video'}"


# ---------------------------------------------------------------- actions
def benchmark() -> dict:
    """Measured accuracy/speed per level, if the benchmark results are present."""
    for p in (HERE.parent / "benchmarks" / "test-videos" / "levels_benchmark.json",
              HERE.parent / "test-videos" / "levels_benchmark.json"):
        try:
            return {r["level"]: r for r in json.loads(p.read_text())}
        except Exception:
            continue
    return {}


def choose_level() -> str | None:
    b = benchmark()
    opts = []
    for lv in LEVEL_ORDER:
        extra = ""
        if lv in b:
            r = b[lv]
            extra = f"\n       accuracy {r['accuracy_score']}/100"
            if "seconds_per_minute" in r:
                extra += f", about {r['seconds_per_minute']} s of processing per minute of video"
        opts.append(LEVEL_TEXT[lv] + extra)
    i = choose("Choose the detail level for this video:", opts)
    return None if i < 0 else LEVEL_ORDER[i]


def choose_focus() -> tuple[str | None, str | None] | None:
    i = choose("Which part of the video?", ["The whole video", "Only part of it (choose start and end)"])
    if i < 0:
        return None
    if i == 0:
        return (None, None)
    say("Type times as seconds (90) or minutes:seconds (1:30).")
    start = ask("Start at: ") or None
    end = ask("End at (leave empty for the end of the video): ") or None
    return (start, end)


def run_tool(source: str, name: str, s: dict, level: str = "word",
             start: str | None = None, end: str | None = None) -> Path | None:
    out = WATCHED / slug_for(name + ("" if level == "word" else f"-{level}"))
    cmd = [sys.executable, str(TOOL), source, "--outdir", str(out), "--level", level,
           "--chapter-minutes", str(s["chapter_minutes"])]
    if s.get("whisper_model") and s["whisper_model"] != "auto":
        cmd += ["--whisper-model", s["whisper_model"]]
    if start:
        cmd += ["--start", start]
    if end:
        cmd += ["--end", end]
    if s.get("browser"):
        cmd += ["--cookies-from-browser", s["browser"]]
    if s.get("proxy"):
        cmd += ["--proxy", s["proxy"]]
    say()
    say("Working on it. A 1-minute video takes about a minute; an hour-long video")
    say("can take around 45 minutes or more, depending on your computer. You can")
    say("leave this window open and do other things.")
    say()
    code = subprocess.run(cmd).returncode
    if code != 0 or not (out / "overview.md").exists():
        say()
        say("It didn't finish. The message just above says why.")
        say("If it's a link that was blocked, try Settings > 'Use my browser's sign-in',")
        say("or save the video to your computer and use option 1 instead.")
        return None
    say()
    say(f"Done. Results are in: {out}")
    return out


def after_run(out: Path) -> None:
    i = choose("What next?", ["Open the results folder",
                              "Make a small zip to upload to Claude (so Claude can write notes)",
                              "Back to the main menu"], allow_back=False)
    if i == 0:
        open_folder(out)
        pause()
    elif i == 1:
        make_zip(out)


def make_zip(out: Path) -> None:
    """overview + chapter pages + contact sheets + highlight pictures + timeline.json."""
    zpath = out.with_suffix(".zip")
    try:
        tl = json.loads((out / "timeline.json").read_text())
        keep = {f["file"] for f in tl["frames"] if f.get("highlight")}
    except Exception:
        keep = set()
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in out.rglob("*"):
            rel = p.relative_to(out).as_posix()
            if p.is_dir() or p.suffix.lower() in (".mp4", ".mkv", ".webm", ".m4a"):
                continue
            if rel.startswith("frames/") and rel not in keep:
                continue
            z.write(p, f"{out.name}/{rel}")
    mb = zpath.stat().st_size / 1e6
    say()
    say(f"Made {zpath.name} ({mb:.1f} MB) next to the results folder.")
    say("To have Claude write the notes: open a Claude chat, attach this zip, and")
    say("type: 'Unzip this AI Watch Video result, read overview.md first, then write my notes.'")
    open_folder(zpath.parent)
    pause()


def watch_file(s: dict) -> None:
    path = pick_file()
    if not path:
        return
    p = Path(path).expanduser()
    if not p.exists():
        say(f"I can't find a file at: {p}")
        pause()
        return
    level = choose_level()
    focus = choose_focus() if level else None
    if not level or focus is None:
        return
    out = run_tool(str(p), p.stem, s, level, *focus)
    if out:
        after_run(out)
    else:
        pause()


def watch_link(s: dict) -> None:
    say()
    say("Paste the video's link (YouTube, TikTok, Instagram or other), then press Enter.")
    say("Tip: in most windows, right-click pastes.")
    url = ask("Link: ")
    if not url.startswith(("http://", "https://")):
        say("That doesn't look like a link (it should start with https://).")
        pause()
        return
    name = url.rstrip("/").split("/")[-1].split("?")[0] or "video"
    level = choose_level()
    focus = choose_focus() if level else None
    if not level or focus is None:
        return
    out = run_tool(url, name, s, level, *focus)
    if out:
        after_run(out)
    else:
        pause()


def my_videos() -> None:
    items = sorted([p for p in WATCHED.glob("*") if p.is_dir()], reverse=True) if WATCHED.exists() else []
    if not items:
        say("\nNo videos watched yet.")
        pause()
        return
    i = choose("Your watched videos (newest first):", [p.name for p in items[:20]])
    if i < 0:
        return
    out = items[i]
    j = choose(out.name, ["Open its folder", "Make a small zip to upload to Claude"])
    if j == 0:
        open_folder(out)
        pause()
    elif j == 1:
        make_zip(out)


def settings_menu(s: dict) -> None:
    while True:
        i = choose("Settings", [
            f"Use my browser's sign-in for links: {s['browser'] or 'off'}",
            f"Speech model: {s['whisper_model']}  (auto = chosen by the level; or always small / base / medium)",
            f"Chapter length for long videos: {s['chapter_minutes']} minutes",
            f"Proxy: {'set' if s['proxy'] else 'off'}"])
        if i < 0:
            return
        if i == 0:
            say("\nThis lets the tool use the sign-in of a browser on this computer, which")
            say("helps with Instagram and age-restricted YouTube videos. You must be signed")
            say("in to that site in that browser. Close the browser first if it's Chrome or Edge.")
            k = choose("Which browser?", ["Off"] + BROWSERS)
            if k >= 0:
                s["browser"] = "" if k == 0 else BROWSERS[k - 1]
        elif i == 1:
            k = choose("Speech model", ["auto (recommended: chosen by the level)", "always small",
                                        "always base (faster)", "always medium (more accurate, slower)"])
            if k >= 0:
                s["whisper_model"] = ["auto", "small", "base", "medium"][k]
        elif i == 2:
            v = ask("Chapter length in minutes (for example 10): ")
            if v.replace(".", "", 1).isdigit() and float(v) > 0:
                s["chapter_minutes"] = float(v)
        elif i == 3:
            say("\nOnly needed if links are blocked even with the browser sign-in.")
            say("Paste the proxy address your proxy company gave you, or leave empty to turn it off.")
            s["proxy"] = ask("Proxy address: ")
        save_settings(s)


def check_install() -> None:
    say("\nChecking the installation...")
    ok = True
    for mod, what in [("faster_whisper", "speech-to-text"), ("transformers", "word timing"),
                      ("torch", "word timing engine"), ("cv2", "picture analysis"),
                      ("av", "video reading"), ("imagehash", "duplicate check"), ("yt_dlp", "link downloads")]:
        try:
            __import__(mod)
            say(f"  OK   {what}")
        except Exception:
            ok = False
            say(f"  MISSING   {what} ({mod})")
    checks = [(["ffmpeg"], "video tools (needed for links)"),
              (["deno", "node"], "YouTube helper (needed for YouTube links)")]
    for progs, what in checks:
        if any(shutil.which(p) for p in progs):
            say(f"  OK   {what}")
        else:
            ok = False
            say(f"  MISSING   {what}")
    say()
    say("Everything is in place." if ok else
        "Something is missing: run the installer again (see the guide in the 'For Mac' or 'For Windows' folder), then check again.")
    pause()


HELP = """
How to use AI Watch Video on this computer

  1. Watch a video file   Pick a video saved on this computer.
  2. Watch from a link    Paste a YouTube, TikTok, Instagram (or other) link.
  3. My watched videos    Open past results, or zip them for Claude.

What you get (in the 'watched' folder, one folder per video):
  overview.md           the story of the video: every sentence, grouped by shot
  chapters/             detail pages and 'contact sheets' (many small pictures)
  frames/               the pictures, named with their exact time
  timeline.json         every word linked to the picture on screen when said

To get written notes, use 'Make a small zip to upload to Claude' and attach
the zip in a Claude chat.

If a link fails: try Settings > 'Use my browser's sign-in', or save the video
to your computer and use option 1.
"""


def main() -> None:
    s = load_settings()
    WATCHED.mkdir(parents=True, exist_ok=True)
    while True:
        say()
        say("=" * 52)
        say("  AI Watch Video: main menu")
        say("=" * 52)
        i = choose("What would you like to do?", [
            "Watch a video file on this computer",
            "Watch a video from a link (YouTube, TikTok, Instagram...)",
            "My watched videos",
            "Settings",
            "Check the installation",
            "Help",
            "Exit"], allow_back=False)
        if i == 0:
            watch_file(s)
        elif i == 1:
            watch_link(s)
        elif i == 2:
            my_videos()
        elif i == 3:
            settings_menu(s)
        elif i == 4:
            check_install()
        elif i == 5:
            say(HELP)
            pause()
        else:
            say("Goodbye.")
            return


if __name__ == "__main__":
    main()
