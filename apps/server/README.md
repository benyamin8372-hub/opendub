# OpenDub Server

FastAPI service for online OpenDub processing.

## Current milestone

- Health endpoint: `GET /health`
- Capacity endpoint: `GET /v1/capacity`
- Audio intake: `POST /v1/jobs` (multipart field: `audio`)
- Job status and transcript: `GET /v1/jobs/{job_id}`
- Subtitle download: `GET /v1/jobs/{job_id}/subtitles?format=srt|vtt|txt`
- Background processing workers (5 by default) with a bounded waiting queue (20 by default).
- English speech recognition using faster-whisper.
- English-to-Persian translation using the open model `quickmt/quickmt-en-fa`.
- Translation is performed per recognized segment and retains each segment's original timestamps.
- Completed jobs can export Persian subtitles as SRT, WebVTT, or plain TXT. The download endpoint returns HTTP 409 until processing is complete.
- Upload limit: 250 MiB by default.

The first use downloads and caches both model assets on the server. No third-party translation inference API is used. The model repository identifies the model as CC-BY-4.0; retain required attribution when distributing or operating it.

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
- `OPENDUB_WHISPER_MODEL` (default: `small`)
- `OPENDUB_WHISPER_DEVICE` (default: `cpu`)
- `OPENDUB_WHISPER_COMPUTE_TYPE` (default: `int8`)
- `OPENDUB_TRANSLATION_MODEL` (default: `quickmt/quickmt-en-fa`)
- `OPENDUB_TRANSLATION_DEVICE` (default: `cpu`)

A five-worker configuration is a software concurrency ceiling, not a guarantee that a small server can process five jobs efficiently. The speech and translation models consume significant memory; benchmark the selected server and consider limiting model execution separately from queued jobs before public deployment.

## Security and deployment status

Do not expose this prototype publicly yet. Authentication, per-user authorization, rate limiting, durable job storage, encrypted deployment, resource quotas, model warm-up, and cleanup policies for job metadata must be added before public deployment. Uploaded audio is deleted after processing finishes or fails. Jobs and results currently live only in process memory and are lost on restart.

## Translation model attribution

Model: `quickmt/quickmt-en-fa`, by the QuickMT project. License: CC-BY-4.0. Model card: https://huggingface.co/quickmt/quickmt-en-fa


## Container deployment baseline

A non-root Docker image and a loopback-only Compose configuration are provided at the repository root.

```bash
docker compose -f compose.yaml config
docker compose -f compose.yaml up --build -d
docker compose -f compose.yaml logs -f opendub-server
```

The Compose service binds to `127.0.0.1:8000`, uses a persistent volume for downloaded model files, keeps temporary uploads under the container's temporary filesystem, runs as a non-root user, drops Linux capabilities, and uses a read-only root filesystem. The default container profile intentionally limits the worker count to one and queue depth to five; adjust only after measuring memory and throughput on the actual host.

The first processing request may be slow because model files are downloaded and cached. Ensure the host has sufficient disk space and outbound access to the model repository. The model cache volume persists across container recreation.

**This is not a public deployment recipe.** The API currently has no authentication or per-user job ownership. Keep the port bound to loopback and do not expose it through a public reverse proxy or firewall until authentication, authorization, rate limiting, quotas, durable job storage, and operational monitoring are implemented. HTTPS must terminate at a properly configured reverse proxy or managed ingress. The five-job target has not been benchmarked and is not guaranteed by this configuration.
