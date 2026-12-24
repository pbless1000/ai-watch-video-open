#!/usr/bin/env python3
"""Score a timeline.json against the hand test: was each moment caught by a kept
picture within 0.25 s, and, where the key says what to look for, does that
picture actually show it?
Usage: python score_changes.py answer_key.json results/.../timeline.json"""
import json, sys
from pathlib import Path

import cv2
import numpy as np


def caught(event, timeline, folder: Path) -> bool:
    for f in timeline["frames"]:
        if not (event["t"] - 0.01 <= f["t"] <= event["t"] + 0.25):
            continue
        look = event.get("look")
        if not look:
            return True
        img = cv2.imread(str(folder / f["file"]))
        if img is None:
            continue
        x0, y0, x1, y1 = look["box"]
        if np.abs(img[y0:y1, x0:x1].reshape(-1, 3).mean(0) - np.array(look["bgr"])).max() < 40:
            return True
    return False


if __name__ == "__main__":
    key = json.load(open(sys.argv[1]))["events"]
    tl_path = Path(sys.argv[2])
    tl = json.load(open(tl_path))
    hits = 0
    for e in key:
        ok = caught(e, tl, tl_path.parent)
        hits += ok
        print(f"  {e['what']:<30} at {e['t']:.2f}s  {'caught' if ok else 'MISSED'}")
    print(f"\nmoments caught {hits}/{len(key)}")
