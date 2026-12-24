#!/usr/bin/env python3
"""Render: turn a blueprint into a finished video, with a storyboard check first and a persistent fix loop.

A blueprint comes from recreate.py plan (one reference video) or format.py plan (a learned format, any topic).
Each shot's picture comes from one of:
  source.clip    a video or picture file (AI clip, stock, screen recording, photo)
  source.scene   a code-drawn scene page (HTML + canvas, three.js for 3D) that draws any moment on request:
                 window.renderFrame(t). Free: no AI credits. One page can serve the whole video (blueprint
                 "scene") so a one-take 3D camera flies through one world, each shot reading its own time.
  nothing        a grey placeholder with the shot id (so the timing can still be checked)

  stills  <blueprint> --out storyboard.jpg [--ref]   3 stills a shot (start, middle, end) on one sheet, with the
          beat, the line and the text of each shot, and the reference's frame at the same moment beside ours
          when there is one. Look at it BEFORE the full render: wrong framing, colours or story show here cheap.
  full    <blueprint> --out video.mp4                 films every scene at the video's frame rate, then
          recreate.py assemble (exact cuts, transitions, text, voice, music, sound hits, loudness)
  loop    <blueprint> --out <folder> --reference <results> | --format <profile> [--rounds 5] [--target 90]
          the persistent mode: render -> watch it with AI Watch Video -> compare -> fix -> render again, round
          after round, until it passes (match 90+, or format fit 85+) or the rounds run out. Measured things are
          fixed by the loop itself (cut times, length, sound hit times, caption place and size); what needs eyes
          or new scene code goes on a ranked fix list for Claude, biggest difference first, and the loop
          waits for those fixes before the next round (--resume).

Needs ffmpeg, Node with Playwright (npm install playwright; npx playwright install chromium) for scene pages.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

TOOL = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOL))
import recreate as RC  # noqa: E402
import skeleton as SK  # noqa: E402


def log(m):
    print(m, flush=True)


def font(size):
    for f in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def scene_of(bp, s, base):
    """(scene page, time inside the scene at the shot's first frame, params) or None."""
    src = s.get("source") or {}
    if src.get("clip"):
        return None
    page = src.get("scene") or bp.get("scene")
    if not page:
        return None
    p = Path(page)
    if not p.is_absolute():
        p = base / p
    own = bool(src.get("scene"))
    t0 = float(src.get("scene_from", 0.0 if own else s["t"]))
    params = {**(bp.get("scene_params") or {}), **(src.get("params") or {}), "shot": s["id"],
              "beat": (s.get("new") or {}).get("beat") or s.get("beat"), "shot_t": s["t"], "shot_dur": s["dur"]}
    return p, t0, params


def film(bp, base, requests, workdir):
    """requests: [(shot, [t inside shot ...], out_dir)] -> writes out_dir/00000.jpg ... for each."""
    pages = {}
    for s, times, od in requests:
        sc = scene_of(bp, s, base)
        if not sc:
            continue
        page, t0, params = sc
        od.mkdir(parents=True, exist_ok=True)
        key = (str(page), json.dumps(params, sort_keys=True))
        pages.setdefault(key, {"scene": str(page), "params": params, "items": []})["items"] += [
            {"t": round(t0 + t, 5), "out": str(od / f"{k:05d}.jpg")} for k, t in enumerate(times)]
    if not pages:
        return
    fmt = bp["format"]
    job = Path(workdir) / "film-job.json"
    job.write_text(json.dumps({"width": fmt["width"], "height": fmt["height"], "fps": fmt["fps"],
                               "pages": list(pages.values())}))
    subprocess.run(["node", str(TOOL / "film.cjs"), str(job)], check=True)


# ---------------------------------------------------------------- stills / storyboard
def stills(bp_path, out, ref=True, cols=3):
    bp_path, out = Path(bp_path), Path(out)
    bp = json.loads(bp_path.read_text())
    base = bp_path.parent
    fmt = bp["format"]
    W, H = fmt["width"], fmt["height"]
    tw = 240
    th = int(tw * H / W)
    ref_video = None
    if ref and bp.get("made_from") and (Path(bp["made_from"]) / "timeline.json").exists():
        src = json.loads((Path(bp["made_from"]) / "timeline.json").read_text()).get("meta", {}).get("source", {})
        rv = src.get("input")
        ref_video = rv if rv and Path(rv).exists() else None
    picks = (0.1, 0.5, 0.9)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        reqs = [(s, [s["dur"] * p for p in picks], td / s["id"]) for s in bp["shots"]]
        film(bp, base, reqs, td)
        rows = []
        for s, times, od in reqs:
            ours = []
            for k, t in enumerate(times):
                f = od / f"{k:05d}.jpg"
                if f.exists():
                    im = Image.open(f).convert("RGB")
                elif (s.get("source") or {}).get("clip"):
                    clip = s["source"]["clip"]
                    is_img = Path(clip).suffix.lower() in RC.IMG_EXT
                    a = SK.grab(clip, 0 if is_img else float(s["source"].get("in") or 0) + t, tw)
                    im = Image.fromarray(a) if a is not None else None
                else:
                    im = None
                ours.append(im)
            theirs = [Image.fromarray(a) if (a := SK.grab(ref_video, s["t"] + t, tw)) is not None else None
                      for t in times] if ref_video else []
            rows.append((s, ours, theirs))
    pad, label_h = 10, 130
    per_row = len(picks) * (2 if ref_video else 1)
    cell_w = tw + pad
    sheet_w = cols * (per_row * cell_w + pad * 3)
    blocks = []
    for s, ours, theirs in rows:
        bw = per_row * cell_w + pad
        b = Image.new("RGB", (bw, th + label_h + pad * 2), (18, 18, 22))
        d = ImageDraw.Draw(b)
        x = pad
        for k in range(len(picks)):
            for im, tag in ((theirs[k] if theirs else None, "REF") if ref_video else (None, None), (ours[k], "OURS")):
                if tag is None:
                    continue
                if im is not None:
                    b.paste(im.resize((tw, th)), (x, pad))
                else:
                    d.rectangle([x, pad, x + tw, pad + th], fill=(60, 60, 60))
                    d.text((x + 10, pad + th // 2), "no picture yet", fill=(230, 230, 230), font=font(16))
                d.rectangle([x, pad, x + 46, pad + 20], fill=(0, 0, 0))
                d.text((x + 4, pad + 2), tag, fill=(255, 210, 0) if tag == "REF" else (0, 230, 160), font=font(14))
                x += cell_w
        beat = (s.get("new") or {}).get("beat") or s.get("beat") or ""
        said = s.get("spoken_new") or ""
        txt = " / ".join(t.get("new") or "" for t in s.get("text") or [])
        y = th + pad + 6
        d.text((pad, y), f"{s['id']}  {s['t']:.2f}-{s['t_end']:.2f}s  {beat}", fill=(255, 255, 255), font=font(18))
        for line in SK.wrap(f"Says: {said or '-'}", 88).split("\n")[:2] + SK.wrap(f"Text: {txt or '-'}", 88).split("\n")[:2]:
            y += 24
            d.text((pad, y), line, fill=(200, 200, 200), font=font(15))
        blocks.append(b)
    if not blocks:
        log("No shots in the blueprint.")
        return 1
    bh = blocks[0].height
    nrows = (len(blocks) + cols - 1) // cols
    sheet = Image.new("RGB", (sheet_w, nrows * (bh + pad) + 60), (8, 8, 10))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 15), f"Storyboard: {bp.get('topic') or bp.get('mode')}  ({len(blocks)} shots, "
                      f"{fmt['duration_s']:.1f} s){'  REF = reference frame at the same moment' if ref_video else ''}",
           fill=(255, 255, 255), font=font(24))
    for i, b in enumerate(blocks):
        sheet.paste(b, ((i % cols) * (b.width + pad * 2) + pad, 60 + (i // cols) * (bh + pad)))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    # each still against the reference: the look numbers, so colour problems show before the render
    notes = []
    for s, ours, theirs in rows:
        for k, (a, b) in enumerate(zip(ours, theirs)):
            if a is None or b is None:
                continue
            x, y = np.asarray(a.resize((108, 192)), np.float32), np.asarray(b.resize((108, 192)), np.float32)
            gx, gy = x.mean(), y.mean()
            wx, wy = x[..., 0].mean() - x[..., 2].mean(), y[..., 0].mean() - y[..., 2].mean()
            if abs(gx - gy) > 22 or abs(wx - wy) > 18:
                notes.append(f"{s['id']} at {int(picks[k] * 100)}%: brightness {gx:.0f} vs reference {gy:.0f}, "
                             f"warmth {wx:.0f} vs {wy:.0f}")
    (out.with_suffix(".md")).write_text("# Storyboard check\n\n" + f"![storyboard]({out.name})\n\n" + (
        "Stills far from the reference look:\n\n" + "\n".join(f"- {n}" for n in notes) if notes else
        "No still is far from the reference look (or there is no reference video).") +
        "\n\nNow look at every still: framing, subject, colours, text, story order. Fix scenes before the full "
        "render.\n")
    log(f"Storyboard: {out} ({len(blocks)} shots){'; ' + str(len(notes)) + ' look warnings' if notes else ''}")
    return 0


# ---------------------------------------------------------------- full render
def flash_frames(frames, fps):
    """Single-frame glitches: a frame that differs from both neighbours while the neighbours match each other.
    Headless Chromium's software GL can drop half of a big plane or draw the floor over objects for exactly one
    frame (same t every run). The fix is in the scene: split big planes into many segments, camera near >= 0.1."""
    small = [np.asarray(Image.open(f).convert("L").resize((90, 160)), dtype=np.int16) for f in frames]
    if len(small) < 3:
        return []
    d = np.array([np.abs(small[i + 1] - small[i]).mean() for i in range(len(small) - 1)])
    floor = max(4.0, 4 * float(np.median(d)))
    out = []
    for i in range(1, len(small) - 1):
        a, b = d[i - 1], d[i]
        if a > floor and b > floor and np.abs(small[i + 1] - small[i - 1]).mean() < 0.35 * min(a, b):
            out.append({"frame": i, "t": round(i / fps, 3), "jump": round(float(min(a, b)), 1)})
    return out


def full(bp_path, out, font_name=None, fonts_dir=None, reuse=False):
    bp_path, out = Path(bp_path), Path(out)
    bp = json.loads(bp_path.read_text())
    base = bp_path.parent
    fps = bp["format"]["fps"]
    clips = base / "scene-clips"      # kept next to the blueprint, so later renders can reuse them
    clips.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        reqs = []
        for i, s in enumerate(bp["shots"]):
            if not scene_of(bp, s, base):
                continue
            nxt = bp["shots"][i + 1] if i + 1 < len(bp["shots"]) else None
            extra = int(round(nxt["transition_s"] * fps)) if nxt and nxt.get("transition_s") and (
                "dissolve" in nxt["transition_in"] or "fade" in nxt["transition_in"]) else 0
            if reuse and (clips / f"{s['id']}.mp4").exists():
                continue          # --reuse-scenes: keep the clip filmed last time (only text, sound or timing changed)
            reqs.append((s, [k / fps for k in range(s["frames"] + extra)], td / s["id"]))
        if reqs:
            log(f"Filming {len(reqs)} scene shots ({sum(len(r[1]) for r in reqs)} frames) ...")
            film(bp, base, reqs, td)
        flashes = {}
        for s, _, od in reqs:
            got = flash_frames(sorted(od.glob("*.jpg")), fps)
            if got:
                flashes[s["id"]] = [{**g, "video_t": round(s["t"] + g["t"], 3)} for g in got]
                log(f"  WARNING {s['id']}: one-frame glitch at " + ", ".join(f"{g['video_t']}s" for g in flashes[s["id"]])
                    + " (split big planes into segments, camera near >= 0.1, then film this shot again)")
        gl = clips / "glitches.json"
        if reqs:
            old = json.loads(gl.read_text()) if gl.exists() else {}
            old.update({s["id"]: flashes.get(s["id"], []) for s, _, _ in reqs})
            gl.write_text(json.dumps(old, indent=1))
        bp2 = copy.deepcopy(bp)
        for s, _, od in reqs:
            RC.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(od / "%05d.jpg"),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
                    str(clips / f"{s['id']}.mp4")])
        for s in bp["shots"]:
            clip = clips / f"{s['id']}.mp4"
            if not scene_of(bp, s, base) or not clip.exists():
                continue
            for s2 in bp2["shots"]:
                if s2["id"] == s["id"]:
                    s2["source"] = {**(s2.get("source") or {}), "clip": str(clip), "in": 0.0,
                                    "match_look": bool((s2.get("source") or {}).get("match_look", False))}
        # relative paths in tracks and sound hits are relative to the blueprint
        for k in ("voice", "music"):
            v = bp2["tracks"].get(k)
            if v and not Path(v).is_absolute():
                bp2["tracks"][k] = str(base / v)
        for h in bp2.get("sound_hits", []):
            if h.get("file") and not Path(h["file"]).is_absolute():
                h["file"] = str(base / h["file"])
        tmp_bp = td / "blueprint.rendered.json"
        tmp_bp.write_text(json.dumps(bp2, ensure_ascii=False))
        RC.assemble(tmp_bp, out, font_name, fonts_dir)
    log(f"Rendered: {out} (scene clips kept in {clips})")
    return 0


# ---------------------------------------------------------------- persistent loop
def autofix(bp, ref_sk):
    """The fixes the loop can make by itself, from the measured reference. Returns what it changed."""
    done = []
    fps = bp["format"]["fps"]
    if ref_sk:
        rs = ref_sk["shots"]
        if len(rs) == len(bp["shots"]):
            moved = 0
            for a, b in zip(bp["shots"], rs):
                if a["frames"] != b["frames"]:
                    a.update(t=b["t"], t_end=b["t_end"], dur=b["dur"], frames=b["frames"])
                    moved += 1
            if moved:
                done.append(f"cut times: {moved} shots set to the reference's exact frames")
        L = ref_sk["format"]["duration_s"]
        if abs(bp["format"]["duration_s"] - L) > 1 / fps:
            bp["format"]["duration_s"] = L
            done.append(f"length set to {L} s")
        if ref_sk["format"]["fps"] and abs(bp["format"]["fps"] - ref_sk["format"]["fps"]) > 0.5:
            bp["format"]["fps"] = ref_sk["format"]["fps"]
            done.append(f"frame rate set to {ref_sk['format']['fps']}")
        rh = ref_sk["audio"].get("sound_hits", [])
        if rh and bp.get("sound_hits"):
            files = [h for h in bp["sound_hits"] if h.get("file")]
            if files:
                for h in bp["sound_hits"]:
                    near = min(rh, key=lambda x: abs(x["t"] - h["t"]))
                    if 0.02 < abs(near["t"] - h["t"]) < 0.5:
                        h["t"] = near["t"]
                done.append("sound hits moved onto the reference's hit times")
        rc = ref_sk.get("caption_style") or {}
        cs = bp.setdefault("caption_style", {})
        for k in ("centre_y_frac_median", "text_height_frac_median"):
            if rc.get(k) and cs.get(k) != rc[k]:
                cs[k] = rc[k]
                done.append(f"caption {k.split('_frac')[0].replace('_', ' ')} set from the reference")
    return done


def loop(bp_path, out, reference=None, profile=None, rounds=5, target=None, resume=False):
    bp_path, out = Path(bp_path), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    state_p = out / "loop.json"
    state = json.loads(state_p.read_text()) if (resume and state_p.exists()) else {"rounds": []}
    target = target or (90 if reference else 85)
    ref_sk = json.loads((Path(reference) / "skeleton" / "skeleton.json").read_text()) if reference else None
    if state["rounds"] and state["rounds"][-1].get("waiting_for_claude"):
        log("Resuming after Claude's fixes.")
        state["rounds"][-1]["waiting_for_claude"] = False
    while len(state["rounds"]) < rounds:
        n = len(state["rounds"]) + 1
        bp = json.loads(bp_path.read_text())
        changed = autofix(bp, ref_sk)
        if changed:
            bp_path.write_text(json.dumps(bp, indent=1, ensure_ascii=False))
        rd = out / f"round-{n}"
        rd.mkdir(exist_ok=True)
        log(f"\n=== Round {n}: {', '.join(changed) or 'no automatic fixes needed'}")
        stills(bp_path, rd / "storyboard.jpg")
        video = rd / "video.mp4"
        full(bp_path, video)
        if reference:
            res = RC.compare(reference, video, rd / "match")
            score, fixes = res["score"], [c for c in res["checks"] if not c["ok"]]
        else:
            sub = subprocess.run([sys.executable, str(TOOL / "ai_watch_video.py"), str(video), "--outdir",
                                  str(rd / "watch"), "--level", "word"], capture_output=True, text=True)
            if sub.returncode:
                log(sub.stderr[-2000:])
                return 1
            SK.build(video, rd / "watch")
            import format as FM  # noqa: E402
            res = FM.fit(profile, rd / "watch")
            score = res.get("score", 0) if isinstance(res, dict) else 0
            fixes = [c for c in (res.get("checks", []) if isinstance(res, dict) else []) if not c.get("ok")]
        gl = bp_path.parent / "scene-clips" / "glitches.json"
        for sid, gs in (json.loads(gl.read_text()) if gl.exists() else {}).items():
            for g in gs:
                fixes.append({"area": f"One-frame glitch in {sid} at {g['video_t']} s", "category": "framing",
                              "weight": 99, "ok": False, "reference": "none", "ours": f"jump {g['jump']}",
                              "fix": "Split big planes into many segments and set camera near >= 0.1, then film the shot again."})
        fixes.sort(key=lambda c: -c.get("weight", 1))
        entry = {"round": n, "score": score, "auto_fixed": changed, "video": str(video),
                 "fix_list": [{"area": c["area"], "category": c.get("category", ""), "fix": c.get("fix", ""),
                               "reference": c.get("reference"), "ours": c.get("recreation", c.get("ours"))}
                              for c in fixes]}
        state["rounds"].append(entry)
        state_p.write_text(json.dumps(state, indent=1, ensure_ascii=False, default=str))
        L = [f"# Round {n}: {score}/100 (target {target})", "", f"Video: {video.name}. Storyboard: storyboard.jpg.",
             "", "Fixed by the loop itself: " + ("; ".join(changed) or "nothing"), "",
             "## What is still different, biggest first", ""]
        L += [f"{i}. **{c['area']}** ({c['category']}): {c['fix']} (reference {RC.short(c['reference'])}, ours "
              f"{RC.short(c['ours'])})" for i, c in enumerate(entry["fix_list"], 1)] or ["Nothing measured is off."]
        L += ["", "Also watch the whole video with AI Watch Video and compare it with the reference's vision.json: "
              "characters, how they move, actions, setting and emotion are judged by eye."]
        (rd / "ROUND.md").write_text("\n".join(L) + "\n")
        log(f"Round {n}: {score}/100 -> {rd / 'ROUND.md'}")
        if score >= target:
            log(f"PASSED at round {n} ({score} >= {target}). Watch it fully once more, then deliver.")
            return 0
        if not changed and entry["fix_list"]:
            # the loop cannot fix the rest alone: Claude fixes the top items (scene code, prompts, script), then
            # runs the loop again with --resume
            entry["waiting_for_claude"] = True
            state_p.write_text(json.dumps(state, indent=1, ensure_ascii=False, default=str))
            log("WAITING FOR FIXES: the top differences need new scene code, prompts or picture choices. Fix the "
                f"first items in {rd / 'ROUND.md'}, then run: render.py loop {bp_path} --out {out} --resume")
            return 3
    log(f"STOPPED after {rounds} rounds without passing (best "
        f"{max(r['score'] for r in state['rounds'])}). Tell the user what is still different.")
    return 2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stills")
    s.add_argument("blueprint")
    s.add_argument("--out", required=True)
    s.add_argument("--no-ref", action="store_true")
    f = sub.add_parser("full")
    f.add_argument("blueprint")
    f.add_argument("--out", required=True)
    f.add_argument("--font")
    f.add_argument("--fonts-dir")
    f.add_argument("--reuse-scenes", action="store_true", help="keep scene clips already filmed")
    lp = sub.add_parser("loop")
    lp.add_argument("blueprint")
    lp.add_argument("--out", required=True)
    g = lp.add_mutually_exclusive_group(required=True)
    g.add_argument("--reference", help="watch results of the reference video (recreation)")
    g.add_argument("--format", help="a learned format profile folder (new topic in a format)")
    lp.add_argument("--rounds", type=int, default=5)
    lp.add_argument("--target", type=int)
    lp.add_argument("--resume", action="store_true")
    x = ap.parse_args()
    if x.cmd == "stills":
        return stills(x.blueprint, x.out, not x.no_ref)
    if x.cmd == "full":
        return full(x.blueprint, x.out, x.font, x.fonts_dir, x.reuse_scenes)
    return loop(x.blueprint, x.out, x.reference, x.format, x.rounds, x.target, x.resume)


if __name__ == "__main__":
    sys.exit(main())
