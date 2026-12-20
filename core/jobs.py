import json
import threading
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
_lock = threading.Lock()


def job_dir(job_id):
    return DATA / job_id


def write_status(job_id, **fields):
    with _lock:
        folder = job_dir(job_id)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "status.json"
        data = {}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        data.update(fields)
        tmp = folder / "status.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def read_status(job_id):
    with _lock:
        path = job_dir(job_id) / "status.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))