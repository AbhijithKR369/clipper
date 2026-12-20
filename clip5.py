import sys
import os
import json
import re
import subprocess

FONT = "Arial"        # if ugly or missing, try "Segoe UI Black" or "Impact"
FONT_SIZE = 88
WORDS_PER_GROUP = 3


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:40]


def ass_time(t):
    t = max(t, 0)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def get_words(transcript, start, end):
    words = []
    for seg in transcript:
        for w in seg.get("words", []):
            if w["start"] >= start - 0.05 and w["end"] <= end + 0.05:
                text = re.sub(r"[{}\\]", "", w["word"]).strip().upper()
                if text:
                    words.append({"text": text,
                                  "start": w["start"] - start,
                                  "end": w["end"] - start})
    return words


def build_ass(words, ass_path):
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},{FONT_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,2,2,60,60,520,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for g in range(0, len(words), WORDS_PER_GROUP):
        group = words[g:g + WORDS_PER_GROUP]
        for i, w in enumerate(group):
            # show whole group, current word yellow
            parts = []
            for j, other in enumerate(group):
                if j == i:
                    parts.append("{\\c&H00FFFF&}" + other["text"] + "{\\c&HFFFFFF&}")
                else:
                    parts.append(other["text"])
            text = " ".join(parts)
            ev_start = w["start"]
            ev_end = group[i + 1]["start"] if i + 1 < len(group) else w["end"]
            if ev_end <= ev_start:
                ev_end = ev_start + 0.2
            lines.append(f"Dialogue: 0,{ass_time(ev_start)},{ass_time(ev_end)},Cap,,0,0,0,,{text}")

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")


def cut_with_captions(video, start, end, ass_rel, out_path, mode):
    if mode == "blur":
        fc = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=25:5[bgb];"
            "[fg]scale=1080:-2[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,subtitles={ass_rel}[v]"
        )
    else:
        fc = f"[0:v]crop=ih*9/16:ih,scale=1080:1920,subtitles={ass_rel}[v]"

    cmd = [
        "ffmpeg", "-y", "-nostdin",
        "-ss", f"{start:.2f}", "-i", video,
        "-t", f"{end - start:.2f}",
        "-filter_complex", fc,
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        out_path,
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def main():
    if len(sys.argv) < 4:
        print("Usage: python clip5.py <video.mp4> <transcript.json> <clips.json> [crop|blur]")
        return

    video, transcript_path, clips_path = sys.argv[1], sys.argv[2], sys.argv[3]
    mode = sys.argv[4] if len(sys.argv) > 4 else "crop"

    with open(transcript_path, encoding="utf-8") as f:
        transcript = json.load(f)
    with open(clips_path, encoding="utf-8") as f:
        clips = json.load(f)

    os.makedirs("final", exist_ok=True)
    os.makedirs("work/ass", exist_ok=True)

    for i, c in enumerate(clips, start=1):
        words = get_words(transcript, c["start"], c["end"])
        print(f"Clip {i}/{len(clips)}: {c['title']} ({len(words)} words)")
        if not words:
            print("  no words found, skipping")
            continue

        ass_rel = f"work/ass/cap_{i:02d}.ass"      # relative path, forward slashes
        build_ass(words, ass_rel)

        out_path = os.path.join("final", f"{i:02d}_{safe_name(c['title'])}.mp4")
        try:
            cut_with_captions(video, c["start"], c["end"], ass_rel, out_path, mode)
            print("  saved:", out_path)
        except subprocess.CalledProcessError as e:
            print("  ffmpeg failed:")
            print(e.stderr.decode(errors="ignore")[-1000:])


main()