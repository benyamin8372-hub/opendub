from fastapi.testclient import TestClient

from opendub_server.main import create_app


def test_health_and_capacity():
    with TestClient(create_app()) as client:
        assert client.get("/health").json()["status"] == "ok"
        capacity = client.get("/v1/capacity").json()
        assert capacity["max_concurrent_jobs"] == 5
        assert capacity["queued_jobs"] == 0


def test_audio_upload_creates_queued_job(tmp_path, monkeypatch):
    monkeypatch.setattr("opendub_server.main.UPLOAD_DIR", tmp_path)
    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/jobs",
            files={"audio": ("sample.wav", b"sample audio bytes", "audio/wav")},
        )
        assert response.status_code == 202
        job = response.json()
        assert job["status"] == "queued"
        assert job["filename"] == "sample.wav"
        assert job["size_bytes"] == len(b"sample audio bytes")
        assert (tmp_path / f'{job["id"]}.wav').exists()

        status_response = client.get(f'/v1/jobs/{job["id"]}')
        assert status_response.status_code == 200
        assert status_response.json()["id"] == job["id"]


def test_rejects_non_audio_upload():
    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/jobs",
            files={"audio": ("notes.txt", b"not audio", "text/plain")},
        )
        assert response.status_code == 415


def test_rejects_upload_when_queue_is_full(tmp_path, monkeypatch):
    monkeypatch.setattr("opendub_server.main.UPLOAD_DIR", tmp_path)
    monkeypatch.setattr("opendub_server.main.QUEUE_LIMIT", 1)
    with TestClient(create_app()) as client:
        first = client.post(
            "/v1/jobs",
            files={"audio": ("first.wav", b"audio", "audio/wav")},
        )
        second = client.post(
            "/v1/jobs",
            files={"audio": ("second.wav", b"audio", "audio/wav")},
        )
        assert first.status_code == 202
        assert second.status_code == 429
