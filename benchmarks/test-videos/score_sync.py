#!/usr/bin/env python3
"""
Score a pipeline timeline.json against a sync test's answer_key.json.

For every colour word in the key:
  - timing error: the transcript's start time for that word minus the true onset
  - frame match:  does the frame paired with the word actually show that colour
                  (the box's centre pixel is compared with the key's colour)

Usage: python score_sync.py answer_key.json results/.../timeline.json
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np


def box_colour(img_path: Path) -> np.ndarray:
    img = cv2.imread(str(img_path))
    h, w = img.shape[:2]
    return img[int(h * 0.45):int(h * 0.65), int(w * 0.42):int(w * 0.58)].reshape(-1, 3).mean(0)


def main(key_path: str, timeline_path: str):
    key = json.loads(Path(key_path).read_text())["events"]
    tl_path = Path(timeline_path)
    tl = json.loads(tl_path.read_text())
    frames = {f["id"]: f for f in tl["frames"]}
    words = tl["words"]
    rows, errs, hits = [], [], 0
    for e in key:
        cands = [w for w in words if e["word"] in w["text"].lower().strip(".,!?")]
        if not cands:
            rows.append(f"  {e['word']:<7} MISSING from transcript")
            continue
        w = min(cands, key=lambda w: abs(w["t"] - e["onset_s"]))
        err_ms = (w["t"] - e["onset_s"]) * 1000
        errs.append(abs(err_ms))
        f = frames[w["frame"]]
        got = box_colour(tl_path.parent / f["file"])
        ok = np.abs(got - np.array(e["color_bgr"])).max() < 40
        hits += ok
        rows.append(f"  {e['word']:<7} true {e['onset_s']:6.2f}s  heard {w['t']:6.2f}s  "
                    f"error {err_ms:+6.0f} ms  frame {w['frame']} @ {f['t']:.2f}s  "
                    f"{'RIGHT colour' if ok else 'WRONG colour'}")
    print("\n".join(rows))
    if errs:
        print(f"\nwords found {len(errs)}/{len(key)} | frame match {hits}/{len(key)} | "
              f"timing error: median {np.median(errs):.0f} ms, worst {max(errs):.0f} ms")


if __name__ == "__main__":
    main(*sys.argv[1:3])
