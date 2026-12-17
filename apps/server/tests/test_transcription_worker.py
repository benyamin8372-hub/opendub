import time

from fastapi.testclient import TestClient

from opendub_server import main


def test_uploaded_audio_is_transcribed_and_translated(tmp_path, monkeypatch):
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

    def fake_translate(transcript):
        assert not list(tmp_path.glob("*.wav"))
        return {
            **transcript,
            "translated_text": "سلام. به OpenDub خوش آمدید.",
            "translated_segments": [
                {"start": 0.0, "end": 1.2, "text": "سلام."},
                {"start": 1.2, "end": 2.5, "text": "به OpenDub خوش آمدید."},
            ],
            "target_language": "fa",
        }

    monkeypatch.setattr(main, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(main, "translate_transcript", fake_translate)
    with TestClient(main.create_app()) as client:
        registered = client.post(
            "/v1/auth/register",
            json={"username": "worker_test", "password": "a-very-strong-test-password"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        response = client.post(
            "/v1/jobs",
            headers=headers,
            files={"audio": ("sample.wav", b"sample audio bytes", "audio/wav")},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        deadline = time.time() + 3
        result = None
        while time.time() < deadline:
            result = client.get(f"/v1/jobs/{job_id}", headers=headers).json()
            if result["status"] in {"completed", "failed"}:
                break
            time.sleep(0.02)

        assert result["status"] == "completed"
        assert result["transcript"]["language"] == "en"
        assert result["transcript"]["text"] == "Hello there. Welcome to OpenDub."
        assert result["transcript"]["translated_text"] == "سلام. به OpenDub خوش آمدید."
        assert len(result["transcript"]["segments"]) == 2
        assert len(result["transcript"]["translated_segments"]) == 2
