from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status, Response, Query
from pydantic import BaseModel, Field

from opendub_server.auth import AuthStore, RateLimiter
from opendub_server.job_store import JobStore
from opendub_server.transcription import transcribe_audio
from opendub_server.translation import translate_transcript
from opendub_server.subtitles import render_subtitles

MAX_CONCURRENT_JOBS = max(1, int(os.getenv("OPENDUB_MAX_CONCURRENT_JOBS", "5")))
QUEUE_LIMIT = max(1, int(os.getenv("OPENDUB_QUEUE_LIMIT", "20")))
MAX_UPLOAD_BYTES = int(os.getenv("OPENDUB_MAX_UPLOAD_BYTES", str(250 * 1024 * 1024)))
MAX_ACTIVE_JOBS_PER_USER = max(1, int(os.getenv("OPENDUB_MAX_ACTIVE_JOBS_PER_USER", "2")))
JOB_SUBMISSIONS_PER_HOUR = max(1, int(os.getenv("OPENDUB_JOB_SUBMISSIONS_PER_HOUR", "8")))
AUTH_REGISTER_LIMIT = max(1, int(os.getenv("OPENDUB_AUTH_REGISTER_LIMIT", "5")))
AUTH_LOGIN_LIMIT = max(1, int(os.getenv("OPENDUB_AUTH_LOGIN_LIMIT", "10")))
AUTH_ACCOUNT_DELETE_LIMIT = max(1, int(os.getenv("OPENDUB_AUTH_ACCOUNT_DELETE_LIMIT", "3")))
AUTH_RATE_WINDOW_SECONDS = max(60, int(os.getenv("OPENDUB_AUTH_RATE_WINDOW_SECONDS", "3600")))
UPLOAD_DIR = Path(os.getenv("OPENDUB_UPLOAD_DIR", "/tmp/opendub/uploads"))
DATABASE_PATH = Path(os.getenv("OPENDUB_DATABASE_PATH", "/tmp/opendub/data/opendub.sqlite3"))
STALE_UPLOAD_TTL_SECONDS = max(3600, int(os.getenv("OPENDUB_STALE_UPLOAD_TTL_SECONDS", "86400")))
JOB_RETENTION_SECONDS = max(3600, int(os.getenv("OPENDUB_JOB_RETENTION_SECONDS", "86400")))
JOB_CLEANUP_INTERVAL_SECONDS = max(60, int(os.getenv("OPENDUB_JOB_CLEANUP_INTERVAL_SECONDS", "600")))
LOGGER = logging.getLogger(__name__)
TRUSTED_PROXY_IPS = {
    ip.strip() for ip in os.getenv("OPENDUB_TRUSTED_PROXIES", "").split(",") if ip.strip()
}
USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,31}$")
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
    owner_id: str = ""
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


class Credentials(BaseModel):
    username: str
    password: str


class AccountDeletionRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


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
    """Transcribe first, delete the source audio, then translate the transcript."""
    try:
        transcript = transcribe_audio(Path(audio_path))
    finally:
        # Translation needs only text and timestamps, not the uploaded audio.
        Path(audio_path).unlink(missing_ok=True)
    return translate_transcript(transcript)


async def _transcription_worker(app: FastAPI) -> None:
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
            app.state.job_store.update(job.id, "processing")
            job.transcript = await asyncio.to_thread(process_audio, job.audio_path)
            job.status = "completed"
            app.state.job_store.update(job.id, "completed", transcript=job.transcript)
        except Exception:
            job.status = "failed"
            job.error = "Audio processing failed. Please retry the job."
            try:
                app.state.job_store.update(job.id, "failed", error=job.error)
            except Exception:
                # A database outage must not permanently kill this worker.
                LOGGER.exception("Could not persist failed status for job %s", job.id)
        finally:
            with suppress(OSError):
                Path(job.audio_path).unlink(missing_ok=True)
            app.state.processing_jobs = max(0, app.state.processing_jobs - 1)
            queue.task_done()


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        peer_ip = str(ipaddress.ip_address(peer))
    except ValueError:
        return peer

    # Forwarded headers are only consulted when the immediate peer is explicitly trusted.
    if peer_ip not in TRUSTED_PROXY_IPS:
        return peer_ip

    forwarded = request.headers.get("X-Forwarded-For", "")
    for candidate in reversed([part.strip() for part in forwarded.split(",") if part.strip()]):
        try:
            candidate_ip = str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
        if candidate_ip not in TRUSTED_PROXY_IPS:
            return candidate_ip
    return peer_ip


async def _job_retention_worker(app: FastAPI) -> None:
    while True:
        expired_ids = await asyncio.to_thread(app.state.job_store.cleanup_expired)
        for job_id in expired_ids:
            app.state.jobs.pop(job_id, None)
        await asyncio.sleep(JOB_CLEANUP_INTERVAL_SECONDS)


def _enforce_limit(request: Request, key: str, limit: int, window: int) -> None:
    if not request.app.state.rate_limiter.allow(key, limit, window):
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please retry later.",
            headers={"Retry-After": str(window)},
        )


def _authenticated_user(request: Request) -> tuple[dict, str]:
    authorization = request.headers.get("Authorization", "")
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = token.strip()
    identity = request.app.state.auth_store.authenticate(token)
    if identity is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return identity, token


def _remove_stale_uploads(upload_dir: Path) -> None:
    now = time.time()
    for path in upload_dir.iterdir():
        try:
            if path.is_file() and now - path.stat().st_mtime > STALE_UPLOAD_TTL_SECONDS:
                path.unlink(missing_ok=True)
        except OSError:
            # A concurrent cleanup or filesystem issue must not prevent startup.
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _remove_stale_uploads(UPLOAD_DIR)
    app.state.job_store.cleanup_expired()
    app.state.job_store.recover_interrupted()
    app.state.retention_task = asyncio.create_task(_job_retention_worker(app))
    app.state.worker_tasks = [
        asyncio.create_task(_transcription_worker(app))
        for _ in range(MAX_CONCURRENT_JOBS)
    ]
    try:
        yield
    finally:
        app.state.retention_task.cancel()
        with suppress(asyncio.CancelledError):
            await app.state.retention_task
        for task in app.state.worker_tasks:
            task.cancel()
        for task in app.state.worker_tasks:
            with suppress(asyncio.CancelledError):
                await task


def create_app() -> FastAPI:
    app = FastAPI(
        title="OpenDub API",
        version="0.4.0",
        description="Authenticated online English speech recognition and Persian translation API.",
        lifespan=lifespan,
    )
    app.state.jobs = {}
    app.state.queue = asyncio.Queue(maxsize=QUEUE_LIMIT)
    app.state.submit_lock = asyncio.Lock()
    app.state.processing_jobs = 0
    app.state.auth_store = AuthStore(DATABASE_PATH)
    app.state.job_store = JobStore(DATABASE_PATH, JOB_RETENTION_SECONDS)
    app.state.rate_limiter = RateLimiter()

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

    @app.post("/v1/auth/register", status_code=status.HTTP_201_CREATED)
    async def register(request: Request, credentials: Credentials):
        _enforce_limit(
            request,
            f"register:{_client_ip(request)}",
            AUTH_REGISTER_LIMIT,
            AUTH_RATE_WINDOW_SECONDS,
        )
        username = credentials.username.strip().lower()
        if not USERNAME_PATTERN.fullmatch(username):
            raise HTTPException(
                status_code=422,
                detail="Username must be 3-32 characters: letters, numbers, dot, dash, or underscore.",
            )
        if len(credentials.password) < 10 or len(credentials.password) > 128:
            raise HTTPException(status_code=422, detail="Password must be 10-128 characters.")
        try:
            user = request.app.state.auth_store.create_user(username, credentials.password)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        token, expires_in = request.app.state.auth_store.issue_session(user["id"])
        return {
            "user_id": user["id"],
            "username": user["username"],
            "access_token": token,
            "token_type": "bearer",
            "expires_in": expires_in,
        }

    @app.post("/v1/auth/login")
    async def login(request: Request, credentials: Credentials):
        _enforce_limit(
            request,
            f"login:{_client_ip(request)}",
            AUTH_LOGIN_LIMIT,
            AUTH_RATE_WINDOW_SECONDS,
        )
        if not credentials.username or len(credentials.password) > 128:
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        user = request.app.state.auth_store.verify_credentials(
            credentials.username,
            credentials.password,
        )
        if user is None:
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        token, expires_in = request.app.state.auth_store.issue_session(user["id"])
        return {
            "user_id": user["id"],
            "username": user["username"],
            "access_token": token,
            "token_type": "bearer",
            "expires_in": expires_in,
        }


    @app.delete("/v1/auth/account")
    async def delete_account(
        request: Request,
        confirmation: AccountDeletionRequest,
    ):
        user, _ = _authenticated_user(request)
        _enforce_limit(
            request,
            f"account-delete:{user['id']}",
            AUTH_ACCOUNT_DELETE_LIMIT,
            3600,
        )
        if not request.app.state.auth_store.verify_credentials(
            user["username"],
            confirmation.password,
        ):
            raise HTTPException(status_code=401, detail="Current password is incorrect.")

        # Serialize against new uploads so that a job cannot be created while
        # the account's data is being removed. Never delete an account mid-job.
        async with request.app.state.submit_lock:
            if request.app.state.job_store.count_active(user["id"]) > 0:
                raise HTTPException(
                    status_code=409,
                    detail="Wait until all your active jobs finish before deleting the account.",
                )
            deleted_job_ids = request.app.state.auth_store.delete_user(user["id"])
            if deleted_job_ids is None:
                raise HTTPException(status_code=404, detail="Account not found.")
            for job_id in deleted_job_ids:
                for temporary_file in UPLOAD_DIR.glob(f"{job_id}*"):
                    temporary_file.unlink(missing_ok=True)
            for job_id, job in list(request.app.state.jobs.items()):
                if job.owner_id == user["id"]:
                    request.app.state.jobs.pop(job_id, None)

        return {"status": "account_deleted"}


    @app.get("/v1/auth/me")
    async def auth_me(request: Request):
        user, _ = _authenticated_user(request)
        return {"user_id": user["id"], "username": user["username"]}

    @app.post("/v1/auth/logout")
    async def logout(request: Request):
        _, token = _authenticated_user(request)
        request.app.state.auth_store.revoke_session(token)
        return {"status": "logged_out"}

    @app.post("/v1/jobs", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
    async def submit_job(
        request: Request,
        audio: Annotated[UploadFile, File(description="Audio extracted from the source video")],
    ):
        user, _ = _authenticated_user(request)
        _enforce_limit(
            request,
            f"jobs:{user['id']}",
            JOB_SUBMISSIONS_PER_HOUR,
            3600,
        )
        if audio.content_type not in ALLOWED_AUDIO_TYPES:
            raise HTTPException(status_code=415, detail="Unsupported audio content type")

        async with request.app.state.submit_lock:
            queue = request.app.state.queue
            if queue.full():
                raise HTTPException(status_code=429, detail="OpenDub queue is full; try again later")
            active_for_user = request.app.state.job_store.count_active(user["id"])
            if active_for_user >= MAX_ACTIVE_JOBS_PER_USER:
                raise HTTPException(
                    status_code=429,
                    detail="You have reached the active job limit. Wait for a job to finish.",
                )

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
                owner_id=user["id"],
            )
            try:
                request.app.state.job_store.create(job)
            except Exception as exc:
                destination.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=503,
                    detail="Could not store the job metadata. Please retry.",
                ) from exc
            request.app.state.jobs[job_id] = job
            queue.put_nowait(job_id)
            return serialize_job(job)


    @app.get("/v1/jobs")
    async def list_jobs(
        request: Request,
        limit: int = Query(default=20, ge=1, le=50),
        before_created_at: float | None = None,
        before_id: str | None = None,
    ):
        user, _ = _authenticated_user(request)
        if (before_created_at is None) != (before_id is None):
            raise HTTPException(
                status_code=422,
                detail="Both before_created_at and before_id are required for pagination.",
            )
        items = request.app.state.job_store.list_for_owner(
            user["id"],
            limit=limit,
            before_created_at=before_created_at,
            before_id=before_id,
        )
        next_cursor = None
        if len(items) == limit and items:
            next_cursor = {
                "before_created_at": items[-1]["created_at"],
                "before_id": items[-1]["id"],
            }
        return {"items": items, "next_cursor": next_cursor}

    @app.get("/v1/jobs/{job_id}", response_model=JobResponse)
    async def get_job(request: Request, job_id: str):
        user, _ = _authenticated_user(request)
        job = request.app.state.job_store.get(job_id)
        if job is None or job["owner_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="Job not found")
        return JobResponse(
            id=job["id"],
            filename=job["filename"],
            size_bytes=job["size_bytes"],
            status=job["status"],
            transcript=job["transcript"],
            error=job["error"],
        )

    @app.delete("/v1/jobs/{job_id}")
    async def delete_job(request: Request, job_id: str):
        user, _ = _authenticated_user(request)
        job = request.app.state.job_store.get(job_id)
        if job is None or job["owner_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="Job not found")
        if job["status"] in {"queued", "processing"}:
            raise HTTPException(status_code=409, detail="A running job cannot be deleted")
        request.app.state.job_store.delete(job_id, user["id"])
        request.app.state.jobs.pop(job_id, None)
        return {"status": "deleted", "job_id": job_id}

    @app.get("/v1/jobs/{job_id}/subtitles")
    async def download_subtitles(request: Request, job_id: str, format: str = "srt"):
        user, _ = _authenticated_user(request)
        output_format = format.lower()
        if output_format not in {"srt", "vtt", "txt"}:
            raise HTTPException(status_code=422, detail="Format must be srt, vtt, or txt")
        job = request.app.state.job_store.get(job_id)
        if job is None or job["owner_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="Job not found")
        if job["status"] != "completed" or not job["transcript"]:
            raise HTTPException(status_code=409, detail="Job is not completed")
        try:
            content, media_type = render_subtitles(job["transcript"], output_format)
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
