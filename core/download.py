import subprocess
import yt_dlp
from . import config


def download_video(url, folder):
    folder.mkdir(parents=True, exist_ok=True)
    h = config.MAX_HEIGHT
    options = {
        "format": f"bv*[height<={h}][protocol!*=m3u8]+ba[protocol!*=m3u8]/b[height<={h}]",
        "outtmpl": str(folder / "video.%(ext)s"),
        "merge_output_format": "mp4",
        "concurrent_fragment_downloads": 8,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)

    video = None
    for p in folder.glob("video.*"):
        if p.suffix.lower() in (".mp4", ".mkv", ".webm"):
            video = p
            break
    if video is None:
        raise RuntimeError("Download finished but video file not found")

    return {
        "path": video,
        "title": info.get("title", ""),
        "duration": info.get("duration", 0),
        "heatmap": info.get("heatmap") or [],
    }


def probe_local(path, title):
    """Info for an uploaded file. No YouTube heatmap available."""
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
           "-of", "default=nw=1:nk=1", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        duration = float(result.stdout.strip())
    except ValueError:
        raise RuntimeError("Could not read this file. Is it a valid video?")
    return {"path": path, "title": title, "duration": duration, "heatmap": []}