#!/usr/bin/env python3
"""Format: learn a whole video format from many torn-down videos, then use it.

One video shows one way to make a format. Five to ten top videos of the same
format show what every winner shares (the rules), what each one varies (the
freedom), and what made them go viral. This merges their skeletons and
Claude's per-shot notes into one format profile.

  learn   <teardown folder> --name "<format>"    -> format.json, FORMAT.md
  check   <profile folder>                        refuses until Claude's synthesis is written
  plan    <profile folder> --topic "..." --length 75 --out blueprint.json
          a blueprint for ANY new topic in this format (beats, shots, cuts, camera,
          text style, look, sound), ready for recreate.py assemble
  fit     <profile folder> <results of one video> score how well one video sits
          inside the format (use it on our own samples before delivery)
  bend    <profile folder> --to "<target niche>" --out <folder>
          a niche bend sheet: what stays from the format, what is translated to
          the target niche, and the checks that prove the bend can work

Every video in the teardown needs its vision.json filled (skeleton.py check)
with a beat name on every shot, so beats line up across videos.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skeleton import vision_units  # noqa: E402  (shots, or the camera segments of a long one-take shot)

BEATS = ["hook", "context", "problem", "twist", "build", "reveal", "proof", "product", "payoff", "story",
         "explain", "list-item", "cta", "loop"]

SYNTHESIS = {
    "what_the_format_is": "one paragraph: what a video in this format is, for whom, and why people watch to the end",
    "why_they_went_viral": "the shared reasons the top videos went viral (hook, curiosity gap, payoff, rewatch, shares), with the videos that show each",
    "hook_formula": "the hook pattern in the first 1-3 s (picture + words + text), with 3 examples from the teardown",
    "script_formula": "the beat-by-beat script pattern with roughly how long each beat runs and what each line does",
    "visual_formula": "footage type, framing, camera, colours, light, motion graphics: what every video does",
    "editing_formula": "cut rhythm, transitions, zooms, text and captions, sound hits, music: what every video does",
    "must_haves": "the things no video in the format skips",
    "freedoms": "what changes from video to video without breaking the format",
    "never_do": "what none of the winners do, or what the weaker videos did",
    "make_any_topic": "how to turn any new topic into this format, step by step",
    "tools": "tools to make it, each marked confirmed or likely, owned or not, connected or not",
}


def log(m):
    print(m, flush=True)


def load_video(d: Path):
    sk = json.loads((d / "skeleton" / "skeleton.json").read_text())
    vp = d / "skeleton" / "vision.json"
    vis = json.loads(vp.read_text()) if vp.exists() else {}
    st = json.loads((d / "stats.json").read_text()) if (d / "stats.json").exists() else {}
    return sk, vis, st


def complete(vis, sk):
    if not vis:
        return False
    if any(not str(v).strip() for v in vis.get("whole_video", {}).values()):
        return False
    for s in vision_units(sk["shots"]):
        v = vis.get("shots", {}).get(s["id"], {})
        if not v or any(not str(x).strip() for x in v.values()):
            return False
    return True


def colour_name(h):
    """'#f8f7f7' -> 'white': the exact hex varies with compression, the colour family is the rule."""
    if not h or not str(h).startswith("#") or len(h) != 7:
        return h
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    mx, mn = max(r, g, b), min(r, g, b)
    if mx - mn < 40:
        return "white" if mx > 200 else "black" if mx < 60 else "grey"
    if r >= g and r >= b:
        return "yellow" if g > 0.75 * r and b < 0.6 * r else "orange" if g > 0.45 * r and b < 0.4 * r else \
            "pink" if b > 0.6 * r else "red"
    if g >= r and g >= b:
        return "green" if b < 0.8 * g else "cyan"
    return "purple" if r > 0.6 * b else "blue"


def beat_of(v):
    b = str(v.get("beat") or "").strip().lower()
    if b:
        return re.split(r"[\s/]", b)[0].strip(",.;:")
    w = str(v.get("why_it_works") or "").lower()
    for k in BEATS:
        if k.replace("-", " ") in w or k in w:
            return k
    return "other"


def summarise(sk, vis, st):
    dur = sk["format"]["duration_s"] or 1
    shots = sk["shots"]
    cap = sk["caption_style"]
    au = sk["audio"]
    edit_text = [e for e in sk["text_events"] if e.get("added_in_edit")]
    bins = [0] * 10
    for s in shots[1:]:
        bins[min(9, int(s["t"] / dur * 10))] += 1
    beats = []
    for s in vision_units(shots):
        b = beat_of(vis.get("shots", {}).get(s["id"], {}))
        if beats and beats[-1]["beat"] == b:
            beats[-1]["end"] = s["t_end"] / dur
            beats[-1]["shots"] += 1
        else:
            beats.append({"beat": b, "start": s["t"] / dur, "end": s["t_end"] / dur, "shots": 1})
    move = lambda m: re.sub(r" \(.*?\)", "", m.split(",")[0])  # noqa: E731
    first = lambda x: re.split(r"[;:(]", str(x or ""))[0].strip().lower() or "none"  # noqa: E731
    units = vision_units(shots)
    vs = [vis.get("shots", {}).get(u["id"], {}) for u in units]
    # edit beats as the skeleton counts them: cuts plus new headlines or labels (not each caption word)
    beat_t = []
    for t in sorted([s["t"] for s in shots[1:]] + [e["t"] for e in edit_text if e["kind"].startswith("on-screen")
                                                   and "animating" not in e["kind"] and e["t"] > 0.2]):
        if not beat_t or t - beat_t[-1] > 0.3:
            beat_t.append(t)
    return {
        "fps": sk["format"].get("fps"),
        "build": Counter(first(v.get("build")) for v in vs if v.get("build")),
        "motion": Counter(first(v.get("motion")) for v in vs if v.get("motion")),
        "subject_motion": Counter(re.split(r"[,(]", (s.get("subject_motion") or {}).get("moves", "not measured"))[0].strip()
                                  for s in shots),
        "sound_hit_kinds": Counter(h.get("kind", "hit").split(" (")[0] for h in au.get("sound_hits", [])),
        # every timed event as a share of the length, for the timeline that repeats across videos
        "events": {"sound_hit": [h["t"] / dur for h in au.get("sound_hits", [])],
                   "edit_beat": [t / dur for t in beat_t],
                   "headline": [e["t"] / dur for e in edit_text if e["kind"].startswith("on-screen")
                                and "animating" not in e["kind"]]},
        "duration_s": dur, "shots": len(shots), "avg_shot_s": sk["pacing"]["avg_shot_s"],
        "cuts_first_3s": sk["pacing"]["cuts_in_first_3s"], "cuts_per_tenth": bins,
        "cuts_per_min": round((len(shots) - 1) / dur * 60, 1),
        "transitions": Counter(re.sub(r" x[\d.]+| \(.*?\)", "", s["transition_in"]) for s in shots[1:]),
        "camera": Counter(move(s["camera"]["move"]) for s in vision_units(shots)),
        "avg_beat_s": sk["pacing"].get("avg_beat_s") or sk["pacing"]["avg_shot_s"],
        "continuous_camera": bool(sk["pacing"].get("continuous_camera")),
        "motion_energy": sk["pacing"].get("motion_energy_median"),
        "framing": Counter(s["framing"].get("framing", "unknown") for s in shots),
        "brightness": np.mean([s["look"]["brightness"] for s in shots]),
        "contrast": np.mean([s["look"]["contrast"] for s in shots]),
        "saturation": np.mean([s["look"]["saturation"] for s in shots]),
        "warmth": np.mean([s["look"]["warmth_r_minus_b"] for s in shots]),
        "edit_text_pieces": len(edit_text), "text_on_screen_share": sk["pacing"]["text_on_screen_share"],
        "caption_kind": str(cap.get("kind") or cap.get("captions") or "none").split(" (")[0],
        "words_per_caption": cap.get("words_per_caption_median"),
        "caption_y": cap.get("centre_y_frac_median"), "caption_height": cap.get("text_height_frac_median"),
        "caption_case": cap.get("case"), "caption_fill": colour_name(cap.get("fill_colour")),
        "caption_fill_hex": cap.get("fill_colour"),
        "caption_outline": bool(cap.get("outline_or_shadow")), "caption_box": bool(cap.get("solid_box_behind")),
        "bed": au.get("bed"), "voice_over_bed_db": au.get("voice_over_bed_db"), "words_are": au.get("words_are"),
        "tempo_bpm": au.get("tempo_bpm"), "lufs": (au.get("loudness") or {}).get("integrated_lufs"),
        "sound_hits_per_min": round(len(au.get("sound_hits", [])) / dur * 60, 1),
        "cuts_on_beat": au.get("cuts_on_beat_share"),
        "words_per_minute": sk["pacing"]["words_per_minute"], "speech_share": sk["pacing"]["speech_share"],
        "hook": sk["script"]["hook_first_3s"], "beats": beats,
        "views": st.get("view_count"), "followers": st.get("channel_follower_count"),
        "creator": st.get("uploader") or st.get("channel"), "url": st.get("webpage_url") or st.get("source"),
        "why_viral": vis.get("whole_video", {}).get("why_it_went_viral", ""),
        "hook_type": vis.get("whole_video", {}).get("hook_type", ""),
        "style": vis.get("whole_video", {}).get("style", ""),
    }


def num(rows, k):
    xs = [float(r[k]) for r in rows if r.get(k) is not None]
    if not xs:
        return None
    a = np.array(xs)
    med = float(np.median(a))
    cv = float(a.std() / abs(a.mean())) if a.mean() else 0.0
    return {"median": round(med, 3), "low": round(float(np.percentile(a, 10)), 3),
            "high": round(float(np.percentile(a, 90)), 3), "spread": round(cv, 2),
            "rule": "steady (a format rule)" if cv < 0.25 else "varies (freedom)" if cv > 0.5 else "fairly steady",
            "n": len(xs)}


def cat(rows, k):
    vals = [r[k] for r in rows if r.get(k) not in (None, "")]
    if not vals:
        return None
    c = Counter(vals)
    n = len(rows)
    return [{"value": v, "share": round(m / n, 2), "how_often": how(m / n)} for v, m in c.most_common()]


def mix(rows, k):
    """Share of shots of each kind, averaged over the videos."""
    tot = Counter()
    for r in rows:
        s = sum(r[k].values()) or 1
        for v, m in r[k].items():
            tot[v] += m / s / len(rows)
    in_videos = {v: sum(1 for r in rows if r[k].get(v)) / len(rows) for v in tot}
    return [{"value": v, "share_of_shots": round(x, 2), "in_videos": round(in_videos[v], 2),
             "how_often": how(in_videos[v])} for v, x in tot.most_common()]


def how(x):
    return "always" if x >= 0.8 else "usually" if x >= 0.6 else "sometimes" if x >= 0.3 else "rare"


def beat_map(rows):
    seen = Counter()
    starts, totals, runs, run_len, shots = {}, {}, {}, {}, {}
    for r in rows:
        per = {}
        for b in r["beats"]:
            k = b["beat"]
            if k not in per:
                starts.setdefault(k, []).append(b["start"])
            run_len.setdefault(k, []).append(b["end"] - b["start"])
            shots.setdefault(k, []).append(b["shots"])
            t, n = per.get(k, (0.0, 0))
            per[k] = (t + b["end"] - b["start"], n + 1)
        for k, (t, n) in per.items():
            seen[k] += 1
            totals.setdefault(k, []).append(t)
            runs.setdefault(k, []).append(n)
    out = []
    for b in seen:
        med = lambda xs: float(np.median(xs))  # noqa: E731
        out.append({"beat": b, "in_videos": round(seen[b] / len(rows), 2), "how_often": how(seen[b] / len(rows)),
                    "starts_at_share": round(med(starts[b]), 3),
                    # share of the whole video this beat takes (all its runs added up), how many times it comes
                    # back (a problem -> fix chain repeats), and how long one run lasts
                    "length_share": round(med(totals[b]), 3), "runs": round(med(runs[b]), 1),
                    "run_share": round(med(run_len[b]), 3), "shots": round(med(shots[b]), 1)})
    out.sort(key=lambda x: x["starts_at_share"])
    return out


def timeline(rows, bins=20):
    """The beat-by-beat timeline the videos share: for each 5% of the length, which beat most videos are in, how
    many of them agree, and how many sound hits, edit beats and headlines land there (median per video). Where
    agreement is high, that moment is a rule of the format; where it is low, it is a freedom."""
    if not rows:
        return []
    L = float(np.median([r["duration_s"] for r in rows]))
    out = []
    for k in range(bins):
        a, b = k / bins, (k + 1) / bins
        mid = (a + b) / 2
        here = []
        for r in rows:
            bt = next((x["beat"] for x in r["beats"] if x["start"] <= mid < x["end"]),
                      r["beats"][-1]["beat"] if r["beats"] else "other")
            here.append(bt)
        top, n = Counter(here).most_common(1)[0]
        ev = {}
        for name in ("sound_hit", "edit_beat", "headline"):
            ev[name] = round(float(np.median([sum(1 for t in r["events"].get(name, []) if a <= t < b)
                                              for r in rows])), 1)
        out.append({"from_share": round(a, 2), "to_share": round(b, 2),
                    "from_s": round(a * L, 1), "to_s": round(b * L, 1), "beat": top,
                    "agree": round(n / len(rows), 2), "all": dict(Counter(here)), **ev})
    return out


def by_creator(rows):
    """The same timeline for each creator with 2+ videos in the teardown: one account repeats its own pattern."""
    groups = {}
    for r in rows:
        groups.setdefault(r.get("creator") or "unknown", []).append(r)
    return {c: {"videos": len(g), "timeline": timeline(g, 10), "length_s": num(g, "duration_s"),
                "avg_beat_s": num(g, "avg_beat_s")} for c, g in groups.items() if len(g) >= 2}


def learn(folder, name, allow_incomplete=False, out=None):
    folder = Path(folder)
    dirs = sorted(p.parent.parent for p in folder.glob("*/skeleton/skeleton.json"))
    if len(dirs) < 2:
        log("Need at least 2 torn-down videos (5 to 10 recommended).")
        return 1
    rows, missing = [], []
    for d in dirs:
        sk, vis, st = load_video(d)
        if not complete(vis, sk):
            missing.append(d.name)
            if not allow_incomplete:
                continue
        r = summarise(sk, vis, st)
        r["id"] = d.name
        rows.append(r)
    if missing and not allow_incomplete:
        log("These videos still have empty vision.json fields (run skeleton.py check on each): " + ", ".join(missing))
        return 1
    if len(rows) < 5:
        log(f"Note: {len(rows)} videos. The standard is 5 to 10+ top videos of the same format; the profile is marked "
            "'thin' until then.")
    out = Path(out or folder / "format")
    out.mkdir(parents=True, exist_ok=True)
    prof = {
        "name": name, "videos": len(rows), "thin": len(rows) < 5,
        "sources": [{k: r[k] for k in ("id", "url", "creator", "views", "followers", "duration_s", "hook",
                                       "hook_type", "why_viral")} for r in rows],
        "length_s": num(rows, "duration_s"), "shots": num(rows, "shots"), "avg_shot_s": num(rows, "avg_shot_s"),
        "cuts_per_min": num(rows, "cuts_per_min"), "cuts_first_3s": num(rows, "cuts_first_3s"),
        "avg_beat_s": num(rows, "avg_beat_s"), "motion_energy": num(rows, "motion_energy"),
        "continuous_camera": cat(rows, "continuous_camera"),
        "cuts_by_tenth_of_video": [round(float(np.median([r["cuts_per_tenth"][i] for r in rows])), 1)
                                   for i in range(10)],
        "transitions": mix(rows, "transitions"), "camera": mix(rows, "camera"), "framing": mix(rows, "framing"),
        "look": {k: num(rows, k) for k in ("brightness", "contrast", "saturation", "warmth")},
        "text": {"edit_text_pieces": num(rows, "edit_text_pieces"),
                 "text_on_screen_share": num(rows, "text_on_screen_share"),
                 "caption_kind": cat(rows, "caption_kind"), "words_per_caption": num(rows, "words_per_caption"),
                 "caption_y": num(rows, "caption_y"), "caption_height": num(rows, "caption_height"),
                 "case": cat(rows, "caption_case"), "fill": cat(rows, "caption_fill"),
                 "outline": cat(rows, "caption_outline"), "box": cat(rows, "caption_box")},
        "sound": {"bed": cat(rows, "bed"), "words_are": cat(rows, "words_are"),
                  "voice_over_bed_db": num(rows, "voice_over_bed_db"), "tempo_bpm": num(rows, "tempo_bpm"),
                  "lufs": num(rows, "lufs"), "sound_hits_per_min": num(rows, "sound_hits_per_min"),
                  "cuts_on_beat": num(rows, "cuts_on_beat"), "words_per_minute": num(rows, "words_per_minute"),
                  "speech_share": num(rows, "speech_share")},
        "fps": num(rows, "fps"),
        "characters": {"build": mix(rows, "build"), "motion": mix(rows, "motion"),
                       "measured_subject_motion": mix(rows, "subject_motion")},
        "sound_hit_kinds": mix(rows, "sound_hit_kinds"),
        "beats": beat_map(rows),
        "timeline": timeline(rows),
        "by_creator": by_creator(rows),
        "per_video": rows,
    }
    old = json.loads((out / "format.json").read_text()) if (out / "format.json").exists() else {}
    prof["synthesis"] = old.get("synthesis") or {k: "" for k in SYNTHESIS}
    prof["synthesis_fields"] = SYNTHESIS
    (out / "format.json").write_text(json.dumps(prof, indent=1, ensure_ascii=False, default=float))
    write_md(prof, out / "FORMAT.md")
    log(f"Format profile from {len(rows)} videos -> {out}/FORMAT.md. Now write the synthesis in format.json "
        f"(every field), then: format.py check {out}")
    return 0


def fmt_num(x, unit=""):
    if not x:
        return "n/a"
    return f"{x['median']:g}{unit} (most between {x['low']:g} and {x['high']:g}; {x['rule']})"


def fmt_mix(xs, k="share_of_shots"):
    if not xs:
        return "n/a"
    if k == "share_of_shots":
        return "; ".join(f"{x['value']}: {int(x['share_of_shots'] * 100)}% of shots, in {int(x['in_videos'] * 100)}% "
                         f"of the videos ({x['how_often']})" for x in xs[:6])
    return "; ".join(f"{x['value']}: {x['how_often']} ({int(x.get(k, x.get('share', 0)) * 100)}%)" for x in xs[:6])


def write_md(p, path):
    L = [f"# Format profile: {p['name']}", "",
         f"Learned from **{p['videos']} videos**" + (" (THIN: the standard is 5 to 10+)" if p["thin"] else "") +
         ". 'Always' = 80%+ of the videos do it, 'usually' = 60%+. Steady numbers are format rules; numbers that "
         "vary are freedoms.", "", "## The videos", "",
         "| video | creator | views | length | hook (first 3 s) |", "|---|---|---|---|---|"]
    for s in p["sources"]:
        L.append(f"| [{s['id']}]({s['url']}) | {s['creator']} | {s['views']} | {s['duration_s']:.0f} s | "
                 f"{(s['hook'] or '')[:90]} |")
    t, so = p["text"], p["sound"]
    L += ["", "## Length and pacing", "",
          f"- Length: {fmt_num(p['length_s'], ' s')}",
          f"- Shots: {fmt_num(p['shots'])}; average shot {fmt_num(p['avg_shot_s'], ' s')}",
          f"- Cuts a minute: {fmt_num(p['cuts_per_min'])}; cuts in the first 3 s: {fmt_num(p['cuts_first_3s'])}",
          f"- Cuts in each tenth of the video (median): {p['cuts_by_tenth_of_video']}",
          f"- Edit beats (cuts plus new headlines or labels): one every {fmt_num(p.get('avg_beat_s'), ' s')}; "
          f"picture motion {fmt_num(p.get('motion_energy'))}; one continuous camera: "
          f"{fmt_mix(p.get('continuous_camera'), 'share')}",
          f"- Transitions: {fmt_mix(p['transitions'])}",
          f"- Frame rate: {fmt_num(p.get('fps'), ' fps')}",
          "", "## Picture", "",
          f"- Camera: {fmt_mix(p['camera'])}", f"- Framing: {fmt_mix(p['framing'])}",
          "- Look: " + ", ".join(f"{k} {fmt_num(v)}" for k, v in p["look"].items()),
          "", "## Characters and objects: how they are made and how they move", "",
          f"- Made as (Claude's eyes, per shot): {fmt_mix((p.get('characters') or {}).get('build'))}",
          f"- Moves by (Claude's eyes): {fmt_mix((p.get('characters') or {}).get('motion'))}",
          f"- Movement measured from the pixels: {fmt_mix((p.get('characters') or {}).get('measured_subject_motion'))}",
          "", "## Text and captions", "",
          f"- Text added in the edit: {fmt_num(t['edit_text_pieces'])} pieces; on screen "
          f"{fmt_num(t['text_on_screen_share'])} of the time",
          f"- Kind: {fmt_mix(t['caption_kind'], 'share')}; words per caption {fmt_num(t['words_per_caption'])}",
          f"- Place (from the top): {fmt_num(t['caption_y'])}; height {fmt_num(t['caption_height'])}",
          f"- Case: {fmt_mix(t['case'], 'share')}; fill: {fmt_mix(t['fill'], 'share')}; outline: "
          f"{fmt_mix(t['outline'], 'share')}; box: {fmt_mix(t['box'], 'share')}",
          "", "## Sound", "",
          f"- Music bed: {fmt_mix(so['bed'], 'share')}; words: {fmt_mix(so['words_are'], 'share')}",
          f"- Voice over the bed: {fmt_num(so['voice_over_bed_db'], ' dB')}; tempo {fmt_num(so['tempo_bpm'], ' BPM')}; "
          f"loudness {fmt_num(so['lufs'], ' LUFS')}",
          f"- Sound hits a minute: {fmt_num(so['sound_hits_per_min'])}; share of cuts on a beat "
          f"{fmt_num(so['cuts_on_beat'])}",
          f"- Kinds of sound hit: {fmt_mix(p.get('sound_hit_kinds'))}",
          f"- Speaking speed: {fmt_num(so['words_per_minute'], ' words/min')}; speech fills "
          f"{fmt_num(so['speech_share'])} of the video",
          "", "## Beats (where each part of the story sits, as a share of the length)", "",
          "| beat | in videos | first starts at | share of the video (all runs) | runs per video | one run | shots per run |",
          "|---|---|---|---|---|---|---|"]
    for b in p["beats"]:
        L.append(f"| {b['beat']} | {b['how_often']} ({int(b['in_videos'] * 100)}%) | {int(b['starts_at_share'] * 100)}% "
                 f"| {int(b['length_share'] * 100)}% | {b.get('runs', 1):g} | {int(b.get('run_share', b['length_share']) * 100)}% "
                 f"| {b['shots']:g} |")
    if p.get("timeline"):
        L += ["", "## The timeline that repeats (each 5% of the video)", "",
              "Beat = what most videos are doing at that moment; agree = share of the videos doing it (80%+ is a rule, "
              "under 50% is a freedom). Hits, edit beats and headlines are medians per video in that slice.", "",
              "| slice | seconds (median length) | beat | agree | sound hits | edit beats | headlines |",
              "|---|---|---|---|---|---|---|"]
        for x in p["timeline"]:
            L.append(f"| {int(x['from_share'] * 100)}-{int(x['to_share'] * 100)}% | {x['from_s']}-{x['to_s']} s | "
                     f"{x['beat']} | {int(x['agree'] * 100)}% | {x['sound_hit']:g} | {x['edit_beat']:g} | "
                     f"{x['headline']:g} |")
    for c, g in (p.get("by_creator") or {}).items():
        L += ["", f"### {c}'s own timeline ({g['videos']} videos, each 10%)", "",
              " → ".join(f"{x['beat']} ({int(x['agree'] * 100)}%)" for x in g["timeline"])]
    L += ["", "## Why they went viral (Claude's notes per video)", ""]
    L += [f"- **{s['id']}** ({s['views']} views): {s['why_viral']}" for s in p["sources"]]
    L += ["", "## Claude's synthesis: the format, learned", ""]
    for k, d in SYNTHESIS.items():
        v = p["synthesis"].get(k) or f"_not written yet: {d}_"
        L += [f"### {k.replace('_', ' ').capitalize()}", "", str(v), ""]
    path.write_text("\n".join(L) + "\n")


def check(profile):
    p = json.loads((Path(profile) / "format.json").read_text())
    empty = [k for k in SYNTHESIS if not str(p.get("synthesis", {}).get(k, "")).strip()]
    write_md(p, Path(profile) / "FORMAT.md")
    if p.get("thin"):
        log(f"THIN: only {p['videos']} videos; tear down more of the same format (5 to 10+).")
    if empty:
        log("NOT COMPLETE: write these synthesis fields: " + ", ".join(empty))
        return 1
    log(f"COMPLETE: {p['name']} learned from {p['videos']} videos. FORMAT.md updated.")
    return 0 if not p.get("thin") else 2


def pick(mixlist, default):
    return mixlist[0]["value"] if mixlist else default


def plan(profile, topic, length, out):
    p = json.loads((Path(profile) / "format.json").read_text())
    length = float(length or p["length_s"]["median"])
    fps = 30
    asl = p["avg_shot_s"]["median"] if p.get("avg_shot_s") else 2.5
    # one-take formats (a 3D camera flying through one world): plan one unit per edit beat, joined by camera moves
    oner = pick(p.get("continuous_camera"), False) is True
    if oner and p.get("avg_beat_s"):
        asl = p["avg_beat_s"]["median"]
    t_med = p["text"]
    shots, t = [], 0.0
    core = [b for b in p["beats"] if b["how_often"] in ("always", "usually")] or p["beats"]
    # the middle beats repeat as a chain (problem -> build -> explain, again and again) as many times as the
    # winners repeat them; the opening and closing beats sit where the winners put them
    opening = [b for b in core if b["starts_at_share"] < 0.03 or b["beat"] == "hook"]
    closing = [b for b in core if b["starts_at_share"] >= 0.75]
    middle = sorted([b for b in core if b not in opening and b not in closing], key=lambda b: b["starts_at_share"])
    cycles = max(1, int(round(max([b.get("runs", 1) for b in middle] or [1]))))
    seq = opening + middle * cycles + closing
    weight = lambda b: b["length_share"] / (cycles if b in middle else 1)  # noqa: E731
    total_share = sum(weight(b) for b in seq) or 1
    for b in seq:
        dur_b = length * weight(b) / total_share
        n = max(1, int(round(dur_b / asl)))
        for k in range(n):
            d = dur_b / n
            frames = max(1, int(round(d * fps)))
            shots.append({"id": f"s{len(shots) + 1:03d}", "beat": b["beat"], "t": round(t, 3),
                          "t_end": round(t + frames / fps, 3), "dur": round(frames / fps, 3), "frames": frames,
                          "transition_in": "start" if not shots else
                          "camera keeps moving (same take, no cut)" if oner else
                          pick(p["transitions"], "hard cut (new scene)"),
                          "transition_s": None,
                          "camera": {"move": pick(p["camera"], "static (locked off)"), "zoom_total": 1.0},
                          "framing": {"framing": pick(p["framing"], "medium shot")},
                          "look": {k: (v or {}).get("median", 0) for k, v in
                                   {"brightness": p["look"]["brightness"], "contrast": p["look"]["contrast"],
                                    "saturation": p["look"]["saturation"],
                                    "warmth_r_minus_b": p["look"]["warmth"]}.items()},
                          "reference": {}, "new": {"topic": topic, "beat": b["beat"], "action": "", "subject": ""},
                          "spoken_new": "", "text": [], "sound_hits": [],
                          "source": {"clip": "", "in": 0.0, "fit": "cover"}, "prompts": {}})
            t += frames / fps
    cap = {"kind": pick(t_med["caption_kind"], "none"),
           "words_per_caption_median": (t_med["words_per_caption"] or {}).get("median"),
           "centre_y_frac_median": (t_med["caption_y"] or {}).get("median"),
           "text_height_frac_median": (t_med["caption_height"] or {}).get("median"),
           "case": pick(t_med["case"], None),
           "fill_colour": next((r.get("caption_fill_hex") for r in p.get("per_video", [])
                                if r.get("caption_fill") == pick(t_med["fill"], None) and r.get("caption_fill_hex")),
                               "#ffffff"),
           "outline_or_shadow": "#000000" if pick(t_med["outline"], False) else None,
           "solid_box_behind": "#000000" if pick(t_med["box"], False) else None, "align": "centre"}
    so = p["sound"]
    # sound hits where the winners put them: each 5% slice gets the median number of hits the videos have there,
    # placed on a shot start in that slice when there is one, of the kind the format uses most
    hits = []
    kind = pick(p.get("sound_hit_kinds"), "hit")
    for x in p.get("timeline") or []:
        n = int(round(x["sound_hit"]))
        if n < 1:
            continue
        a, b = x["from_share"] * t, x["to_share"] * t
        starts = [sh["t"] for sh in shots if a <= sh["t"] < b]
        for j in range(n):
            ht = starts[j] if j < len(starts) else a + (b - a) * (j + 0.5) / n
            hits.append({"t": round(ht, 3), "kind": kind, "on_cut": ht in starts, "file": "", "gain_db": 0})
    bp = {"made_from": str(profile), "mode": "format", "topic": topic, "changes": {"topic": topic},
          "format": {"width": 1080, "height": 1920, "fps": fps, "duration_s": round(t, 3), "aspect": "9:16"},
          "pacing": {"cuts_by_tenth_of_video": p["cuts_by_tenth_of_video"]}, "caption_style": cap,
          "audio": {"loudness": {"integrated_lufs": (so["lufs"] or {}).get("median", -14)},
                    "voice_over_bed_db": (so["voice_over_bed_db"] or {}).get("median"),
                    "bed": pick(so["bed"], None), "tempo_bpm": (so["tempo_bpm"] or {}).get("median"),
                    "words_are": pick(so["words_are"], None),
                    "words_per_minute": (so["words_per_minute"] or {}).get("median")},
          "sound_hits": hits, "whole_video": {}, "font": {"name": "", "file": "", "guess": ""},
          "script": [], "captions": [], "shots": shots,
          "tracks": {"voice": "", "music": "", "music_gain_db": None, "keep_reference_audio": False},
          "format_synthesis": p.get("synthesis", {})}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(bp, indent=1, ensure_ascii=False))
    words = int(length / 60 * ((so["words_per_minute"] or {}).get("median") or 150))
    log(f"Blueprint for '{topic}': {len(shots)} shots over {t:.1f} s in {len(seq)} beat runs -> {out}. "
        f"Script target about {words} words. Write each shot's new action, line and prompt from the format "
        "synthesis, then make the parts and run recreate.py assemble.")
    return 0


def category(area):
    """Which kind of difference a check is about, so a fix list reads framing, timing, colours, captions, sound."""
    a = area.lower()
    for cat_, keys in (("captions", ("caption", "text")), ("sound", ("sound", "music", "loud", "speaking", "voice")),
                       ("colours", ("look", "colour")), ("framing", ("framing", "camera", "subject", "size and")),
                       ("timing", ("length", "cut", "shot", "beat", "transition", "frame rate"))):
        if any(k in a for k in keys):
            return cat_
    return "other"


def fit(profile, results):
    p = json.loads((Path(profile) / "format.json").read_text())
    sk, vis, st = load_video(Path(results))
    r = summarise(sk, vis, st)
    checks = []

    def rng(label, key, val, w=1.0):
        x = p.get(key) if not isinstance(key, tuple) else p[key[0]][key[1]]
        if not x or val is None:
            return
        lo, hi = x["low"], x["high"]
        pad = max(abs(hi - lo) * 0.25, abs(x["median"]) * 0.1)
        ok = lo - pad <= float(val) <= hi + pad
        checks.append((label, ok, f"{float(val):g}", f"{lo:g} to {hi:g}", w))

    rng("Length", "length_s", r["duration_s"], 2)
    rng("Average shot", "avg_shot_s", r["avg_shot_s"], 2)
    rng("Cuts a minute", "cuts_per_min", r["cuts_per_min"], 2)
    rng("Cuts in the first 3 s", "cuts_first_3s", r["cuts_first_3s"], 1)
    for k, kk in (("brightness", "brightness"), ("saturation", "saturation"), ("warmth", "warmth")):
        rng(f"Look: {k}", ("look", kk), r[kk], 1)
    rng("Words per caption", ("text", "words_per_caption"), r["words_per_caption"], 1)
    rng("Caption place", ("text", "caption_y"), r["caption_y"], 1)
    rng("Caption size", ("text", "caption_height"), r["caption_height"], 1)
    rng("Speaking speed", ("sound", "words_per_minute"), r["words_per_minute"], 1.5)
    rng("Sound hits a minute", ("sound", "sound_hits_per_min"), r["sound_hits_per_min"], 1)
    rng("Edit beat every (s)", "avg_beat_s", r["avg_beat_s"], 1.5)
    rng("Frame rate", "fps", r["fps"], 1)
    kinds = [x["value"] for x in p.get("sound_hit_kinds") or [] if x["how_often"] in ("always", "usually")]
    if kinds:
        ok = any(r["sound_hit_kinds"].get(k) for k in kinds)
        checks.append(("Kinds of sound hit", ok, ", ".join(r["sound_hit_kinds"]) or "none", ", ".join(kinds), 1))
    case = pick(p["text"]["case"], None)
    if case:
        checks.append(("Caption case", r["caption_case"] == case, str(r["caption_case"]), case, 1))
    top_cam = [x["value"] for x in p["camera"] if x["how_often"] in ("always", "usually")]
    if top_cam:
        ok = any(r["camera"].get(c) for c in top_cam)
        checks.append(("Camera moves the format always uses", ok, ", ".join(r["camera"]), ", ".join(top_cam), 1))
    must = [b["beat"] for b in p["beats"] if b["how_often"] == "always"]
    have = {b["beat"] for b in r["beats"]}
    if must:
        miss = [b for b in must if b not in have]
        checks.append(("Beats every winner has", not miss, ", ".join(sorted(have)), ", ".join(must), 2))
    tot = sum(c[4] for c in checks) or 1
    score = round(100 * sum(c[4] for c in checks if c[1]) / tot)
    L = [f"# Format fit: {score}/100 ({p['name']})", "", "| | area | this video | the format |", "|---|---|---|---|"]
    L += [f"| {'✓' if ok else '✗'} | {a} | {v} | {f} |" for a, ok, v, f, _ in checks]
    (Path(results) / "FORMAT-FIT.md").write_text("\n".join(L) + "\n")
    log(f"Format fit {score}/100 -> {Path(results) / 'FORMAT-FIT.md'}")
    fixes = {"Length": "Change the script length or pacing to the format's range.",
             "Caption": "Set the caption style (place, size, case, words per caption) to the format's.",
             "Look": "Grade the scenes toward the format's colours.",
             "Beats": "Add the missing beats (and fill vision.json so the beats can be read).",
             "Sound": "Add sound hits of the format's kinds at its timeline slices.",
             "Speaking": "Re-time or re-voice to the format's words a minute."}
    res = {"score": score, "checks": [
        {"area": a, "ok": bool(ok), "recreation": v, "reference": f, "weight": w, "category": category(a),
         "fix": "" if ok else next((x for k, x in fixes.items() if a.startswith(k)), f"Bring '{a}' into {f}.")}
        for a, ok, v, f, w in checks]}
    (Path(results) / "format-fit.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


BEND_TYPES = {
    1: ("sub-niche", "a narrower slice of the same niche, the same viewers"),
    2: ("sister niche", "another niche under the same broad umbrella, close viewers"),
    3: ("adjacent niche", "the same viewers, a different topic they also care about"),
    4: ("parent niche", "the broader umbrella the niche sits in"),
    5: ("different niche", "a different topic and audience (always a new account)"),
}


def bend(profile, target, out, kind=None):
    p = json.loads((Path(profile) / "format.json").read_text())
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    keep = []
    for k in ("transitions", "camera", "framing"):
        keep += [f"{k}: {x['value']} ({x['how_often']})" for x in p[k] if x["how_often"] in ("always", "usually")]
    keep += [f"beat: {b['beat']} at {int(b['starts_at_share'] * 100)}% for {int(b['length_share'] * 100)}%"
             for b in p["beats"] if b["how_often"] in ("always", "usually")]
    for label, key in (("length", "length_s"), ("average shot", "avg_shot_s"), ("cuts a minute", "cuts_per_min"),
                       ("edit beat every", "avg_beat_s")):
        if p.get(key):
            keep.append(f"{label}: {fmt_num(p[key])}")
    t, so = p.get("text", {}), p.get("sound", {})
    for label, v in (("caption kind", fmt_mix(t.get("caption_kind"), "share")),
                     ("words per caption", fmt_num(t.get("words_per_caption"))),
                     ("caption place from the top", fmt_num(t.get("caption_y"))),
                     ("text on screen", fmt_num(t.get("text_on_screen_share"))),
                     ("speaking speed (words a minute)", fmt_num(so.get("words_per_minute"))),
                     ("sound hits a minute", fmt_num(so.get("sound_hits_per_min")))):
        if v and v != "n/a":
            keep.append(f"{label}: {v}")
    for label, v in (("caption size (share of frame height)", fmt_num(t.get("caption_height"))),
                     ("caption case", fmt_mix(t.get("case"), "share")),
                     ("frame rate", fmt_num(p.get("fps"))),
                     ("cuts in the first 3 s", fmt_num(p.get("cuts_first_3s"))),
                     ("one continuous camera (no cuts)", fmt_mix(p.get("continuous_camera"), "share")),
                     ("voice over music (dB)", fmt_num(so.get("voice_over_bed_db"))),
                     ("music tempo (BPM)", fmt_num(so.get("tempo_bpm"))),
                     ("loudness (LUFS)", fmt_num(so.get("lufs"))),
                     ("share of the video with speech", fmt_num(so.get("speech_share"))),
                     ("music bed", fmt_mix(so.get("bed"), "share")),
                     ("kinds of sound hit", fmt_mix(p.get("sound_hit_kinds")))):
        if v and v != "n/a":
            keep.append(f"{label}: {v}")
    ch = p.get("characters") or {}
    for label, k in (("how characters and objects are made", "build"), ("how they move", "motion"),
                     ("measured subject movement", "measured_subject_motion")):
        v = fmt_mix(ch.get(k))
        if v and v != "n/a":
            keep.append(f"{label}: {v}")
    rules = [sl for sl in (p.get("timeline") or []) if sl.get("agree", 0) >= 0.8]
    if rules:
        keep.append("timeline rules (80%+ of the winners agree): " + "; ".join(
            f"{int(sl['from_s'])}-{int(sl['to_s'])} s {sl['beat']}" for sl in rules))
    lk = p.get("look") or {}
    if lk:
        keep.append("look as a RANGE our own palette must land in (never the leader's colours): " + ", ".join(
            f"{k} {fmt_num(lk[k])}" for k in ("brightness", "saturation", "warmth", "contrast") if lk.get(k)))
    if (p.get("synthesis") or {}).get("must_haves"):
        keep.append("must haves (Claude's synthesis): " + p["synthesis"]["must_haves"])
    sheet = {
        "from_format": p["name"], "to_niche": target, "keep_from_format": keep,
        "bend_type": ({"number": kind, "name": BEND_TYPES[kind][0], "means": BEND_TYPES[kind][1]} if kind else None),
        "format_synthesis": p.get("synthesis", {}),
        "fill": {
            "target_audience": "who watches the target niche, and what they already like (with proof links)",
            "type_check": "why the target really is this bend type (how it sits against the source niche and its "
                          "audience), and which account it goes on (types 1-4: same account only if the audience "
                          "is the same; type 5: a new account)",
            "target_validation": "the target niche's own research and validation (search scan, 3 to 5 accounts with "
                                 "real views, freshness, demand, status), as in the studio's workflow 01",
            "packaging_translation": "hook line, on-screen text, cover, caption, hashtags and series name, "
                                     "translated to the target niche",
            "evidence_format_is_missing_or_new_there": "searches in the target niche showing this format is not "
                                                      "done there yet, or done badly (links, views)",
            "evidence_target_wants_it": "3+ target-niche videos with big views for this audience (links, views, "
                                        "followers), showing the topic pull",
            "beat_translation": "each beat of the format, what it becomes in the target niche",
            "footage_translation": "what the pictures become in the target niche, and how we make them (tools: "
                                   "confirmed or likely, owned or not, connected or not)",
            "words_and_tone": "vocabulary, tone and on-screen text style changes for the target audience",
            "what_must_not_change": "the format rules that carry the virality (from keep_from_format)",
            "risks": "why the bend might not work, and how the first test checks it",
            "first_test": "the first 3 videos to make, and the numbers that say keep or stop",
            "studio_rules": "the target studio's rules this bend must respect (originality, claims, safe zones, the beat "
                            "check against the target niche's leader). CRP length: under 1 minute is fine while the "
                            "account is not in the Creator Rewards Program; once monetized every video is 1 minute or "
                            "more, so if this format is shorter, say how the monetized version reaches 1 minute",
            "our_own_look": "our palette, characters, set and font for the target niche (built from the style's set-design "
                            "principles, SETS.md), inside the format's look range, never the leader's",
        },
    }
    old = json.loads((out / "bend.json").read_text()) if (out / "bend.json").exists() else {}
    if old.get("fill"):
        for k, v in old["fill"].items():
            if v and v != sheet["fill"].get(k):
                sheet["fill"][k] = v
        sheet["filled"] = old.get("filled", {})
    sheet.setdefault("filled", {k: "" for k in sheet["fill"]})
    (out / "bend.json").write_text(json.dumps(sheet, indent=1, ensure_ascii=False))
    L = [f"# Niche bend: {p['name']} → {target}", "",
         (f"Bend type {kind}: **{BEND_TYPES[kind][0]}**, {BEND_TYPES[kind][1]}." if kind else
          "Bend type: not set (pass --type 1 to 5)."), "",
         "A format that already works in one niche, moved into another. The format's rules stay; the topic, words, "
         "footage and audience change. Write every field under 'filled' in bend.json with real evidence.", "",
         "## What stays (the format's rules)", ""] + [f"- {k}" for k in keep] + ["", "## What Claude fills in", ""]
    for k, d in sheet["fill"].items():
        v = sheet["filled"].get(k) or f"_not written yet: {d}_"
        L += [f"### {k.replace('_', ' ').capitalize()}", "", str(v), ""]
    (out / "BEND.md").write_text("\n".join(L) + "\n")
    empty = [k for k, v in sheet["filled"].items() if not str(v).strip()]
    log(f"Bend sheet -> {out}/BEND.md" + (f" ({len(empty)} fields to fill, then run bend again)" if empty
                                           else " (complete)"))
    return 0 if not empty else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("learn")
    a.add_argument("folder")
    a.add_argument("--name", required=True)
    a.add_argument("--out")
    a.add_argument("--allow-incomplete", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("profile")
    p = sub.add_parser("plan")
    p.add_argument("profile")
    p.add_argument("--topic", required=True)
    p.add_argument("--length", type=float)
    p.add_argument("--out", required=True)
    f = sub.add_parser("fit")
    f.add_argument("profile")
    f.add_argument("results")
    b = sub.add_parser("bend")
    b.add_argument("profile")
    b.add_argument("--to", required=True)
    b.add_argument("--type", type=int, choices=range(1, 6), help="1 sub-niche, 2 sister, 3 adjacent, 4 parent, 5 different")
    b.add_argument("--out", required=True)
    x = ap.parse_args()
    if x.cmd == "learn":
        return learn(x.folder, x.name, x.allow_incomplete, x.out)
    if x.cmd == "check":
        return check(x.profile)
    if x.cmd == "plan":
        return plan(x.profile, x.topic, x.length, x.out)
    if x.cmd == "fit":
        fit(x.profile, x.results)
        return 0
    return bend(x.profile, x.to, x.out, x.type)


if __name__ == "__main__":
    sys.exit(main())
