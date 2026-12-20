import os
import sys
import json
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

load_dotenv()

# Try in order. If one is busy or missing, go to next.
# Model names change often. Check AI Studio model dropdown for current names.
MODELS = [
    "gemini-3.5-flash-lite",     # light, less crowded
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",  # alias, always points to current lite
    "gemini-3.5-flash",
    "gemini-flash-latest",       # alias, current flash
    "gemini-3.7-flash",
    "gemini-3.8-flash",          # newest, most crowded, last
]


def build_prompt(segments, count=5, min_len=20, max_len=60):
    lines = [f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in segments]
    transcript = "\n".join(lines)
    return f"""You are an expert short-form video editor (YouTube Shorts, Reels).
Below is a timestamped transcript. Pick the {count} best moments to turn into
viral vertical clips.

Rules:
- Each clip is {min_len}-{max_len} seconds long.
- Start at a natural sentence start. End at a natural sentence end.
- Prefer: strong hook in first 3 seconds, emotion, surprise, strong opinion,
  clear story or useful tip. Skip filler, intros, sponsor reads.
- Clips must not overlap.
- Use only timestamps that exist in the transcript.

Return ONLY a JSON list. Each item:
{{"start": number, "end": number, "title": "short catchy title",
  "score": number 1-100, "reason": "one sentence why"}}

Transcript:
{transcript}
"""


def ask_gemini(prompt):
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    config = types.GenerateContentConfig(response_mime_type="application/json")

    for model in MODELS:
        for attempt in range(3):
            try:
                print(f"Trying {model} (attempt {attempt + 1})...")
                response = client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
                text = response.text.strip()
                text = text.replace("```json", "").replace("```", "").strip()
                return json.loads(text)

            except errors.APIError as e:
                code = getattr(e, "code", None)
                print(f"  failed, code {code}")
                if code in (429, 500, 503):      # busy or rate limit: wait, retry
                    time.sleep(5 * (attempt + 1))
                    continue
                if code == 404:                  # model name not found: next model
                    break
                raise                            # other error (bad key etc): stop

            except json.JSONDecodeError:
                print("  bad JSON from model, retrying")
                continue

    raise RuntimeError("All models failed. Wait a few minutes and retry.")


def clean_clips(clips, video_end, min_len=15, max_len=75):
    good = []
    for c in clips:
        start, end = float(c["start"]), float(c["end"])
        if start < 0 or end > video_end + 1 or end <= start:
            continue
        if not (min_len <= end - start <= max_len):
            continue
        good.append({**c, "start": start, "end": end})
    return sorted(good, key=lambda c: c.get("score", 0), reverse=True)


def main():
    if len(sys.argv) < 2:
        print("Usage: python clip3.py <transcript_json>")
        return

    path = sys.argv[1]
    with open(path, encoding="utf-8") as f:
        segments = json.load(f)

    if len(segments) < 3:
        print("Transcript too short. Use a talking video.")
        return

    video_end = segments[-1]["end"]
    clips = ask_gemini(build_prompt(segments))
    clips = clean_clips(clips, video_end)

    out_path = path.replace("_transcript.json", "_clips.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(clips, f, ensure_ascii=False, indent=2)

    print(f"\n{len(clips)} clips picked:\n")
    for c in clips:
        print(f"  {c['start']:.0f}s - {c['end']:.0f}s | score {c.get('score')} | {c['title']}")
        print(f"     {c.get('reason')}")
    print("\nSaved:", out_path)


main()