#!/bin/bash
# Installs everything AI Watch Video needs on a Claude Code cloud machine.
#
# Best use: paste this whole file into the cloud environment's "Setup script"
# box (environment name in the title bar -> Edit -> Setup script). The setup
# script runs once, Anthropic then saves a snapshot of the machine and starts
# later sessions from it, so the tools AND the ~2.3 GB of speech models below
# are downloaded once and reused (refreshed about every 7 days, or when the
# script changes). Needs Network access "Full". Takes about 3-4 minutes.
#
# Can also be run by hand in a session:  bash tool/setup.sh
set -e

# Independent steps run side by side to stay well inside the ~5 minute
# window the environment snapshot needs.
echo "== System tools (ffmpeg; espeak-ng only for the timing test) + Python packages, in parallel =="
( if ! command -v ffmpeg >/dev/null || ! command -v espeak-ng >/dev/null; then
    apt-get update -qq && apt-get install -y -qq ffmpeg espeak-ng >/dev/null
  fi ) &
APT=$!
( pip install -q torch --index-url https://download.pytorch.org/whl/cpu && \
  pip install -q "yt-dlp[default,curl-cffi]" bgutil-ytdlp-pot-provider opencv-python-headless \
    imagehash Pillow faster-whisper numpy transformers idna certifi rapidocr_onnxruntime librosa && \
  pip install -q "av==15.1.0" ) &
PIP=$!
wait $PIP

echo "== Speech models (downloaded once; kept by the environment snapshot) =="
python3 - <<'EOF'
from faster_whisper import WhisperModel
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
WhisperModel("small", device="cpu", compute_type="int8")        # transcription
WhisperModel("medium", device="cpu", compute_type="int8")       # Frame level
Wav2Vec2Processor.from_pretrained("facebook/wav2vec2-base-960h")  # word timing
Wav2Vec2ForCTC.from_pretrained("facebook/wav2vec2-base-960h")
print("models ready")
EOF
# Face finder for the skeleton's framing (tool/skeleton.py downloads it itself if missing)
mkdir -p "$HOME/.cache/ai-watch-video"
[ -s "$HOME/.cache/ai-watch-video/yunet.onnx" ] || curl -sSL -o "$HOME/.cache/ai-watch-video/yunet.onnx" \
  https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx || true

wait $APT

echo "== YouTube 'proof of origin' token helper (used automatically by yt-dlp) =="
NODE=$(ls /opt/node22/bin/node 2>/dev/null || command -v node || true)
if [ -n "$NODE" ] && [ ! -f "$HOME/bgutil-ytdlp-pot-provider/server/build/main.js" ]; then
  git clone -q --depth 1 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git \
    "$HOME/bgutil-ytdlp-pot-provider"
  (cd "$HOME/bgutil-ytdlp-pot-provider/server" && PATH="$(dirname "$NODE"):$PATH" npm ci --silent \
     && PATH="$(dirname "$NODE"):$PATH" npx tsc)
fi
# The snapshot keeps files, not running programs, so the helper is started
# here for this session; ai_watch_video.py downloads still work without it
# for most sites.
if [ -n "$NODE" ] && ! curl -s -o /dev/null http://127.0.0.1:4416/ping; then
  # Redirect the whole launcher, not just the helper, so nothing keeps this
  # script's output open after it finishes.
  (cd "$HOME/bgutil-ytdlp-pot-provider/server" && exec setsid nohup "$NODE" build/main.js) \
    </dev/null >/tmp/bgutil.log 2>&1 &
fi

echo "== Make /ai-watch-video available in every session, whatever the project =="
# A small personal skill: when the ai-watch-video repository isn't part of a
# session, it tells Claude how to attach it, then hands over to the full menu.
mkdir -p "$HOME/.claude/skills/ai-watch-video"
cat > "$HOME/.claude/skills/ai-watch-video/SKILL.md" <<'SKILL'
---
name: ai-watch-video
description: AI Watch Video (GitHub repository pbless1000/ai-watch-video-open). Use when the user types /ai-watch-video, mentions AI Watch Video, asks Claude to watch, analyze, summarize or take notes on a video (a link or an uploaded file), or asks for one of the user's video-trained experts (/expert-...), in any session and whatever the project.
---

# AI Watch Video (loader)

1. If `/home/user/ai-watch-video/.claude/skills/ai-watch-video/SKILL.md` exists, read it and follow it. That file is the full menu; everything below is only for getting it. For an expert, follow that menu's *My experts* section: experts are files the user keeps or skills installed on their account, not part of the repository.
2. Otherwise tell the user in one line: "Loading AI Watch Video (about a minute)...". Then:
   - call the `add_repo` tool with owner `pbless1000`, repo `ai-watch-video-open`, access `read` (load it with ToolSearch if needed);
   - clone it to `/home/user/ai-watch-video` (that exact folder name), otherwise as add_repo's result says;
   - call `register_repo_root` for it, if available;
   - read `/home/user/ai-watch-video/.claude/skills/ai-watch-video/SKILL.md` and follow it, carrying over any link, file or request the user already gave.
3. You are probably inside another project. AI Watch Video watches and analyses; then hand over. Nothing made from a video is committed to the ai-watch-video repository: finished files go to the user in the chat, or into this project's own results folder if it has one. Give the exact results folder (`/home/user/ai-watch-video/watched/<slug>/`), read its README.md and the full analysis it requires, and if this project has its own content frameworks or instructions (its CLAUDE.md, skills, memory/context folders), create or recreate with those only (see MAKING-CONTENT.md, section 0, in the ai-watch-video skill).
4. If add_repo is refused, tell the user in plain words that this session can't reach the ai-watch-video-open repository, and that they can start a session with it selected, or reconnect GitHub at https://claude.ai/connect-github.
SKILL

echo "== AI Watch Video: setup done =="
