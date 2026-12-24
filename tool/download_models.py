"""Download the speech models AI Watch Video uses (about 2.3 GB, once), so every
level, including Frame, works without internet afterwards."""
from faster_whisper import WhisperModel
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

WhisperModel("small", device="cpu", compute_type="int8")         # speech-to-text
WhisperModel("medium", device="cpu", compute_type="int8")        # Frame level's larger model
Wav2Vec2Processor.from_pretrained("facebook/wav2vec2-base-960h")  # word timing
Wav2Vec2ForCTC.from_pretrained("facebook/wav2vec2-base-960h")
print("models ready")
