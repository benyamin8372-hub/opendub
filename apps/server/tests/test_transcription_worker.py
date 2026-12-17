import time

from fastapi.testclient import TestClient

from opendub_server import main


def test_uploaded_audio_is_transcribed_and_returned(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)

    def fake_transcribe(path):
        assert path.exists()
        return {
            "language": "en",
            "language_probability": 0.99,
            "duration": 2.5,
            "segments": [
                {"start": 0.0, "end": 1.2, "text": "Hello there."},
                {"start": 1.2, "end": 2.5, "text": "Welcome to OpenDub."},
            ],
            "text": "Hello there. Welcome to OpenDub.",
        }

    monkeypatch.setattr(main, "transcribe_audio", fake_transcribe)
    with TestClient(main.create_app()) as client:
        response = client.post(
            "/v1/jobs",
            files={"audio": ("sample.wav", b"sample audio bytes", "audio/wav")},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        deadline = time.time() + 3
        result = None
        while time.time() < deadline:
            result = client.get(f"/v1/jobs/{job_id}").json()
            if result["status"] in {"completed", "failed"}:
                break
            time.sleep(0.02)

        assert result["status"] == "completed"
        assert result["transcript"]["language"] == "en"
        assert result["transcript"]["text"] == "Hello there. Welcome to OpenDub."
        assert len(result["transcript"]["segments"]) == 2
