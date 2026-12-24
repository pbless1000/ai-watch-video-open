#!/usr/bin/env python3
"""
Build a video with KNOWN shot changes, to test shot detection.

  0.0 -  3.0  shot A  (blue room, small ball moving)          -> hard cut at 3.0
  3.0 -  7.5  shot B  (striped wall, bar sliding)             -> hard cut at 7.5
  7.5 - 11.5  shot C  (grey, circles)
 11.5 - 12.5  dissolve C -> D (gradual transition, centre 12.0)
 12.5 - 16.0  shot D  camera PANS across a textured scene      (must NOT count as a cut)
 16.0 - 20.0  shot E  (dark, text)                            <- hard cut at 16.0

Film-like grain is added everywhere. answer_key.json lists the true boundaries.
Usage: python make_shot_test.py --outdir test-videos/shot-test
"""
import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

W, H, FPS, DUR = 640, 360, 30, 20.0
rng = np.random.default_rng(1)
texture = cv2.GaussianBlur(rng.integers(0, 255, (H, W * 3, 3), dtype=np.uint8), (0, 0), 6)
texture = cv2.normalize(texture, None, 40, 220, cv2.NORM_MINMAX)
for x in range(0, W * 3, 90):  # some strong features so the pan is trackable
    cv2.rectangle(texture, (x + 10, 60), (x + 50, 120), (20, 20, 200), -1)


def scene(t: float) -> np.ndarray:
    if t < 3.0:                                     # A
        img = np.full((H, W, 3), (160, 90, 40), np.uint8)
        cv2.rectangle(img, (40, 40), (220, 300), (200, 150, 90), -1)
        cv2.circle(img, (int(300 + 40 * t), 200), 18, (255, 255, 255), -1)
    elif t < 7.5:                                   # B
        img = np.zeros((H, W, 3), np.uint8)
        for y in range(0, H, 30):
            img[y:y + 15] = (60, 160, 90)
        img[img.sum(2) == 0] = (40, 60, 120)
        x = int(100 + 60 * (t - 3.0))
        cv2.rectangle(img, (x, 150), (x + 40, 230), (240, 240, 240), -1)
    elif t < 12.5:                                  # C (and start of dissolve)
        img = np.full((H, W, 3), 110, np.uint8)
        for i in range(5):
            cv2.circle(img, (80 + i * 120, 180), 40, (30 + 40 * i, 200, 250 - 40 * i), -1)
        if t >= 11.5:                               # dissolve into D's first view
            a = t - 11.5
            img = cv2.addWeighted(img, 1 - a, texture[:, :W], a, 0)
    elif t < 16.0:                                  # D: pan 60 px/s
        x = int(60 * (t - 12.5))
        img = texture[:, x:x + W].copy()
    else:                                           # E
        img = np.full((H, W, 3), 25, np.uint8)
        cv2.putText(img, "THE END", (180, 200), cv2.FONT_HERSHEY_SIMPLEX, 2, (200, 200, 200), 4)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="shot-test")
    out = Path(ap.parse_args().outdir)
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "_raw.mp4"
    vw = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for i in range(int(DUR * FPS)):
        f = scene(i / FPS).astype(np.int16) + rng.normal(0, 5, (H, W, 3)).astype(np.int16)
        vw.write(np.clip(f, 0, 255).astype(np.uint8))
    vw.release()
    final = out / "shot_test.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(final)], check=True)
    raw.unlink()
    (out / "answer_key.json").write_text(json.dumps({
        "video": final.name,
        "boundaries": [{"t": 3.0, "kind": "cut"}, {"t": 7.5, "kind": "cut"},
                       {"t": 12.0, "kind": "gradual"}, {"t": 16.0, "kind": "cut"}],
        "no_boundary_during": [[12.5, 16.0, "camera pan"], [0.0, 3.0, "moving ball"],
                               [3.0, 7.5, "sliding bar"]],
        "how_to_score": "cuts must be found within 0.2 s, gradual within 0.7 s; nothing else may be detected"},
        indent=1))
    print(f"wrote {final} and answer_key.json")


if __name__ == "__main__":
    main()
