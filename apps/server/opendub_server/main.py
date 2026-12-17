from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel

MAX_CONCURRENT_JOBS = int(os.getenv("OPENDUB_MAX_CONCURRENT_JOBS", "5"))
QUEUE_LIMIT = int(os.getenv("OPENDUB_QUEUE_LIMIT", "20"))
MAX_UPLOAD_BYTES = int(os.getenv("OPENDUB_MAX_UPLOAD_BYTES", str(250 * 1024 * 1024)))
UPLOAD_DIR = Path(os.getenv("OPENDUB_UPLOAD_DIR", "/tmp/opendub/uploads"))
ALLOWED_AUDIO_TYPES = {
    "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp3",
    "audio/mp4", "audio/x-m4a", "audio/aac", "audio/ogg",
    "audio/webm", "audio/flac", "application/octet-stream",
}


@dataclass
class Job:
    id: str
    filename: str
    size_bytes: int
    status: str = "queued"


class JobResponse(BaseModel):
    id: str
    filename: str
    size_bytes: int
    status: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="OpenDub API",
        version="0.1.0",
        description=(
            "Online job intake API. Speech recognition and translation "
            "workers are added in later milestones."
        ),
        lifespan=lifespan,
    )
    app.state.jobs = {}
    app.state.queue = asyncio.Queue(maxsize=QUEUE_LIMIT)
    # Serialize intake so simultaneous uploads cannot overfill the bounded queue.
    app.state.submit_lock = asyncio.Lock()

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "opendub-server"}

    @app.get("/v1/capacity")
    async def capacity(request: Request):
        return {
            "max_concurrent_jobs": MAX_CONCURRENT_JOBS,
            "queue_limit": QUEUE_LIMIT,
            "queued_jobs": request.app.state.queue.qsize(),
            "processing_jobs": 0,
        }

    @app.post("/v1/jobs", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
    async def submit_job(
        request: Request,
        audio: Annotated[UploadFile, File(description="Audio extracted from the source video")],
    ):
        if audio.content_type not in ALLOWED_AUDIO_TYPES:
            raise HTTPException(status_code=415, detail="Unsupported audio content type")

        async with request.app.state.submit_lock:
            queue = request.app.state.queue
            if queue.full():
                raise HTTPException(status_code=429, detail="OpenDub queue is full; try again later")

            job_id = str(uuid.uuid4())
            safe_suffix = Path(audio.filename or "audio.bin").suffix[:12]
            destination = UPLOAD_DIR / f"{job_id}{safe_suffix}"
            size = 0
            try:
                with destination.open("wb") as output:
                    while chunk := await audio.read(1024 * 1024):
                        size += len(chunk)
                        if size > MAX_UPLOAD_BYTES:
                            raise HTTPException(
                                status_code=413,
                                detail="Audio file exceeds the upload limit",
                            )
                        output.write(chunk)
            except Exception:
                destination.unlink(missing_ok=True)
                raise
            finally:
                await audio.close()

            job = Job(
                id=job_id,
                filename=Path(audio.filename or "audio").name,
                size_bytes=size,
            )
            request.app.state.jobs[job_id] = job
            queue.put_nowait(job_id)
            return JobResponse(**asdict(job))

    @app.get("/v1/jobs/{job_id}", response_model=JobResponse)
    async def get_job(request: Request, job_id: str):
        job = request.app.state.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return JobResponse(**asdict(job))

    return app


app = create_app()
