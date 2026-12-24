#!/usr/bin/env python3
"""Skeleton: break a video down to every measurable detail, for recreating it.

Runs on top of AI Watch Video. ai_watch_video.py gives the words, sentences,
pictures and shots; this adds everything an editor needs to rebuild the video
in the exact same timing and style:

  format      size, fps, length, aspect, black bars, TikTok safe zones
  edit        frame-exact cuts, the kind of each transition (hard cut, jump
              cut, punch-in zoom, dissolve, fade, flash), shot lengths, pacing
  camera      per shot: pan / tilt / zoom / shake / static, from the pixels
  framing     per shot: faces, face size (close-up ... wide), face position
  look        per shot: brightness, contrast, saturation, warmth, palette
  text        every piece of on-screen text with its time, place, size,
              colours, case, and whether it is a caption of the spoken words
  captions    the caption style: words per caption, position, size, case,
              colours, how tightly they follow the voice
  audio       loudness, music bed under the voice, tempo and beats, sound
              hits (SFX) and which cuts land on them, voice pitch and speed
  script      every line with times, the hook (first 3 s)

What pixels cannot say (who the character is, what they do, the setting, the
product, the emotion, the lighting) Claude fills in shot by shot in
vision.json, looking at the shot sheets. `check` refuses to pass until every
shot is filled in, so nothing is skipped.

  python3 tool/skeleton.py build <video> <watch results folder>
  python3 tool/skeleton.py check <watch results folder>

Results go to <watch results folder>/skeleton/: skeleton.json, SKELETON.md,
vision.json (to fill), sheets/ (shot sheets), text/ (crops of each text style).
"""
from __future__ import annotations

import argparse
import difflib
import json
from collections import Counter
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

VERSION = "skeleton 1.0"
AW, AH = 108, 192          # analysis size for every frame (9:16 friendly)

# TikTok's own buttons and caption sit over these parts of a 9:16 video.
SAFE = {"bottom": 0.20, "right": 0.15, "top": 0.08}

VISION_FIELDS = {
    "beat": ("the shot's job in the story, one word first: hook, context, problem, twist, build, reveal, proof, "
             "product, payoff, story, explain, list-item, cta or loop (then any detail)"),
    "subject": "who or what fills the picture (person, hands, product, screen, animal, b-roll)",
    "character": "look of each person: age range, gender presentation, skin, hair, build, wardrobe, accessories",
    "build": ("how each character or object is MADE: filmed real person, AI-generated (realistic or Pixar-like), "
              "3D render (low-poly, toy-like, realistic), 2D drawn (vector shapes in code, hand-drawn, stick figure), "
              "stock clip, screen recording; one rigid model or rigged with moving parts (limbs, wheels, mouth)"),
    "motion": ("how the subject MOVES (read it with the measured subject path in SKELETON.md): walks, drives or "
               "slides, orbits, bounces, assembles or morphs, talks (lip-sync), gestures, or still; speed and direction"),
    "action": "exactly what happens: gestures, movement, how the product is held or used",
    "expression": "face and body emotion, energy, eye contact with the camera",
    "setting": "location and background: room, light sources, props, colours, tidy or messy",
    "product": "product shown: which one, how much of the frame, label visible, packaging, 'none'",
    "camera": "angle (eye level, high, low, top-down), lens feel, selfie or filmed by someone, handheld or tripod",
    "lighting": "natural or artificial, direction, hard or soft, colour, time of day",
    "graphics": "stickers, emojis, arrows, green screen, overlays, split screen, progress bar, 'none'",
    "why_it_works": "what this shot does for the video (hook, proof, problem, payoff, call to action)",
}


def log(m):
    print(m, flush=True)


def ffprobe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration:stream=codec_type,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels",
                        "-of", "json", str(video)], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {"width": v["width"], "height": v["height"], "fps": round(fps, 3),
            "duration_s": round(float(j["format"].get("duration", 0)), 3),
            "vfr": (v.get("avg_frame_rate") or "") != (v.get("r_frame_rate") or ""),
            "has_audio": a is not None,
            "audio": {"sample_rate": int(a.get("sample_rate", 0)), "channels": a.get("channels")} if a else None}


def frames_stream(video, w, h, fps=None):
    vf = f"scale={w}:{h}:flags=area" + (f",fps={fps}" if fps else "")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", vf, "-pix_fmt", "rgb24",
                          "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def rgb_to_hsv(img):
    x = img.astype(np.float32) / 255.0
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    mx, mn = x.max(-1), x.min(-1)
    d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    h = np.zeros_like(mx)
    m = d > 1e-6
    rc = np.where(m, (mx - r) / np.maximum(d, 1e-6), 0)
    gc = np.where(m, (mx - g) / np.maximum(d, 1e-6), 0)
    bc = np.where(m, (mx - b) / np.maximum(d, 1e-6), 0)
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2 + rc - bc, 4 + gc - rc))
    h = (h / 6.0) % 1.0
    return np.stack([h * 255, s * 255, mx * 255], -1)


def phase_shift(a, b, win):
    """Pixel shift of b against a (phase correlation)."""
    fa, fb = np.fft.fft2(a * win), np.fft.fft2(b * win)
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-6
    c = np.fft.ifft2(r).real
    y, x = np.unravel_index(np.argmax(c), c.shape)
    hh, ww = a.shape
    if y > hh // 2:
        y -= hh
    if x > ww // 2:
        x -= ww
    return float(x), float(y), float(c.max())


def zoom_between(a, b):
    """Scale of b against a (>1 = b is zoomed in), by best match of centre crops."""
    best, bs, at1 = -2, 1.0, None
    hh, ww = a.shape
    A = Image.fromarray(a.astype(np.uint8))
    for s in np.arange(0.80, 1.26, 0.02):
        cw, ch = int(ww / s), int(hh / s)
        if cw > ww or ch > hh:
            # b zoomed out: shrink a's crop of b instead
            cw2, ch2 = int(ww * s), int(hh * s)
            x0, y0 = (ww - cw2) // 2, (hh - ch2) // 2
            ref = np.asarray(A.resize((cw2, ch2)), np.float32)
            tgt = b[y0:y0 + ch2, x0:x0 + cw2].astype(np.float32)
        else:
            x0, y0 = (ww - cw) // 2, (hh - ch) // 2
            ref = np.asarray(A.crop((x0, y0, x0 + cw, y0 + ch)).resize((ww, hh)), np.float32)
            tgt = b.astype(np.float32)
        r, t = ref - ref.mean(), tgt - tgt.mean()
        ncc = float((r * t).sum() / (np.sqrt((r * r).sum() * (t * t).sum()) + 1e-6))
        if abs(s - 1.0) < 1e-6:
            at1 = ncc
        if ncc > best:
            best, bs = ncc, float(s)
    zoom_between.gain = best - (at1 if at1 is not None else best)
    return round(bs, 3), round(best, 3)


# ---------------------------------------------------------------- pass 1: every frame
def scan_frames(video, fps, vfr=False):
    """One pass over every frame at small size: cut scores and look.

    Many TikTok downloads have a changing frame rate: their frames are counted at
    an even rate then, or every time in the skeleton would drift later and later.
    """
    gray_prev = hsv_prev = None
    win = np.outer(np.hanning(AH), np.hanning(AW)).astype(np.float32)
    rows = []
    keep = []            # small gray of every frame (for zoom checks; 108x192 bytes each)
    for i, f in enumerate(frames_stream(video, AW, AH, fps=fps if vfr else None)):
        hsv = rgb_to_hsv(f)
        g = (0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]).astype(np.float32)
        r = {"i": i, "t": round(i / fps, 4),
             "luma": float(g.mean()), "contrast": float(g.std()),
             "sat": float(hsv[..., 1].mean()),
             "warmth": float(f[..., 0].astype(np.float32).mean() - f[..., 2].astype(np.float32).mean())}
        if hsv_prev is not None:
            dh = np.abs(hsv[..., 0] - hsv_prev[..., 0])
            dh = np.minimum(dh, 255 - dh)
            r["score"] = float((dh.mean() + np.abs(hsv[..., 1] - hsv_prev[..., 1]).mean()
                                + np.abs(hsv[..., 2] - hsv_prev[..., 2]).mean()) / 3)
            dx, dy, conf = phase_shift(gray_prev, g, win)
            r.update(dx=dx, dy=dy, pc=conf)
        else:
            r.update(score=0.0, dx=0.0, dy=0.0, pc=1.0)
        rows.append(r)
        keep.append(g.astype(np.uint8))
        gray_prev, hsv_prev = g, hsv
    return rows, keep


def find_cuts(rows, keep, fps, thr):
    s = np.array([r["score"] for r in rows])
    n = len(s)
    cuts, used = [], set()
    min_gap = max(2, int(round(fps * 0.12)))
    last = -min_gap
    for i in range(1, n):
        lo = max(1, i - int(fps * 0.5))
        base = float(np.median(s[lo:i])) if i - lo >= 2 else 0.0
        if s[i] >= thr and s[i] >= 2.5 * base + 4 and i - last >= min_gap:
            cuts.append({"i": i, "kind": "cut"})
            used.add(i)
            last = i
    # gradual changes (dissolves, slow fades): a run of medium scores that adds up to a big change
    i = 1
    while i < n:
        if s[i] >= thr * 0.22 and i not in used:
            j = i
            while j + 1 < n and s[j + 1] >= thr * 0.22 and (j + 1) not in used:
                j += 1
            L = j - i + 1
            if 4 <= L <= int(fps * 1.5):
                a, b = keep[max(0, i - 1)].astype(np.float32), keep[min(n - 1, j + 1)].astype(np.float32)
                mid = keep[(i + j) // 2].astype(np.float32)
                k = ((i + j) // 2 - i + 1) / (L + 1)
                blend = np.abs(mid - ((1 - k) * a + k * b)).mean()
                apart = np.abs(a - b).mean()
                dark = mid.mean() < 20 or mid.mean() > 235
                # a dissolve's middle frame is a mix of the two pictures; a fade dips to black or white
                if apart > 22 and (blend < 0.45 * apart or dark) and not any(abs(c["i"] - i) < L + 2 for c in cuts):
                    cuts.append({"i": i, "kind": "gradual", "frames": L})
            i = j + 1
        else:
            i += 1
    cuts.sort(key=lambda c: c["i"])
    luma = np.array([r["luma"] for r in rows])
    for c in cuts:
        i = c["i"]
        before, after = keep[max(0, i - 1)], keep[i]
        c["t"] = round(i / fps, 4)
        L = c.get("frames", 1)
        win = luma[max(0, i - 6): min(n, i + L + 6)]
        if win.min() < 14:
            c["transition"] = "fade through black"
        elif win.max() > 235 and luma[max(0, i - 1)] < 225:
            c["transition"] = "flash (white)"
        elif c["kind"] == "gradual":
            c["transition"] = f"dissolve / cross-fade ({L / fps:.2f} s)"
            c["duration_s"] = round(L / fps, 3)
        else:
            sim = 1 - np.abs(before.astype(np.float32) - after.astype(np.float32)).mean() / 255
            hb = np.histogram(before, 32, (0, 255))[0].astype(np.float32)
            ha = np.histogram(after, 32, (0, 255))[0].astype(np.float32)
            hsim = float(np.minimum(hb / hb.sum(), ha / ha.sum()).sum())
            z, ncc = zoom_between(before.astype(np.float32), after.astype(np.float32))
            c["hist_similarity"] = round(hsim, 3)
            gain = zoom_between.gain
            c["zoom_match_gain"] = round(gain, 3)
            # a real punch-in: the zoomed picture matches clearly better than the unzoomed one
            na, nb = before.astype(np.float32), after.astype(np.float32)
            na, nb = (na - na.mean()) / (na.std() + 1e-6), (nb - nb.mean()) / (nb.std() + 1e-6)
            same_shape = float((na * nb).mean())
            c["structure_similarity"] = round(same_shape, 3)
            if same_shape > 0.65 and hsim < 0.80:
                # same picture, new light (an explosion glow, a lamp, a flash): a lighting beat, not a cut
                c["kind"] = "light"
                c["transition"] = "light change on the same picture (glow or flash, not a cut)"
            elif ncc > 0.7 and abs(z - 1) >= 0.06 and gain > 0.12:
                c["transition"] = f"punch-in zoom x{z:.2f}" if z > 1 else f"punch-out zoom x{z:.2f}"
                c["zoom"] = z
            elif hsim > 0.80:
                c["transition"] = "jump cut (same scene)"
            else:
                c["transition"] = "hard cut (new scene)"
            c["frame_similarity"] = round(float(sim), 3)
    # one-frame white flashes that were not cuts
    for i in range(1, n - 1):
        if luma[i] > 235 and luma[i - 1] < 200 and luma[i + 1] < 200 and not any(abs(c["i"] - i) < 3 for c in cuts):
            cuts.append({"i": i, "t": round(i / fps, 4), "kind": "flash", "transition": "flash frame (white)"})
    cuts.sort(key=lambda c: c["i"])
    return cuts


def camera_motion(rows, keep, a, b, fps):
    seg = rows[a + 1:b]
    if not seg:
        return {"move": "static", "pan_px_s": 0, "tilt_px_s": 0, "zoom_per_s": 0, "shake": 0}
    dx = np.array([r["dx"] for r in seg])
    dy = np.array([r["dy"] for r in seg])
    good = np.array([r["pc"] for r in seg]) > 0.08
    dx, dy = (dx[good], dy[good]) if good.sum() > 2 else (dx, dy)
    # in output-frame units: fraction of frame width (height) per second
    pan = float(np.median(dx)) * fps / AW
    tilt = float(np.median(dy)) * fps / AH
    shake = float(np.std(dx) / AW + np.std(dy) / AH) * 100
    z = 1.0
    if b - a > 4:
        z, _ = zoom_between(keep[a].astype(np.float32), keep[b - 1].astype(np.float32))
    dur = (b - a) / fps
    zps = (z - 1) / dur if dur > 0 else 0
    parts = []
    if abs(zps) > 0.02:
        parts.append(("slow " if abs(zps) < 0.08 else "") + ("zoom in (or subject coming closer)" if zps > 0
                                                            else "zoom out (or subject moving away)"))
    if abs(pan) > 0.03:
        parts.append("pan left" if pan < 0 else "pan right")
    if abs(tilt) > 0.03:
        parts.append("tilt up" if tilt < 0 else "tilt down")
    if shake > 0.9:
        parts.append("handheld shake")
    elif shake > 0.35:
        parts.append("slight handheld movement")
    return {"move": ", ".join(parts) or "static (locked off)", "pan_frac_s": round(pan, 3),
            "tilt_frac_s": round(tilt, 3), "zoom_total": z, "zoom_per_s": round(zps, 3),
            "shake": round(shake, 2)}


def subject_motion(rows, keep, a, b, fps, texts=()):
    """Measured movement of whatever moves against the background: each frame is lined up with the one before
    (the camera move taken out), the pixels that still changed are the moving subject. Gives its path (centre at
    start and end, as a share of the frame), size change, speed and any bounce. Never a guess: when too little
    moves, it says so."""
    if b - a < 4:
        return {"moves": "too short to measure"}
    cx, cy, ar = [], [], []
    for i in range(a + 1, b):
        r = rows[i]
        if r["pc"] < 0.05:
            continue
        p0, p1 = keep[i - 1].astype(np.int16), keep[i].astype(np.int16)
        dx, dy = int(round(r["dx"])), int(round(r["dy"]))
        best = None
        for sx, sy in ((dx, dy), (-dx, -dy)):
            d = np.abs(p1 - np.roll(np.roll(p0, sy, 0), sx, 1))
            m = 4 + abs(sy)
            n = 4 + abs(sx)
            d = d[m:-m, n:-n] if d.shape[0] > 2 * m and d.shape[1] > 2 * n else d
            if best is None or d.mean() < best[0]:
                best = (d.mean(), d, m, n)
        _, d, m, n = best
        mask = d > 18
        t = i / fps
        for e in texts:   # captions and headlines popping in are not the subject moving
            if e["t"] - 0.2 <= t <= e["t_end"] + 0.2:
                x0, y0, x1, y1 = e["box_frac"]
                ya, yb = max(0, int(y0 * AH) - m - 3), max(0, int(y1 * AH) - m + 3)
                xa, xb = max(0, int(x0 * AW) - n - 3), max(0, int(x1 * AW) - n + 3)
                mask[ya:yb, xa:xb] = False
        if mask.mean() < 0.004:
            continue
        ys, xs = np.nonzero(mask)
        cx.append((xs.mean() + n) / AW)
        cy.append((ys.mean() + m) / AH)
        ar.append(float(mask.mean()))
    if len(cx) < max(3, (b - a) // 4):
        return {"moves": "nothing moves on its own against the background (or only the camera moves)",
                "measured_frames": len(cx)}
    cx, cy, ar = np.array(cx), np.array(cy), np.array(ar)
    k = max(1, len(cx) // 5)
    x0, y0, x1, y1 = cx[:k].mean(), cy[:k].mean(), cx[-k:].mean(), cy[-k:].mean()
    dur = (b - a) / fps
    speed = float(np.hypot(np.diff(cx), np.diff(cy)).mean() * fps)
    parts = []
    if abs(x1 - x0) > 0.12:
        parts.append("moves right" if x1 > x0 else "moves left")
    if abs(y1 - y0) > 0.10:
        parts.append("moves down" if y1 > y0 else "moves up")
    grow = float(ar[-k:].mean() / max(ar[:k].mean(), 1e-4))
    if grow > 1.6:
        parts.append("moving area grows (comes closer or more of it moves)")
    elif grow < 0.6:
        parts.append("moving area shrinks (moves away or settles)")
    bounce = None
    if len(cy) >= 12:
        v = cy - np.convolve(cy, np.ones(5) / 5, "same")
        sign = np.sign(v[2:-2])
        flips = int(np.sum(sign[1:] != sign[:-1]))
        per_s = flips / 2 / max(dur, 1e-3)
        if np.std(v[2:-2]) > 0.02 and 0.7 < per_s < 4:
            bounce = round(per_s, 1)
            parts.append(f"bounces or bobs about {bounce} times a second")
    if not parts:
        parts.append("moves in place (turns, animates, talks or wobbles) without travelling")
    return {"moves": ", ".join(parts), "start_xy": [round(float(x0), 2), round(float(y0), 2)],
            "end_xy": [round(float(x1), 2), round(float(y1), 2)], "speed_frame_per_s": round(speed, 2),
            "moving_area_share": round(float(np.median(ar)), 3), "size_change": round(grow, 2),
            "bounce_per_s": bounce, "measured_frames": int(len(cx))}


def palette(img, k=5):
    q = Image.fromarray(img).convert("RGB").quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:k * 3]
    counts = sorted(q.getcolors(), reverse=True)
    out = []
    for c, idx in counts[:k]:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        out.append({"hex": f"#{r:02x}{g:02x}{b:02x}", "share": round(c / (img.shape[0] * img.shape[1]), 3)})
    return out


def grab(video, t, w):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={w}:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                       capture_output=True)
    if not r.stdout:
        return None
    from io import BytesIO
    return np.asarray(Image.open(BytesIO(r.stdout)).convert("RGB"))


# ---------------------------------------------------------------- faces / framing
_FACE = None


YUNET_URL = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
             "face_detection_yunet/face_detection_yunet_2023mar.onnx")


def _face_model():
    """YuNet face detector (OpenCV 4.8+ and 5), downloaded once; Haar cascade as a fallback."""
    import cv2
    p = Path.home() / ".cache" / "ai-watch-video" / "yunet.onnx"
    if not p.exists() or p.stat().st_size < 10000:
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(["curl", "-sSL", "-o", str(p), YUNET_URL], check=True, timeout=60)
        except Exception:  # noqa: BLE001
            pass
    if hasattr(cv2, "FaceDetectorYN") and p.exists() and p.stat().st_size > 10000:
        return ("yunet", cv2.FaceDetectorYN.create(str(p), "", (320, 320), 0.7))
    if hasattr(cv2, "CascadeClassifier"):
        return ("haar", cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml"))
    return ("none", None)


def faces(img):
    global _FACE
    try:
        import cv2
    except ImportError:
        return None
    if _FACE is None:
        _FACE = _face_model()
    kind, m = _FACE
    h, w = img.shape[:2]
    if kind == "yunet":
        m.setInputSize((w, h))
        _, fs = m.detect(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        return [] if fs is None else [(int(f[0]), int(f[1]), int(f[2]), int(f[3])) for f in fs]
    if kind == "haar":
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        fs = m.detectMultiScale(g, 1.1, 7, minSize=(int(h * 0.05), int(h * 0.05)))
        return [(int(x), int(y), int(a), int(b)) for x, y, a, b in fs]
    return None


def framing(fs, w, h):
    if fs is None:
        return {"faces": None, "framing": "unknown (opencv missing)"}
    if not len(fs):
        return {"faces": 0, "framing": "no face (product, hands, object, screen or b-roll)"}
    x, y, fw, fh = max(fs, key=lambda f: f[2] * f[3])
    r = fh / h
    name = ("extreme close-up" if r > 0.42 else "close-up" if r > 0.26 else "medium close-up" if r > 0.16
            else "medium shot" if r > 0.09 else "wide / full body")
    cx = (x + fw / 2) / w
    pos = "left" if cx < 0.4 else "right" if cx > 0.6 else "centre"
    eye = (y + fh * 0.4) / h
    return {"faces": len(fs), "framing": name, "face_height": round(r, 3), "face_x": pos,
            "eye_line_from_top": round(eye, 3)}


def shot_framing(video, t0, t1):
    """Framing from 3 pictures of the shot (25%, 50%, 75%), so one missed or false face can't decide it."""
    reads = []
    for k in (0.25, 0.5, 0.75):
        im = grab(video, t0 + (t1 - t0) * k, 360)
        if im is None:
            continue
        fs = faces(im)
        if fs is None:
            return {"faces": None, "framing": "unknown (opencv missing)"}
        reads.append(framing(fs, im.shape[1], im.shape[0]))
    if not reads:
        return {"framing": "unknown"}
    with_face = [r for r in reads if r.get("faces")]
    if len(with_face) * 2 < len(reads):
        return {"faces": 0, "framing": "no face (product, hands, object, screen or b-roll)"}
    with_face.sort(key=lambda r: r["face_height"])
    out = dict(with_face[len(with_face) // 2])
    out["reads"] = len(reads)
    return out


# ---------------------------------------------------------------- on-screen text
_OCR = None


def ocr(img):
    global _OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return None
    if _OCR is None:
        _OCR = RapidOCR()
    res, _ = _OCR(img)
    out = []
    for box, text, conf in res or []:
        if float(conf) < 0.6 or not text.strip():
            continue
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        out.append({"text": text.strip(), "box": [min(xs), min(ys), max(xs), max(ys)], "conf": float(conf)})
    return out


def text_colours(img, box):
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    crop = img[max(0, y0):y1, max(0, x0):x1]
    if crop.size == 0:
        return {}
    px = crop.reshape(-1, 3).astype(np.float32)
    # 3 clusters: fill, outline, background (k-means, a few rounds)
    rng = np.random.default_rng(0)
    cent = px[rng.choice(len(px), 3, replace=False)]
    for _ in range(8):
        lab = np.argmin(((px[:, None] - cent[None]) ** 2).sum(-1), 1)
        cent = np.array([px[lab == k].mean(0) if (lab == k).any() else cent[k] for k in range(3)])
    lab = lab.reshape(crop.shape[:2])
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = int(np.bincount(border, minlength=3).argmax())
    others = [k for k in range(3) if k != bg]
    share = {k: float((lab == k).mean()) for k in range(3)}
    # fill = the non-background cluster with the most contrast against the background
    luma = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]  # noqa: E731
    fill = max(others, key=lambda k: abs(luma(cent[k]) - luma(cent[bg])) * (share[k] > 0.04))
    if all(share[k] > 0.04 for k in others):
        # outlined text: the outline touches the background, the fill sits inside it
        from scipy.ndimage import distance_transform_edt
        depth = distance_transform_edt(lab != bg)
        inside = {k: float(depth[lab == k].mean()) for k in others}
        a, b = others
        # (only when the two are of similar size: a box behind the text is much bigger than the letters)
        if (abs(inside[a] - inside[b]) > 0.5 and abs(luma(cent[a]) - luma(cent[b])) > 100
                and 1 / 2.5 < share[a] / max(share[b], 1e-6) < 2.5):
            fill = a if inside[a] > inside[b] else b
    rest = [k for k in others if k != fill][0]
    hexc = lambda c: "#%02x%02x%02x" % tuple(int(v) for v in c)  # noqa: E731
    out = {"fill": hexc(cent[fill]), "background_in_box": hexc(cent[bg])}
    if share[rest] > 0.06 and abs(luma(cent[rest]) - luma(cent[fill])) > 60:
        out["outline_or_shadow"] = hexc(cent[rest])
    # a solid box behind the text: border pixels almost all one colour, and that colour
    # is not what surrounds the box
    if (border == bg).mean() > 0.9 and crop[..., :].reshape(-1, 3)[border.size:].size >= 0:
        H, W = img.shape[:2]
        ring = img[max(0, y0 - 6):max(0, y0 - 2), max(0, x0):x1].reshape(-1, 3)
        if ring.size and np.abs(ring.mean(0) - cent[bg]).mean() > 40:
            out["solid_box_behind"] = hexc(cent[bg])
    return out


def pixel_stability(e, video, sw):
    """Share of the text's own pixels that are still the same colour, at the same place, at the end of
    its time on screen. Text added in the edit stays put (about 1.0) while the picture under it moves;
    text printed on a product moves with the camera."""
    fill = e["colours"].get("fill")
    if not fill:
        return None
    last = grab(video, e["t_last"], sw)
    if last is None:
        return None
    x0, y0, x1, y1 = [int(round(v)) for v in e["box"]]
    a = e["_img"][max(0, y0):y1, max(0, x0):x1].astype(np.int16)
    b = last[max(0, y0):y1, max(0, x0):x1].astype(np.int16)
    if a.size == 0 or a.shape != b.shape:
        return None
    fc = np.array([int(fill[i:i + 2], 16) for i in (1, 3, 5)], np.int16)
    mask = np.abs(a - fc).sum(-1) < 60
    if mask.sum() < 20:
        return None
    still = np.abs(b - fc).sum(-1) < 60
    # pixels that did not change at all while the picture moved = the text itself: its true colour
    same = np.abs(a - b).sum(-1) < 24
    share = float(same.mean())
    hx = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)  # noqa: E731
    lum = lambda c: float(c @ np.array([0.299, 0.587, 0.114], np.float32))  # noqa: E731
    weak = abs(lum(hx(fill)) - lum(hx(e["colours"].get("background_in_box", fill)))) < 50
    if 0.02 < share < (0.5 if weak else 0.35):
        e["colours"]["fill"] = "#%02x%02x%02x" % tuple(int(v) for v in np.median(a[same], 0))
        e["colours"]["fill_from"] = "pixels that stayed still while the picture moved"
    return float((mask & still).sum() / mask.sum())


def norm_words(s):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w]


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(tok):
    """'2000' -> ['two', 'thousand']: the voice transcript writes digits, captions often spell numbers out."""
    if not tok.isdigit() or len(tok) > 6:
        return []
    n = int(tok)

    def say(n):
        if n < 20:
            return [_ONES[n]]
        if n < 100:
            return [_TENS[n // 10]] + (say(n % 10) if n % 10 else [])
        if n < 1000:
            return say(n // 100) + ["hundred"] + (say(n % 100) if n % 100 else [])
        return say(n // 1000) + ["thousand"] + (say(n % 1000) if n % 1000 else [])
    out = say(n)
    if 1100 <= n <= 2099 and n % 100:  # years: 1999 -> nineteen ninety-nine
        out += say(n // 100) + say(n % 100)
    return out


def text_events(video, info, words, fps_ocr, crops_dir, cut_times=()):
    W, H = info["width"], info["height"]
    sw = 540 if W >= 540 else W
    scale = W / sw
    dur = info["duration_s"]
    samples = []
    prev_small = None
    prev_res = []
    sh = int(round(H / scale / 2)) * 2
    # one decoding pass at the OCR rate (much faster than seeking to each time)
    for k, img in enumerate(frames_stream(video, sw, sh, fps=fps_ocr)):
        t = k / fps_ocr
        if t >= dur:
            break
        small = np.asarray(Image.fromarray(img).resize((54, 96)), np.float32)
        if prev_small is not None and np.abs(small - prev_small).mean() < 1.2:
            res = prev_res        # picture did not change: same text
        else:
            res = ocr(img)
            if res is None:
                return None
            for r in res:
                r["colours"] = text_colours(img, r["box"])
                r["img"] = None
        samples.append((t, res, img))
        prev_small, prev_res = small, res
    events = []
    open_ev = []
    step = 1.0 / fps_ocr
    for t, res, img in samples:
        still = []
        for r in res:
            m = None
            for e in open_ev:
                if (difflib.SequenceMatcher(None, e["text"].lower(), r["text"].lower()).ratio() > 0.8
                        and abs(e["box"][1] - r["box"][1]) < 30 and t - e["t_last"] <= step * 1.6):
                    m = e
                    break
            if m:
                m["t_last"] = t
                m["boxes"].append(r["box"])
                still.append(m)
            else:
                e = {"text": r["text"], "t": round(max(0, t - step / 2), 2), "t_last": t, "box": r["box"],
                     "conf": r["conf"], "colours": r["colours"], "_img": img, "boxes": [r["box"]]}
                events.append(e)
                still.append(e)
        open_ev = still
    out = []
    wl = [(w["t"], w.get("t_end", w["t"]), norm_words(w["text"])) for w in words]
    for n, e in enumerate(events):
        x0, y0, x1, y1 = e["box"]
        t_end = round(min(dur, e["t_last"] + step / 2), 2)
        # snap to a cut when one is within one OCR step (text usually changes on the cut)
        for ct in cut_times:
            if abs(ct - e["t"]) <= step * 0.75:
                e["t"] = round(ct, 3)
            if abs(ct - t_end) <= step * 0.75:
                t_end = round(ct, 3)
        if e["t"] <= step:
            e["t"] = 0.0
        if dur - t_end <= step:
            t_end = dur
        Hs = H / scale
        cy = [(b[1] + b[3]) / 2 / Hs for b in e["boxes"]]
        drift = max(cy) - min(cy)
        spans_cut = any(e["t"] + 0.05 < ct < t_end - 0.05 for ct in cut_times)
        # the same words seen just before or after at another place = text that moves with the scene
        moved = any(o is not e and difflib.SequenceMatcher(None, o["text"].lower(), e["text"].lower()).ratio() > 0.8
                    and (abs(o["t_last"] - e["t"]) <= step * 1.6 or abs(o["t"] - e["t_last"]) <= step * 1.6)
                    and abs((o["box"][1] + o["box"][3]) / 2 - (e["box"][1] + e["box"][3]) / 2) / Hs > 0.01
                    for o in events)
        stable = pixel_stability(e, video, sw) if e["t_last"] - e["t"] > step * 0.9 else None
        rr = lambda v: float(np.percentile(v, 90) - np.percentile(v, 10))  # noqa: E731  (robust to OCR jitter)
        lefts = [b[0] / sw for b in e["boxes"]]
        cxs = [(b[0] + b[2]) / 2 / sw for b in e["boxes"]]
        still_box = (len(e["boxes"]) >= 3 and rr(cy) < 0.006 and min(rr(lefts), rr(cxs)) < 0.01)
        spoken = [x for a, b, ws in wl if a < t_end + 1.0 and b > e["t"] - 1.0 for x in ws]
        spoken += [y for x in spoken for y in number_words(x)]
        tw = [y for x in norm_words(e["text"].replace("-", " ")) for y in x.split()]
        hit = sum(1 for x in tw if x in spoken) / len(tw) if tw else 0
        first_word = next((a for a, b, ws in wl if tw and ws and (tw[0] in ws[:1] or tw[0] in number_words(ws[0])[:1])
                           and abs(a - e["t"]) < 1.2), None)
        # word-by-word captions flash too briefly (and pop in too fast) for the stability tests: text that shows
        # the exact word being said, at the moment it is said, was added in the edit (seen up to one OCR step late)
        voice_timed = (hit >= 0.8 and first_word is not None and -0.6 <= e["t"] - first_word <= max(0.35, step * 1.2))
        overlay = not moved and (spans_cut or (stable is not None and stable > 0.75) or still_box or voice_timed)
        letters = re.sub(r"[^A-Za-z]", "", e["text"])
        case = ("ALL CAPS" if letters and letters.isupper() else "lower case" if letters and letters.islower()
                else "Sentence / Title case")
        ev = {"id": f"tx{n + 1:03d}", "text": e["text"], "t": e["t"], "t_end": t_end,
              "box_frac": [round(x0 / sw, 3), round(y0 / (H / scale), 3), round(x1 / sw, 3), round(y1 / (H / scale), 3)],
              "text_height_frac": round((y1 - y0) / (H / scale), 4),
              "centre_y_frac": round((y0 + y1) / 2 / (H / scale), 3),
              "align": ("left" if x0 / sw < 0.12 and (x0 + x1) / 2 / sw < 0.45 else
                        "right" if x1 / sw > 0.88 and (x0 + x1) / 2 / sw > 0.55 else "centre"),
              "words": len(tw), "case": case, "colours": e["colours"],
              "kind": ("text in the scene (packaging, sign, screen: filmed, not added in the edit)" if not overlay
                       else "caption (spoken words)" if hit >= 0.5 else "on-screen text (hook, label, title or note)"),
              "added_in_edit": bool(overlay), "position_drift": round(drift, 3),
              "pixel_stability": None if stable is None else round(stable, 2),
              "spoken_match": round(hit, 2)}
        if first_word is not None:
            ev["shown_vs_voice_s"] = round(e["t"] - first_word, 2)
        by, bx = ev["box_frac"][1], ev["box_frac"][2]
        ev["in_tiktok_ui_zone"] = by + ev["text_height_frac"] > 1 - SAFE["bottom"] or bx > 1 - SAFE["right"] * 0.5
        im = e["_img"]
        pad = 8
        crop = im[max(0, int(y0) - pad):int(y1) + pad, max(0, int(x0) - pad):int(x1) + pad]
        if crop.size:
            p = crops_dir / f"{ev['id']}.png"
            Image.fromarray(crop).save(p)
            ev["crop"] = f"text/{p.name}"
        out.append(ev)
    # two caption tracks (e.g. word-by-word captions plus a headline box that repeats the key words):
    # the busiest track is the caption, a slower track elsewhere on screen is a headline
    caps = [e for e in out if e["kind"].startswith("caption")]
    slots = {}
    for e in caps:
        slots.setdefault(round(e["centre_y_frac"] * 10), []).append(e)
    if len(slots) > 1:
        main = max(slots.values(), key=len)
        md = float(np.median([e["t_end"] - e["t"] for e in main]))
        for evs in slots.values():
            if evs is not main and float(np.median([e["t_end"] - e["t"] for e in evs])) > 1.5 * md:
                for e in evs:
                    e["kind"] = "on-screen text (headline that repeats the voice's key words)"
    # broken reads in the same place just before or after a headline = the headline animating in or out
    # (scramble, typing, glitch, wipe): a style detail of the edit, not text in the scene
    heads = [e for e in out if e["added_in_edit"] and not e["kind"].startswith("caption")]
    for e in out:
        if e["added_in_edit"]:
            continue
        for h in heads:
            near = -0.8 <= h["t"] - e["t_end"] <= 0.3 or -0.3 <= e["t"] - h["t_end"] <= 0.8
            if near and abs(h["centre_y_frac"] - e["centre_y_frac"]) < 0.03:
                e["kind"] = "on-screen text (headline animating in or out: partial read)"
                e["added_in_edit"] = True
                e["animates"] = h["id"]
                break
    return out


def caption_style(evs):
    caps = [e for e in evs if e["kind"].startswith("caption")]
    overlays = [e for e in evs if e["kind"].startswith("on-screen") and "animating" not in e["kind"]]
    animated = sorted({e["animates"] for e in evs if e.get("animates")})
    allt = caps + overlays
    if not allt:
        return {"captions": "none found (no text added in the edit)"}
    hs = np.repeat([e["text_height_frac"] for e in allt],
                   [max(1, int((e["t_end"] - e["t"]) * 10)) for e in allt])
    fine = [e for e in allt if e["text_height_frac"] < 0.75 * float(np.median(hs))]
    caps = [e for e in caps if e not in fine]
    overlays = [e for e in overlays if e not in fine]
    if not caps:
        caps = overlays
        if not caps:
            return {"captions": "none found (no text added in the edit)"}
        kind = "overlay text (no captions of the voice; the added text is hook, story or label text)"
    else:
        kind = "captions of the spoken words"
    med = lambda xs: float(np.median(xs)) if xs else None  # noqa: E731
    cases = [e["case"] for e in caps]
    fills = [e["colours"].get("fill") for e in caps if e["colours"].get("fill")]
    outl = [e["colours"].get("outline_or_shadow") for e in caps if e["colours"].get("outline_or_shadow")]
    boxes = [e["colours"].get("solid_box_behind") for e in caps if e["colours"].get("solid_box_behind")]
    lag = [e["shown_vs_voice_s"] for e in caps if "shown_vs_voice_s" in e]
    mc = lambda xs: max(set(xs), key=xs.count) if xs else None  # noqa: E731
    return {
        "kind": kind,
        "fine_print": [{"text": e["text"], "t": e["t"], "t_end": e["t_end"], "centre_y_frac": e["centre_y_frac"],
                        "text_height_frac": e["text_height_frac"]} for e in fine],
        "count": len(caps),
        "words_per_caption_median": med([e["words"] for e in caps]),
        "words_per_caption_range": [min(e["words"] for e in caps), max(e["words"] for e in caps)],
        "seconds_on_screen_median": round(med([e["t_end"] - e["t"] for e in caps]), 2),
        "centre_y_frac_median": round(med([e["centre_y_frac"] for e in caps]), 3),
        "text_height_frac_median": round(med([e["text_height_frac"] for e in caps]), 4),
        "case": mc(cases), "fill_colour": mc(fills), "outline_or_shadow": mc(outl),
        "solid_box_behind": mc(boxes), "align": mc([e["align"] for e in caps]),
        "fill_colours_seen": sorted(set(fills)),
        "headlines_that_animate_in_or_out": len(animated),
        "headlines": len(overlays),
        "shown_vs_voice_s_median": round(med(lag), 2) if lag else None,
        "note": ("More than one fill colour means a highlight word or colour change: check the text crops."
                 if len(set(fills)) > 1 else ""),
    }


# ---------------------------------------------------------------- audio
def audio_analysis(video, words, cuts, dur):
    try:
        import librosa
    except ImportError:
        return {"note": "librosa not installed: pip install librosa"}
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "22050", str(wav)],
                       check=True)
        y, sr = librosa.load(str(wav), sr=22050)
        lufs = None
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af", "loudnorm=print_format=json", "-f",
                            "null", "-"], capture_output=True, text=True)
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
        if m:
            j = json.loads(m.group(0))
            lufs = {"integrated_lufs": float(j["input_i"]), "true_peak_db": float(j["input_tp"]),
                    "loudness_range": float(j["input_lra"])}
    hop = 512
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    db = 20 * np.log10(rms + 1e-9)
    tt = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    speech = np.zeros(len(tt), bool)
    for w in words:
        speech |= (tt >= w["t"] - 0.05) & (tt <= w.get("t_end", w["t"]) + 0.05)
    gaps = ~speech
    sp_db = float(np.median(db[speech])) if speech.any() else None
    gap_db = float(np.median(db[gaps])) if gaps.sum() > 10 else None
    # music bed: energy that stays in the gaps between words, with harmonic content
    harm, perc = librosa.effects.hpss(y)
    hr = librosa.feature.rms(y=harm, hop_length=hop)[0]
    pr = librosa.feature.rms(y=perc, hop_length=hop)[0]
    n = min(len(hr), len(gaps))
    h_gap = float(np.median(20 * np.log10(hr[:n][gaps[:n]] + 1e-9))) if gaps[:n].sum() > 10 else None
    p_gap = float(np.median(20 * np.log10(pr[:n][gaps[:n]] + 1e-9))) if gaps[:n].sum() > 10 else None
    bed = None
    if gap_db is not None:
        bed = ("music or ambience under the voice" if gap_db > -45 else "near-silent between words (dry voice)")
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, hop_length=hop)
    beat_t = librosa.frames_to_time(beats, sr=sr, hop_length=hop)
    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    ons = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, hop_length=hop, backtrack=False)
    on_t = librosa.frames_to_time(ons, sr=sr, hop_length=hop)
    strength = onset_env[ons] if len(ons) else np.array([])
    hits = []
    if len(strength):
        thr = np.percentile(onset_env, 97)
        wstarts = np.array([w["t"] for w in words]) if words else np.array([])
        for t, s in zip(on_t, strength):
            if s < thr:
                continue
            near_word = wstarts.size and np.min(np.abs(wstarts - t)) < 0.06
            near_cut = min((abs(c["t"] - t) for c in cuts), default=9) < 0.1
            if not near_word or near_cut:
                hits.append({"t": round(float(t), 3), "strength": round(float(s), 2),
                             "on_cut": bool(near_cut), "between_words": not near_word})
    # what each hit sounds like, measured from the sound itself (not guessed from the picture)
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    cent = librosa.feature.spectral_centroid(S=S, sr=sr)[0]
    flat = librosa.feature.spectral_flatness(S=S)[0]
    low = S[freqs < 150].sum(0) / (S.sum(0) + 1e-9)
    for h in hits:
        i = int(round(h["t"] * sr / hop))
        j = min(len(db) - 1, i + int(0.6 * sr / hop))
        if i >= len(db) - 2:
            h["kind"] = "hit"
            continue
        pk = int(i + np.argmax(db[i:min(len(db), i + 4)]))
        decay = next((k for k in range(pk, j) if db[k] < db[pk] - 12), j) - pk
        decay_s = decay * hop / sr
        w = slice(pk, min(len(cent), pk + 6))
        c, f, lo = float(np.median(cent[w])), float(np.median(flat[w])), float(np.median(low[w]))
        pre = db[max(0, i - int(1.0 * sr / hop)):i]
        rise = float(pre[-3:].mean() - pre[:3].mean()) if len(pre) > 8 else 0.0
        if rise > 10 and np.corrcoef(np.arange(len(pre)), pre)[0, 1] > 0.8:
            kind = "riser (sound builds up into this moment)"
        elif lo > 0.35 and decay_s > 0.12:
            kind = "boom or bass hit"
        elif lo > 0.25:
            kind = "thud or impact"
        elif f > 0.12 and decay_s > 0.15:
            kind = "whoosh or swish"
        elif decay_s < 0.08 and c > 2500:
            kind = "click, tick or snap"
        elif f < 0.02 and c > 1200 and decay_s > 0.2:
            kind = "ding, chime or bell"
        elif f < 0.015:
            kind = "tonal note (pluck, piano or synth: may be part of the music)"
        elif decay_s < 0.1:
            kind = "pop"
        else:
            kind = "hit (short sound effect)"
        # a hit that sits on the music's beat is more likely part of the song than an added sound effect
        on_beat_ = bool(len(beat_t) and np.min(np.abs(beat_t - h["t"])) < 0.07)
        h.update(kind=kind, decay_s=round(decay_s, 2), brightness_hz=round(c), noisiness=round(f, 3),
                 bass_share=round(lo, 2), on_music_beat=on_beat_)
    tempo = float(np.atleast_1d(tempo)[0])
    on_beat = None
    if len(beat_t) and cuts:
        on_beat = round(sum(1 for c in cuts if np.min(np.abs(beat_t - c["t"])) < 0.07) / len(cuts), 2)
    pitch = None
    if speech.any():
        try:
            f0 = librosa.yin(y, fmin=70, fmax=400, sr=sr, hop_length=hop)
            m = min(len(f0), len(speech))
            v = f0[:m][speech[:m] & (db[:m] > (sp_db - 10 if sp_db else -40))]
            if v.size:
                pitch = round(float(np.median(v)), 1)
        except Exception:  # noqa: BLE001
            pass
    if pitch is not None and pitch <= 72:
        pitch = None          # stuck at the bottom of the search range: not a real voice reading
    words_kind = None
    if words and sp_db is not None and gap_db is not None:
        # sung lyrics sit in the music (barely above it) and come slower than a narrator; a fast voice-over
        # over a loud bed is still a voice-over
        wpm = len(words) / (dur / 60) if dur else 0
        sung = (sp_db - gap_db < 2) or (sp_db - gap_db < 6 and (h_gap or -99) > -35 and wpm < 130)
        words_kind = ("probably sung lyrics of the background song (a trending sound), not a voice-over"
                      if sung else "voice-over or talking on camera")
    curve = [[round(float(a), 2), round(float(b), 1)] for a, b in zip(tt[::4], db[::4])]
    return {
        "loudness": lufs, "voice_level_db": round(sp_db, 1) if sp_db is not None else None,
        "between_words_level_db": round(gap_db, 1) if gap_db is not None else None,
        "bed": bed, "bed_harmonic_db": round(h_gap, 1) if h_gap is not None else None,
        "bed_percussive_db": round(p_gap, 1) if p_gap is not None else None,
        "voice_over_bed_db": round(sp_db - gap_db, 1) if (sp_db is not None and gap_db is not None) else None,
        "tempo_bpm": round(tempo, 1), "beats": [round(float(b), 3) for b in beat_t],
        "cuts_on_beat_share": on_beat, "sound_hits": hits,
        "sound_hit_kinds": dict(Counter(h.get("kind", "hit").split(" (")[0] for h in hits)),
        "time_step_s": round(hop / sr, 3),
        "words_are": words_kind, "voice_pitch_hz_median": pitch,
        "voice_pitch_note": (None if pitch is None else "low (typical adult male)" if pitch < 155
                             else "high (typical adult female or a young voice)" if pitch > 175 else "middle"),
        "level_curve_db": curve,
    }


# ---------------------------------------------------------------- sheets
def vision_units(shots):
    """What Claude looks at and describes: each shot, or each camera segment of a long one-take shot."""
    units = []
    for s in shots:
        segs = s.get("camera_segments") or []
        if len(segs) < 2:
            units.append(s)
            continue
        for k, g in enumerate(segs, 1):
            units.append({"id": f"{s['id']}.{k}", "t": g["t"], "t_end": g["t_end"], "dur": round(g["t_end"] - g["t"], 3),
                          "transition_in": s["transition_in"] if k == 1 else "camera keeps moving (same take)",
                          "framing": s["framing"], "camera": g["camera"]})
    return units


def shot_sheets(video, shots, info, out_dir, per_sheet=8):
    out_dir.mkdir(parents=True, exist_ok=True)
    tw = 200
    th = int(tw * info["height"] / info["width"])
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    files = []
    for k in range(0, len(shots), per_sheet):
        group = shots[k:k + per_sheet]
        sheet = Image.new("RGB", (tw * 3 + 230, (th + 8) * len(group)), "white")
        d = ImageDraw.Draw(sheet)
        for r, s in enumerate(group):
            y = r * (th + 8)
            ts = [s["t"] + 0.04, (s["t"] + s["t_end"]) / 2, max(s["t"], s["t_end"] - 0.08)]
            for c, t in enumerate(ts):
                im = grab(video, t, tw)
                if im is not None:
                    sheet.paste(Image.fromarray(im).resize((tw, th)), (230 + c * tw, y))
            txt = (f"{s['id']}\n{s['t']:.2f}-{s['t_end']:.2f}s\n({s['dur']:.2f}s)\nin: {s['transition_in']}\n"
                   f"{s['framing']['framing']}\n{s['camera']['move']}")
            d.multiline_text((6, y + 6), wrap(txt, 26), fill="black", font=font, spacing=3)
        p = out_dir / f"shots_{k // per_sheet + 1:02d}.jpg"
        sheet.save(p, quality=85)
        files.append(f"sheets/{p.name}")
    return files


def wrap(s, n):
    out = []
    for line in s.split("\n"):
        while len(line) > n:
            cut = line.rfind(" ", 0, n)
            cut = cut if cut > 0 else n
            out.append(line[:cut])
            line = line[cut:].lstrip()
        out.append(line)
    return "\n".join(out)


# ---------------------------------------------------------------- build
def build(video, results, ocr_fps=None, cut_thr=24.0, vision=True):
    video, results = Path(video), Path(results)
    tl_path = results / "timeline.json"
    tl = json.loads(tl_path.read_text()) if tl_path.exists() else {"words": [], "sentences": []}
    words = tl.get("words", [])
    sents = tl.get("sentences", [])
    out = results / "skeleton"
    (out / "text").mkdir(parents=True, exist_ok=True)
    info = ffprobe(video)
    fps, dur = info["fps"], info["duration_s"]
    log(f"[1/6] Every frame: {info['width']}x{info['height']} @ {fps} fps, {dur} s")
    rows, keep = scan_frames(video, fps, info.get("vfr", False))
    log(f"      {len(rows)} frames read")
    log("[2/6] Cuts and transitions (frame-exact)")
    cuts = find_cuts(rows, keep, fps, cut_thr)
    starts = [0] + [c["i"] for c in cuts if c["kind"] in ("cut", "gradual")]
    trans = ["start"] + [c["transition"] for c in cuts if c["kind"] in ("cut", "gradual")]
    ends = starts[1:] + [len(rows)]
    log(f"      {len(starts)} shots")
    log("[3/6] Each shot: camera, framing, look")
    shots = []
    for n, (a, b, tr) in enumerate(zip(starts, ends, trans)):
        if b <= a:
            continue
        t0, t1 = a / fps, b / fps
        mid = grab(video, (t0 + t1) / 2, 360)
        fr = shot_framing(video, t0, t1)
        seg = rows[a:b]
        look = {"brightness": round(float(np.mean([r["luma"] for r in seg])), 1),
                "contrast": round(float(np.mean([r["contrast"] for r in seg])), 1),
                "saturation": round(float(np.mean([r["sat"] for r in seg])), 1),
                "warmth_r_minus_b": round(float(np.mean([r["warmth"] for r in seg])), 1),
                "palette": palette(mid) if mid is not None else []}
        sw = [w for w in words if t0 - 0.02 <= w["t"] < t1]
        shots.append({"id": f"s{n + 1:03d}", "t": round(t0, 3), "t_end": round(t1, 3), "dur": round(t1 - t0, 3),
                      "frames": b - a, "first_frame": a, "transition_in": tr,
                      "camera": camera_motion(rows, keep, a, b, fps), "framing": fr, "look": look,
                      "spoken": " ".join(w["text"] for w in sw).strip(),
                      "words_per_s": round(len(sw) / (t1 - t0), 2) if t1 > t0 else 0})
    log("[4/6] On-screen text and captions (OCR)")
    of = ocr_fps or (4 if dur <= 90 else 2 if dur <= 240 else 1)
    texts = text_events(video, info, words, of, out / "text",
                        [c["t"] for c in cuts if c["kind"] in ("cut", "gradual")])
    if texts is None:
        texts, cap = [], {"note": "OCR not installed: pip install rapidocr_onnxruntime"}
    else:
        cap = caption_style(texts)
    for s in shots:
        s["text_on_screen"] = [e["id"] for e in texts if e["t"] < s["t_end"] and e["t_end"] > s["t"]]
    log(f"      {len(texts)} text events, {cap.get('count', 0)} captions")
    # edit beats: every moment the edit gives the eye something new (a cut, or a new headline or label
    # added in the edit). In one-take videos (a 3D camera flying through one world) these are the pacing.
    beat_t = sorted([s["t"] for s in shots[1:]] + [e["t"] for e in texts if e["kind"].startswith("on-screen")
                                                   and "animating" not in e["kind"] and e["t"] > 0.2])
    beats = []
    for t in beat_t:
        if not beats or t - beats[-1] > 0.3:
            beats.append(round(t, 3))
    sc = np.array([r["score"] for r in rows])
    for s in shots:
        a, b = s["first_frame"], s["first_frame"] + s["frames"]
        # how much the picture keeps changing frame to frame (0 = a still, 10+ = fast camera or animation)
        s["motion_energy"] = round(float(np.median(sc[a + 1:b])), 1) if b - a > 2 else 0.0
        s["subject_motion"] = subject_motion(rows, keep, a, b, fps, texts)
        if s["dur"] > 6:
            edges = [s["t"]]
            for t in beats:  # a segment per beat, at least 2.5 s long, so each one can be looked at and described
                if t - edges[-1] >= 2.5 and s["t_end"] - t >= 1.5:
                    edges.append(t)
            edges.append(s["t_end"])
            # no beat for a long stretch: split it evenly into parts of about 3 s, so nothing goes unseen
            even = [edges[0]]
            for x, y in zip(edges, edges[1:]):
                if y - x > 7:
                    k = int(round((y - x) / 3))
                    even += list(np.linspace(x, y, k + 1))[1:]
                else:
                    even.append(y)
            edges = [round(float(e), 3) for e in even]
            segs = []
            for x, y in zip(edges, edges[1:]):
                i, j = int(round(x * fps)), int(round(y * fps))
                if j - i < 3:
                    continue
                segs.append({"t": round(x, 3), "t_end": round(y, 3), "camera": camera_motion(rows, keep, i, j, fps),
                             "motion_energy": round(float(np.median(sc[i + 1:j])), 1),
                             "subject_motion": subject_motion(rows, keep, i, j, fps, texts)})
            s["camera_segments"] = segs
    log("[5/6] Audio: loudness, music bed, beats, sound hits, voice")
    audio = audio_analysis(video, words, cuts, dur) if info["has_audio"] else {"note": "no audio track"}
    for s in shots:
        s["sound_hits"] = [h["t"] for h in audio.get("sound_hits", []) if s["t"] <= h["t"] < s["t_end"]]
    log("[6/6] Shot sheets, pacing, report")
    sheets = shot_sheets(video, vision_units(shots), info, out / "sheets")
    durs = [s["dur"] for s in shots]
    speech_t = sum(max(0, w.get("t_end", w["t"]) - w["t"]) for w in words)
    text_cov = np.zeros(int(dur * 10) + 1, bool)
    for e in texts:
        text_cov[int(e["t"] * 10):int(e["t_end"] * 10)] = True
    pacing = {
        "shots": len(shots), "avg_shot_s": round(float(np.mean(durs)), 2) if durs else None,
        "median_shot_s": round(float(np.median(durs)), 2) if durs else None,
        "shortest_s": round(min(durs), 2) if durs else None, "longest_s": round(max(durs), 2) if durs else None,
        "cuts_in_first_3s": sum(1 for s in shots[1:] if s["t"] < 3),
        "cuts_per_10s": [sum(1 for s in shots[1:] if k <= s["t"] < k + 10) for k in range(0, int(dur) + 1, 10)],
        "transitions": {k: trans.count(k) for k in sorted(set(trans))},
        "speech_share": round(speech_t / dur, 2) if dur else None,
        "words_per_minute": round(len(words) / (dur / 60), 1) if dur else None,
        "text_on_screen_share": round(float(text_cov.mean()), 2),
        "edit_beats": len(beats) + 1,
        "avg_beat_s": round(dur / (len(beats) + 1), 2) if dur else None,
        "beats_per_10s": [sum(1 for t in beats if k <= t < k + 10) for k in range(0, int(dur) + 1, 10)],
        # long takes where a moving camera, not cuts, carries the video (a 3D camera flying through one world)
        "light_changes": sum(1 for c in cuts if c["kind"] == "light"),
        "continuous_camera": bool(dur > 15 and dur / max(1, len(shots)) > 8),
        "motion_energy_median": round(float(np.median(sc)), 1) if len(sc) else 0.0,
        "pauses_over_0.4s": [[round(a.get("t_end", a["t"]), 2), round(b["t"], 2)] for a, b in zip(words, words[1:])
                             if b["t"] - a.get("t_end", a["t"]) > 0.4],
    }
    W, H = info["width"], info["height"]
    first = grab(video, dur / 2, 360)
    bars = None
    if first is not None:
        g = first.mean(-1)
        top = int(np.argmax(g.mean(1) > 12))
        bot = int(np.argmax(g[::-1].mean(1) > 12))
        if top > 4 or bot > 4:
            bars = {"top_frac": round(top / g.shape[0], 3), "bottom_frac": round(bot / g.shape[0], 3)}
    fmt = {**info, "aspect": f"{W}:{H}" if not (W and H) else ("9:16" if abs(W / H - 9 / 16) < 0.02 else
                                                             "16:9" if abs(W / H - 16 / 9) < 0.02 else
                                                             "1:1" if abs(W / H - 1) < 0.02 else
                                                             "4:5" if abs(W / H - 0.8) < 0.02 else f"{W}:{H}"),
           "black_bars": bars, "tiktok_ui_zones": SAFE}
    hook = " ".join(w["text"] for w in words if w["t"] < 3).strip()
    script = [{"id": s["id"], "t": s["t"], "t_end": s["t_end"], "text": s["text"]} for s in sents]
    sk = {"version": VERSION, "source": tl.get("meta", {}).get("source", {"input": str(video)}),
          "format": fmt, "pacing": pacing, "caption_style": cap, "audio": audio,
          "script": {"hook_first_3s": hook, "lines": script, "words": len(words)},
          "shots": shots, "cuts": cuts, "text_events": texts, "sheets": sheets}
    (out / "skeleton.json").write_text(json.dumps(sk, indent=1, ensure_ascii=False))
    if vision:
        vp = out / "vision.json"
        if not vp.exists():
            vp.write_text(json.dumps(vision_template(vision_units(shots)), indent=1, ensure_ascii=False))
    write_report(out, sk)
    log(f"\nDone -> {out}/SKELETON.md  (then fill vision.json and run: skeleton.py check {results})")
    return sk


def vision_template(shots):
    return {
        "how_to_fill": ("Look at every shot sheet (sheets/*.jpg) and, where detail matters, single frames "
                        "(ffmpeg -ss <t> -i video -frames:v 1). Fill every field of every shot in plain words. "
                        "Write 'none' when something is truly absent; never leave a field empty. Then run "
                        "skeleton.py check."),
        "whole_video": {"format_name": "", "style": "", "characters": "", "product": "", "story_structure": "",
                        "editing_style": "", "font_guess": "", "audio_source": "", "hook_type": "", "music_and_sound": "", "why_it_went_viral": ""},
        "fields": VISION_FIELDS,
        "shots": {s["id"]: {k: "" for k in VISION_FIELDS} for s in shots},
    }


def fmt_t(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def write_report(out, sk):
    f, p, c, a = sk["format"], sk["pacing"], sk["caption_style"], sk["audio"]
    vis = {}
    vp = out / "vision.json"
    if vp.exists():
        vis = json.loads(vp.read_text())
    L = ["# Video skeleton", "",
         f"Made by {VERSION} (AI Watch Video). Source: {sk['source'].get('webpage_url') or sk['source'].get('input')}",
         "", "Read this whole page, then every shot sheet, then the text crops. vision.json holds what Claude "
         "saw in each shot; skeleton.json holds every number.", "",
         "## Format", "",
         f"- {f['width']}x{f['height']} ({f['aspect']}), {f['fps']} fps, {f['duration_s']} s"
         + (f", black bars {f['black_bars']}" if f.get("black_bars") else ", no black bars"),
         "", "## Pacing and edit", "",
         f"- {p['shots']} shots, average {p['avg_shot_s']} s (median {p['median_shot_s']}, shortest {p['shortest_s']}, "
         f"longest {p['longest_s']})",
         f"- Cuts in the first 3 s: {p['cuts_in_first_3s']}. Cuts per 10 s: {p['cuts_per_10s']}",
         "- Transitions: " + ", ".join(f"{k} x{v}" for k, v in p["transitions"].items()),
         f"- Edit beats (cuts plus new headlines or labels added in the edit): {p.get('edit_beats')}, one every "
         f"{p.get('avg_beat_s')} s. Beats per 10 s: {p.get('beats_per_10s')}. Picture motion (median frame change): "
         f"{p.get('motion_energy_median')}."
         + (" **One continuous camera (no cuts): the pacing comes from camera moves and text beats; see each "
            "shot's camera segments.**" if p.get("continuous_camera") else ""),
         f"- Speech fills {int((p['speech_share'] or 0) * 100)}% of the video at {p['words_per_minute']} words a minute. "
         f"Text is on screen {int(p['text_on_screen_share'] * 100)}% of the time.",
         f"- Pauses over 0.4 s: {p['pauses_over_0.4s'] or 'none'}",
         "", "## Captions and on-screen text", ""]
    if c.get("count"):
        L += [f"- Style measured from: {c['kind']}.", f"- {c['count']} pieces. {c['words_per_caption_median']:g} words each (range "
              f"{c['words_per_caption_range']}), {c['seconds_on_screen_median']} s on screen each.",
              f"- Position: centre at {int(c['centre_y_frac_median'] * 100)}% from the top, aligned {c['align']}. "
              f"Text height {c['text_height_frac_median'] * 100:.1f}% of the frame height.",
              f"- {c['case']}, fill {c['fill_colour']}, outline/shadow {c['outline_or_shadow'] or 'none seen'}, "
              f"box behind {c['solid_box_behind'] or 'none'}. Fill colours seen: {', '.join(c['fill_colours_seen'])}.",
              (f"- Shown {c['shown_vs_voice_s_median']} s against the voice (negative = before the word is said). "
               if c.get("shown_vs_voice_s_median") is not None else "- ") + c.get("note", ""),
              f"- Headlines/labels added in the edit: {c.get('headlines', 0)}; {c.get('headlines_that_animate_in_or_out', 0)} "
              "of them animate in or out (scramble, typing, glitch or wipe: look at the frames around them).",
              "- Fine print (disclaimers, small notes): " + ("; ".join(
                  f"“{x['text']}” {x['t']:.2f}-{x['t_end']:.2f}s at {int(x['centre_y_frac'] * 100)}%"
                  for x in c.get("fine_print", [])) or "none")]
    else:
        L.append(f"- {c.get('captions') or c.get('note')}")
    L += ["", "| id | time | kind | text | place (y from top) | height | colours | crop |", "|---|---|---|---|---|---|---|---|"]
    for e in sk["text_events"]:
        if not e.get("added_in_edit", True):
            continue
        col = ", ".join(f"{k} {v}" for k, v in e["colours"].items())
        L.append(f"| {e['id']} | {e['t']:.2f}-{e['t_end']:.2f} | {e['kind'].split(' (')[0]} | {e['text'][:60]} | "
                 f"{int(e['centre_y_frac'] * 100)}% {e['align']}{' ⚠ UI zone' if e['in_tiktok_ui_zone'] else ''} | "
                 f"{e['text_height_frac'] * 100:.1f}% | {col} | [crop]({e.get('crop', '')}) |")
    L += ["", "## Audio", ""]
    if a.get("loudness") or a.get("tempo_bpm"):
        lo = a.get("loudness") or {}
        L += [f"- Loudness {lo.get('integrated_lufs')} LUFS, true peak {lo.get('true_peak_db')} dB.",
              f"- Voice at {a['voice_level_db']} dB; between words {a['between_words_level_db']} dB: {a['bed']} "
              f"(voice {a['voice_over_bed_db']} dB over it; harmonic {a['bed_harmonic_db']} dB, percussive "
              f"{a['bed_percussive_db']} dB).",
              f"- Tempo about {a['tempo_bpm']} BPM; {a['cuts_on_beat_share']} of cuts land on a beat.",
              f"- Sound hits, each at its exact time (to {a.get('time_step_s', 0.023)} s) with what it sounds like: "
              + (", ".join(f"{h['t']}s {h.get('kind', 'hit').split(' (')[0]}{' (on cut)' if h['on_cut'] else ''}"
                           for h in a["sound_hits"]) or "none"),
              "- Kinds: " + (", ".join(f"{k} x{v}" for k, v in (a.get("sound_hit_kinds") or {}).items()) or "none"),
              f"- The words heard are {a.get('words_are')}.",
              f"- Voice pitch median {a['voice_pitch_hz_median']} Hz: {a['voice_pitch_note']}."]
    else:
        L.append(f"- {a.get('note')}")
    L += ["", "## Script", "", f"Hook (first 3 s): “{sk['script']['hook_first_3s']}”", ""]
    L += [f"- [{fmt_t(s['t'])}–{fmt_t(s['t_end'])}] {s['text']}" for s in sk["script"]["lines"]]
    wv = vis.get("whole_video", {})
    if any(wv.values()):
        L += ["", "## Whole video (Claude's eyes)", ""] + [f"- **{k}**: {v}" for k, v in wv.items()]
    tx = {e["id"]: e for e in sk["text_events"]}
    L += ["", "## Shot by shot", "", "Shot sheets: " + ", ".join(f"[{Path(s).name}]({s})" for s in sk["sheets"]), ""]
    for s in sk["shots"]:
        cam, fr, lk = s["camera"], s["framing"], s["look"]
        L += [f"### {s['id']} · {fmt_t(s['t'])} → {fmt_t(s['t_end'])} · {s['dur']:.2f} s ({s['frames']} frames)", "",
              f"- In: {s['transition_in']}. Camera: {cam['move']} (zoom x{cam.get('zoom_total', 1)}, shake "
              f"{cam.get('shake', 0)}).",
              f"- Framing: {fr.get('framing')}" + (f", face {fr.get('face_height')} of the height, {fr.get('face_x')}"
                                                   if fr.get("faces") else ""),
              f"- Look: brightness {lk['brightness']}, contrast {lk['contrast']}, saturation {lk['saturation']}, "
              f"warmth {lk['warmth_r_minus_b']}; palette " + " ".join(x["hex"] for x in lk["palette"]),
              f"- Said: “{s['spoken'] or '(nothing)'}” ({s['words_per_s']} words/s)",
              f"- Text added in the edit: {', '.join(x for x in s['text_on_screen'] if tx[x].get('added_in_edit', True)) or 'none'}. "
              f"Sound hits: {s['sound_hits'] or 'none'}",
              f"- Subject movement (measured): {(s.get('subject_motion') or {}).get('moves', 'not measured')}"
              + (f" from {s['subject_motion']['start_xy']} to {s['subject_motion']['end_xy']} (x, y share of frame)"
                 if (s.get("subject_motion") or {}).get("start_xy") else "")]
        scene = [tx[x]["text"] for x in s["text_on_screen"] if not tx[x].get("added_in_edit", True)]
        if scene:
            L.append(f"- Text filmed in the scene (packaging, signs): {' · '.join(dict.fromkeys(scene))}")
        segs = s.get("camera_segments") or []
        if len(segs) >= 2:
            L.append(f"- One continuous take in {len(segs)} camera segments (picture motion {s.get('motion_energy')}):")
            for k, g in enumerate(segs, 1):
                L.append(f"  - {s['id']}.{k} {fmt_t(g['t'])} → {fmt_t(g['t_end'])}: {g['camera']['move']}, motion "
                         f"{g['motion_energy']}; subject: {(g.get('subject_motion') or {}).get('moves', 'not measured')}")
                v = vis.get("shots", {}).get(f"{s['id']}.{k}", {})
                if any(v.values()):
                    L += [f"    - **{kk}**: {val}" for kk, val in v.items()]
        v = vis.get("shots", {}).get(s["id"], {})
        if any(v.values()):
            L += [f"- **{k}**: {val}" for k, val in v.items()]
        L.append("")
    (out / "SKELETON.md").write_text("\n".join(L) + "\n")


def check(results):
    out = Path(results) / "skeleton"
    sk = json.loads((out / "skeleton.json").read_text())
    vis = json.loads((out / "vision.json").read_text())
    missing = [f"whole_video.{k}" for k, v in vis.get("whole_video", {}).items() if not str(v).strip()]
    for s in vision_units(sk["shots"]):
        v = vis.get("shots", {}).get(s["id"])
        if not v:
            missing.append(f"{s['id']} (whole shot)")
            continue
        missing += [f"{s['id']}.{k}" for k in VISION_FIELDS if not str(v.get(k, "")).strip()]
    write_report(out, sk)
    if missing:
        log(f"NOT COMPLETE: {len(missing)} field(s) still empty:\n  " + "\n  ".join(missing[:60]))
        return 1
    log(f"COMPLETE: all {len(vision_units(sk['shots']))} shots (or camera segments) and the whole-video fields are filled. SKELETON.md updated.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("video")
    b.add_argument("results", help="the AI Watch Video results folder (with timeline.json)")
    b.add_argument("--ocr-fps", type=float, default=None, help="pictures a second read for text (default 4 up to 90 s)")
    b.add_argument("--cut-threshold", type=float, default=24.0)
    c = sub.add_parser("check")
    c.add_argument("results")
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.video, a.results, a.ocr_fps, a.cut_threshold)
        return 0
    return check(a.results)


if __name__ == "__main__":
    sys.exit(main())
