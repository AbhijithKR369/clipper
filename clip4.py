import sys
import os
import json
import re
import subprocess


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:40]


def cut_clip(video, start, end, out_path, mode="blur"):
    duration = end - start

    if mode == "crop":
        # center crop, fills screen, cut left/right sides
        fc = "[0:v]crop=ih*9/16:ih,scale=1080:1920[v]"
    else:
        # blur: full video in middle, blurred copy as background
        fc = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=25:5[bgb];"
            "[fg]scale=1080:-2[fgs];"
            "[bgb][fgs]overlay=(W-w)/2:(H-h)/2[v]"
        )

    cmd = [
        "ffmpeg", "-y", "-nostdin",
        "-ss", f"{start:.2f}",
        "-i", video,
        "-t", f"{duration:.2f}",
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
    if len(sys.argv) < 3:
        print('Usage: python clip4.py <video.mp4> <clips.json> [blur|crop]')
        return

    video = sys.argv[1]
    clips_path = sys.argv[2]
    mode = sys.argv[3] if len(sys.argv) > 3 else "blur"

    with open(clips_path, encoding="utf-8") as f:
        clips = json.load(f)

    os.makedirs("output", exist_ok=True)

    for i, c in enumerate(clips, start=1):
        name = f"{i:02d}_{safe_name(c['title'])}.mp4"
        out_path = os.path.join("output", name)
        print(f"Cutting {i}/{len(clips)}: {c['title']} ({c['start']:.0f}s-{c['end']:.0f}s)")
        try:
            cut_clip(video, c["start"], c["end"], out_path, mode)
            print("  saved:", out_path)
        except subprocess.CalledProcessError as e:
            print("  ffmpeg failed:")
            print(e.stderr.decode(errors="ignore")[-800:])


main()