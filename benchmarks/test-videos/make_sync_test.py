#!/usr/bin/env python3
"""
Build a video with a KNOWN answer for word <-> frame timing.

A synthetic voice says short phrases ending in a colour word ("... the box is
now RED"). At the exact instant the colour word starts, a box on screen turns
that colour. Because both the audio and the pictures are generated here, the
true onset of every colour word is known to the millisecond and written to
answer_key.json.

A tool matches words to frames correctly if, for each colour word, the frame
it associates with the word shows that colour, and its word start time is
close to the true onset.

Needs: espeak-ng, ffmpeg, numpy, opencv-python-headless.
Usage: python make_sync_test.py --outdir test-videos/sync-test
"""
import argparse
import json
import subprocess
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np

SR = 22050
W, H, FPS = 640, 360, 30
DURATION = 30.0
# (true onset of the colour word in seconds, lead-in phrase, colour word, BGR)
EVENTS = [
    (2.00, "the box is now", "red", (40, 40, 220)),
    (5.40, "and next it turns", "blue", (220, 90, 30)),
    (8.10, "watch it become", "green", (60, 180, 60)),
    (11.70, "now it changes to", "yellow", (40, 220, 230)),
    (14.20, "then", "purple", (170, 50, 140)),
    (17.90, "after that it is", "orange", (30, 140, 250)),
    (21.30, "and suddenly", "white", (245, 245, 245)),
    (24.80, "finally it goes", "black", (15, 15, 15)),
]


def tts(text: str) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", f.name, text], check=True)
        with wave.open(f.name) as w:
            assert w.getframerate() == SR
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)


def trim(x: np.ndarray, thresh: float = 300.0) -> np.ndarray:
    idx = np.nonzero(np.abs(x) > thresh)[0]
    return x[idx[0]: idx[-1] + 1] if len(idx) else x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="sync-test")
    args = ap.parse_args()
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    audio = np.zeros(int(DURATION * SR), np.float32)
    key = []
    for onset, lead, word, bgr in EVENTS:
        lead_a, word_a = trim(tts(lead)), trim(tts(word))
        gap = int(0.12 * SR)                      # natural short pause before the colour word
        start_lead = int(onset * SR) - gap - len(lead_a)
        audio[start_lead:start_lead + len(lead_a)] += lead_a
        s = int(onset * SR)
        audio[s:s + len(word_a)] += word_a
        key.append({"word": word, "onset_s": onset,
                    "end_s": round(onset + len(word_a) / SR, 3),
                    "lead_in": lead, "color_bgr": list(bgr)})

    wav = out / "_audio.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.clip(audio, -32768, 32767).astype(np.int16).tobytes())

    raw = out / "_video.mp4"
    vw = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for i in range(int(DURATION * FPS)):
        t = i / FPS
        img = np.full((H, W, 3), 128, np.uint8)
        cv2.putText(img, "TIMING TEST", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (60, 60, 60), 2)
        colour = (128, 128, 128)
        for e in key:
            if t >= e["onset_s"]:
                colour = tuple(e["color_bgr"])
        cv2.rectangle(img, (220, 90), (420, 290), colour, -1)
        cv2.rectangle(img, (220, 90), (420, 290), (0, 0, 0), 2)
        vw.write(img)
    vw.release()

    final = out / "sync_test.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-i", str(wav),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", str(final)], check=True)
    raw.unlink(); wav.unlink()
    (out / "answer_key.json").write_text(json.dumps(
        {"video": final.name, "fps": FPS, "events": key,
         "how_to_score": "For each colour word: (1) |tool word start - onset_s| in ms; "
                         "(2) does the frame the tool pairs with the word show that colour?"},
        indent=1))
    print(f"wrote {final} and answer_key.json")


if __name__ == "__main__":
    main()
