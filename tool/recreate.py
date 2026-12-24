#!/usr/bin/env python3
"""Recreate: rebuild a video from its skeleton, in the exact same timing and style.

Works on the skeleton made by skeleton.py. Four steps:

  plan      skeleton + the change sheet  ->  blueprint.json + BLUEPRINT.md
            (every shot with its exact length, transition, camera move, framing,
            look, text and sound; the reference next to what changes)
  captions  new voice-over -> caption lines timed to each word, chunked the way
            the reference chunks them
  assemble  the new clips or images, voice, music and sound effects -> one video
            cut on the reference's exact frames, with its transitions, camera
            moves, colour look, text style and place, and sound levels
  compare   reference vs recreation -> MATCH.md: a match score and a fix list

  python3 tool/recreate.py plan <watch results> --changes changes.json --out <job>/blueprint.json
  python3 tool/recreate.py captions <job>/blueprint.json --voice voice.mp3
  python3 tool/recreate.py assemble <job>/blueprint.json --out <job>/final/v1.mp4
  python3 tool/recreate.py compare <watch results> <job>/final/v1.mp4 --out <job>/match

The change sheet (changes.json) says what changes and what must stay:
  {"mode": "1:1" or "adapt",
   "swap": {"character": "...", "product": "...", "setting": "...", "audience": "..."},
   "text": {"tx001": "new overlay text", ...},
   "lines": {"s0001": "new spoken line", ...},
   "keep": ["anything that must stay exactly as the reference"],
   "notes": "anything else"}
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import format as FM  # noqa: E402
import skeleton as SK  # noqa: E402

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def log(m):
    print(m, flush=True)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"command failed: {' '.join(map(str, cmd[:6]))}...\n{r.stderr[-2000:]}")
    return r


# ================================================================== plan
def plan(results, changes_path, out):
    results, out = Path(results), Path(out)
    sk = json.loads((results / "skeleton" / "skeleton.json").read_text())
    vp = results / "skeleton" / "vision.json"
    vis = json.loads(vp.read_text()) if vp.exists() else {}
    ch = json.loads(Path(changes_path).read_text()) if changes_path else {"mode": "1:1"}
    swap = ch.get("swap", {})
    tx = {e["id"]: e for e in sk["text_events"]}
    cap = sk["caption_style"]
    shots = []
    for s in sk["shots"]:
        v = vis.get("shots", {}).get(s["id"], {})
        texts = []
        for tid in s["text_on_screen"]:
            e = tx[tid]
            if not e.get("added_in_edit", True) or e["t"] < s["t"] - 0.05 and any(t["id"] == tid for x in shots
                                                                                 for t in x["text"]):
                continue
            texts.append({"id": tid, "reference": e["text"], "new": ch.get("text", {}).get(tid, e["text"]),
                          "t": e["t"], "t_end": e["t_end"], "kind": e["kind"],
                          "style": {"centre_y_frac": e["centre_y_frac"], "text_height_frac": e["text_height_frac"],
                                    "align": e["align"], "case": e["case"], "colours": e["colours"],
                                    "box_frac": e["box_frac"]}})
        shots.append({
            "id": s["id"], "t": s["t"], "t_end": s["t_end"], "dur": s["dur"], "frames": s["frames"],
            "transition_in": s["transition_in"],
            "transition_s": next((c.get("duration_s") for c in sk["cuts"] if abs(c["t"] - s["t"]) < 0.01), None),
            "camera": s["camera"], "framing": s["framing"], "look": s["look"],
            "reference": {"spoken": s["spoken"], **v},
            "new": {k: apply_swap(val, swap) for k, val in v.items()} if ch.get("mode") != "1:1" else dict(v),
            # a long one-take shot: describe and make it segment by segment (same camera take, no cuts)
            "segments": [{"id": f"{s['id']}.{k}", "t": g["t"], "t_end": g["t_end"], "camera": g["camera"],
                          "reference": vis.get("shots", {}).get(f"{s['id']}.{k}", {}),
                          "new": {kk: apply_swap(val, swap) if ch.get("mode") != "1:1" else val for kk, val in
                                  vis.get("shots", {}).get(f"{s['id']}.{k}", {}).items()}}
                         for k, g in enumerate(s.get("camera_segments") or [], 1)]
            if len(s.get("camera_segments") or []) >= 2 else [],
            "spoken_new": s["spoken"],
            "text": texts,
            "sound_hits": s["sound_hits"],
            "source": {"clip": "", "in": 0.0, "fit": "cover"},
            "prompts": {},
        })
    lines = [{**ln, "new": ch.get("lines", {}).get(ln["id"], ln["text"])} for ln in sk["script"]["lines"]]
    bp = {
        "made_from": str(results), "mode": ch.get("mode", "1:1"), "changes": ch,
        "format": {k: sk["format"][k] for k in ("width", "height", "fps", "duration_s", "aspect")},
        "pacing": sk["pacing"], "caption_style": cap,
        "audio": {k: sk["audio"].get(k) for k in ("loudness", "voice_level_db", "bed", "voice_over_bed_db",
                                                   "tempo_bpm", "words_are", "voice_pitch_hz_median",
                                                   "voice_pitch_note")},
        "sound_hits": [{"t": h["t"], "on_cut": h["on_cut"], "file": ""} for h in sk["audio"].get("sound_hits", [])],
        "whole_video": vis.get("whole_video", {}),
        "font": {"name": "", "file": "", "guess": vis.get("whole_video", {}).get("font_guess", "")},
        "script": lines, "captions": [], "shots": shots,
        "tracks": {"voice": "", "music": "", "music_gain_db": None, "keep_reference_audio": False},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(bp, indent=1, ensure_ascii=False))
    write_blueprint_md(bp, out.with_name("BLUEPRINT.md"))
    log(f"Blueprint: {out} and {out.with_name('BLUEPRINT.md')}. Fill each shot's source.clip (and prompts), "
        "then run assemble.")
    return bp


def apply_swap(text, swap):
    """Mark where a swap applies, so Claude rewrites that field (never a blind find-and-replace)."""
    if not isinstance(text, str) or not swap:
        return text
    notes = [f"{k} → {v}" for k, v in swap.items() if v]
    return f"{text}  [CHANGE: {'; '.join(notes)}]" if notes else text


def write_blueprint_md(bp, path):
    f = bp["format"]
    L = ["# Recreation blueprint", "",
         f"Mode: **{bp['mode']}**. {f['width']}x{f['height']} ({f['aspect']}), {f['fps']} fps, {f['duration_s']} s, "
         f"{len(bp['shots'])} shots.", ""]
    sw = bp["changes"].get("swap", {})
    if sw:
        L += ["## What changes", ""] + [f"- {k}: {v}" for k, v in sw.items() if v] + [""]
    keep = bp["changes"].get("keep")
    if keep:
        L += ["## Must stay exactly as the reference", ""] + [f"- {k}" for k in keep] + [""]
    L += ["## Shots", "", "| shot | time | length | in | camera | framing | reference | new | text |",
          "|---|---|---|---|---|---|---|---|---|"]
    for s in bp["shots"]:
        ref = s["reference"].get("action") or s["reference"].get("subject") or s["reference"].get("spoken") or ""
        new = s["new"].get("action") or s["new"].get("subject") or ""
        txt = "; ".join(f"“{t['new']}”" for t in s["text"])
        L.append(f"| {s['id']} | {s['t']:.2f}-{s['t_end']:.2f} | {s['dur']:.2f} s ({s['frames']} fr) | "
                 f"{s['transition_in']} | {s['camera']['move']} | {s['framing'].get('framing')} | "
                 f"{str(ref)[:80]} | {str(new)[:80]} | {txt} |")
    L += ["", "## Script", ""] + [f"- [{x['t']:.2f}] {x['new']}" + ("" if x['new'] == x['text'] else
                                                                   f"  (was: {x['text']})") for x in bp["script"]]
    a = bp["audio"]
    L += ["", "## Sound", "",
          f"- Loudness target {((a.get('loudness') or {}).get('integrated_lufs'))} LUFS. "
          f"{a.get('bed')}; voice {a.get('voice_over_bed_db')} dB over the bed. Tempo {a.get('tempo_bpm')} BPM.",
          f"- Words heard: {a.get('words_are')}.",
          f"- Sound hits at: {', '.join(str(h['t']) for h in bp['sound_hits']) or 'none'}"]
    path.write_text("\n".join(L) + "\n")


# ================================================================== captions
class _W:
    def __init__(self, word, start, end):
        self.word, self.start, self.end = word, start, end


def align_to_script(words, script):
    """Speech recognition mishears names ('turbophen' for 'turbofan'). When the script is known, the captions
    show the script's own words, with the times heard in the voice."""
    import difflib
    sw = script.split()
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())  # noqa: E731
    a, b = [norm(w.word) for w in words], [norm(x) for x in sw]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal" or op == "replace":
            heard, said = words[i1:i2], sw[j1:j2]
            if not heard:
                continue
            t0, t1 = heard[0].start, heard[-1].end
            n = len(said)
            for k, x in enumerate(said):   # spread the script words over the time the heard words took
                out.append(_W(x, t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n) if len(heard) != n
                           else _W(x, heard[k].start, heard[k].end))
        elif op == "insert" and out:       # script words the recogniser missed: squeeze them after the last word
            last = out[-1]
            for x in sw[j1:j2]:
                out.append(_W(x, last.end, last.end + 0.05))
        # "delete": heard but not in the script (a breath or a misheard filler): dropped
    return out


def captions(bp_path, voice, model="small", words_per=None, script=None):
    bp = json.loads(Path(bp_path).read_text())
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segs, _ = m.transcribe(str(voice), word_timestamps=True)
    words = [w for s in segs for w in (s.words or [])]
    if script:
        words = align_to_script(words, Path(script).read_text() if Path(str(script)).exists() else str(script))
    cs = bp["caption_style"]
    if not str(cs.get("kind", "")).startswith("captions"):
        log("Note: the reference has no captions of the voice (its text is hook or story text). Captions are "
            "added anyway; leave bp['captions'] empty to match the reference.")
    n = words_per or int(round(cs.get("words_per_caption_median") or 3))
    lag = cs.get("shown_vs_voice_s_median") or 0.0
    out, cur = [], []
    for w in words:
        cur.append(w)
        end_sentence = re.search(r"[.!?]$", w.word.strip())
        if len(cur) >= n or end_sentence:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    caps = []
    for i, g in enumerate(out):
        t = max(0.0, g[0].start + lag)
        t_end = out[i + 1][0].start + lag if i + 1 < len(out) else g[-1].end + 0.3
        text = " ".join(w.word.strip() for w in g)
        caps.append({"t": round(t, 3), "t_end": round(t_end, 3), "text": text,
                     "words": [{"text": w.word.strip(), "t": round(w.start, 3), "t_end": round(w.end, 3)} for w in g]})
    bp["captions"] = caps
    bp["tracks"]["voice"] = str(voice)
    Path(bp_path).write_text(json.dumps(bp, indent=1, ensure_ascii=False))
    log(f"{len(caps)} captions written into the blueprint ({n} words each, like the reference).")


# ================================================================== assemble
def clip_stats(path, t, dur, is_img):
    pts = [0.0] if is_img else [t + dur * k for k in (0.2, 0.5, 0.8)]
    ims = [SK.grab(path, p, 108) for p in pts]
    ims = [i for i in ims if i is not None]
    if not ims:
        return None
    x = np.stack(ims).astype(np.float32)
    g = 0.299 * x[..., 0] + 0.587 * x[..., 1] + 0.114 * x[..., 2]
    hsv = SK.rgb_to_hsv(np.concatenate(ims, 0))
    return {"brightness": float(g.mean()), "contrast": float(g.std()), "saturation": float(hsv[..., 1].mean()),
            "warmth_r_minus_b": float(x[..., 0].mean() - x[..., 2].mean())}


def look_filter(src, tgt, strength=1.0):
    """ffmpeg filters that move the clip's look toward the reference shot's look."""
    if not src or not tgt:
        return []
    c = float(np.clip(1 + strength * (tgt["contrast"] / max(src["contrast"], 1) - 1), 0.6, 1.6))
    b = float(np.clip(strength * (tgt["brightness"] - src["brightness"] * c - 128 * (1 - c)) / 255, -0.3, 0.3))
    s = float(np.clip(1 + strength * (tgt["saturation"] / max(src["saturation"], 1) - 1), 0.4, 1.8))
    w = float(np.clip(strength * (tgt["warmth_r_minus_b"] - src["warmth_r_minus_b"]) / 255, -0.25, 0.25))
    f = [f"eq=contrast={c:.3f}:brightness={b:.3f}:saturation={s:.3f}"]
    if abs(w) > 0.01:
        f.append(f"colorbalance=rm={w / 2:.3f}:bm={-w / 2:.3f}:rh={w / 4:.3f}:bh={-w / 4:.3f}")
    return f


def render_shot(s, fmt, tmp, idx, extra_frames=0, color=True):
    W, H, fps = fmt["width"], fmt["height"], fmt["fps"]
    n = s["frames"] + extra_frames
    dur = n / fps
    src = s["source"]
    clip = src.get("clip")
    out = tmp / f"seg{idx:03d}.mp4"
    cam = s["camera"]
    if not clip:
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x202020:s={W}x{H}:r={fps}",
             "-frames:v", str(n), "-vf", f"drawtext=text='{s['id']} missing clip':fontcolor=white:fontsize=60:"
             "x=(w-tw)/2:y=(h-th)/2", "-pix_fmt", "yuv420p", str(out)])
        return out
    is_img = Path(clip).suffix.lower() in IMG_EXT
    t_in = float(src.get("in") or 0)
    look = look_filter(clip_stats(clip, t_in, dur, is_img), s["look"]) if color and src.get("match_look", True) else []
    # camera: still pictures get the reference's move (zoom, pan, tilt); video keeps its own move unless asked
    z_total = float(cam.get("zoom_total") or 1.0)
    pan, tilt = float(cam.get("pan_frac_s") or 0), float(cam.get("tilt_frac_s") or 0)
    add_move = is_img or src.get("add_camera_move")
    pre = "" if not src.get("punch_in") else f"crop=iw/{src['punch_in']}:ih/{src['punch_in']},"
    if add_move and (abs(z_total - 1) > 0.01 or abs(pan) > 0.005 or abs(tilt) > 0.005):
        # render 10% oversized, then a moving crop: zoom from 1 to z_total, drift by pan/tilt
        zs = max(1.0, z_total) * 1.1 + abs(pan) * dur + abs(tilt) * dur
        BW, BH = int(W * zs) // 2 * 2, int(H * zs) // 2 * 2
        z0, z1 = (1.0, z_total) if z_total >= 1 else (1 / z_total, 1.0)
        zexpr = f"({z0}+({z1}-{z0})*t/{dur:.4f})"
        vf = (f"{pre}scale={BW}:{BH}:force_original_aspect_ratio=increase,crop={BW}:{BH},"
              f"scale=w='trunc({BW}*{zexpr}/2)*2':h='trunc({BH}*{zexpr}/2)*2':eval=frame,"
              f"crop={W}:{H}:x='(iw-{W})/2+{pan * W:.2f}*t':y='(ih-{H})/2+{tilt * H:.2f}*t'")
    else:
        vf = (f"{pre}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}" if src.get("fit", "cover") ==
              "cover" else f"{pre}scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2")
    if src.get("mirror"):
        vf += ",hflip"
    vf += f",fps={fps}," + ",".join(look + [f"tpad=stop_mode=clone:stop={n}", "setsar=1"])
    cmd = ["ffmpeg", "-v", "error", "-y"]
    cmd += (["-loop", "1", "-framerate", str(fps), "-i", clip] if is_img else ["-ss", f"{t_in:.3f}", "-i", clip])
    if src.get("speed") and not is_img:
        vf = f"setpts=PTS/{float(src['speed'])}," + vf
    cmd += ["-vf", vf, "-frames:v", str(n), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-pix_fmt", "yuv420p", str(out)]
    run(cmd)
    if look and src.get("match_look", True):
        # second pass: measure what came out and correct what is left (saturation and contrast are not linear)
        got = clip_stats(str(out), 0, dur, False)
        tgt = s["look"]
        if got and (abs(got["saturation"] - tgt["saturation"]) > 6 or abs(got["brightness"] - tgt["brightness"]) > 5
                    or abs(got["warmth_r_minus_b"] - tgt["warmth_r_minus_b"]) > 5):
            fix = look_filter(got, tgt)
            out2 = tmp / f"seg{idx:03d}b.mp4"
            run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-vf", ",".join(fix), "-frames:v", str(n),
                 "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(out2)])
            out2.replace(out)
    return out


def ass_colour(hexc, alpha=0):
    h = (hexc or "#ffffff").lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def write_ass(bp, path, font_name):
    f = bp["format"]
    W, H = f["width"], f["height"]
    cs = bp["caption_style"]
    L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
         "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
         "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
         "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
         "MarginR, MarginV, Encoding"]
    events = []

    def style_for(st, name):
        hpx = st["text_height_frac"] * H
        size = max(18, int(round(hpx * 1.2)))  # measured on our renders: x1.05 gave 0.029 for a 0.038 target, x1.38 gave 0.045
        col = st.get("colours", {})
        fill = ass_colour(col.get("fill", "#ffffff"))
        has_box = bool(col.get("solid_box_behind"))
        outl = ass_colour(col.get("solid_box_behind") or col.get("outline_or_shadow") or "#000000")
        border_style = 3 if has_box else 1
        outline = (max(4, size // 5) if has_box else (max(1, size // 18) if col.get("outline_or_shadow") else 0))
        shadow = 0 if has_box else 1
        align = {"left": 7, "centre": 8, "right": 9}.get(st.get("align", "centre"), 8)
        bf = st.get("box_frac") or [0.1, st["centre_y_frac"] - st["text_height_frac"] / 2, 0.9, 0]
        margin_v = max(0, int(round(st["centre_y_frac"] * H - hpx / 2)))
        ml = int(bf[0] * W) if align == 7 else 40
        mr = int((1 - bf[2]) * W) if align == 9 else 40
        L.append(f"Style: {name},{font_name},{size},{fill},{fill},{outl},&H80000000,0,0,0,0,100,100,0,0,"
                 f"{border_style},{outline},{shadow},{align},{ml},{mr},{margin_v},1")

    def ts(t):
        h, m = int(t // 3600), int(t % 3600 // 60)
        return f"{h}:{m:02d}:{t % 60:05.2f}"

    one_word = (cs.get("words_per_caption_median") or 3) <= 1.5

    def case(text, c):
        if one_word and "{" not in text:
            # word-by-word captions show the bare word ("Around", not "around,"), as the references do
            text = re.sub(r"[,.;:]+$", "", text.strip())
        if c == "ALL CAPS":
            return text.upper()
        if c == "lower case":
            return text.lower()
        if c and "title" in c.lower() and one_word and "{" not in text:
            return text[:1].upper() + text[1:]
        return text

    k = 0
    for s in bp["shots"]:
        for t in s["text"]:
            k += 1
            nm = f"T{k}"
            style_for(t["style"], nm)
            body = case(t["new"], t["style"].get("case")).replace("\n", "\\N")
            events.append(f"Dialogue: 0,{ts(t['t'])},{ts(t['t_end'])},{nm},,0,0,0,,{body}")
    if bp.get("captions"):
        st = {"text_height_frac": cs.get("text_height_frac_median") or 0.035,
              "centre_y_frac": cs.get("centre_y_frac_median") or 0.6, "align": cs.get("align") or "centre",
              "colours": {"fill": cs.get("fill_colour") or "#ffffff", "outline_or_shadow": cs.get("outline_or_shadow"),
                          "solid_box_behind": cs.get("solid_box_behind")}, "case": cs.get("case")}
        style_for(st, "Cap")
        hi = bp.get("caption_highlight")   # optional: colour for the word being said
        for c in bp["captions"]:
            if hi and c.get("words"):
                for i, w in enumerate(c["words"]):
                    end = c["words"][i + 1]["t"] if i + 1 < len(c["words"]) else c["t_end"]
                    parts = [("{\\c" + ass_colour(hi) + "}" + x["text"] + "{\\r}") if j == i else x["text"]
                             for j, x in enumerate(c["words"])]
                    events.append(f"Dialogue: 1,{ts(max(c['t'], w['t']))},{ts(end)},Cap,,0,0,0,,"
                                  + case(" ".join(parts), st["case"]))
            else:
                events.append(f"Dialogue: 1,{ts(c['t'])},{ts(c['t_end'])},Cap,,0,0,0,,{case(c['text'], st['case'])}")
    L += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"] + events
    path.write_text("\n".join(L) + "\n")


def assemble(bp_path, out, font=None, fonts_dir=None, no_color=False):
    bp = json.loads(Path(bp_path).read_text())
    fmt = bp["format"]
    fps = fmt["fps"]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    font_name = font or bp.get("font", {}).get("name") or "Inter SemiBold"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shots = bp["shots"]
        segs = []
        for i, s in enumerate(shots):
            nxt = shots[i + 1] if i + 1 < len(shots) else None
            extra = 0
            if nxt and nxt.get("transition_s") and ("dissolve" in nxt["transition_in"] or "fade" in nxt["transition_in"]):
                extra = int(round(nxt["transition_s"] * fps))
            log(f"  shot {s['id']}: {s['frames']} frames{f' (+{extra} for the transition)' if extra else ''}")
            segs.append((render_shot(s, fmt, tmp, i, extra, not no_color), extra))
        # join: hard cuts by concat, gradual ones with xfade at the exact reference time
        inputs, filt = [], []
        for p, _ in segs:
            inputs += ["-i", str(p)]
        acc = "[0:v]"
        acc_frames = shots[0]["frames"] + segs[0][1]
        for i in range(1, len(segs)):
            s = shots[i]
            tr = s["transition_in"]
            lab = f"[v{i}]"
            if s.get("transition_s") and ("dissolve" in tr or "fade" in tr):
                d = s["transition_s"]
                kind = "fadeblack" if "black" in tr else "fade"
                off = (acc_frames - segs[i - 1][1]) / fps
                filt.append(f"{acc}[{i}:v]xfade=transition={kind}:duration={d:.3f}:offset={off:.4f}{lab}")
                acc_frames = acc_frames - segs[i - 1][1] + s["frames"] + segs[i][1]
            else:
                filt.append(f"{acc}[{i}:v]concat=n=2:v=1:a=0{lab}")
                acc_frames += s["frames"] + segs[i][1]
            acc = lab
        # flashes from the reference
        ref_sk = Path(bp.get("made_from") or "") / "skeleton" / "skeleton.json"   # a format profile has none
        flashes = [c for c in json.loads(ref_sk.read_text())["cuts"]
                   if "flash" in c.get("transition", "")] if ref_sk.is_file() else []
        for k, c in enumerate(flashes):
            filt.append(f"{acc}drawbox=c=white@0.9:t=fill:enable='between(t,{c['t']:.3f},{c['t'] + 2 / fps:.3f})'[fl{k}]")
            acc = f"[fl{k}]"
        ass = tmp / "text.ass"
        write_ass(bp, ass, font_name)
        shutil.copy(ass, out.with_suffix(".ass"))
        fd = f":fontsdir={fonts_dir}" if fonts_dir else ""
        filt.append(f"{acc}ass={ass}{fd}[vout]")
        # audio
        a_in, a_filt, mix = [], [], []
        k = len(segs)
        dur = fmt["duration_s"]
        tr = bp["tracks"]
        a = bp["audio"]
        if tr.get("keep_reference_audio"):
            src = json.loads((Path(bp["made_from"]) / "timeline.json").read_text())["meta"]["source"]
            ref_video = tr.get("reference_video") or src.get("input")
            a_in += ["-i", ref_video]
            a_filt.append(f"[{k}:a]atrim=0:{dur}[ar]")
            mix.append("[ar]")
            k += 1
        if tr.get("voice"):
            a_in += ["-i", tr["voice"]]
            a_filt.append(f"[{k}:a]adelay={int((tr.get('voice_start') or 0) * 1000)}:all=1[av]")
            mix.append("[av]")
            k += 1
        if tr.get("music"):
            gain = tr.get("music_gain_db")
            if gain is None:
                gap = a.get("voice_over_bed_db")
                gain = -(gap if (gap and tr.get("voice")) else 0) - 6
            a_in += ["-stream_loop", "-1", "-i", tr["music"]]
            a_filt.append(f"[{k}:a]atrim=0:{dur},volume={gain}dB[am]")
            mix.append("[am]")
            k += 1
        for j, h in enumerate(bp.get("sound_hits", [])):
            if h.get("file"):
                a_in += ["-i", h["file"]]
                a_filt.append(f"[{k}:a]adelay={int(h['t'] * 1000)}:all=1,volume={h.get('gain_db', 0)}dB[sx{j}]")
                mix.append(f"[sx{j}]")
                k += 1
        target = ((a.get("loudness") or {}).get("integrated_lufs")) or -14
        cmd = ["ffmpeg", "-v", "error", "-y"] + inputs + a_in
        fc = ";".join(filt)
        if mix:
            fc += ";" + ";".join(a_filt) + ";" + "".join(mix) + \
                f"amix=inputs={len(mix)}:normalize=0:duration=longest,atrim=0:{dur},loudnorm=I={target}:TP=-1.5[aout]"
            cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
        else:
            cmd += ["-filter_complex", fc, "-map", "[vout]"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-frames:v", str(int(round(dur * fps))), "-movflags", "+faststart", str(out)]
        log("  joining, text, sound ...")
        run(cmd)
    log(f"Done: {out}")


# ================================================================== compare
def compare(ref_results, video, out, watch_level=None):
    ref_results, out = Path(ref_results), Path(out)
    if not watch_level:      # watch the recreation exactly like the reference was watched
        try:
            watch_level = json.loads((ref_results / "timeline.json").read_text())["meta"]["level"]
        except Exception:  # noqa: BLE001
            watch_level = "word"
    out.mkdir(parents=True, exist_ok=True)
    tool = Path(__file__).parent
    if not (out / "timeline.json").exists():
        log("  watching the recreation (AI Watch Video) ...")
        subprocess.run([sys.executable, str(tool / "ai_watch_video.py"), str(video), "--outdir", str(out),
                        "--level", watch_level], check=True, capture_output=True)
    rec = SK.build(video, out, vision=False)
    ref = json.loads((ref_results / "skeleton" / "skeleton.json").read_text())
    checks = []

    def add(area, ok, ref_v, rec_v, weight, fix):
        checks.append({"area": area, "ok": bool(ok), "reference": ref_v, "recreation": rec_v, "weight": weight,
                       "category": FM.category(area), "fix": "" if ok else fix})

    fr, fc = ref["format"], rec["format"]
    add("Size and aspect", (fr["width"], fr["height"]) == (fc["width"], fc["height"]),
        f"{fr['width']}x{fr['height']}", f"{fc['width']}x{fc['height']}", 5, "Render at the reference size.")
    add("Frame rate", abs(fr["fps"] - fc["fps"]) < 0.5, fr["fps"], fc["fps"], 2, "Render at the reference fps.")
    add("Length", abs(fr["duration_s"] - fc["duration_s"]) <= 0.1, fr["duration_s"], fc["duration_s"], 6,
        "Match the reference length to the frame.")
    rs, cs = ref["shots"], rec["shots"]
    add("Number of shots", len(rs) == len(cs), len(rs), len(cs), 8,
        "A cut is missing or extra: check the shot list against the blueprint (a clip may contain its own cut).")
    rc = [s["t"] for s in rs[1:]]
    cc = [s["t"] for s in cs[1:]]
    if rc:
        err = [min((abs(t - u) for u in cc), default=9) for t in rc]
        add("Cut timing", max(err) <= 1.5 / fr["fps"], f"{len(rc)} cuts", f"worst off by {max(err):.3f} s", 12,
            "Cut on the reference's exact frames (shot lengths in the blueprint).")
    pairs = list(zip(rs, cs))
    if pairs:
        same_tr = sum(1 for a, b in pairs[1:] if a["transition_in"].split(" (")[0].split(" x")[0] ==
                      b["transition_in"].split(" (")[0].split(" x")[0])
        add("Transition types", same_tr == len(pairs) - 1, [a["transition_in"] for a, _ in pairs[1:]],
            [b["transition_in"] for _, b in pairs[1:]], 6,
            "Use the same kind of transition at each cut (jump cut = same scene; punch-in = same shot zoomed in).")
        def same_frame(a, b):
            fa, fb = a["framing"], b["framing"]
            if not fa.get("faces") or not fb.get("faces"):
                return bool(fa.get("faces")) == bool(fb.get("faces"))
            return abs(fa["face_height"] - fb["face_height"]) <= 0.35 * fa["face_height"]
        fr_ok = sum(1 for a, b in pairs if same_frame(a, b))
        add("Framing per shot", fr_ok >= 0.8 * len(pairs), [a["framing"].get("framing") for a, _ in pairs],
            [b["framing"].get("framing") for _, b in pairs], 8,
            "Frame each shot like the reference (face size and place): re-prompt or re-crop the off shots.")
        mv = lambda m: re.sub(r" \(.*?\)", "", m.split(",")[0])  # noqa: E731
        cam_ok = sum(1 for a, b in pairs if mv(a["camera"]["move"]) == mv(b["camera"]["move"]))
        add("Camera moves", cam_ok >= 0.7 * len(pairs), [a["camera"]["move"] for a, _ in pairs],
            [b["camera"]["move"] for _, b in pairs], 6,
            "Give the off shots the reference move (prompt the move, or set add_camera_move).")
        dl = [abs(a["look"]["brightness"] - b["look"]["brightness"]) for a, b in pairs]
        ds = [abs(a["look"]["saturation"] - b["look"]["saturation"]) for a, b in pairs]
        dw = [abs(a["look"]["warmth_r_minus_b"] - b["look"]["warmth_r_minus_b"]) for a, b in pairs]
        add("Colour look", max(dl) < 22 and max(ds) < 25 and max(dw) < 18,
            "per shot", f"worst: brightness {max(dl):.0f}, saturation {max(ds):.0f}, warmth {max(dw):.0f}", 8,
            "Grade the off shots toward the reference (assemble matches the look; check source clips).")
    ro = [e for e in ref["text_events"] if e.get("added_in_edit")]
    co = [e for e in rec["text_events"] if e.get("added_in_edit")]
    add("Text added in the edit", abs(len(ro) - len(co)) <= max(1, len(ro) // 5), len(ro), len(co), 8,
        "Add the missing on-screen text (or remove extra), at the reference times.")
    if ro and co:
        def near(e):
            # the same piece of text: close in time AND place
            return min(co, key=lambda x: abs(x["t"] - e["t"]) + 5 * abs(x["centre_y_frac"] - e["centre_y_frac"]))
        dy = [abs(e["centre_y_frac"] - near(e)["centre_y_frac"]) for e in ro]
        dh = [abs(e["text_height_frac"] - near(e)["text_height_frac"]) / max(e["text_height_frac"], 1e-3) for e in ro]
        dt = [abs(e["t"] - near(e)["t"]) for e in ro]
        add("Text place", max(dy) < 0.03, "y per text", f"worst off by {max(dy) * 100:.1f}% of the height", 6,
            "Move the text to the reference height.")
        add("Text size", max(dh) < 0.25, "height per text", f"worst off by {max(dh) * 100:.0f}%", 5,
            "Match the text size (font size in the blueprint style).")
        add("Text timing", max(dt) < 0.3, "start per text", f"worst off by {max(dt):.2f} s", 5,
            "Show each text at the reference time.")
        cr, cc2 = ref["caption_style"], rec["caption_style"]
        add("Text case and colour", cr.get("case") == cc2.get("case") and colour_close(cr.get("fill_colour"),
                                                                                         cc2.get("fill_colour")),
            f"{cr.get('case')} {cr.get('fill_colour')}", f"{cc2.get('case')} {cc2.get('fill_colour')}", 4,
            "Use the reference letter case and text colour.")
    ar, ac = ref["audio"], rec["audio"]
    if ar.get("loudness") and ac.get("loudness"):
        add("Loudness", abs(ar["loudness"]["integrated_lufs"] - ac["loudness"]["integrated_lufs"]) <= 1.5,
            ar["loudness"]["integrated_lufs"], ac["loudness"]["integrated_lufs"], 4,
            "Normalise to the reference loudness.")
    if ar.get("bed") and ac.get("bed"):
        add("Music bed", ar["bed"] == ac["bed"], ar["bed"], ac["bed"], 5,
            "Add (or remove) the music under the voice like the reference.")
    if ar.get("tempo_bpm") and ac.get("tempo_bpm") and ar.get("bed", "").startswith("music"):
        t1, t2 = ar["tempo_bpm"], ac["tempo_bpm"]
        ok = min(abs(t1 - t2), abs(t1 - 2 * t2), abs(2 * t1 - t2)) <= 6
        add("Music tempo", ok, t1, t2, 3, "Pick music close to the reference tempo (or the same trending sound).")
    hr, hc = ar.get("sound_hits", []), ac.get("sound_hits", [])
    if hr:
        got = sum(1 for h in hr if any(abs(h["t"] - x["t"]) < 0.12 for x in hc))
        add("Sound hits", got >= 0.6 * len(hr), len(hr), f"{got} matched", 4,
            "Add sound effects at the reference times (blueprint sound_hits).")
        kr = [h.get("kind", "hit").split(" (")[0] for h in hr]
        kc = {round(x["t"], 1): x.get("kind", "hit").split(" (")[0] for x in hc}
        same = sum(1 for h, k in zip(hr, kr) if any(abs(h["t"] - x["t"]) < 0.12 and
                                                     x.get("kind", "hit").split(" (")[0] == k for x in hc))
        add("Sound hit kinds", same >= 0.6 * len(hr), dict(Counter(kr)), dict(Counter(kc.values())), 3,
            "Use the same kind of sound at each hit (boom, whoosh, pop, click, ding, riser), at the same time.")
    if pairs:
        mvs = lambda s: (s.get("subject_motion") or {}).get("moves", "").split(",")[0]  # noqa: E731
        sm = sum(1 for a, b in pairs if mvs(a) == mvs(b))
        add("Subject movement", sm >= 0.7 * len(pairs), [mvs(a) for a, _ in pairs], [mvs(b) for _, b in pairs], 5,
            "Make the subject move like the reference in the off shots (direction, coming closer, bounce).")
    pr, pc = ref["pacing"], rec["pacing"]
    if pr.get("words_per_minute") and not str(ar.get("words_are") or "").startswith("probably sung"):
        add("Speaking speed", abs(pr["words_per_minute"] - (pc.get("words_per_minute") or 0)) <= 0.15 * pr["words_per_minute"]
            + 5, pr["words_per_minute"], pc.get("words_per_minute"), 5,
            "Re-record or speed the voice to the reference words a minute.")
    total = sum(c["weight"] for c in checks)
    score = round(100 * sum(c["weight"] for c in checks if c["ok"]) / total) if total else 0
    res = {"score": score, "checks": checks}
    (out / "match.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    L = [f"# Match check: {score}/100", "", "Reference vs recreation, measured by the same skeleton engine.", "",
         "| | area | reference | recreation |", "|---|---|---|---|"]
    L += [f"| {'✓' if c['ok'] else '✗'} | {c['area']} | {short(c['reference'])} | {short(c['recreation'])} |"
          for c in checks]
    fixes = sorted([c for c in checks if not c["ok"]], key=lambda c: -c["weight"])
    L += ["", "## What is different, by kind", ""]
    for cat_ in ("framing", "timing", "colours", "captions", "sound", "other"):
        cs = [c for c in checks if c["category"] == cat_]
        if cs:
            off = [c["area"] for c in cs if not c["ok"]]
            L.append(f"- **{cat_}**: {len(cs) - len(off)}/{len(cs)} match" + (f"; off: {', '.join(off)}" if off else ""))
    L += ["", "## Fix list (biggest difference first)", ""] + (
        [f"{i}. **{c['area']}** ({c['category']}): {c['fix']}" for i, c in enumerate(fixes, 1)] or
        ["Nothing to fix: every measured area matches."])
    L += ["", "Pixels can't judge everything: also watch the recreation fully and compare it with the reference's "
          "vision.json (characters, actions, product, setting, emotion)."]
    (out / "MATCH.md").write_text("\n".join(L) + "\n")
    log(f"Match score {score}/100 -> {out / 'MATCH.md'}")
    return res


def colour_close(a, b, tol=60):
    if not a or not b:
        return a == b
    x = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return math.dist(x, y) <= tol


def short(v):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) < 140 else s[:137] + "..."


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("results")
    p.add_argument("--changes")
    p.add_argument("--out", required=True)
    c = sub.add_parser("captions")
    c.add_argument("blueprint")
    c.add_argument("--voice", required=True)
    c.add_argument("--words-per", type=int)
    c.add_argument("--script", help="the script as text (or a .txt file): captions show its exact words")
    a = sub.add_parser("assemble")
    a.add_argument("blueprint")
    a.add_argument("--out", required=True)
    a.add_argument("--font", help="font name (installed), e.g. 'Inter SemiBold', 'Montserrat ExtraBold'")
    a.add_argument("--fonts-dir", help="folder with the font file if it is not installed")
    a.add_argument("--no-color-match", action="store_true")
    m = sub.add_parser("compare")
    m.add_argument("results", help="the reference's watch results folder (with skeleton/)")
    m.add_argument("video", help="the recreation")
    m.add_argument("--out", required=True)
    x = ap.parse_args()
    if x.cmd == "plan":
        plan(x.results, x.changes, x.out)
    elif x.cmd == "captions":
        captions(x.blueprint, x.voice, words_per=x.words_per, script=x.script)
    elif x.cmd == "assemble":
        assemble(x.blueprint, x.out, x.font, x.fonts_dir, x.no_color_match)
    else:
        compare(x.results, x.video, x.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
