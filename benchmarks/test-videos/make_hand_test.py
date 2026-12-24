#!/usr/bin/env python3
"""
Build a video with KNOWN small movements on a grainy, flickering still scene,
to test whether pictures are taken at the right moments.

  3.0 s  a "hand" (70x50 block, 1.5% of the picture) appears and slides right
  4.5 s  it vanishes
  7.0 s  a small object (36x36, 0.6% of the picture) appears and moves
  7.6 s  it vanishes
  9.03 s a white dot flashes for just 2 frames (about 0.07 s)

answer_key.json lists these moments. A tool passes an event if it keeps a
picture within 0.25 s after it; where the key gives a "look" box, that picture
must also actually show the object (checked by colour).
Usage: python make_hand_test.py --outdir test-videos/hand-test
"""
import argparse, json, subprocess
from pathlib import Path
import cv2, numpy as np

W, H, FPS, DUR = 640, 360, 30, 10.0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--outdir", default="hand-test")
    out = Path(ap.parse_args().outdir); out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    bg = np.full((H, W, 3), 150, np.uint8)
    cv2.rectangle(bg, (40, 40), (300, 300), (90, 90, 90), -1)
    cv2.putText(bg, "STILL SCENE", (330, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (40, 40, 40), 3)
    raw = out / "_raw.mp4"
    vw = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for i in range(int(DUR * FPS)):
        t = i / FPS
        f = bg.astype(np.int16) + int(3 * np.sin(t * 7))                     # flicker
        if 3.0 <= t < 4.5:
            x = int(380 + (t - 3.0) * 120); cv2.rectangle(f, (x, 250), (x + 70, 300), (230, 200, 180), -1)
        if 7.0 <= t < 7.6:
            x = int(100 + (t - 7.0) * 150); cv2.rectangle(f, (x, 60), (x + 36, 96), (20, 20, 200), -1)
        if i in (271, 272):  # 9.033 s and 9.067 s: a 2-frame flash
            cv2.circle(f, (500, 100), 22, (255, 255, 255), -1)
        f += rng.normal(0, 6, f.shape).astype(np.int16)                      # grain
        vw.write(np.clip(f, 0, 255).astype(np.uint8))
    vw.release()
    final = out / "hand_test.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(final)], check=True)
    raw.unlink()
    (out / "answer_key.json").write_text(json.dumps({"video": final.name, "events": [
        {"t": 3.0, "what": "hand appears", "look": {"box": [385, 255, 445, 295], "bgr": [230, 200, 180]}},
        {"t": 4.5, "what": "hand vanishes"},
        {"t": 7.0, "what": "small object appears", "look": {"box": [104, 64, 132, 92], "bgr": [20, 20, 200]}},
        {"t": 7.6, "what": "small object vanishes"},
        {"t": 9.033, "what": "very quick flash (2 frames)", "look": {"box": [490, 90, 510, 110], "bgr": [255, 255, 255]}}],
        "how_to_score": "an event passes if a kept picture is within 0.25 s after it and, where a look box "
                        "is given, that picture shows the object (every colour channel within 40)"}, indent=1))
    print(f"wrote {final}")


if __name__ == "__main__":
    main()
