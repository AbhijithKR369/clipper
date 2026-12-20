import sys
import yt_dlp


def download_video(url):
    options = {
        "format": "bestvideo[height<=1080]+bestaudio/best",
        "outtmpl": "work/%(id)s.%(ext)s",
        "merge_output_format": "mp4",
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
    return info


def get_top_moments(info, count=5):
    heatmap = info.get("heatmap")
    if not heatmap:
        return []
    best = sorted(heatmap, key=lambda h: h["value"], reverse=True)
    return best[:count]


def main():
    if len(sys.argv) < 2:
        print("Usage: python clip1.py <youtube_url>")
        return

    url = sys.argv[1]
    info = download_video(url)

    print("\nTitle:", info.get("title"))
    print("Duration (sec):", info.get("duration"))

    moments = get_top_moments(info)
    if not moments:
        print("No 'most replayed' data for this video.")
    else:
        print("\nMost replayed moments:")
        for m in moments:
            print(f"  {m['start_time']:.0f}s to {m['end_time']:.0f}s  (score {m['value']:.2f})")


main()