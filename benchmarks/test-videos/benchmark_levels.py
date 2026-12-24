#!/usr/bin/env python3
"""
Measure every AI Watch Video level against the tests with known right answers,
and write LEVELS-BENCHMARK.md plus levels_benchmark.json.

Accuracy score = the average of four measured percentages:
  1. words linked to the right picture          (timing test)
  2. words timed within 0.1 s of the truth       (timing test)
  3. quick moments caught within 0.25 s          (hand test)
  4. shot changes found                          (shot test; false alarms listed)
Speed = seconds of processing per minute of video, on a real 60 s clip.

Usage: python benchmark_levels.py [--speed-video clip.mp4] [--levels scene,sentence,word,frame]
"""
import argparse, json, subprocess, sys, tempfile, time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TOOL = next(p for p in (HERE.parent.parent / "tool" / "ai_watch_video.py",
                        HERE.parent / "ai-watch-video" / "ai_watch_video.py") if p.exists())


def run(video, out, level):
    t0 = time.perf_counter()
    subprocess.run([sys.executable, str(TOOL), str(video), "--outdir", str(out), "--level", level],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.perf_counter() - t0, json.loads((out / "timeline.json").read_text())


def box_colour(path):
    img = cv2.imread(str(path)); h, w = img.shape[:2]
    return img[int(h * .45):int(h * .65), int(w * .42):int(w * .58)].reshape(-1, 3).mean(0)


def score_timing(tl, out):
    key = json.loads((HERE / "sync-test/answer_key.json").read_text())["events"]
    frames = {f["id"]: f for f in tl["frames"]}
    right = close = 0
    for e in key:
        cands = [w for w in tl["words"] if e["word"] in w["text"].lower().strip(".,!?")]
        if not cands:
            continue
        w = min(cands, key=lambda w: abs(w["t"] - e["onset_s"]))
        close += abs(w["t"] - e["onset_s"]) <= 0.1
        right += np.abs(box_colour(out / frames[w["frame"]]["file"]) - np.array(e["color_bgr"])).max() < 40
    return 100 * right / len(key), 100 * close / len(key)


def score_moments(tl, out):
    from score_changes import caught
    key = json.loads((HERE / "hand-test/answer_key.json").read_text())["events"]
    return 100 * sum(caught(e, tl, out) for e in key) / len(key)


def score_shots(tl):
    key = json.loads((HERE / "shot-test/answer_key.json").read_text())["boundaries"]
    tol = {"cut": 0.2, "gradual": 0.7}
    used, hits = set(), 0
    for b in key:
        m = [i for i, c in enumerate(tl["cuts"]) if i not in used and abs(c["t"] - b["t"]) <= tol[b["kind"]]]
        if m:
            used.add(min(m, key=lambda i: abs(tl["cuts"][i]["t"] - b["t"]))); hits += 1
    return 100 * hits / len(key), len(tl["cuts"]) - len(used)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--speed-video", default=None, help="a real ~60 s clip for timing speed")
    ap.add_argument("--levels", default="scene,sentence,word,frame")
    args = ap.parse_args()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for level in args.levels.split(","):
            print(f"measuring {level}...", flush=True)
            _, tl = run(HERE / "sync-test/sync_test.mp4", tmp / f"{level}-sync", level)
            right, close = score_timing(tl, tmp / f"{level}-sync")
            _, tl = run(HERE / "hand-test/hand_test.mp4", tmp / f"{level}-hand", level)
            moments = score_moments(tl, tmp / f"{level}-hand")
            _, tl = run(HERE / "shot-test/shot_test.mp4", tmp / f"{level}-shot", level)
            shots, false_alarms = score_shots(tl)
            row = {"level": level, "about": tl["meta"]["level_about"], "right_picture_pct": right,
                   "timed_within_0_1s_pct": close, "moments_caught_pct": moments,
                   "shots_found_pct": shots, "shot_false_alarms": false_alarms,
                   "accuracy_score": round((right + close + moments + shots) / 4)}
            if args.speed_video:
                secs, tl = run(args.speed_video, tmp / f"{level}-speed", level)
                mins = (tl["meta"]["video"]["duration_s"] or 60) / 60
                row["seconds_per_minute"] = round(secs / mins)
                row["pictures_per_minute"] = round(tl["meta"]["counts"]["frames_kept"] / mins)
            rows.append(row)
            print("  ", row, flush=True)
    (HERE / "levels_benchmark.json").write_text(json.dumps(rows, indent=1))
    L = ["# AI Watch Video levels: measured accuracy and speed", "",
         "Measured on the test videos with known right answers (`test-videos/`).",
         "Accuracy score = average of the four percentages.", "",
         "| Level | Accuracy score | Words → right picture | Words timed within 0.1 s | Quick moments caught | Shot changes found | Processing time per minute of video |",
         "|---|---|---|---|---|---|---|"]
    for r in rows:
        speed = f"{r['seconds_per_minute']} s" if "seconds_per_minute" in r else "–"
        fa = f" ({r['shot_false_alarms']} false alarm{'s' if r['shot_false_alarms'] != 1 else ''})" if r["shot_false_alarms"] else ""
        L.append(f"| **{r['level']}** | **{r['accuracy_score']}/100** | {r['right_picture_pct']:.0f}% | "
                 f"{r['timed_within_0_1s_pct']:.0f}% | {r['moments_caught_pct']:.0f}% | {r['shots_found_pct']:.0f}%{fa} | {speed} |")
    L += ["", *[f"- **{r['level']}**: {r['about']}" for r in rows], "",
          "What the tests contain: 8 colour words said as a box changes colour (timing test); a hand and a "
          "small object moving and vanishing on a grainy scene, plus a 2-frame flash (hand test); 3 cuts, a "
          "dissolve and a camera pan (shot test). Speed measured on a 60-second 720p clip."]
    (HERE / "LEVELS-BENCHMARK.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
