"""FastAPI-приложение: HTTP API сервиса + отдача статического UI."""
from datetime import datetime

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, stats, storage
from .downloader import NSK, JobManager

app = FastAPI(title="Сервис скачивания и анализа файлов")
storage.init_db()
manager = JobManager()


def _fmt_nsk(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone(NSK).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return iso


# ----------------------------- модели запросов -----------------------------
class StartRequest(BaseModel):
    candidate_id: str | None = None


class StatsRequest(BaseModel):
    candidate_id: str | None = None
    scope: str = "selected"  # "selected" | "all"
    names: list[str] = []


def _resolve_cid(candidate_id: str | None) -> str:
    cid = (candidate_id or "").strip()
    return cid or manager.last_candidate_id or config.DEFAULT_CANDIDATE_ID


# ----------------------------- служебные ручки -----------------------------
@app.get("/api/config")
def get_config():
    return {"default_candidate_id": config.DEFAULT_CANDIDATE_ID}


@app.post("/api/start")
async def start_download(req: StartRequest):
    cid = (req.candidate_id or config.DEFAULT_CANDIDATE_ID).strip() or config.DEFAULT_CANDIDATE_ID
    job = await manager.start(cid)
    return job.snapshot()


@app.get("/api/status")
def status():
    if manager.job is None:
        return {"status": "idle", "candidate_id": manager.last_candidate_id}
    snap = manager.job.snapshot()
    snap["stored_total"] = storage.count_files(manager.job.candidate_id)
    return snap


@app.get("/api/files")
def list_files(
    candidate_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    sort: str = Query("desc", pattern="^(asc|desc)$"),
):
    cid = _resolve_cid(candidate_id)
    items, total = storage.list_files(cid, page, page_size, sort)
    for it in items:
        it["downloaded_at_nsk"] = _fmt_nsk(it["downloaded_at"])
    pages = (total + page_size - 1) // page_size if total else 0
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "sort": sort,
        "candidate_id": cid,
    }


@app.post("/api/stats")
def compute_stats(req: StatsRequest):
    cid = _resolve_cid(req.candidate_id)
    if req.scope == "all":
        rows = storage.get_contents(cid)
    else:
        rows = storage.get_contents(cid, req.names)
    return stats.compute(rows)


# ----------------------------- статический UI ------------------------------
@app.get("/")
def index():
    return FileResponse(config.STATIC_DIR / "index.html")


@app.get("/files")
def files_page():
    return FileResponse(config.STATIC_DIR / "files.html")


app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
