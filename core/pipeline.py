import json
import traceback
from . import jobs
from .download import download_video, probe_local
from .transcribe import transcribe
from .llm import pick_clips, make_posts
from .render import render_clip, safe_name


def run_job(job_id, url=None, count=5, language=None, mode="face",
            min_len=20, max_len=60, tags="", local_name=None):
    try:
        folder = jobs.job_dir(job_id)

        if url:
            jobs.write_status(job_id, state="downloading", message="Downloading video")
            info = download_video(url, folder)
        else:
            video = next((p for p in folder.glob("video.*")), None)
            if video is None:
                raise RuntimeError("Uploaded file missing")
            info = probe_local(video, local_name or video.stem)
        jobs.write_status(job_id, title=info["title"], duration=info["duration"])

        jobs.write_status(job_id, state="transcribing", message="Transcribing audio")
        transcript, lang = transcribe(info["path"], language=language, hint=info["title"])
        (folder / "transcript.json").write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")

        jobs.write_status(job_id, state="picking", message="AI is picking best moments")
        clips = pick_clips(transcript, info["heatmap"], count, min_len, max_len)
        (folder / "clips.json").write_text(
            json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")

        jobs.write_status(job_id, state="picking", message="Writing captions and hashtags")
        posts = make_posts(clips, tags)

        out_dir = folder / "clips"
        out_dir.mkdir(exist_ok=True)
        done = []
        for i, c in enumerate(clips, start=1):
            jobs.write_status(job_id, state="rendering",
                              message=f"Rendering clip {i}/{len(clips)}", clips=done)
            name = f"{i:02d}_{safe_name(c['title'])}.mp4"
            try:
                render_clip(info["path"], c, transcript, folder / "ass",
                            out_dir / name, i, mode, lang)
                done.append({**c, "file": name, **posts[i - 1]})
            except Exception as e:
                print(f"[render] clip {i} failed: {e}")

        if not done:
            raise RuntimeError("No clip could be rendered")
        jobs.write_status(job_id, state="done", message="Finished", clips=done)

    except Exception as e:
        traceback.print_exc()
        jobs.write_status(job_id, state="error", message=str(e))