import sys
from core import jobs
from core.render import render_clip, safe_name
import json


def main():
    if len(sys.argv) < 2:
        print("Usage: python rerender.py <job_id> [face|crop|blur]")
        return

    job_id = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "face"

    folder = jobs.job_dir(job_id)
    video = next(p for p in folder.glob("video.*") if p.suffix.lower() in (".mp4", ".mkv", ".webm"))
    transcript = json.loads((folder / "transcript.json").read_text(encoding="utf-8"))
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))

    out_dir = folder / f"clips_{mode}"
    out_dir.mkdir(exist_ok=True)

    for i, c in enumerate(clips, start=1):
        name = f"{i:02d}_{safe_name(c['title'])}.mp4"
        print(f"Clip {i}/{len(clips)}: {c['title']}")
        try:
            render_clip(video, c, transcript, folder / "ass", out_dir / name, i, mode)
            print("  saved:", out_dir / name)
        except Exception as e:
            print("  failed:", getattr(e, "stderr", b"").decode(errors="ignore")[-600:] or e)


main()