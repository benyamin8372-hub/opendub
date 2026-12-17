# OpenDub Server

FastAPI service for online OpenDub processing.

## Current milestone

- Health endpoint: `GET /health`
- Capacity endpoint: `GET /v1/capacity`
- Audio intake: `POST /v1/jobs` (multipart field: `audio`)
- Job status and transcript: `GET /v1/jobs/{job_id}`
- Background faster-whisper workers (5 by default) with a bounded waiting queue (20 by default).
- Upload limit: 250 MiB by default.
- Completed jobs return detected language, transcript text, and timestamped segments.

The first transcription request loads the configured Whisper model. Model files are downloaded by faster-whisper when needed and cached on the server. Translation and subtitle export are not included yet.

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
- `OPENDUB_WHISPER_MODEL` (default: `small`; options include tiny, base, small, medium, large-v3)
- `OPENDUB_WHISPER_DEVICE` (default: `cpu`)
- `OPENDUB_WHISPER_COMPUTE_TYPE` (default: `int8`)

A five-worker configuration is a software concurrency ceiling, not a guarantee that a small server can process five model jobs efficiently. Benchmark the chosen CPU/RAM/GPU before setting production concurrency.

## Security and deployment status

Do not expose this prototype publicly yet. Authentication, per-user authorization, rate limiting, durable job storage, encrypted deployment, resource quotas, and cleanup policies for job metadata must be added before public deployment. Uploaded audio is deleted after its transcription finishes or fails. Jobs and results currently live only in process memory and are lost on restart.
