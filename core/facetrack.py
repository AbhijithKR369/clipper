import cv2

_cascade = None


def _get_cascade():
    global _cascade
    if _cascade is None:
        path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        _cascade = cv2.CascadeClassifier(path)
        if _cascade.empty():
            raise RuntimeError("Face detector file not found")
    return _cascade


def _detect(frame, width):
    """Return pixel x-center of biggest face, or None."""
    scale = 480 / width if width > 480 else 1.0
    small = cv2.resize(frame, None, fx=scale, fy=scale) if scale != 1.0 else frame
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    faces = _get_cascade().detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=6, minSize=(24, 24)
    )
    if len(faces) == 0:
        return None
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    return (x + w / 2) / scale


def _sample(video_path, start, end, per_sec=4):
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)

    step = max(1, int(round(fps / per_sec)))
    total = int((end - start) * fps)
    samples = []
    for i in range(total):
        if not cap.grab():
            break
        if i % step == 0:
            ok, frame = cap.retrieve()
            if ok:
                samples.append((i / fps, _detect(frame, W)))
    cap.release()
    return W, H, samples


def _median(values):
    s = sorted(values)
    return s[len(s) // 2]


def face_crop(video_path, start, end):
    """
    Return {"crop_w", "expr", "keyframes"} for ffmpeg crop filter,
    or None if no usable faces (caller falls back to center crop).
    """
    res = _sample(video_path, start, end)
    if not res:
        return None
    W, H, samples = res

    cw = int(H * 9 / 16) // 2 * 2
    if cw >= W or not samples:
        return None

    found = [(t, cx) for t, cx in samples if cx is not None]
    if len(found) < max(3, 0.2 * len(samples)):
        return None

    # one keyframe per second: median face position in that second
    n = int(end - start) + 1
    raw = []
    for k in range(n + 1):
        near = [cx for t, cx in found if k - 0.5 <= t <= k + 0.5]
        raw.append(_median(near) if near else None)

    # fill gaps with nearest known value
    known = [v for v in raw if v is not None]
    filled, last = [], known[0]
    for v in raw:
        last = v if v is not None else last
        filled.append(last)

    # kill one-off outliers
    smooth = [filled[0]]
    for i in range(1, len(filled) - 1):
        smooth.append(_median(filled[i - 1:i + 2]))
    smooth.append(filled[-1])

    # face center -> crop left edge, kept inside frame
    xs = [int(min(max(c - cw / 2, 0), W - cw)) for c in smooth]

    # dead zone: ignore small moves, camera stays steady
    held = [xs[0]]
    for x in xs[1:]:
        held.append(x if abs(x - held[-1]) > 0.12 * cw else held[-1])

    # keep only keyframes where value changes
    keep = []
    for i, x in enumerate(held):
        if i == 0 or i == len(held) - 1 or x != held[i - 1] or x != held[i + 1]:
            keep.append((i, x))

    # build ffmpeg expression: linear move between keyframes
    expr = str(keep[-1][1])
    for j in range(len(keep) - 2, -1, -1):
        (t0, x0), (t1, x1) = keep[j], keep[j + 1]
        if x0 == x1:
            seg = str(x0)
        else:
            seg = f"{x0}+({x1}-{x0})*(t-{t0})/{t1 - t0}"
        expr = f"if(lt(t,{t1}),{seg},{expr})"

    return {"crop_w": cw, "expr": expr, "keyframes": len(keep)}