import sys
import json
import subprocess
import numpy as np
from faster_whisper import WhisperModel


def load_audio(path):
    """Use ffmpeg to get 16kHz mono audio as numpy array."""
    cmd = [
        "ffmpeg", "-nostdin", "-i", path,
        "-vn", "-ac", "1", "-ar", "16000",
        "-f", "s16le", "-",
    ]
    result = subprocess.run(cmd, capture_output=True, check=True)
    audio = np.frombuffer(result.stdout, np.int16).astype(np.float32) / 32768.0
    return audio


def transcribe(video_path, model_size="base"):
    model = WhisperModel(model_size, device="cpu", compute_type="int8")

    audio = load_audio(video_path)
    print(f"Audio loaded: {len(audio) / 16000:.0f} sec")

    segments, info = model.transcribe(
        audio,
        word_timestamps=True,
        vad_filter=True,
    )
    print("Detected language:", info.language)

    result = []
    for seg in segments:
        print(f"[{seg.start:7.1f} - {seg.end:7.1f}] {seg.text.strip()}")
        result.append({
            "start": seg.start,
            "end": seg.end,
            "text": seg.text.strip(),
            "words": [
                {"word": w.word, "start": w.start, "end": w.end}
                for w in (seg.words or [])
            ],
        })
    return result


def main():
    if len(sys.argv) < 2:
        print("Usage: python clip2.py <video_path>")
        return

    video_path = sys.argv[1]
    segments = transcribe(video_path)

    out_path = video_path.rsplit(".", 1)[0] + "_transcript.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(segments, f, ensure_ascii=False, indent=2)
    print("\nSaved:", out_path)


main()