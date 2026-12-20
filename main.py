import re
import uuid
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from core import jobs
from core.pipeline import run_job

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Clipper")

# Local use only. Restrict origins before publishing.
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

# One video at a time. Your RAM is tight.
executor = ThreadPoolExecutor(max_workers=1)

ID_RE = re.compile(r"^[a-f0-9]{12}$")
LANG_RE = re.compile(r"^[a-z]{2,3}$")
ALLOWED_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
MAX_UPLOAD = 4 * 1024 ** 3   # 4 GB


class JobRequest(BaseModel):
    url: str
    clips: int = Field(5, ge=1, le=10)
    language: Optional[str] = None      # "en", "hi", "ta", "ml" ... or null = auto
    mode: Literal["face", "crop", "blur"] = "face"
    min_len: int = Field(20, ge=10, le=90)
    max_len: int = Field(60, ge=15, le=180)
    tags: str = Field("", max_length=300)


def check_options(clips, min_len, max_len, language, mode):
    if not 1 <= clips <= 10:
        raise HTTPException(400, "clips must be 1-10")
    if not (10 <= min_len <= 90 and 15 <= max_len <= 180 and min_len < max_len):
        raise HTTPException(400, "bad clip length range")
    if language and not LANG_RE.match(language):
        raise HTTPException(400, "bad language code")
    if mode not in ("face", "crop", "blur"):
        raise HTTPException(400, "bad mode")


@app.get("/")
def root():
    page = WEB_DIR / "index.html"
    if not page.exists():
        raise HTTPException(404, "web/index.html not found")
    return FileResponse(page)


@app.post("/jobs")
def create_job(req: JobRequest):
    if not re.match(r"^https?://", req.url.strip()):
        raise HTTPException(400, "url must start with http:// or https://")
    check_options(req.clips, req.min_len, req.max_len, req.language, req.mode)

    job_id = uuid.uuid4().hex[:12]
    jobs.write_status(job_id, id=job_id, state="queued", message="Waiting in queue",
                      url=req.url.strip(), clips=[])
    executor.submit(run_job, job_id, req.url.strip(), count=req.clips,
                    language=req.language, mode=req.mode,
                    min_len=req.min_len, max_len=req.max_len, tags=req.tags)
    return {"id": job_id}


@app.post("/jobs/upload")
async def create_upload_job(
    file: UploadFile = File(...),
    clips: int = Form(5),
    language: str = Form(""),
    mode: str = Form("face"),
    min_len: int = Form(20),
    max_len: int = Form(60),
    tags: str = Form(""),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "file must be mp4, mov, mkv, webm or m4v")
    check_options(clips, min_len, max_len, language or None, mode)

    job_id = uuid.uuid4().hex[:12]
    folder = jobs.job_dir(job_id)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"video{ext}"

    size = 0
    too_big = False
    with open(dest, "wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD:
                too_big = True
                break
            out.write(chunk)
    if too_big:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(413, "file too big (max 4 GB)")

    jobs.write_status(job_id, id=job_id, state="queued", message="Waiting in queue",
                      url="", clips=[])
    executor.submit(run_job, job_id, None, count=clips,
                    language=language or None, mode=mode,
                    min_len=min_len, max_len=max_len, tags=tags[:300],
                    local_name=Path(file.filename).stem)
    return {"id": job_id}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    if not ID_RE.match(job_id):
        raise HTTPException(400, "bad id")
    status = jobs.read_status(job_id)
    if status is None:
        raise HTTPException(404, "job not found")
    return status


@app.get("/jobs/{job_id}/clips/{filename}")
def get_clip(job_id: str, filename: str, download: bool = False):
    if not ID_RE.match(job_id):
        raise HTTPException(400, "bad id")
    safe = filename.split("/")[-1].split("\\")[-1]
    path = jobs.job_dir(job_id) / "clips" / safe
    if not path.exists() or path.suffix != ".mp4":
        raise HTTPException(404, "clip not found")
    if download:
        return FileResponse(path, media_type="video/mp4", filename=path.name)
    return FileResponse(path, media_type="video/mp4")