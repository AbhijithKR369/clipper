import re
import subprocess
from . import config
from .facetrack import face_crop


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:40] or "clip"


def ass_time(t):
    t = max(t, 0)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def fix_word(text):
    m = re.match(r"^(\W*)(.*?)(\W*)$", text)
    pre, core, post = m.group(1), m.group(2), m.group(3)
    return pre + config.WORD_FIXES.get(core, core) + post


def get_words(transcript, start, end):
    words = []
    for seg in transcript:
        for w in seg.get("words", []):
            if w["start"] >= start - 0.05 and w["end"] <= end + 0.05:
                text = re.sub(r"[{}\\]", "", w["word"]).strip().upper()
                text = fix_word(text)
                if text:
                    words.append({"text": text,
                                  "start": w["start"] - start,
                                  "end": w["end"] - start})
    return words


def build_ass(words, ass_path, font=None):
    font_name = font or config.FONT
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font_name},{config.FONT_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,2,2,60,60,{config.CAPTION_MARGIN_V},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    n = config.WORDS_PER_GROUP
    lines = []
    for g in range(0, len(words), n):
        group = words[g:g + n]
        for i, w in enumerate(group):
            parts = []
            for j, other in enumerate(group):
                if j == i:
                    parts.append("{\\c&H00FFFF&}" + other["text"] + "{\\c&HFFFFFF&}")
                else:
                    parts.append(other["text"])
            ev_start = w["start"]
            ev_end = group[i + 1]["start"] if i + 1 < len(group) else w["end"]
            if ev_end <= ev_start:
                ev_end = ev_start + 0.2
            lines.append(
                f"Dialogue: 0,{ass_time(ev_start)},{ass_time(ev_end)},Cap,,0,0,0,,{' '.join(parts)}"
            )
    ass_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


def video_filter(mode, ass_name, track=None):
    if mode == "face" and track:
        return (
            f"[0:v]crop=w={track['crop_w']}:h=ih:x='{track['expr']}':y=0,"
            f"scale=1080:1920,subtitles={ass_name}[v]"
        )
    if mode == "blur":
        return (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=25:5[bgb];"
            "[fg]scale=1080:-2[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,subtitles={ass_name}[v]"
        )
    return f"[0:v]crop=ih*9/16:ih,scale=1080:1920,subtitles={ass_name}[v]"


def render_clip(video_path, clip, transcript, work_dir, out_path, index,
                mode="face", lang=None):
    words = get_words(transcript, clip["start"], clip["end"])
    if not words:
        raise RuntimeError("no words in clip range")

    work_dir.mkdir(parents=True, exist_ok=True)
    ass_name = f"cap_{index:02d}.ass"
    font = config.INDIC_FONT if lang in config.INDIC_LANGS else config.FONT
    build_ass(words, work_dir / ass_name, font)

    track = None
    if mode == "face":
        track = face_crop(video_path, clip["start"], clip["end"])
        if track:
            print(f"[face] clip {index}: tracking ok, {track['keyframes']} keyframes")
        else:
            print(f"[face] clip {index}: no stable face, using center crop")

    cmd = [
        "ffmpeg", "-y", "-nostdin",
        "-ss", f"{clip['start']:.2f}", "-i", str(video_path),
        "-t", f"{clip['end'] - clip['start']:.2f}",
        "-filter_complex", video_filter(mode, ass_name, track),
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        str(out_path),
    ]
    # cwd = ass folder, so subtitles filter gets plain filename (Windows path safe)
    subprocess.run(cmd, check=True, capture_output=True, cwd=str(work_dir))