# OpenDub Server

FastAPI service for online OpenDub processing.

## Current milestone

- Health endpoint: `GET /health`
- Capacity endpoint: `GET /v1/capacity`
- Audio intake: `POST /v1/jobs` (multipart field: `audio`)
- Job status: `GET /v1/jobs/{job_id}`
- Default target: at most 5 concurrent processing workers and 20 waiting jobs.
- Upload limit: 250 MiB by default.

This milestone accepts and queues audio files. It does **not** yet run speech recognition, translation, or subtitle export. Jobs remain queued until the worker pipeline is implemented.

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
- `OPENDUB_UPLOAD_DIR` (default: `/tmp/opendub/uploads`)

## Security status

Do not expose this prototype publicly yet. Authentication, per-user authorization, rate limiting, durable job storage, encrypted transport, and automatic file cleanup must be added before public deployment. Uploaded audio is stored on the server filesystem.
