# OpenDub Server

FastAPI service for online English speech recognition, English-to-Persian translation, and subtitle export.

## Current API

Development-stage privacy and usage documents are in `docs/PRIVACY.md` and `docs/TERMS.md`. They are descriptive drafts, not final legal terms.

### Public endpoints

- `GET /health` — process health.
- `GET /v1/capacity` — aggregate queue and worker counts.

### Account endpoints

- `POST /v1/auth/register` — create a username/password account and return a bearer session.
- `POST /v1/auth/login` — authenticate and issue a new bearer session.
- `GET /v1/auth/me` — identify the current account.
- `POST /v1/auth/logout` — revoke the current session.
- `DELETE /v1/auth/account` — permanently delete the authenticated account, all sessions, and all stored jobs/results. Requires the current password and is rejected while the account has queued/processing jobs.

Registration accepts usernames of 3-32 characters (`a-z`, `0-9`, dot, dash, underscore) and passwords of 10-128 characters. The service does not collect email addresses or phone numbers in this milestone. Account recovery and email verification are not implemented. Account deletion is self-service and requires re-entering the current password; deletion is blocked until active jobs finish.

Example registration:

```bash
curl -X POST http://127.0.0.1:8000/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"sample_user","password":"a-long-unique-password"}'
```

The response contains an `access_token`. Send it on every job request:

```bash
curl -X POST http://127.0.0.1:8000/v1/jobs \
  -H 'Authorization: Bearer YOUR_ACCESS_TOKEN' \
  -F 'audio=@/path/to/audio.m4a'
```

Treat the access token like a password. Do not write it to logs, source control, crash reports, or analytics. Sessions expire after 30 days; logout revokes the active token. A maximum of 10 sessions per account is retained.

### Processing endpoints

- `POST /v1/jobs` — upload audio (multipart field: `audio`).
- `GET /v1/jobs?limit=20` — list the caller's recent jobs (1-50 per page; cursor-based pagination).
- `GET /v1/jobs/{job_id}` — read job status and transcript.
- `GET /v1/jobs/{job_id}/subtitles?format=srt|vtt|txt` — download translated subtitles.
- `DELETE /v1/jobs/{job_id}` — delete a completed or failed job belonging to the caller.

Job history, submission, status, transcript, and subtitle endpoints require authentication. The history endpoint returns metadata only, not transcript bodies; each page is limited to 50 jobs and scoped to the current account. Every job is associated with its submitting account. A different account receives HTTP 404 when requesting that job, so job IDs cannot be used to discover another user's content. Completed transcripts and job metadata are stored in SQLite and expire after 24 hours by default. A user can delete a completed or failed job earlier with the DELETE endpoint.

## Processing pipeline

- Background processing workers (5 by default) with a bounded waiting queue (20 by default).
- English speech recognition using faster-whisper.
- English-to-Persian translation using the open model `quickmt/quickmt-en-fa`.
- Translation runs per recognized segment and retains the original timestamps.
- SRT, WebVTT, and plain TXT subtitle export.
- Upload limit: 250 MiB by default.
- Raw uploaded audio is removed immediately after transcription, before translation; failures also trigger cleanup.
- Startup cleanup removes upload files older than the configured retention window.

The first use downloads and caches model assets on the server. No third-party translation inference API is used. The model repository identifies the model as CC-BY-4.0; retain required attribution when distributing or operating it.

## Security controls in this milestone

- Passwords are stored as salted scrypt hashes; plaintext passwords are not stored.
- Session tokens are random, high-entropy bearer tokens. Only SHA-256 token digests are stored in SQLite.
- User records, sessions, job metadata, and completed transcripts persist in SQLite across restarts when the configured database path is on a persistent volume.
- Users can permanently delete their own account and all associated sessions/jobs after confirming their current password; accounts with active jobs cannot be deleted until processing finishes.
- Completed job records expire after 24 hours by default and can be deleted by their owner.
- Job operations enforce owner identity; unknown and foreign-owned jobs both return 404.
- Registration and login are rate-limited by client IP.
- Job submissions are rate-limited per account and capped at two active jobs per account by default.
- Upload size and queue depth are bounded.
- Job list responses contain metadata only; transcript text is returned only by the owner-scoped job status/subtitle endpoints.
- The API container runs as a non-root user with a read-only root filesystem, dropped Linux capabilities, and a loopback-only published port in Compose.

The rate limiter is process-local and intended for the current single-worker deployment profile. It is not a distributed limiter. If a reverse proxy is used, set `OPENDUB_TRUSTED_PROXIES` to the exact proxy IP addresses before relying on `X-Forwarded-For`; forwarded headers from untrusted peers are ignored. Do not scale multiple API workers or replicas without moving rate limits and job coordination to shared infrastructure.

## Important remaining limitations

This is still a development milestone, not a public-production release.

- The waiting queue and in-flight worker state remain in process memory. After a restart, queued/processing jobs are marked failed and must be submitted again; completed transcripts remain available in SQLite until their retention expiry.
- SQLite data includes translated transcripts and is not encrypted by the application. Protect the host disk/volume with storage encryption, backups access controls, and file permissions. Do not mount the data volume on an untrusted host.
- The Android registration/login and encrypted token-storage implementation is in draft PR #15, stacked on the authentication backend; it must be integrated and tested against a deployed HTTPS server.
- HTTPS must be configured at a trusted reverse proxy or managed ingress before internet exposure. Do not expose the current loopback-bound Compose port directly.
- Email verification, account recovery, admin moderation, distributed rate limiting, durable queue recovery, request-body timeouts, monitoring, backups, and server-side quotas by storage/compute remain future work.
- The five-worker setting is a software concurrency ceiling, not a throughput guarantee. Model execution consumes significant RAM; benchmark the actual CPU/RAM/GPU and media sizes before enabling concurrency above one.
- The model weights are downloaded on first use; ensure outbound connectivity and sufficient persistent disk space.

## Run locally

```bash
cd apps/server
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn opendub_server.main:app --host 127.0.0.1 --port 8000
```

## Configuration

- `OPENDUB_MAX_CONCURRENT_JOBS` (default: `5`)
- `OPENDUB_QUEUE_LIMIT` (default: `20`)
- `OPENDUB_MAX_UPLOAD_BYTES` (default: `262144000`)
- `OPENDUB_MAX_ACTIVE_JOBS_PER_USER` (default: `2`)
- `OPENDUB_JOB_SUBMISSIONS_PER_HOUR` (default: `8`)
- `OPENDUB_AUTH_REGISTER_LIMIT` (default: `5` per IP per hour)
- `OPENDUB_AUTH_LOGIN_LIMIT` (default: `10` per IP per hour)
- `OPENDUB_AUTH_ACCOUNT_DELETE_LIMIT` (default: `3` per account per hour)
- `OPENDUB_AUTH_RATE_WINDOW_SECONDS` (default: `3600`)
- `OPENDUB_UPLOAD_DIR` (default: `/tmp/opendub/uploads`)
- `OPENDUB_DATABASE_PATH` (default: `/tmp/opendub/data/opendub.sqlite3`)
- `OPENDUB_STALE_UPLOAD_TTL_SECONDS` (default: `86400`)
- `OPENDUB_JOB_RETENTION_SECONDS` (default: `86400`; minimum one hour)
- `OPENDUB_JOB_CLEANUP_INTERVAL_SECONDS` (default: `600`)
- `OPENDUB_TRUSTED_PROXIES` (comma-separated exact trusted proxy IPs; empty by default)
- `OPENDUB_WHISPER_MODEL` (default: `small`)
- `OPENDUB_WHISPER_DEVICE` (default: `cpu`)
- `OPENDUB_WHISPER_COMPUTE_TYPE` (default: `int8`)
- `OPENDUB_TRANSLATION_MODEL` (default: `quickmt/quickmt-en-fa`)
- `OPENDUB_TRANSLATION_DEVICE` (default: `cpu`)

## Container deployment baseline

A non-root Docker image and a loopback-only Compose configuration are provided at the repository root.

```bash
docker compose -f compose.yaml config
docker compose -f compose.yaml up --build -d
docker compose -f compose.yaml logs -f opendub-server
```

Compose persists model assets in `opendub-model-cache` and user/session/job data in `opendub-data`. Temporary uploads stay under the container's temporary filesystem. The job queue is intentionally not persisted; unfinished jobs are marked failed after restart rather than silently retried without their source audio. The default container profile intentionally limits the worker count to one and queue depth to five; adjust only after measuring memory and throughput on the actual host.

## Translation model attribution

Model: `quickmt/quickmt-en-fa`, by the QuickMT project. License: CC-BY-4.0. Model card: https://huggingface.co/quickmt/quickmt-en-fa
