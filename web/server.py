"""FastAPI service: upload a deck, get the one-page investor summary.

Analysis takes a minute or two, which is longer than a proxy will happily hold
a response open for. So the upload starts a background job and returns an id;
the browser polls for status and then downloads the PDF. Jobs live in memory,
which is why the deployment runs a single replica.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.analysis.llm_client import LLMError
from app.config import SUPPORTED_SUFFIXES, EmailSettings, Settings
from app.ingestion.errors import IngestionError
from app.output.docx_generator import RenderError
from app.pipeline import run, slug
from app.utils.logging import configure, get_logger
from web.pages import page_html

configure(Settings.from_env().log_level)
log = get_logger("web")

app = FastAPI(title="Investor Deal Summary", docs_url=None, redoc_url=None)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

MAX_UPLOAD_MB = 32
CHUNK = 1024 * 1024
JOB_TTL_SECONDS = 3600


@dataclass
class Job:
    id: str
    filename: str
    status: str = "queued"  # queued | running | done | error
    message: str = ""
    created_at: float = field(default_factory=time.time)
    workdir: Optional[Path] = None
    doc_path: Optional[Path] = None
    json_path: Optional[Path] = None
    company: str = ""
    slots: str = ""
    cost: float = 0.0
    flagged: int = 0
    archetypes: list = field(default_factory=list)
    email: str = ""

    def public(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "message": self.message,
            "filename": self.filename,
            "company": self.company,
            "slots": self.slots,
            "cost": round(self.cost, 3),
            "flagged": self.flagged,
            "archetypes": self.archetypes,
            "email": self.email,
        }


_jobs: Dict[str, Job] = {}
_lock = threading.Lock()


def _settings() -> Settings:
    return Settings.from_env()


# ----------------------------------------------------------------------
@app.get("/health")
def health() -> JSONResponse:
    """Liveness for the platform health check. Never touches either API."""
    email = EmailSettings.from_env()
    return JSONResponse(
        {
            "status": "ok",
            "api_key_configured": bool(_settings().api_key),
            "email_configured": email.enabled and email.available,
            "email_to": email.default_to if email.enabled else "",
        }
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Browsers request this path directly, regardless of the link tags."""
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    """The upload page, told the truth about what this service accepts and does."""
    return HTMLResponse(
        page_html(
            configured=bool(_settings().api_key),
            max_upload_mb=MAX_UPLOAD_MB,
            email=EmailSettings.from_env(),
        )
    )


@app.post("/analyze")
async def analyze_upload(
    background: BackgroundTasks, deck: UploadFile = File(...)
) -> JSONResponse:
    settings = _settings()
    if not settings.api_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "The service has no ANTHROPIC_API_KEY configured. Set it in the "
                "Railway service variables and redeploy."
            ),
        )

    name = Path(deck.filename or "deck").name
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix or name}'. "
            f"Supported: {', '.join(SUPPORTED_SUFFIXES)}.",
        )

    workdir = Path(tempfile.mkdtemp(prefix="onepager_"))
    target = workdir / name
    written = 0
    try:
        with target.open("wb") as handle:
            while chunk := await deck.read(CHUNK):
                written += len(chunk)
                if written > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds the {MAX_UPLOAD_MB} MB upload limit.",
                    )
                handle.write(chunk)
    except HTTPException:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    finally:
        await deck.close()

    if written == 0:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    job = Job(id=uuid.uuid4().hex[:12], filename=name, workdir=workdir)
    with _lock:
        _jobs[job.id] = job
    background.add_task(_process, job, target, settings)
    _reap()
    return JSONResponse(job.public(), status_code=202)


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> JSONResponse:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown or expired job.")
    return JSONResponse(job.public())


@app.get("/jobs/{job_id}/docx")
def job_docx(job_id: str) -> FileResponse:
    job = _require_done(job_id)
    if job.doc_path is None or not job.doc_path.exists():
        raise HTTPException(status_code=404, detail="The document is no longer available.")
    return FileResponse(
        job.doc_path,
        media_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        filename=job.doc_path.name,
    )


@app.get("/jobs/{job_id}/json")
def job_json(job_id: str) -> FileResponse:
    job = _require_done(job_id)
    if job.json_path is None or not job.json_path.exists():
        raise HTTPException(status_code=404, detail="The JSON is no longer available.")
    return FileResponse(
        job.json_path, media_type="application/json", filename=job.json_path.name
    )


def _require_done(job_id: str) -> Job:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown or expired job.")
    if job.status != "done":
        raise HTTPException(status_code=409, detail=f"Job is {job.status}.")
    return job


# ----------------------------------------------------------------------
def _process(job: Job, deck_path: Path, settings: Settings) -> None:
    job.status = "running"
    job.message = "Reading the deck..."
    try:
        result = run(
            deck_path,
            job.workdir,
            settings=settings,
            write_json=True,
            basename=slug(Path(job.filename).stem),
        )
    except IngestionError as exc:
        _fail(job, f"Could not read the deck: {exc}")
        return
    except LLMError as exc:
        _fail(job, f"Analysis failed: {exc}")
        return
    except RenderError as exc:
        _fail(job, f"Could not render the document: {exc}")
        return
    except Exception as exc:  # noqa: BLE001 - a worker thread must never die silently
        log.exception("unexpected failure in job %s", job.id)
        _fail(job, f"Unexpected error: {exc}")
        return

    analysis = result.analysis
    job.doc_path = result.doc_path
    job.json_path = result.json_path
    job.company = analysis.display_name()
    job.slots = f"{len(analysis.vignettes)} vignettes"
    job.archetypes = [v.title for v in analysis.vignettes]
    job.cost = analysis.provenance.estimated_cost_usd
    job.flagged = len(analysis.low_confidence())
    job.email = result.email.summary()
    job.status = "done"
    job.message = "Ready."
    log.info("job %s done: %s", job.id, job.company)


def _fail(job: Job, message: str) -> None:
    job.status = "error"
    job.message = message
    log.warning("job %s failed: %s", job.id, message)


def _reap() -> None:
    """Drop expired jobs and their temporary directories."""
    cutoff = time.time() - JOB_TTL_SECONDS
    with _lock:
        expired = [j for j in _jobs.values() if j.created_at < cutoff]
        for job in expired:
            _jobs.pop(job.id, None)
    for job in expired:
        if job.workdir:
            shutil.rmtree(job.workdir, ignore_errors=True)
