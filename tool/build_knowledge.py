#!/usr/bin/env python3
"""
Build a knowledge summary from AI Watch Video results.

Reads overview.md, notes.md/README.md and timeline.json from a watched/<slug>
folder and produces knowledge.md — a single file that makes Claude an expert
on the video.  It is small enough to load in full at the start of any session,
and contains the complete transcript, every key moment, motion/visual-change
data per highlight frame, and word-to-frame mappings so Claude can answer
questions without opening the heavyweight timeline.json.

Usage:
    python build_knowledge.py watched/2026-10-06-my-video
    python build_knowledge.py watched/2026-10-06-my-video --rebuild
"""
import argparse
import json
import sys
from pathlib import Path


def fmt_ts(t: float) -> str:
    t = max(t, 0.0)
    h, rest = divmod(t, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h)}:{int(m):02d}:{s:04.1f}" if h else f"{int(m):02d}:{s:04.1f}"


def find_notes(result_dir: Path) -> str:
    """Return notes text from notes.md or README.md (whichever exists)."""
    for name in ("notes.md", "README.md"):
        p = result_dir / name
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace").strip()
    return ""


def build_knowledge(result_dir: Path) -> str:
    tl_path = result_dir / "timeline.json"
    overview_path = result_dir / "overview.md"

    if not tl_path.exists():
        print(f"No timeline.json in {result_dir}", file=sys.stderr)
        return ""

    tl = json.loads(tl_path.read_text())
    meta = tl["meta"]
    chapters = tl.get("chapters", [])
    shots = tl.get("shots", [])
    sentences = tl.get("sentences", [])
    words = tl.get("words", [])
    frames = tl.get("frames", [])

    src = meta.get("source", {})
    title = src.get("title") or src.get("input") or result_dir.name
    duration = meta.get("video", {}).get("duration_s") or 0
    counts = meta.get("counts", {})
    highlight_frames = [f for f in frames if f.get("highlight")]
    pruned = not any(not f.get("highlight") for f in frames)

    lines = []
    lines.append(f"# {title} — Knowledge Summary")
    lines.append("")
    lines.append(f"**Made by:** {meta.get('tool', 'AI Watch Video')} · "
                 f"**Level:** {meta.get('level', '?')} · "
                 f"**Duration:** {fmt_ts(duration)}")
    if src.get("webpage_url"):
        lines.append(f"**Source:** {src['webpage_url']}")
    lines.append(f"**Stats:** {counts.get('chapters', 0)} chapters · "
                 f"{counts.get('shots', 0)} shots · "
                 f"{counts.get('sentences', 0)} sentences · "
                 f"{counts.get('words', 0)} words · "
                 f"{len(highlight_frames)} highlight frames"
                 f" (of {counts.get('frames_kept', 0)} kept)")
    if pruned:
        lines.append("**Pruned:** yes — only highlight frames saved on disk")
    lines.append("")

    # What this file covers and what it doesn't
    lines.append("### What this file contains")
    lines.append("")
    lines.append("- Full transcript with timestamps (every word spoken)")
    lines.append("- Every highlight frame: timestamp, why it was picked, "
                 "motion amount and direction, what was being said")
    lines.append("- Word-to-frame mapping for highlight frames "
                 "(which exact words were spoken during each frame)")
    lines.append("- Notes written after watching")
    lines.append("")
    lines.append("### What this file does NOT contain")
    lines.append("")
    lines.append("- Visual descriptions of what is in each frame "
                 "(to see that, open the frame images or contact sheets)")
    lines.append("- Camera angles, background details, props, gestures, "
                 "on-screen text, or physical actions")
    lines.append("- Non-highlight frame detail "
                 "(for those, query timeline.json)")
    lines.append("")
    lines.append("To get visual descriptions, have Claude look at the actual "
                 "frame images in `frames/` or the contact sheets in `chapters/`.")
    lines.append("")

    # Notes
    notes_text = find_notes(result_dir)
    if notes_text:
        lines.append("---")
        lines.append("")
        lines.append("## Notes")
        lines.append("")
        lines.append(notes_text)
        lines.append("")

    # Full transcript by chapter and shot
    lines.append("---")
    lines.append("")
    lines.append("## Full Transcript (by chapter and shot)")
    lines.append("")

    smap = {s["id"]: s for s in sentences}
    shmap = {s["id"]: s for s in shots}
    fmap = {f["id"]: f for f in frames}
    wmap = {w["id"]: w for w in words}

    for ch in chapters:
        if len(chapters) > 1:
            lines.append(f"### Chapter {ch['id'][2:]} "
                         f"({fmt_ts(ch['t'])} – {fmt_ts(ch['t_end'])})")
            lines.append("")
        for sid in ch.get("shot_ids", []):
            sh = shmap.get(sid, {})
            lines.append(f"**{sid}** "
                         f"[{fmt_ts(sh.get('t', 0))} – {fmt_ts(sh.get('t_end', 0))}]")
            for s_id in sh.get("sentence_ids", []):
                se = smap.get(s_id, {})
                lines.append(f"  [{fmt_ts(se.get('t', 0))}] {se.get('text', '')}")
            if not sh.get("sentence_ids"):
                lines.append("  _(no speech)_")
            lines.append("")

    # Highlight frames — detailed index with motion and word-level data
    lines.append("---")
    lines.append("")
    lines.append("## Highlight Frames — Detailed Index")
    lines.append("")
    lines.append("Every highlight frame with motion data, speech context, "
                 "and the exact words spoken during that frame. "
                 "Use this to map visual moments to speech and vice versa.")
    lines.append("")
    lines.append("To see what each frame actually SHOWS (the person, "
                 "setting, objects, text on screen), open the image file listed below.")
    lines.append("")

    for f in highlight_frames:
        fid = f["id"]
        reasons = "+".join(f.get("reasons", []))
        shot_id = f.get("shot", "")
        motion_frac = f.get("motion_fraction")
        motion_where = f.get("motion_where", "")
        speech = f.get("speech_while_on_screen", "").strip()
        word_ids = f.get("word_ids", [])
        file_path = f.get("file", "")

        header = f"**{fid}** [{fmt_ts(f['t'])}] ({reasons})"
        if motion_frac is not None:
            header += f" — motion: {motion_frac:.0%} of frame"
            if motion_where:
                header += f", {motion_where}"
        header += f" · {shot_id}"
        lines.append(header)

        if file_path:
            lines.append(f"  File: `{file_path}`")

        # Words spoken during this exact frame
        if word_ids:
            spoken = []
            for wid in word_ids:
                w = wmap.get(wid)
                if w:
                    spoken.append(f"{w['text']} ({fmt_ts(w['t'])})")
            if spoken:
                lines.append(f"  Words on screen: {', '.join(spoken)}")

        # Broader speech context
        if speech:
            lines.append(f'  Speech context: "{speech}"')
        else:
            lines.append("  _(no speech)_")
        lines.append("")

    # Flagged words
    flagged = [w for w in words if "check" in w]
    if flagged:
        lines.append("---")
        lines.append("")
        lines.append("## Uncertain Words")
        lines.append("")
        for w in flagged:
            lines.append(f"- {w['id']} [{fmt_ts(w['t'])}] \"{w['text']}\": "
                         f"{'; '.join(w['check'])}")
        lines.append("")

    # How to use
    lines.append("---")
    lines.append("")
    lines.append("## How to Use This Knowledge")
    lines.append("")
    lines.append("**For questions about what was said:** "
                 "search the transcript above.")
    lines.append("")
    lines.append("**For questions about what was on screen:** "
                 "find the timestamp in the highlight frames index, "
                 "then open the frame image to see it.")
    lines.append("")
    lines.append("**To replicate the video:** "
                 "this file gives you the complete script (transcript) "
                 "and timing. For visual replication (actions, settings, "
                 "backgrounds, gestures, camera angles), read `scenes.md` "
                 "— it describes what every scene looks like. Together, "
                 "knowledge.md + scenes.md cover ~95% of the video. "
                 "Open frame images only when you need detail "
                 "scenes.md compressed.")
    lines.append("")
    lines.append("**For exact word-to-frame lookups** on non-highlight frames, "
                 "query timeline.json.")
    lines.append("")

    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result_dir", help="path to a watched/<slug> folder")
    ap.add_argument("--rebuild", action="store_true",
                    help="overwrite an existing knowledge.md")
    args = ap.parse_args()

    result_dir = Path(args.result_dir)
    out = result_dir / "knowledge.md"

    if out.exists() and not args.rebuild:
        print(f"knowledge.md already exists in {result_dir} "
              "(use --rebuild to overwrite)")
        return

    text = build_knowledge(result_dir)
    if text:
        out.write_text(text)
        kb = out.stat().st_size / 1024
        print(f"Built {out} ({kb:.0f} KB)")


if __name__ == "__main__":
    main()
