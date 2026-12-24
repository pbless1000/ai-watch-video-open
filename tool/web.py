"""
AI Watch Video – Browser Interface

A local web UI that wraps the same tool the terminal menu uses.
Start it with: python web.py  (or double-click "Start AI Watch Video (Browser).bat")
"""

import json, os, re, shutil, subprocess, sys, threading, time, uuid, zipfile
from datetime import date
from pathlib import Path

try:
    from flask import (Flask, Response, abort, jsonify, request,
                       send_file, send_from_directory)
except ImportError:
    print("Installing Flask (one-time)...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "flask"])
    from flask import (Flask, Response, abort, jsonify, request,
                       send_file, send_from_directory)

TOOL_DIR = Path(__file__).resolve().parent
REPO_DIR = TOOL_DIR.parent
WATCHED_DIR = REPO_DIR / "watched"
UPLOAD_DIR = TOOL_DIR / "uploads"
SETTINGS_FILE = TOOL_DIR / "menu_settings.json"
DEFAULTS = {"browser": "", "whisper_model": "auto", "chapter_minutes": 10, "proxy": ""}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024 * 1024

jobs = {}


# ── helpers ─────────────────────────────────────────────────────────

def load_settings():
    try:
        return {**DEFAULTS, **json.loads(SETTINGS_FILE.read_text())}
    except Exception:
        return dict(DEFAULTS)


def save_settings(s):
    SETTINGS_FILE.write_text(json.dumps(s, indent=1))


def slug_for(name, level="word"):
    keep = "".join(c.lower() if c.isalnum() else "-" for c in name)[:50].strip("-")
    while "--" in keep:
        keep = keep.replace("--", "-")
    suffix = "" if level == "word" else f"-{level}"
    return f"{date.today().isoformat()}-{keep or 'video'}{suffix}"


def run_job(job_id, source, level, start_time, end_time):
    job = jobs[job_id]
    job["status"] = "running"

    if source.startswith(("http://", "https://")):
        name = source.rstrip("/").split("/")[-1].split("?")[0] or "video"
    else:
        name = Path(source).stem

    slug = slug_for(name, level)
    job["slug"] = slug
    outdir = WATCHED_DIR / slug

    s = load_settings()
    cmd = [
        sys.executable, str(TOOL_DIR / "ai_watch_video.py"),
        source, "--outdir", str(outdir), "--level", level,
        "--chapter-minutes", str(s["chapter_minutes"]),
    ]
    if s.get("whisper_model") and s["whisper_model"] != "auto":
        cmd += ["--whisper-model", s["whisper_model"]]
    if start_time:
        cmd += ["--start", start_time]
    if end_time:
        cmd += ["--end", end_time]
    if s.get("browser"):
        cmd += ["--cookies-from-browser", s["browser"]]
    if s.get("proxy"):
        cmd += ["--proxy", s["proxy"]]

    try:
        env = dict(os.environ)
        bin_dir = TOOL_DIR / "bin"
        if bin_dir.is_dir():
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")

        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, cwd=str(TOOL_DIR), env=env,
        )
        for line in proc.stdout:
            job["lines"].append(line.rstrip("\n"))
        proc.wait()

        if proc.returncode == 0 and (outdir / "overview.md").exists():
            job["status"] = "done"
        elif proc.returncode == 2:
            job["status"] = "error"
            job["error"] = "Download failed — the link may be blocked or invalid."
        else:
            job["status"] = "error"
            job["error"] = f"Processing failed (exit code {proc.returncode})."
    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)


# ── page routes ─────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory(str(TOOL_DIR), "web_ui.html")


# ── API routes ──────────────────────────────────────────────────────

@app.route("/api/watch", methods=["POST"])
def api_watch():
    source = ""
    level = request.form.get("level", "word")
    start_time = request.form.get("start", "").strip() or None
    end_time = request.form.get("end", "").strip() or None

    if "file" in request.files and request.files["file"].filename:
        f = request.files["file"]
        UPLOAD_DIR.mkdir(exist_ok=True)
        filepath = UPLOAD_DIR / f.filename
        f.save(str(filepath))
        source = str(filepath)
    else:
        source = request.form.get("link", "").strip()

    if not source:
        return jsonify({"error": "No video source provided"}), 400

    job_id = uuid.uuid4().hex[:8]
    jobs[job_id] = {
        "status": "starting", "lines": [], "slug": None,
        "error": None, "source": source,
    }

    t = threading.Thread(
        target=run_job, args=(job_id, source, level, start_time, end_time),
        daemon=True,
    )
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/api/progress/<job_id>")
def api_progress(job_id):
    if job_id not in jobs:
        return jsonify({"error": "Job not found"}), 404

    def stream():
        job = jobs[job_id]
        sent = 0
        while True:
            while sent < len(job["lines"]):
                yield f"data: {json.dumps({'type': 'log', 'line': job['lines'][sent]})}\n\n"
                sent += 1
            if job["status"] == "done":
                yield f"data: {json.dumps({'type': 'done', 'slug': job['slug']})}\n\n"
                return
            if job["status"] == "error":
                msg = job.get("error", "Unknown error")
                yield f"data: {json.dumps({'type': 'error', 'message': msg})}\n\n"
                return
            time.sleep(0.3)

    return Response(
        stream(), mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/api/videos")
def api_videos():
    videos = []
    if WATCHED_DIR.exists():
        for d in sorted(WATCHED_DIR.iterdir(), reverse=True):
            if not d.is_dir():
                continue
            notes = d / "notes.md"
            overview = d / "overview.md"
            summary = ""
            if notes.exists():
                in_summary = False
                for line in notes.read_text(encoding="utf-8", errors="replace").splitlines():
                    if "## One-line summary" in line:
                        in_summary = True
                        continue
                    if in_summary and line.strip() and not line.startswith("#"):
                        summary = line.strip()
                        break

            thumb = None
            chapters_dir = d / "chapters"
            if chapters_dir.exists():
                sheets = sorted(chapters_dir.glob("*_sheet_*.jpg"))
                if sheets:
                    thumb = f"/api/video/{d.name}/file/chapters/{sheets[0].name}"

            videos.append({
                "slug": d.name,
                "has_notes": notes.exists(),
                "has_overview": overview.exists(),
                "summary": summary,
                "thumbnail": thumb,
            })
    return jsonify(videos)


@app.route("/api/video/<slug>/notes")
def api_video_notes(slug):
    p = WATCHED_DIR / slug / "notes.md"
    if not p.exists():
        return "No notes yet.", 404
    return (p.read_text(encoding="utf-8", errors="replace"), 200,
            {"Content-Type": "text/plain; charset=utf-8"})


@app.route("/api/video/<slug>/overview")
def api_video_overview(slug):
    p = WATCHED_DIR / slug / "overview.md"
    if not p.exists():
        return "No overview.", 404
    return (p.read_text(encoding="utf-8", errors="replace"), 200,
            {"Content-Type": "text/plain; charset=utf-8"})


@app.route("/api/video/<slug>/chapters")
def api_video_chapters(slug):
    d = WATCHED_DIR / slug / "chapters"
    if not d.exists():
        return jsonify([])
    files = sorted(f.name for f in d.iterdir()
                   if f.suffix in (".jpg", ".jpeg", ".png", ".md"))
    return jsonify(files)


@app.route("/api/video/<slug>/frames")
def api_video_frames(slug):
    d = WATCHED_DIR / slug / "frames"
    if not d.exists():
        return jsonify([])
    files = sorted(f.name for f in d.iterdir()
                   if f.suffix in (".jpg", ".jpeg", ".png"))
    return jsonify(files)


@app.route("/api/video/<slug>/file/<path:filepath>")
def api_video_file(slug, filepath):
    base = (WATCHED_DIR / slug).resolve()
    target = (base / filepath).resolve()
    if not str(target).startswith(str(base)):
        abort(403)
    if not target.exists():
        abort(404)
    return send_from_directory(str(target.parent), target.name)


@app.route("/api/video/<slug>/zip")
def api_video_zip(slug):
    outdir = WATCHED_DIR / slug
    if not outdir.exists():
        abort(404)
    zpath = outdir.with_suffix(".zip")
    if not zpath.exists():
        try:
            tl = json.loads((outdir / "timeline.json").read_text())
            keep = {f["file"] for f in tl["frames"] if f.get("highlight")}
        except Exception:
            keep = set()
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for p in outdir.rglob("*"):
                rel = p.relative_to(outdir).as_posix()
                if p.is_dir() or p.suffix.lower() in (".mp4", ".mkv", ".webm", ".m4a"):
                    continue
                if rel.startswith("frames/") and rel not in keep:
                    continue
                z.write(p, f"{outdir.name}/{rel}")
    return send_file(str(zpath), as_attachment=True, download_name=f"{slug}.zip")


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "GET":
        return jsonify(load_settings())
    data = request.get_json()
    if data:
        s = load_settings()
        s.update(data)
        save_settings(s)
    return jsonify({"ok": True})


@app.route("/api/check")
def api_check():
    results = []
    for mod, what in [
        ("faster_whisper", "Speech-to-text"),
        ("transformers", "Word timing"),
        ("torch", "Word timing engine"),
        ("cv2", "Picture analysis"),
        ("av", "Video reading"),
        ("imagehash", "Duplicate check"),
        ("yt_dlp", "Link downloads"),
    ]:
        try:
            __import__(mod)
            results.append({"name": what, "module": mod, "ok": True})
        except Exception:
            results.append({"name": what, "module": mod, "ok": False})

    for progs, what in [(["ffmpeg"], "Video tools"),
                        (["deno", "node"], "YouTube helper")]:
        found = any(shutil.which(p) for p in progs)
        results.append({"name": what, "module": "/".join(progs), "ok": found})

    return jsonify(results)


@app.route("/api/benchmark")
def api_benchmark():
    for p in (REPO_DIR / "benchmarks" / "test-videos" / "levels_benchmark.json",
              REPO_DIR / "test-videos" / "levels_benchmark.json"):
        try:
            return jsonify({r["level"]: r for r in json.loads(p.read_text())})
        except Exception:
            continue
    return jsonify({})


# ── main ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    WATCHED_DIR.mkdir(parents=True, exist_ok=True)
    port = 8910
    print(f"\n  AI Watch Video is running at http://localhost:{port}")
    print("  Press Ctrl+C to stop.\n", flush=True)
    import webbrowser
    webbrowser.open(f"http://localhost:{port}")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
