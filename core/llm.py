import os
import json
import time
from dotenv import load_dotenv

load_dotenv()

# Tried in order. First that answers wins. Check names with list_models.py
GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash",
    "gemini-flash-latest",
    "gemini-3.8-flash",
]
# Check current names at console.groq.com/docs/models
GROQ_MODELS = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]


def _peaks_text(heatmap, n=6):
    if not heatmap:
        return "No replay data available."
    best = sorted(heatmap, key=lambda h: h["value"], reverse=True)[:n]
    return ", ".join(f"{h['start_time']:.0f}-{h['end_time']:.0f}s" for h in best)


def build_prompt(segments, heatmap, count=5, min_len=20, max_len=60):
    lines = [f"[{s['start']:.0f}-{s['end']:.0f}] {s['text']}" for s in segments]
    transcript = "\n".join(lines)
    return f"""You are an expert short-form video editor (YouTube Shorts, Reels).
Below is a timestamped transcript. Pick the {count} best moments for viral vertical clips.

Viewer replay peaks (hint only, intro peaks are common, do not pick blindly): {_peaks_text(heatmap)}

Rules:
- Each clip is {min_len}-{max_len} seconds long.
- Start at a natural sentence start. End at a natural sentence end.
- Prefer: strong hook in first 3 seconds, emotion, surprise, strong opinion,
  clear story or useful tip. Skip filler, sponsor reads, outros.
- Clips must not overlap.
- Use only timestamps that exist in the transcript.
- The title must only describe what the transcript actually says.

Return ONLY a JSON object like:
{{"clips": [{{"start": 12.0, "end": 45.0, "title": "short catchy title",
  "score": 90, "reason": "one sentence why"}}]}}

Transcript:
{transcript}
"""


def _call_gemini(model, prompt):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    r = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return r.text


def _call_groq(model, prompt):
    from groq import Groq
    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    r = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.3,
    )
    return r.choices[0].message.content


def _parse(text, key="clips"):
    text = text.strip().replace("```json", "").replace("```", "").strip()
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get(key, [])
    return data


def _code(e):
    c = getattr(e, "code", None) or getattr(e, "status_code", None)
    return c if isinstance(c, int) else None


def _routes():
    routes = []
    if os.getenv("GEMINI_API_KEY"):
        routes += [("gemini", m, _call_gemini) for m in GEMINI_MODELS]
    if os.getenv("GROQ_API_KEY"):
        routes += [("groq", m, _call_groq) for m in GROQ_MODELS]
    return routes


def ask_llm(prompt, key="clips"):
    routes = _routes()
    if not routes:
        raise RuntimeError("No API keys found in .env")

    for provider, model, fn in routes:
        for attempt in range(2):
            try:
                print(f"[llm] {provider}/{model} attempt {attempt + 1}")
                return _parse(fn(model, prompt), key)
            except json.JSONDecodeError:
                print("  bad JSON, retry")
            except Exception as e:
                code = _code(e)
                print(f"  failed ({code or type(e).__name__})")
                if code in (429, 500, 503):
                    time.sleep(3 * (attempt + 1))
                    continue
                break   # 404, 401, other: next model
    raise RuntimeError("All AI providers failed. Wait a few minutes and retry.")


def clean_clips(clips, video_end, min_len=15, max_len=75):
    valid = []
    for c in clips:
        try:
            start, end = float(c["start"]), float(c["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if start < 0 or end > video_end + 1 or end <= start:
            continue
        if not (min_len <= end - start <= max_len):
            continue
        valid.append({
            "start": start, "end": end,
            "title": str(c.get("title", "clip")),
            "score": c.get("score", 0),
            "reason": str(c.get("reason", "")),
        })

    valid.sort(key=lambda c: c["score"] or 0, reverse=True)
    kept = []
    for c in valid:   # drop overlaps, keep higher score
        if all(c["end"] <= k["start"] or c["start"] >= k["end"] for k in kept):
            kept.append(c)
    return kept


def pick_clips(segments, heatmap, count=5, min_len=20, max_len=60):
    if len(segments) < 3:
        raise RuntimeError("Transcript too short. Video needs clear speech.")
    video_end = segments[-1]["end"]
    raw = ask_llm(build_prompt(segments, heatmap, count, min_len, max_len))
    # small tolerance: AI timing is not exact
    clips = clean_clips(raw, video_end, max(5, min_len - 5), max_len + 10)
    if not clips:
        raise RuntimeError("AI returned no usable clips. Retry.")
    return clips


def _hashtag(h):
    h = str(h).strip()
    if not h or " " in h or len(h) > 40:
        return None
    return h if h.startswith("#") else "#" + h


def make_posts(clips, required_tags=""):
    """Caption + hashtags per clip. Required tags always included. Never raises."""
    required = [t for t in (_hashtag(x) for x in required_tags.replace(",", " ").split()) if t]
    posts = [{"caption": c["title"], "hashtags": list(required)} for c in clips]

    try:
        items = [{"index": i, "title": c["title"], "about": c["reason"]}
                 for i, c in enumerate(clips)]
        prompt = (
            "Write a short engaging caption (max 100 characters) and 5 relevant "
            "hashtags for each short video clip below. Do not invent facts.\n"
            'Return ONLY JSON: {"posts": [{"index": 0, "caption": "...", '
            '"hashtags": ["#one", "#two"]}]}\n\n'
            + json.dumps(items, ensure_ascii=False)
        )
        data = ask_llm(prompt, key="posts")
        for item in data:
            i = int(item["index"])
            if not 0 <= i < len(posts):
                continue
            extra = [t for t in (_hashtag(x) for x in item.get("hashtags", [])) if t]
            seen, merged = set(), []
            for t in required + extra:       # required tags first
                if t.lower() not in seen:
                    seen.add(t.lower())
                    merged.append(t)
            posts[i] = {
                "caption": str(item.get("caption", clips[i]["title"]))[:150],
                "hashtags": merged[:12],
            }
    except Exception as e:
        print("[posts] skipped:", e)
    return posts