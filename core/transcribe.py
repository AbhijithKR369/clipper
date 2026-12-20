import subprocess
import numpy as np
from faster_whisper import WhisperModel
from . import config

_model = None


def _get_model():
    global _model
    if _model is None:
        _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    return _model


def load_audio(path):
    cmd = [
        "ffmpeg", "-nostdin", "-i", str(path),
        "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-",
    ]
    result = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(result.stdout, np.int16).astype(np.float32) / 32768.0


def transcribe(video_path, language=None, hint=None):
    """hint = video title. Helps Whisper spell names and rare words."""
    model = _get_model()
    audio = load_audio(video_path)
    segments, info = model.transcribe(
        audio,
        language=language,
        initial_prompt=hint,
        word_timestamps=True,
        vad_filter=True,
    )
    out = []
    for seg in segments:
        out.append({
            "start": seg.start,
            "end": seg.end,
            "text": seg.text.strip(),
            "words": [
                {"word": w.word, "start": w.start, "end": w.end}
                for w in (seg.words or [])
            ],
        })
    return out, info.language