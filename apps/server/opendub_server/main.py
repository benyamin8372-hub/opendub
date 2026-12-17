from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status, Response
from pydantic import BaseModel

from opendub_server.transcription import transcribe_audio
from opendub_server.translation import translate_transcript
from opendub_server.subtitles import render_subtitles

MAX_CONCURRENT_JOBS = max(1, int(os.getenv("OPENDUB_MAX_CONCURRENT_JOBS", "5")))
QUEUE_LIMIT = max(1, int(os.getenv("OPENDUB_QUEUE_LIMIT", "20")))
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
    audio_path: str
    status: str = "queued"
    transcript: dict | None = None
    error: str | None = None


class JobResponse(BaseModel):
    id: str
    filename: str
    size_bytes: int
    status: str
    transcript: dict | None = None
    error: str | None = None


def serialize_job(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        filename=job.filename,
        size_bytes=job.size_bytes,
        status=job.status,
        transcript=job.transcript,
        error=job.error,
    )


def process_audio(audio_path: str) -> dict:
    """Run speech recognition, then translate each segment to Persian."""
    transcript = transcribe_audio(Path(audio_path))
    return translate_transcript(transcript)


async def transcription_worker(app: FastAPI) -> None:
    queue = app.state.queue
    while True:
        job_id = await queue.get()
        job = app.state.jobs.get(job_id)
        if job is None:
            queue.task_done()
            continue
        job.status = "processing"
        app.state.processing_jobs += 1
        try:
            job.transcript = await asyncio.to_thread(process_audio, job.audio_path)
            job.status = "completed"
        except Exception:
            job.status = "failed"
            job.error = "Audio processing failed. Please retry the job."
        finally:
            Path(job.audio_path).unlink(missing_ok=True)
            app.state.processing_jobs -= 1
            queue.task_done()


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    app.state.worker_tasks = [
        asyncio.create_task(transcription_worker(app))
        for _ in range(MAX_CONCURRENT_JOBS)
    ]
    try:
        yield
    finally:
        for task in app.state.worker_tasks:
            task.cancel()
        for task in app.state.worker_tasks:
            with suppress(asyncio.CancelledError):
                await task


def create_app() -> FastAPI:
    app = FastAPI(
        title="OpenDub API",
        version="0.3.0",
        description="Online English speech recognition and Persian translation API.",
        lifespan=lifespan,
    )
    app.state.jobs = {}
    app.state.queue = asyncio.Queue(maxsize=QUEUE_LIMIT)
    app.state.submit_lock = asyncio.Lock()
    app.state.processing_jobs = 0

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "opendub-server"}

    @app.get("/v1/capacity")
    async def capacity(request: Request):
        return {
            "max_concurrent_jobs": MAX_CONCURRENT_JOBS,
            "queue_limit": QUEUE_LIMIT,
            "queued_jobs": request.app.state.queue.qsize(),
            "processing_jobs": request.app.state.processing_jobs,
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
                audio_path=str(destination),
            )
            request.app.state.jobs[job_id] = job
            queue.put_nowait(job_id)
            return serialize_job(job)

    @app.get("/v1/jobs/{job_id}", response_model=JobResponse)
    async def get_job(request: Request, job_id: str):
        job = request.app.state.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return serialize_job(job)

    @app.get("/v1/jobs/{job_id}/subtitles")
    async def download_subtitles(request: Request, job_id: str, format: str = "srt"):
        output_format = format.lower()
        if output_format not in {"srt", "vtt", "txt"}:
            raise HTTPException(status_code=422, detail="Format must be srt, vtt, or txt")
        job = request.app.state.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status != "completed" or not job.transcript:
            raise HTTPException(status_code=409, detail="Job is not completed")
        try:
            content, media_type = render_subtitles(job.transcript, output_format)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return Response(
            content=content,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="opendub-{job_id}.{output_format}"'
            },
        )

    return app


app = create_app()
