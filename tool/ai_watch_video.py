#!/usr/bin/env python3
"""
AI Watch Video V3.0

Turns a video (YouTube or other link, or a local file) into one folder Claude
can read to understand the whole video: what is said (sentence by sentence and
word by word), what is on screen, and exactly how the two line up.

Output folder
    overview.md          START HERE. Reading guide, chapter list, and the whole
                         transcript organised shot by shot (text only, cheap).
    chapters/            one detailed page per chapter (default 10 minutes):
      chapter_01.md        every kept picture with the full sentence(s) it falls
                           in, the words said on that exact picture in bold
      chapter_01_sheet_1.jpg  up to 48 pictures on one image: Claude "sees" a
                           whole chapter cheaply before opening single pictures
    frames/              the kept pictures, e.g. f0007_00m03.200s_motion-peak.jpg
    timeline.json        everything, cross-referenced, for exact lookups
    source.mp4           the downloaded video (not meant to be committed)

How the layers fit together
    video -> chapters -> shots -> sentences -> words
                         shots -> pictures  <- words (each word names the
                                                picture on screen when said)

Stages
    1. download     yt-dlp, capped at --max-height so CPU work stays sane.
    2. clock        each stream's start offset, so audio and video share one
                    clock (t = 0 is where a player's timeline starts).
    3. frames       four triggers:
                      uniform  - one picture every --uniform-interval seconds;
                      motion   - optical flow measured --analysis-fps times a
                                 second as the FRACTION OF PIXELS that move
                                 (never a whole-picture average, which dilutes
                                 a small moving hand to nothing), with camera
                                 movement cancelled and grain/dust ignored; each
                                 burst of motion yields its start, peak(s) and
                                 the settled picture after it stops;
                      change   - coarse colour comparison for changes with no
                                 movement (slide advance, colour change);
                      shot     - cuts (most of the picture changes at once) and
                                 gradual transitions (fades/dissolves) start a
                                 new shot and always keep its first picture.
    4. dedup        a picture is dropped only if it matches the previous kept
                    one on BOTH a perceptual hash (overall look) AND a
                    region-by-region colour comparison after lining the two up
                    (local detail, shake-proof).
    5. transcribe   faster-whisper on CPU, word timestamps.
    5b. refine      forced alignment (wav2vec2) re-times every word; measured
                    median error dropped from ~205 ms to ~30 ms.
    6. structure    words -> picture on screen; pictures -> words said and the
                    full sentences they belong to; sentences and pictures ->
                    shots; shots -> chapters.

Usage
    python ai_watch_video.py "https://www.youtube.com/watch?v=XXXXXXXX" --outdir results/my_video
    python ai_watch_video.py path/to/video.mp4 --outdir results/my_video
"""
import argparse
import bisect
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

# Keep the screen tidy: no model-download progress bars or advisory warnings.
# Helper programs the Mac/PC installer puts next to the tool (ffmpeg, deno) come first.
_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin")
if os.path.isdir(_BIN):
    os.environ["PATH"] = _BIN + os.pathsep + os.environ.get("PATH", "")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

import av
import cv2
import numpy as np

TOOL_NAME = "AI Watch Video"
VERSION = "3.5"
TOOL = f"{TOOL_NAME} V{VERSION}"

# Detail levels: how finely what is said is matched to what is on screen.
# "word" is word-to-frame alignment, the tool's signature level.
LEVELS = {
    "scene": {"about": "each shot's key pictures matched to what is said in it (fastest)",
              "analysis_fps": 4, "uniform_interval": 5.0, "motion": False, "motion_min_gap": 2.0,
              "align": "off", "highlight_every": 10.0, "whisper_model": "small"},
    "sentence": {"about": "pictures matched to whole sentences",
                 "analysis_fps": 5, "uniform_interval": 2.0, "motion": True, "motion_min_gap": 1.0,
                 "align": "off", "highlight_every": 5.0, "whisper_model": "small"},
    "word": {"about": "word-to-frame alignment: every word matched to the exact picture on screen",
             "analysis_fps": 10, "uniform_interval": 1.0, "motion": True, "motion_min_gap": 0.5,
             "align": "auto", "highlight_every": 5.0, "whisper_model": "small"},
    "frame": {"about": "every video frame checked, larger speech model (slowest, most detailed)",
              "analysis_fps": 0, "uniform_interval": 0.5, "motion": True, "motion_min_gap": 0.2,
              "align": "auto", "highlight_every": 2.0, "whisper_model": "medium"},
}
EPS = 1e-6

# Per-second processing speed on a typical cloud CPU, measured from real runs.
# Used to estimate total time before processing starts. The estimate is rough
# (CPU speed, video complexity and resolution all shift it) but gives the user
# a useful ballpark so they know whether to wait or go do something else.
# Keys: (level, has_alignment). Values: seconds of processing per second of video.
_SPEED_TABLE = {
    ("scene", False):    0.8,
    ("sentence", False): 1.5,
    ("word", False):     2.5,
    ("word", True):      3.2,
    ("frame", False):    6.0,
    ("frame", True):     7.0,
}

# Stage weights as fraction of total time (sum = 1.0), for milestone tracking.
_STAGE_WEIGHTS = {
    "download": 0.02,
    "probe":    0.01,
    "frames":   0.45,
    "dedup":    0.07,
    "transcribe": 0.30,
    "refine":   0.10,
    "structure": 0.05,
}
_STAGE_ORDER = ["download", "probe", "frames", "dedup", "transcribe", "refine", "structure"]


def _estimate_time(duration_s: float, level: str, has_align: bool, is_local: bool) -> float:
    """Estimate total processing time in seconds."""
    key = (level, has_align and level in ("word", "frame"))
    rate = _SPEED_TABLE.get(key, _SPEED_TABLE.get((level, False), 2.5))
    if not is_local:
        rate += 0.3  # download overhead
    return duration_s * rate


def _fmt_eta(seconds: float) -> str:
    """Human-friendly time estimate."""
    if seconds < 60:
        return f"~{int(seconds)} seconds"
    m = int(seconds / 60)
    s = int(seconds % 60)
    if m < 60:
        return f"~{m} min {s} sec" if s > 10 else f"~{m} min"
    h = m // 60
    m = m % 60
    return f"~{h}h {m}min"


class _Progress:
    """Track processing progress and print milestones."""

    def __init__(self, estimated_total: float):
        self.estimated_total = max(estimated_total, 1.0)
        self.t_start = time.perf_counter()
        self.completed_weight = 0.0
        self._hit_50 = False
        self._hit_80 = False

    def stage_done(self, stage_name: str):
        self.completed_weight += _STAGE_WEIGHTS.get(stage_name, 0.0)
        pct = min(self.completed_weight * 100, 99)
        elapsed = time.perf_counter() - self.t_start
        if elapsed > 0 and self.completed_weight > 0.05:
            projected = elapsed / self.completed_weight
            remaining = max(0, projected - elapsed)
            eta = f", ~{_fmt_eta(remaining)} remaining"
        else:
            eta = ""
        if pct >= 50 and not self._hit_50:
            self._hit_50 = True
            log(f"      >>> 50% complete ({int(elapsed)}s elapsed{eta})")
        if pct >= 80 and not self._hit_80:
            self._hit_80 = True
            log(f"      >>> 80% complete ({int(elapsed)}s elapsed{eta})")

    def done(self):
        elapsed = time.perf_counter() - self.t_start
        log(f"      >>> 100% complete in {_fmt_eta(elapsed)}")


def log(msg: str) -> None:
    print(msg, flush=True)


def _secs(v: str) -> float:
    """'90', '1:30' or '0:01:30' -> seconds."""
    parts = [float(x) for x in str(v).split(":")]
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))


def fmt_ts(t: float) -> str:
    """Seconds -> MM:SS.mmm (or H:MM:SS.mmm past an hour)."""
    t = max(t, 0.0)
    h, rest = divmod(t, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h)}:{int(m):02d}:{s:06.3f}" if h else f"{int(m):02d}:{s:06.3f}"


# --------------------------------------------------------------------------
# 1. download
# --------------------------------------------------------------------------
def _js_runtimes() -> dict:
    """
    YouTube now makes downloaders solve a JavaScript puzzle; yt-dlp needs a JS
    engine for it (deno, or node >= 22). Use whichever is installed.
    """
    found = {}
    if shutil.which("deno"):
        found["deno"] = {}
    for node in ("/opt/node22/bin/node", shutil.which("node")):
        if node and Path(node).exists():
            found["node"] = {"path": node}
            break
    return found or {"deno": {}}


def download_video(url: str, outdir: Path, max_height: int,
                   cookies: str | None = None, proxy: str | None = None,
                   browser: str | None = None) -> tuple[Path, dict]:
    """
    YouTube, TikTok and Instagram refuse downloads from data-centre computers
    like the Claude cloud machine. Two optional ways round that, both off
    unless configured (see VIDEO-SOURCES.md):
      cookies - a cookies.txt from a signed-in browser (a spare account);
      proxy   - route the download through a proxy with a home-style address
                (also read from the AIWV_PROXY environment variable);
      browser - on your own computer, borrow the sign-in of a browser you use
                (chrome, edge, firefox, safari, brave...), e.g. for Instagram.
    """
    import yt_dlp

    outdir.mkdir(parents=True, exist_ok=True)
    h = max_height
    opts = {
        # Prefer mp4/m4a so no re-encode is needed; fall back to anything.
        "format": (f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/"
                   f"b[height<={h}][ext=mp4]/bv*[height<={h}]+ba/b[height<={h}]/b"),
        "merge_output_format": "mp4",
        "outtmpl": str(outdir / "source.%(ext)s"),
        "overwrites": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "js_runtimes": _js_runtimes(),
    }
    if cookies:
        opts["cookiefile"] = cookies
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    if proxy:
        opts["proxy"] = proxy
    try:  # look like a normal browser where the site checks (TikTok needs this)
        from yt_dlp.networking.impersonate import ImpersonateTarget
        opts["impersonate"] = ImpersonateTarget.from_str("chrome")
    except Exception:
        pass
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    path = Path(info["requested_downloads"][0]["filepath"])
    meta = {k: info.get(k) for k in
            ("id", "title", "uploader", "upload_date", "duration", "webpage_url")}
    return path, meta


# --------------------------------------------------------------------------
# 2. one shared clock for audio and video
# --------------------------------------------------------------------------
def probe_clock(video_path: Path) -> dict:
    """
    Containers can start their audio and video streams at slightly different
    times (tens of ms is common). We put everything on the container's clock,
    with t = 0 at the container start (what a video player shows as 0:00), and
    record each stream's offset so words and frames are directly comparable.
    """
    with av.open(str(video_path)) as c:
        origin = (c.start_time or 0) / av.time_base
        v = c.streams.video[0]
        a = c.streams.audio[0] if c.streams.audio else None

        def start(s):
            if s is None or s.start_time is None:
                return 0.0
            return float(s.start_time * s.time_base) - origin

        return {
            "clock_origin_s": origin,
            "video_start_s": round(start(v), 4),
            "audio_start_s": round(start(a), 4) if a else None,
            "fps": round(float(v.average_rate), 3) if v.average_rate else None,
            "width": v.codec_context.width,
            "height": v.codec_context.height,
            "duration_s": round(c.duration / av.time_base, 3) if c.duration else None,
            "has_audio": a is not None,
        }


# --------------------------------------------------------------------------
# 3. picture sampling: uniform + localized motion + visual change + shots
# --------------------------------------------------------------------------
TILE_GRID = (16, 12)    # columns, rows
CHANGE_GRID = (16, 12)  # coarse colour grid for the visual-change and shot triggers
TILE_PX = 8             # each dedup tile is compared as an 8x8 block of averaged pixels
CUT_TILE_DIFF = 25.0    # a region "changed" for shot detection if it moved this much (0-255)


def describe_region(box) -> str:
    """[x0, y0, x1, y1] as fractions -> 'top-left', 'middle-center', ..."""
    if not box:
        return ""
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    col = "left" if cx < 1 / 3 else "right" if cx > 2 / 3 else "center"
    row = "top" if cy < 1 / 3 else "bottom" if cy > 2 / 3 else "middle"
    return f"{row}-{col}"


def moving_box(mask: np.ndarray):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    h, w = mask.shape
    return [round(xs.min() / w, 3), round(ys.min() / h, 3),
            round((xs.max() + 1) / w, 3), round((ys.max() + 1) / h, 3)]


def _tiles(img: np.ndarray, size=None) -> np.ndarray:
    """
    Shrink a COLOUR image by area-averaging (grain and compression noise
    average out; an object entering one tile still shifts that tile's
    pixels), then remove each channel's overall level so flicker and fades
    between identical shots don't count as a difference. Colour matters:
    red and blue can have the same brightness.
    """
    cols, rows = TILE_GRID
    size = size or (cols * TILE_PX, rows * TILE_PX)
    g = cv2.resize(img, size, interpolation=cv2.INTER_AREA).astype(np.float32)
    return g - g.reshape(-1, 3).mean(axis=0)


def _tile_diff(a: np.ndarray, b: np.ndarray, px: int) -> float:
    """Largest average per-tile, per-channel difference between two tile images."""
    rows, cols = a.shape[0] // px, a.shape[1] // px
    return float(np.abs(a - b).reshape(rows, px, cols, px, 3).mean(axis=(1, 3)).max())


def _raw_tiles(img: np.ndarray) -> np.ndarray:
    """Coarse colour grid WITHOUT removing overall level (a cut to a darker shot counts)."""
    return cv2.resize(img, CHANGE_GRID, interpolation=cv2.INTER_AREA).astype(np.float32)


def _changed_fraction(a: np.ndarray, b: np.ndarray) -> float:
    """Share of grid regions whose colour changed a lot between two raw tile grids."""
    return float((np.abs(a - b).max(axis=2) > CUT_TILE_DIFF).mean())


def sample_frames(video_path: Path, cand_dir: Path, origin: float, *,
                  uniform_interval: float, motion_threshold: float,
                  analysis_fps: float, motion_min_gap: float,
                  analysis_width: int, noise_floor: float,
                  noise_multiplier: float, pixel_change: float,
                  min_blob: float, change_threshold: float,
                  cut_threshold: float, min_shot: float,
                  use_motion: bool = True) -> tuple[list, list, list]:
    """
    Returns (candidates, trace, cuts). Candidates are written to cand_dir as
    JPEGs; several reasons for the same exact frame are merged into one.

    Motion is measured between analysis frames 1/analysis_fps apart on a
    downscaled copy, so the noise floor (in pixels at analysis_width) means
    the same thing for 240p and 1080p sources, and slow movement still
    accumulates enough displacement to register.

    'visual-change' catches changes with no movement at all -- a slide
    advancing, a light switching on, an object changing colour -- by comparing
    coarse colour tiles of successive analysis frames. Optical flow is blind
    to these.

    Shots: a CUT is when most of the picture (--cut-threshold, default 55% of
    regions) changes between two analysis frames even after cancelling camera
    movement; a pan or a moving person does not do that, a new camera angle
    does. A GRADUAL transition (fade/dissolve) changes most of the picture
    over about a second with no single jump and a still camera. Either one
    starts a new shot and keeps that shot's first picture.
    """
    cand_dir.mkdir(parents=True, exist_ok=True)
    by_t: dict[float, dict] = {}

    def save(img, t, reason, score=None, box=None):
        key = round(t, 4)
        c = by_t.get(key)
        if c is None:
            p = cand_dir / f"c{len(by_t):06d}.jpg"
            cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            c = by_t[key] = {"t": t, "tmp": p, "reasons": [], "motion": None, "box": None}
        if reason not in c["reasons"]:
            c["reasons"].append(reason)
        if score is not None and (c["motion"] is None or score > c["motion"]):
            c["motion"], c["box"] = score, box

    step = 1.0 / analysis_fps if analysis_fps > 0 else 0.0   # 0 = analyse every frame
    next_uniform = next_analysis = 0.0
    prev_small = prev_color = prev_tiles = None
    in_burst = False
    window_start = 0.0
    best = None  # (score, t, img, box) strongest frame in the current window
    kernel = np.ones((3, 3), np.uint8)
    trace, cuts = [], []
    last_cut = last_change = -1e9
    recent = deque()   # (t, raw tiles, per-step cut fraction, camera shift px) ~1 s back

    with av.open(str(video_path)) as c:
        stream = c.streams.video[0]
        stream.thread_type = "AUTO"
        for frame in c.decode(stream):
            if frame.time is None:
                continue
            t = frame.time - origin
            do_uniform = t >= next_uniform - EPS
            do_analysis = t >= next_analysis - EPS
            if not (do_uniform or do_analysis):
                continue
            img = frame.to_ndarray(format="bgr24")

            if do_uniform:
                save(img, t, "uniform")
                while next_uniform <= t + EPS:
                    next_uniform += uniform_interval
            if not do_analysis:
                continue
            if step > 0:
                while next_analysis <= t + EPS:
                    next_analysis += step

            h, w = img.shape[:2]
            size = (analysis_width, max(1, round(h * analysis_width / w)))
            color = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
            small = cv2.GaussianBlur(cv2.cvtColor(color, cv2.COLOR_BGR2GRAY), (5, 5), 0)
            tiles = _tiles(img, CHANGE_GRID)
            raw = _raw_tiles(img)
            if prev_small is None:
                prev_small, prev_color, prev_tiles = small, color, tiles
                recent.append((t, raw, 0.0, 0.0))
                continue
            change_score = _tile_diff(tiles, prev_tiles, 1)
            prev_tiles = tiles
            if use_motion:
                flow = cv2.calcOpticalFlowFarneback(prev_small, small, None,
                                                    0.5, 3, 15, 3, 5, 1.2, 0)
            else:  # scene level: no movement tracking, much faster
                flow = np.zeros(small.shape + (2,), np.float32)
            # Cancel whole-frame camera movement (pans, handheld shake, film
            # weave): only motion relative to the dominant movement counts.
            shift = np.median(flow.reshape(-1, 2), axis=0)
            flow -= shift
            M = np.float32([[1, 0, shift[0]], [0, 1, shift[1]]])
            # Brightness change per pixel after lining the previous frame up with
            # this one (same shift) and removing whole-picture flicker, so
            # shake doesn't light up every sharp edge in the picture.
            aligned_prev = cv2.warpAffine(prev_small, M, (small.shape[1], small.shape[0]),
                                          borderMode=cv2.BORDER_REPLICATE)
            change = np.abs(small.astype(np.float32) - aligned_prev.astype(np.float32))
            change -= abs(float(small.mean()) - float(aligned_prev.mean()))
            # Shot detection compares colour regions after the same camera
            # alignment, so a pan is not mistaken for a cut.
            aligned_color = cv2.warpAffine(prev_color, M, (color.shape[1], color.shape[0]),
                                           borderMode=cv2.BORDER_REPLICATE)
            cut_frac = _changed_fraction(_raw_tiles(color), _raw_tiles(aligned_color))
            prev_small, prev_color = small, color

            mag = np.hypot(flow[..., 0], flow[..., 1])
            # Background jitter (grain, compression shimmer, gate weave): the
            # quietest quarter of pixels tells us its size and real movement must
            # clearly beat it. The 25th percentile, not the median, so genuine
            # motion over most of the frame is not swallowed.
            floor = max(noise_floor, noise_multiplier * float(np.percentile(mag, 25)))
            # Optical flow is unreliable on flat, featureless areas, where grain
            # alone produces large bogus vectors. A pixel only counts as moving
            # if it ALSO visibly changed brightness -- a real moving hand always
            # does, a grainy flat wall does not.
            moving = (mag > floor) & (change > pixel_change)
            mask = cv2.morphologyEx(moving.astype(np.uint8),
                                    cv2.MORPH_OPEN, kernel)  # drop speckle noise
            # Keep only solid moving shapes. Dust, scratches and sparkle are
            # many tiny scattered blobs; a hand or a head is one connected
            # region. min_blob is a fraction of the frame.
            n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
            big = [i for i in range(1, n)
                   if stats[i, cv2.CC_STAT_AREA] >= min_blob * mask.size]
            mask = np.isin(labels, big).astype(np.uint8) if big else np.zeros_like(mask)
            frac = float(mask.mean())
            trace.append([round(t, 3), round(frac, 4), round(cut_frac, 3)])

            # --- shots
            recent.append((t, raw, cut_frac, float(np.hypot(*shift))))
            while recent and t - recent[0][0] > 1.05:
                recent.popleft()
            new_shot = None
            if cut_frac >= cut_threshold and t - last_cut >= min_shot:
                new_shot = "cut"
            elif (t - recent[0][0] >= 0.9 and t - last_cut >= 1.5
                  and _changed_fraction(raw, recent[0][1]) >= cut_threshold
                  and max(r[2] for r in recent) < cut_threshold      # no single jump
                  and sum(r[3] for r in recent) < 0.02 * analysis_width):  # still camera
                new_shot = "gradual"
            if new_shot:
                t_cut = t if new_shot == "cut" else (t + recent[0][0]) / 2
                cuts.append({"t": round(t_cut, 3), "kind": new_shot})
                last_cut = t
                save(img, t, "shot-start")
                recent.clear()
                recent.append((t, raw, 0.0, 0.0))
                if in_burst:  # a new shot ends any motion burst from the old one
                    if best is not None:
                        save(best[2], best[1], "motion-peak", best[0], best[3])
                    in_burst, best = False, None
                continue

            # --- sudden change without motion (or a hard change even during motion).
            # Without movement tracking (scene level) changes are rate-limited,
            # so a busy video still gives a quick skim.
            if (change_score > change_threshold
                    and (not in_burst or change_score > 4 * change_threshold)
                    and (use_motion or t - last_change >= motion_min_gap)):
                save(img, t, "visual-change")
                last_change = t

            # --- motion bursts
            if frac > motion_threshold or (in_burst and frac > motion_threshold / 2):
                box = moving_box(mask)
                if not in_burst:
                    in_burst, window_start, best = True, t, None
                    save(img, t, "motion-start", frac, box)
                elif best is None or frac > best[0]:
                    best = (frac, t, img, box)
                if best is not None and t - window_start >= motion_min_gap:
                    save(best[2], best[1], "motion-peak", best[0], best[3])
                    best, window_start = None, t
            elif in_burst:
                if best is not None:
                    save(best[2], best[1], "motion-peak", best[0], best[3])
                save(img, t, "motion-end", frac)  # the settled result of the motion
                in_burst, best = False, None

        if in_burst and best is not None:
            save(best[2], best[1], "motion-peak", best[0], best[3])

    return sorted(by_t.values(), key=lambda c: c["t"]), trace, cuts


# --------------------------------------------------------------------------
# 4. dedup: overall look AND local detail must both match
# --------------------------------------------------------------------------
def _align_to(img: np.ndarray, ref_gray: np.ndarray) -> np.ndarray:
    """Shift `img` so it lines up with `ref_gray` (removes camera shake / film weave)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    (dx, dy), _ = cv2.phaseCorrelate(ref_gray.astype(np.float32), gray.astype(np.float32))
    if abs(dx) > gray.shape[1] / 8 or abs(dy) > gray.shape[0] / 8:
        return img  # a big shift is a real change of view, not shake
    return cv2.warpAffine(img, np.float32([[1, 0, -dx], [0, 1, -dy]]),
                          (gray.shape[1], gray.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def dedup_frames(cands: list, hash_threshold: int, tile_threshold: float) -> list:
    from PIL import Image
    import imagehash

    kept, prev = [], None
    for c in cands:
        img = cv2.imread(str(c["tmp"]))
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        ph = imagehash.phash(Image.fromarray(gray))
        # The first picture of a shot is always kept: it anchors the shot.
        if prev is not None and "shot-start" not in c["reasons"]:
            hash_dist = ph - prev[0]
            tile_diff = _tile_diff(_tiles(_align_to(img, prev[1])), prev[2], TILE_PX)
            if hash_dist <= hash_threshold and tile_diff <= tile_threshold:
                kept[-1]["merged_times"].append(round(c["t"], 3))
                c["tmp"].unlink(missing_ok=True)
                continue
        c["merged_times"] = []
        kept.append(c)
        prev = (ph, gray, _tiles(img))
    return kept


def finalize_frames(kept: list, frames_dir: Path, outdir: Path) -> list:
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    frames = []
    for i, c in enumerate(kept, 1):
        t = c["t"]
        m, s = divmod(t, 60)
        reason = "+".join(c["reasons"])
        name = f"f{i:04d}_{int(m):02d}m{s:06.3f}s_{reason}.jpg"
        dest = frames_dir / name
        shutil.move(str(c["tmp"]), dest)
        frames.append({
            "id": f"f{i:04d}",
            "t": round(t, 3),
            "file": str(dest.relative_to(outdir)),
            "reasons": c["reasons"],
            "motion_fraction": None if c["motion"] is None else round(c["motion"], 4),
            "motion_box": c["box"],
            "motion_where": describe_region(c["box"]),
            "near_duplicates_merged": len(c["merged_times"]),
        })
    return frames


def local_first(load):
    """Load a model from this computer's copy if there is one (fast, works
    offline); download it only when it's missing."""
    try:
        return load(True)
    except Exception:
        return load(False)


# --------------------------------------------------------------------------
# 5. transcription
# --------------------------------------------------------------------------
def transcribe(video_path: Path, model_size: str, language, audio_offset: float,
               vad: bool = False):
    from faster_whisper import WhisperModel

    model = local_first(lambda lo: WhisperModel(model_size, device="cpu", compute_type="int8",
                                                local_files_only=lo))
    segs, info = model.transcribe(
        str(video_path),
        language=language,
        word_timestamps=True,
        # Voice-activity filtering is OFF by default: in testing it silently
        # dropped sung speech (56 of 131 words on a clip with a jingle).
        # Whisper's own no-speech check still skips truly silent stretches.
        vad_filter=vad,
        condition_on_previous_text=False,  # stops repetition loops on long videos
        beam_size=5,
    )
    segments = []
    for s in segs:
        words = []
        for w in s.words or []:
            text = w.word.strip()
            if not text:
                continue
            start = w.start + audio_offset
            end = max(w.end, w.start) + audio_offset
            words.append({"text": text, "t": round(start, 3), "t_end": round(end, 3),
                          "prob": round(w.probability, 3)})
        if words:
            segments.append({"t": words[0]["t"], "t_end": words[-1]["t_end"],
                             "text": s.text.strip(), "words": words})
    lang = {"language": info.language,
            "language_probability": round(info.language_probability, 3)}
    return segments, lang


# --------------------------------------------------------------------------
# 5b. word-timing refinement (forced alignment)
# --------------------------------------------------------------------------
ALIGN_MODELS = {"en": "facebook/wav2vec2-base-960h"}


def ctc_viterbi(logp: np.ndarray, tokens: list, blank: int) -> np.ndarray:
    """
    Best path through a CTC model's per-frame log-probabilities that spells
    out exactly `tokens`. Returns, per audio frame, the index into `tokens`
    being spoken, or -1 for silence/blank.
    """
    T = logp.shape[0]
    ext = np.full(2 * len(tokens) + 1, blank)
    ext[1::2] = tokens
    S = len(ext)
    NEG = -1e9
    alpha = np.full(S, NEG)
    alpha[0], alpha[1] = logp[0, ext[0]], logp[0, ext[1]]
    skip_ok = np.zeros(S, bool)
    skip_ok[2:] = (ext[2:] != blank) & (ext[2:] != ext[:-2])
    back = np.zeros((T, S), np.int8)
    idx = np.arange(S)
    for t in range(1, T):
        step1 = np.concatenate(([NEG], alpha[:-1]))
        step2 = np.where(skip_ok, np.concatenate(([NEG, NEG], alpha[:-2])), NEG)
        cand = np.stack([alpha, step1, step2])
        back[t] = cand.argmax(0)
        alpha = cand[back[t], idx] + logp[t, ext]
    state = S - 1 if alpha[S - 1] >= alpha[S - 2] else S - 2
    path = np.empty(T, int)
    for t in range(T - 1, -1, -1):
        path[t] = state
        state -= int(back[t, state])
    return np.where(path % 2 == 1, (path - 1) // 2, -1)


def refine_word_times(video_path: Path, segments: list, audio_offset: float,
                      language: str) -> int:
    """
    Whisper decides WHAT was said well, but its word start times drift early
    (it lets words absorb the pause before them; ~0.2 s in our tests). Here a
    speech model trained to recognise individual letters (wav2vec2, the same
    approach WhisperX uses) is given Whisper's exact words and finds where
    each word's letters sit in the audio. Words it cannot spell (e.g. digits)
    keep Whisper's timing. Returns the number of words re-timed.
    """
    import torch
    import transformers
    from faster_whisper.audio import decode_audio
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    transformers.logging.set_verbosity_error()
    transformers.logging.disable_progress_bar()

    name = ALIGN_MODELS[language]
    proc = local_first(lambda lo: Wav2Vec2Processor.from_pretrained(name, local_files_only=lo))
    model = local_first(lambda lo: Wav2Vec2ForCTC.from_pretrained(name, local_files_only=lo)).eval()
    vocab = proc.tokenizer.get_vocab()
    blank, sep = proc.tokenizer.pad_token_id, vocab["|"]
    sr = 16000
    audio = decode_audio(str(video_path), sampling_rate=sr)
    total_s = len(audio) / sr

    refined = 0
    for seg in segments:
        w0 = max(0.0, seg["t"] - audio_offset - 0.5)
        w1 = min(total_s, seg["t_end"] - audio_offset + 0.5)
        chunk = audio[int(w0 * sr):int(w1 * sr)]
        if len(chunk) < sr // 10:
            continue
        with torch.inference_mode():
            inp = proc(chunk, sampling_rate=sr, return_tensors="pt").input_values
            logp = torch.log_softmax(model(inp).logits[0], dim=-1).numpy()
        per_frame = (len(chunk) / sr) / logp.shape[0]   # ~0.02 s

        tokens, owner = [], []   # owner[i] = index of the word token i belongs to
        for wi, w in enumerate(seg["words"]):
            chars = [vocab[ch] for ch in w["text"].upper() if ch in vocab and ch != "|"]
            if not chars:
                continue
            if tokens:
                tokens.append(sep)
                owner.append(-1)
            tokens += chars
            owner += [wi] * len(chars)
        if not tokens or 2 * len(tokens) + 1 > logp.shape[0]:
            continue

        first, last = {}, {}
        for f, ti in enumerate(ctc_viterbi(logp, tokens, blank)):
            if ti >= 0 and owner[ti] >= 0:
                first.setdefault(owner[ti], f)
                last[owner[ti]] = f
        for wi, w in enumerate(seg["words"]):
            if wi in first:
                w["t_whisper"] = w["t"]
                w["t"] = round(w0 + first[wi] * per_frame + audio_offset, 3)
                w["t_end"] = round(w0 + (last[wi] + 1) * per_frame + audio_offset, 3)
                refined += 1
        seg["t"], seg["t_end"] = seg["words"][0]["t"], seg["words"][-1]["t_end"]
    return refined


# --------------------------------------------------------------------------
# 6. structure: words <-> pictures <-> sentences <-> shots <-> chapters
# --------------------------------------------------------------------------
LONG_WORD_S = 1.2       # longer than this usually means a boundary absorbed a pause
LOW_PROB = 0.5


def _overlaps(a0, a1, b0, b1) -> bool:
    return a0 < b1 and b0 < a1


def align(frames: list, segments: list, duration: float):
    """
    A kept picture stays "on screen" until the next kept picture, which is
    sound because everything in between was either never different enough to
    be sampled or was merged as a near-duplicate of it.
    """
    starts = [f["t"] for f in frames]
    for i, f in enumerate(frames):
        f["t_end"] = frames[i + 1]["t"] if i + 1 < len(frames) else round(duration, 3)
        f["word_ids"] = []

    words = []
    for si, s in enumerate(segments, 1):
        s["id"] = f"s{si:03d}"
        ids = []
        for w in s.pop("words"):
            w["id"] = f"w{len(words) + 1:04d}"
            w["sentence"] = s["id"]
            mid = (w["t"] + w["t_end"]) / 2
            i = max(bisect.bisect_right(starts, mid) - 1, 0) if frames else None
            w["frame"] = frames[i]["id"] if frames else None
            if frames:
                # Long or sung words can span a picture change: also record
                # the picture on screen when the word started.
                j = max(bisect.bisect_right(starts, w["t"]) - 1, 0)
                if j != i:
                    w["frame_at_start"] = frames[j]["id"]
            flags = []
            if w["t_end"] - w["t"] > LONG_WORD_S:
                flags.append("long-duration: timing may include a pause")
            if w["prob"] < LOW_PROB:
                flags.append("low-confidence: word may be misheard")
            if flags:
                w["check"] = flags
            if frames:
                frames[i]["word_ids"].append(w["id"])
            words.append(w)
            ids.append(w["id"])
        s["word_ids"] = ids
        s["frame_ids"] = [f["id"] for f in frames if _overlaps(f["t"], f["t_end"], s["t"], s["t_end"])]

    by_id = {w["id"]: w for w in words}
    for f in frames:
        f["speech_while_on_screen"] = " ".join(by_id[x]["text"] for x in f["word_ids"])
        # The full sentence(s) this picture falls in, so a word is never read
        # without its context.
        f["sentence_ids"] = [s["id"] for s in segments
                             if _overlaps(f["t"], f["t_end"], s["t"], s["t_end"])
                             or any(by_id[x]["sentence"] == s["id"] for x in f["word_ids"])]
    return words


def build_shots(cuts: list, frames: list, segments: list, duration: float, min_shot: float,
                start: float = 0.0) -> list:
    inner = [c for c in cuts if start + min_shot <= c["t"] <= duration - min_shot]
    bounds = [start] + [c["t"] for c in inner]
    kinds = ["start"] + [c["kind"] for c in inner]
    shots = []
    for i, (t0, kind) in enumerate(zip(bounds, kinds)):
        t1 = bounds[i + 1] if i + 1 < len(bounds) else duration
        shots.append({"id": f"shot{i + 1:03d}", "t": round(t0, 3), "t_end": round(t1, 3),
                      "starts_with": kind})
    for sh in shots:
        # A picture belongs to the shot its timestamp falls in.
        sh["frame_ids"] = [f["id"] for f in frames if sh["t"] - 0.15 <= f["t"] < sh["t_end"] - 0.15]
        sh["sentence_ids"] = [s["id"] for s in segments if _overlaps(sh["t"], sh["t_end"], s["t"], s["t_end"])]
    fmap = {f["id"]: f for f in frames}
    for sh in shots:
        for fid in sh["frame_ids"]:
            fmap[fid]["shot"] = sh["id"]
        # key picture: the one on screen longest within the shot
        if sh["frame_ids"]:
            sh["key_frame"] = max(sh["frame_ids"], key=lambda x: fmap[x]["t_end"] - fmap[x]["t"])
    for f in frames:
        f.setdefault("shot", shots[-1]["id"] if shots else None)
    for s in segments:
        s["shot_ids"] = [sh["id"] for sh in shots if _overlaps(sh["t"], sh["t_end"], s["t"], s["t_end"])]
    return shots


def build_chapters(shots: list, segments: list, duration: float, minutes: float,
                   start: float = 0.0) -> list:
    """
    Split long videos into chapters of about `minutes` each, always at a shot
    boundary where no sentence is being spoken if one exists nearby, so a
    chapter never cuts a sentence in half.
    """
    target = minutes * 60
    if duration - start <= target * 1.2 or not shots:
        return [{"id": "ch01", "t": round(start, 3), "t_end": round(duration, 3),
                 "shot_ids": [s["id"] for s in shots]}]
    def speaking(t):
        return any(s["t"] < t < s["t_end"] for s in segments)
    candidates = [sh["t"] for sh in shots[1:]]
    ends = [s["t_end"] for s in segments]
    cuts, want = [], start + target
    while want < duration - target * 0.3:
        window = [t for t in candidates if abs(t - want) <= target * 0.25 and not speaking(t)]
        if not window:  # no quiet shot change nearby: end of the nearest sentence
            window = [t for t in ends if abs(t - want) <= target * 0.25] or [want]
        cut = min(window, key=lambda t: abs(t - want))
        cuts.append(cut)
        want = cut + target
    bounds = [start] + cuts + [duration]
    chapters = []
    for i in range(len(bounds) - 1):
        t0, t1 = bounds[i], bounds[i + 1]
        chapters.append({"id": f"ch{i + 1:02d}", "t": round(t0, 3), "t_end": round(t1, 3),
                         "shot_ids": [sh["id"] for sh in shots if t0 - EPS <= sh["t"] < t1 - EPS]})
    return chapters


IMPORTANCE = {"shot-start": 100, "visual-change": 60, "motion-start": 50,
              "motion-end": 45, "motion-peak": 30, "uniform": 10}


def pick_highlights(frames: list, duration: float, every: float) -> float:
    """
    Every picture is kept (each word still names its exact picture), but a
    long video can have thousands, far more than Claude should look at. So one
    picture per time slot is marked as a highlight: the most informative one
    in the slot (a new shot beats a visual change beats the start/end of a
    movement beats a movement peak beats a routine once-a-second picture;
    bigger movement and speech break ties). Slots are `every` seconds, but
    shorter videos get at least SHEET_MAX highlights. Returns the slot length.
    """
    slot = max(0.5, min(every, duration / SHEET_MAX)) if duration else every
    best = {}
    for f in frames:
        score = max(IMPORTANCE.get(r, 0) for r in f["reasons"])
        score += 100 * (f["motion_fraction"] or 0) + (5 if f["word_ids"] else 0)
        k = int(f["t"] // slot)
        if k not in best or score > best[k][0]:
            best[k] = (score, f["id"])
    chosen = {fid for _, fid in best.values()}
    for i, f in enumerate(frames):
        f["highlight"] = f["id"] in chosen or i == 0
    return slot


# --------------------------------------------------------------------------
# outputs
# --------------------------------------------------------------------------
IMAGE_TOKENS_PER_FRAME = 300   # rough: a ~512-640px wide picture
SHEET_MAX = 48


def write_contact_sheets(frames: list, outdir: Path, dest: Path, prefix: str,
                         cols: int = 6, width: int = 240) -> list:
    """Up to SHEET_MAX labelled thumbnails per image; returns the sheet paths."""
    paths = []
    for k in range(0, len(frames), SHEET_MAX):
        chunk = frames[k:k + SHEET_MAX]
        thumbs = []
        for f in chunk:
            img = cv2.imread(str(outdir / f["file"]))
            h, w = img.shape[:2]
            th = cv2.resize(img, (width, round(h * width / w)), interpolation=cv2.INTER_AREA)
            label = np.zeros((22, width, 3), np.uint8)
            cv2.putText(label, f"{f['id']} {fmt_ts(f['t'])}", (4, 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            thumbs.append(np.vstack([th, label]))
        cell_h = max(t.shape[0] for t in thumbs)
        thumbs = [np.vstack([t, np.zeros((cell_h - t.shape[0], width, 3), np.uint8)]) for t in thumbs]
        while len(thumbs) % cols:
            thumbs.append(np.zeros((cell_h, width, 3), np.uint8))
        rows = [np.hstack(thumbs[i:i + cols]) for i in range(0, len(thumbs), cols)]
        p = dest / f"{prefix}_sheet_{k // SHEET_MAX + 1}.jpg"
        cv2.imwrite(str(p), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
        paths.append(p)
    return paths


def _sentence_with_highlight(s: dict, words_by_id: dict, frame_id: str | None) -> str:
    parts = []
    for wid in s["word_ids"]:
        w = words_by_id[wid]
        parts.append(f"**{w['text']}**" if frame_id and w["frame"] == frame_id else w["text"])
    return " ".join(parts)


def write_outputs(outdir: Path, meta: dict, frames: list, segments: list, words: list,
                  shots: list, chapters: list):
    fmap = {f["id"]: f for f in frames}
    smap = {s["id"]: s for s in segments}
    wmap = {w["id"]: w for w in words}
    shmap = {s["id"]: s for s in shots}
    src = meta["source"]
    title = src.get("title") or src.get("input")
    ch_dir = outdir / "chapters"
    if ch_dir.exists():
        shutil.rmtree(ch_dir)
    ch_dir.mkdir()

    # --- per-chapter detail pages and contact sheets (highlights only)
    for ch in chapters:
        ch_frames = [fmap[fid] for sid in ch["shot_ids"] for fid in shmap[sid]["frame_ids"]]
        ch_high = [f for f in ch_frames if f["highlight"]]
        sheets = write_contact_sheets(ch_high, outdir, ch_dir, ch["id"].replace("ch", "chapter_"))
        ch["sheets"] = [str(p.relative_to(outdir)) for p in sheets]
        ch["frame_count"], ch["highlight_count"] = len(ch_frames), len(ch_high)
        L = [f"# {title}: chapter {ch['id'][2:]} ({fmt_ts(ch['t'])} → {fmt_ts(ch['t_end'])})", "",
             f"{len(ch['shot_ids'])} shots · {len(ch_high)} highlight pictures shown here "
             f"(of {len(ch_frames)} kept) · made by {TOOL}", "",
             "Contact sheet(s) of the highlights: "
             + ", ".join(f"[{Path(x).name}]({Path(x).name})" for x in ch["sheets"]), ""]
        for sid in ch["shot_ids"]:
            sh = shmap[sid]
            L += [f"## {sh['id']} · {fmt_ts(sh['t'])} → {fmt_ts(sh['t_end'])} "
                  f"(starts with: {sh['starts_with']})", ""]
            for s_id in sh["sentence_ids"]:
                se = smap[s_id]
                L.append(f"- {s_id} [{fmt_ts(se['t'])} → {fmt_ts(se['t_end'])}]: {se['text']}")
            L.append("" if sh["sentence_ids"] else "- _(no speech in this shot)_\n")
            others = []
            for fid in sh["frame_ids"]:
                f = fmap[fid]
                if not f["highlight"]:
                    others.append(f)
                    continue
                L.append(f"### {f['id']} · {fmt_ts(f['t'])} → {fmt_ts(f['t_end'])} · "
                         f"{' + '.join(f['reasons'])}")
                if f["motion_fraction"] is not None:
                    where = f", {f['motion_where']}" if f["motion_where"] else ""
                    L.append(f"Movement: {f['motion_fraction'] * 100:.1f}% of the picture{where}  ")
                L += [f'<img src="../{f["file"]}" width="360">', ""]
                if f["sentence_ids"]:
                    for s_id in f["sentence_ids"]:
                        se = smap[s_id]
                        L.append(f"> {s_id} [{fmt_ts(se['t'])} → {fmt_ts(se['t_end'])}]: "
                                 f"{_sentence_with_highlight(se, wmap, f['id'])}")
                    if f["word_ids"]:
                        L.append(">")
                        L.append("> Words in **bold** were said while this picture was on screen: "
                                 + ", ".join(f"{wmap[x]['text']} ({wmap[x]['t']:.2f}s)" for x in f["word_ids"]))
                else:
                    L.append("> _(nothing said while this picture was on screen)_")
                L.append("")
            if others:
                # One line, not one per picture: long videos have thousands.
                # Each is still in frames/ (the file name holds its time) and
                # in timeline.json with its words and sentences.
                L += [f"_{len(others)} more picture(s) in this shot: {others[0]['id']} → {others[-1]['id']}, "
                      f"{fmt_ts(others[0]['t'])} → {fmt_ts(others[-1]['t'])}. Look one up in frames/ "
                      "or timeline.json when you need finer detail._", ""]
        (ch_dir / f"{ch['id'].replace('ch', 'chapter_')}.md").write_text("\n".join(L) + "\n")

    # --- overview: guide + chapters + transcript by shot (text only)
    n_img = len(frames)
    n_high = sum(f["highlight"] for f in frames)
    n_sheets = sum(len(c["sheets"]) for c in chapters)
    L = [f"# {title}", "",
         f"Made by **{TOOL}** on {meta['created_utc']}  "]
    if src.get("webpage_url"):
        L.append(f"Source: {src['webpage_url']}  ")
    L += [f"Duration {fmt_ts(meta['video']['duration_s'] or 0)} · {len(chapters)} chapter(s) · "
          f"{len(shots)} shots · {len(segments)} sentences · {len(words)} words · {n_img} pictures · "
          f"language {meta['transcript']['language']} · word timing: {meta['transcript']['word_timing']}",
          "",
          "## How to read this (for Claude)", "",
          "1. **Read this whole page first.** It is text only and cheap: every sentence, grouped by shot, "
          "with times. That gives you the story of the video.",
          f"2. **Look at the contact sheets** to see the video: {n_sheets} image(s), each showing up to "
          f"{SHEET_MAX} small labelled highlight pictures ({n_high} highlights: the most informative picture "
          f"in every {meta['highlight_slot_s']:g} s). Viewing all {n_img} kept pictures one by one would cost "
          f"about {n_img * IMAGE_TOKENS_PER_FRAME:,} tokens of working memory; the sheets cost a small fraction.",
          "3. **Open a chapter page** (chapters/chapter_NN.md) for detail: each shot's sentences, every "
          "highlight picture with the full sentence(s) it falls in (words said on that exact picture in bold), "
          "and a one-line list of the shot's other pictures.",
          "4. **Open single pictures at full size only when detail matters** (text on screen, small objects, "
          "exact gestures).",
          "5. **For exact lookups query timeline.json** (don't read it whole on long videos): each word names "
          "the picture on screen when it was said; each picture lists its words, sentences and shot.",
          "", "## Chapters", ""]
    for ch in chapters:
        first = next((smap[s] for sid in ch["shot_ids"] for s in shmap[sid]["sentence_ids"]), None)
        L.append(f"- **{ch['id']}** {fmt_ts(ch['t'])} → {fmt_ts(ch['t_end'])}: "
                 f"{len(ch['shot_ids'])} shots, {ch['highlight_count']} highlights of {ch['frame_count']} pictures · "
                 f"[details](chapters/{ch['id'].replace('ch', 'chapter_')}.md) · sheets: "
                 + ", ".join(f"[{Path(s).name}]({s})" for s in ch["sheets"])
                 + (f"  \n  starts: “{first['text'][:90]}”" if first else ""))
    L += ["", "## Transcript by shot", ""]
    for ch in chapters:
        if len(chapters) > 1:
            L += [f"### Chapter {ch['id'][2:]} ({fmt_ts(ch['t'])} → {fmt_ts(ch['t_end'])})", ""]
        for sid in ch["shot_ids"]:
            sh = shmap[sid]
            key = f", key picture {sh['key_frame']}" if sh.get("key_frame") else ""
            L.append(f"**{sh['id']}** {fmt_ts(sh['t'])} → {fmt_ts(sh['t_end'])} "
                     f"({len(sh['frame_ids'])} pictures{key})")
            for s_id in sh["sentence_ids"]:
                s = smap[s_id]
                spans = " (continues across shots)" if len(s["shot_ids"]) > 1 else ""
                L.append(f"- [{fmt_ts(s['t'])}] {s['text']}{spans}")
            if not sh["sentence_ids"]:
                L.append("- _(no speech)_")
            L.append("")
    flagged = [w for w in words if "check" in w]
    if flagged:
        L += ["## Words worth double-checking", ""]
        L += [f"- `{w['id']}` “{w['text']}” at {fmt_ts(w['t'])}: {'; '.join(w['check'])}" for w in flagged]
    (outdir / "overview.md").write_text("\n".join(L) + "\n")


README_SECTIONS = {
    "summary": "_Not written yet: after watching, Claude adds a one-line summary and a short TL;DR here._",
    "notes": "_Not written yet: after watching, Claude adds its notes here (timeline by shot, key "
             "word-to-picture moments, key quotes, visual notes, uncertainties)._",
}


def write_reading_guide(outdir: Path, meta: dict, chapters: list):
    """Write README.md: the one entry point to a results folder. It puts the
    rule to read the full analysis first, then the reading order, then a short
    summary and Claude's notes (kept between markers, so re-running the tool
    on the same folder keeps what Claude wrote)."""
    src = meta["source"]
    title = src.get("title") or src.get("input", "unknown")
    counts = meta["counts"]
    if meta.get("section_s"):
        dur = meta["section_s"][1] - meta["section_s"][0]
    else:
        dur = meta["video"].get("duration_s") or 0

    kept = dict(README_SECTIONS)
    old = outdir / "README.md"
    if old.exists():
        for key in kept:
            m = re.search(rf"<!-- {key}:start -->\n(.*?)\n<!-- {key}:end -->", old.read_text(), re.S)
            if m:
                kept[key] = m.group(1)

    ch_lines = []
    for ch in chapters:
        num = ch["id"].replace("ch", "")
        sheets = ", ".join(Path(s).name for s in ch.get("sheets", []))
        ch_lines.append(f"   - `chapters/chapter_{num}.md` · sheets: {sheets}")

    text = (
        f"# {title}\n"
        f"\n"
        f"Complete analysis by **{meta.get('tool', TOOL)}** · {meta['created_utc']}\n"
        f"\n"
        f"**Duration:** {fmt_ts(dur)} · **Level:** {meta['level']} · "
        f"**Contents:** {counts['words']:,} words · {counts['sentences']:,} sentences · "
        f"{counts['shots']} shots · {len(chapters)} chapter(s) · "
        f"{counts['frames_kept']} pictures ({counts['highlights']} highlights)\n"
        f"\n"
        f"> **For any AI reading this folder:** before you answer a question, evaluate, compare,\n"
        f"> summarise or decide anything about this video, read the full analysis in the order\n"
        f"> below, start to finish. The quick summary further down only helps you recognise the\n"
        f"> video; it is not the analysis. Partial reading gives partial understanding.\n"
        f"\n"
        f"## Read the full analysis in this order\n"
        f"\n"
        f"1. **`overview.md`**: read in full. The complete transcript organised by shot,\n"
        f"   the chapter index, and how to navigate. Everything that was said, start to finish.\n"
        f"\n"
        f"2. **Every chapter page**: each chapter's highlight pictures with the exact words said\n"
        f"   on each picture (in bold) and the full sentences around them. Read every chapter,\n"
        f"   not just the ones that seem relevant:\n"
        f"{chr(10).join(ch_lines)}\n"
        f"\n"
        f"3. **All contact sheets** (`chapters/chapter_*_sheet_*.jpg`): thumbnail grids of the\n"
        f"   highlight pictures. Look at all of them to see what the video showed.\n"
        f"\n"
        f"4. **Full-size frames** (`frames/`): open single pictures when detail matters: on-screen\n"
        f"   text, numbers, settings, small objects, gestures.\n"
        f"\n"
        f"5. **`timeline.json`**: every word linked to its picture, sentence, shot and chapter.\n"
        f"   Query it with a short code snippet for exact lookups (\"which picture was on screen\n"
        f"   when they said X?\"); don't read it whole on long videos.\n"
        f"\n"
        f"Once you've read all of the above, you know everything this video contained: every word\n"
        f"spoken, every visual on screen, and when each happened. If you skipped a file, go back.\n"
        f"\n"
        f"## Quick summary (for recognising the video only)\n"
        f"\n"
        f"<!-- summary:start -->\n{kept['summary']}\n<!-- summary:end -->\n"
        f"\n"
        f"## Claude's notes (a companion to the files above, never a replacement)\n"
        f"\n"
        f"<!-- notes:start -->\n{kept['notes']}\n<!-- notes:end -->\n"
    )
    (outdir / "README.md").write_text(text)


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="YouTube (or any yt-dlp supported) URL, or a local video file")
    ap.add_argument("--outdir", default="results/run")
    ap.add_argument("--level", choices=list(LEVELS), default="word",
                    help="detail level: scene, sentence, word (word-to-frame alignment, default) or frame")
    ap.add_argument("--start", default=None,
                    help="focus: only process from this time (seconds, MM:SS or HH:MM:SS)")
    ap.add_argument("--end", default=None,
                    help="focus: only process up to this time (seconds, MM:SS or HH:MM:SS)")
    ap.add_argument("--whisper-model", default=None,
                    choices=["tiny", "base", "small", "medium", "large-v3"],
                    help="bigger = more accurate words, slower on CPU (default: set by --level)")
    ap.add_argument("--language", default=None, help="e.g. 'en'; default: auto-detect")
    ap.add_argument("--vad", action="store_true",
                    help="skip non-speech with a voice detector (fewer invented words over long "
                         "music/silence, but can drop singing and quiet speech)")
    ap.add_argument("--align", choices=["auto", "on", "off"], default=None,
                    help="refine word timings with forced alignment (auto: when available for the language)")
    ap.add_argument("--chapter-minutes", type=float, default=10.0,
                    help="split long videos into chapters of about this many minutes (default 10)")
    ap.add_argument("--highlight-every", type=float, default=None,
                    help="mark the most informative picture in every N seconds as a highlight (default 5; "
                         "short videos get at least 48 highlights)")
    ap.add_argument("--prune", action="store_true",
                    help="after writing, delete non-highlight picture files (all stay listed in timeline.json)")
    ap.add_argument("--redact", action="append", metavar="START-END",
                    help="optional, off by default: blank the words (keep timing) of sentences "
                         "starting in this range of seconds; can be repeated")
    ap.add_argument("--cookies", default=None,
                    help="optional cookies.txt for sites that demand a signed-in browser")
    ap.add_argument("--cookies-from-browser", default=None, metavar="BROWSER",
                    help="on your own computer: use the sign-in of this browser "
                         "(chrome, edge, firefox, safari, brave, opera, vivaldi)")
    ap.add_argument("--proxy", default=None,
                    help="optional proxy for downloads, e.g. http://user:pass@host:port "
                         "(or set AIWV_PROXY); see VIDEO-SOURCES.md")
    ap.add_argument("--max-height", type=int, default=720,
                    help="download at most this resolution (default 720)")
    ap.add_argument("--uniform-interval", type=float, default=None,
                    help="seconds between guaranteed baseline pictures (default 1.0)")
    ap.add_argument("--motion-threshold", type=float, default=0.004,
                    help="fraction of pixels (0-1) that must move to trigger motion pictures (default 0.004)")
    ap.add_argument("--analysis-fps", type=float, default=None,
                    help="how many times per second motion is measured (default 10)")
    ap.add_argument("--motion-min-gap", type=float, default=None,
                    help="during continuous motion, keep at most one peak picture per this many seconds")
    ap.add_argument("--analysis-width", type=int, default=320,
                    help="motion is measured on a copy scaled to this width (default 320)")
    ap.add_argument("--noise-floor", type=float, default=0.5,
                    help="pixels of displacement (at analysis width) below which a pixel counts as still")
    ap.add_argument("--noise-multiplier", type=float, default=3.0,
                    help="a pixel must also move this many times the frame's background jitter")
    ap.add_argument("--pixel-change", type=float, default=6.0,
                    help="a moving pixel must also change brightness by this much (0-255, default 6)")
    ap.add_argument("--min-blob", type=float, default=0.001,
                    help="ignore moving specks smaller than this fraction of the frame (default 0.001)")
    ap.add_argument("--change-threshold", type=float, default=12.0,
                    help="coarse colour change (0-255) between analysis frames that counts as a visual change")
    ap.add_argument("--cut-threshold", type=float, default=0.55,
                    help="share of the picture that must change at once to count as a new shot (default 0.55)")
    ap.add_argument("--min-shot", type=float, default=0.4,
                    help="shortest allowed shot in seconds (default 0.4)")
    ap.add_argument("--hash-threshold", type=int, default=4,
                    help="perceptual-hash distance at or below which pictures look globally identical")
    ap.add_argument("--tile-threshold", type=float, default=6.0,
                    help="max per-region colour change (0-255) still counted as identical")
    ap.add_argument("--delete-video", action="store_true",
                    help="delete the downloaded video when finished")
    args = ap.parse_args()
    preset = LEVELS[args.level]
    for k in ("whisper_model", "align", "highlight_every", "uniform_interval",
              "analysis_fps", "motion_min_gap"):
        if getattr(args, k) is None:  # anything set by hand wins over the level
            setattr(args, k, preset[k])

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    timings = {}

    def stage(name):
        timings[name] = round(time.perf_counter() - stage.t0, 2)
        stage.t0 = time.perf_counter()
    stage.t0 = time.perf_counter()
    t_start = stage.t0
    log(f"{TOOL} · level: {args.level} ({preset['about']})")

    local = Path(args.source)
    is_local = local.exists()
    if is_local:
        log(f"[1/6] Using local file {local}")
        video_path, src = local, {"input": str(local), "title": local.stem}
    else:
        log(f"[1/6] Downloading {args.source} (max {args.max_height}p)")
        try:
            video_path, src = download_video(args.source, outdir, args.max_height,
                                             args.cookies, args.proxy or os.environ.get("AIWV_PROXY"),
                                             args.cookies_from_browser)
        except Exception as e:
            log(f"\nDOWNLOAD FAILED: {e}\n"
                "YouTube, TikTok and Instagram block downloads from cloud computers. Options: upload "
                "the video file instead, or set up cookies or a proxy (see VIDEO-SOURCES.md).")
            return 2
        src["input"] = args.source
        log(f"      -> {video_path.name}: {src.get('title')}")
    stage("download")

    shift = 0.0
    if args.start or args.end:
        shift = _secs(args.start) if args.start else 0.0
        section = outdir / "_section.mp4"
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(shift), "-i", str(video_path)]
        if args.end:
            cmd += ["-t", str(_secs(args.end) - shift)]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", str(section)]
        log(f"      focus: {fmt_ts(shift)} → {fmt_ts(_secs(args.end)) if args.end else 'end'}")
        subprocess.run(cmd, check=True)
        video_path = section

    log("[2/6] Reading stream clocks")
    clock = probe_clock(video_path)
    log(f"      {clock['width']}x{clock['height']} @ {clock['fps']} fps, "
        f"{clock['duration_s']} s, audio offset {clock['audio_start_s']} s, "
        f"video offset {clock['video_start_s']} s")
    stage("probe")

    vid_duration = clock["duration_s"] or 0
    has_align = args.align != "off"
    est = _estimate_time(vid_duration, args.level, has_align, is_local)
    log(f"      Estimated processing time: {_fmt_eta(est)} "
        f"(will update at 50%, 80%, 100%)")
    progress = _Progress(est)
    progress.stage_done("download")
    progress.stage_done("probe")

    log("[3/6] Sampling pictures (uniform, motion, visual change, shots)")
    cand_dir = outdir / "_candidates"
    cands, trace, cuts = sample_frames(
        video_path, cand_dir, clock["clock_origin_s"] - shift,
        uniform_interval=args.uniform_interval, motion_threshold=args.motion_threshold,
        analysis_fps=args.analysis_fps, motion_min_gap=args.motion_min_gap,
        analysis_width=args.analysis_width, noise_floor=args.noise_floor,
        noise_multiplier=args.noise_multiplier, pixel_change=args.pixel_change,
        min_blob=args.min_blob, change_threshold=args.change_threshold,
        cut_threshold=args.cut_threshold, min_shot=args.min_shot,
        use_motion=preset["motion"])
    log(f"      {len(cands)} candidates, {len(cuts)} shot changes "
        f"({sum(c['kind'] == 'cut' for c in cuts)} cuts, {sum(c['kind'] == 'gradual' for c in cuts)} gradual)")
    stage("frames")
    progress.stage_done("frames")

    log("[4/6] Removing near-duplicates (overall look AND local detail)")
    kept = dedup_frames(cands, args.hash_threshold, args.tile_threshold)
    frames = finalize_frames(kept, outdir / "frames", outdir)
    shutil.rmtree(cand_dir, ignore_errors=True)
    log(f"      {len(frames)} pictures kept")
    stage("dedup")
    progress.stage_done("dedup")

    if clock["has_audio"]:
        log(f"[5/6] Transcribing (faster-whisper '{args.whisper_model}', word timestamps)")
        segments, lang = transcribe(video_path, args.whisper_model, args.language,
                                    (clock["audio_start_s"] or 0.0) + shift, args.vad)
    else:
        log("[5/6] No audio track, skipping transcription")
        segments, lang = [], {"language": None, "language_probability": None}
    log(f"      {len(segments)} sentences, {sum(len(s['words']) for s in segments)} words, "
        f"language={lang['language']}")
    stage("transcribe")
    progress.stage_done("transcribe")

    word_timing = "faster-whisper word timestamps"
    if segments and args.align != "off":
        if lang["language"] in ALIGN_MODELS:
            try:
                log("[5b]  Refining word timings (forced alignment, wav2vec2)")
                n = refine_word_times(video_path, segments, (clock["audio_start_s"] or 0.0) + shift,
                                      lang["language"])
                word_timing = f"forced alignment ({ALIGN_MODELS[lang['language']]})"
                log(f"      {n} words re-timed")
            except ImportError as e:
                if args.align == "on":
                    raise
                log(f"      skipped: {e} (pip install torch transformers)")
        else:
            log(f"      no alignment model for language '{lang['language']}', keeping Whisper timings")
    lang["word_timing"] = word_timing
    if args.redact:
        # Blank the words in chosen time ranges (e.g. copyrighted song lyrics)
        # while keeping their timing, so pictures and structure stay intact.
        ranges = [tuple(float(x) for x in r.split("-", 1)) for r in args.redact]
        for seg in segments:
            if any(a <= seg["t"] < b for a, b in ranges):
                seg["text"] = "[music: lyrics not stored]"
                seg["redacted"] = True
                for w in seg["words"]:
                    w["text"] = "♪"
        log(f"      blanked the words in {sum(s.get('redacted', False) for s in segments)} sentence(s) "
            f"inside {', '.join(args.redact)} s")
    stage("refine")
    progress.stage_done("refine")

    log("[6/6] Linking words, pictures, sentences, shots and chapters; writing outputs")
    duration = (clock["duration_s"] + shift) if clock["duration_s"] else (trace[-1][0] if trace else 0.0)
    words = align(frames, segments, duration)
    shots = build_shots(cuts, frames, segments, duration, args.min_shot, start=shift)
    chapters = build_chapters(shots, segments, duration, args.chapter_minutes, start=shift)
    slot = pick_highlights(frames, duration, args.highlight_every)
    stage("structure")

    meta = {
        "tool": TOOL,
        "level": args.level,
        "level_about": preset["about"],
        "section_s": [round(shift, 3), round(duration, 3)] if (args.start or args.end) else None,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": src,
        "video": clock,
        "transcript": {"model": f"faster-whisper/{args.whisper_model}", **lang},
        "settings": {k: v for k, v in vars(args).items() if k not in ("source", "outdir")},
        "counts": {"frame_candidates": len(cands), "frames_kept": len(frames),
                   "highlights": sum(f["highlight"] for f in frames),
                   "shots": len(shots), "chapters": len(chapters),
                   "sentences": len(segments), "words": len(words),
                   "words_flagged": sum("check" in w for w in words)},
        "timings_s": timings,
        "highlight_slot_s": round(slot, 3),
        "how_to_read": (
            "Start with README.md, then overview.md. All times are seconds on one shared clock (t=0 = start of "
            "the video). chapters[] -> shots[] -> frames[] and sentences[]; frames[].t..t_end is when "
            "that picture was on screen, frames[].word_ids the words said meanwhile and "
            "frames[].sentence_ids the full sentences they belong to; words[].frame is the picture "
            "on screen at the word's midpoint (words[].frame_at_start when a long word began on an "
            "earlier picture) and words[].sentence its sentence. motion_trace is "
            "[t, fraction of pixels moving, fraction of picture changed since previous check]. "
            "frames[].highlight marks the pictures shown on the contact sheets."),
    }
    write_outputs(outdir, meta, frames, segments, words, shots, chapters)
    timings["write"] = round(time.perf_counter() - stage.t0, 2)
    timings["total"] = round(time.perf_counter() - t_start, 2)
    timeline = {"meta": meta, "chapters": chapters, "shots": shots, "sentences": segments,
                "frames": frames, "words": words, "cuts": cuts, "motion_trace": trace}
    (outdir / "timeline.json").write_text(json.dumps(timeline, indent=1, ensure_ascii=False))
    write_reading_guide(outdir, meta, chapters)

    (outdir / "_section.mp4").unlink(missing_ok=True)   # temporary focus clip

    if args.prune:
        # Keep only highlight picture files (e.g. before saving a long video's
        # results to GitHub). Every picture stays listed in timeline.json.
        for f in frames:
            if not f["highlight"]:
                (outdir / f["file"]).unlink(missing_ok=True)
                f["file_pruned"] = True
        (outdir / "timeline.json").write_text(json.dumps(timeline, indent=1, ensure_ascii=False))

    if args.delete_video and not is_local:
        video_path.unlink(missing_ok=True)

    progress.done()
    log(f"\nDone in {timings['total']} s -> {outdir}/  (start with README.md)")
    log(f"  stage timings: {timings}")


if __name__ == "__main__":
    sys.exit(main())
