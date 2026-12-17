import time

from fastapi.testclient import TestClient

from opendub_server import main, translation


def _register(client, username):
    response = client.post(
        "/v1/auth/register",
        json={"username": username, "password": "a-very-strong-test-password"},
    )
    assert response.status_code == 201
    return {
        "Authorization": f"Bearer {response.json()['access_token']}",
        "user_id": response.json()["user_id"],
    }


def test_health_and_capacity():
    with TestClient(main.create_app()) as client:
        assert client.get("/health").json()["status"] == "ok"
        capacity = client.get("/v1/capacity").json()
        assert capacity["max_concurrent_jobs"] == 5
        assert capacity["queued_jobs"] == 0


def test_audio_upload_is_transcribed_and_translated(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "transcribe_audio",
        lambda path: {
            "language": "en",
            "language_probability": 0.98,
            "duration": 1.0,
            "segments": [{"start": 0.0, "end": 1.0, "text": "Test sentence."}],
            "text": "Test sentence.",
        },
    )
    monkeypatch.setattr(
        main,
        "translate_transcript",
        lambda transcript: {
            **transcript,
            "translated_text": "جمله آزمایشی.",
            "translated_segments": [
                {"start": 0.0, "end": 1.0, "text": "جمله آزمایشی."}
            ],
            "target_language": "fa",
        },
    )
    with TestClient(main.create_app()) as client:
        headers = _register(client, "upload_test")
        response = client.post(
            "/v1/jobs",
            headers={"Authorization": headers["Authorization"]},
            files={"audio": ("sample.wav", b"sample audio bytes", "audio/wav")},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        deadline = time.time() + 3
        result = None
        while time.time() < deadline:
            result = client.get(
                f"/v1/jobs/{job_id}",
                headers={"Authorization": headers["Authorization"]},
            ).json()
            if result["status"] in {"completed", "failed"}:
                break
            time.sleep(0.02)

        assert result["status"] == "completed"
        assert result["filename"] == "sample.wav"
        assert result["size_bytes"] == len(b"sample audio bytes")
        assert result["transcript"]["text"] == "Test sentence."
        assert result["transcript"]["translated_text"] == "جمله آزمایشی."
        assert result["transcript"]["translated_segments"][0]["start"] == 0.0
        assert not (tmp_path / f"{job_id}.wav").exists()


def test_translate_transcript_preserves_timestamps(monkeypatch):
    monkeypatch.setattr(
        translation,
        "translate_text",
        lambda text: f"ترجمه: {text}",
    )
    source = {
        "language": "en",
        "text": "Hello. Goodbye.",
        "segments": [
            {"start": 0.0, "end": 1.25, "text": "Hello."},
            {"start": 1.25, "end": 2.5, "text": "Goodbye."},
        ],
    }
    result = translation.translate_transcript(source)
    assert result["target_language"] == "fa"
    assert result["translated_text"] == "ترجمه: Hello. ترجمه: Goodbye."
    assert result["translated_segments"][0]["start"] == 0.0
    assert result["translated_segments"][1]["end"] == 2.5


def test_rejects_non_audio_upload():
    with TestClient(main.create_app()) as client:
        headers = _register(client, "format_test")
        response = client.post(
            "/v1/jobs",
            headers={"Authorization": headers["Authorization"]},
            files={"audio": ("notes.txt", b"not audio", "text/plain")},
        )
        assert response.status_code == 415


def test_rejects_upload_when_queue_is_full(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main, "QUEUE_LIMIT", 1)
    monkeypatch.setattr(main, "MAX_CONCURRENT_JOBS", 0)
    with TestClient(main.create_app()) as client:
        headers = _register(client, "queue_test")
        authorization = {"Authorization": headers["Authorization"]}
        first = client.post(
            "/v1/jobs",
            headers=authorization,
            files={"audio": ("first.wav", b"audio", "audio/wav")},
        )
        second = client.post(
            "/v1/jobs",
            headers=authorization,
            files={"audio": ("second.wav", b"audio", "audio/wav")},
        )
        assert first.status_code == 202
        assert second.status_code == 429


def test_job_results_are_private_to_the_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main, "MAX_CONCURRENT_JOBS", 0)
    with TestClient(main.create_app()) as client:
        owner = _register(client, "owner_test")
        other = _register(client, "other_test")
        response = client.post(
            "/v1/jobs",
            headers={"Authorization": owner["Authorization"]},
            files={"audio": ("private.wav", b"audio", "audio/wav")},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        own_status = client.get(
            f"/v1/jobs/{job_id}",
            headers={"Authorization": owner["Authorization"]},
        )
        other_status = client.get(
            f"/v1/jobs/{job_id}",
            headers={"Authorization": other["Authorization"]},
        )
        other_subtitles = client.get(
            f"/v1/jobs/{job_id}/subtitles",
            headers={"Authorization": other["Authorization"]},
        )
        assert own_status.status_code == 200
        assert other_status.status_code == 404
        assert other_subtitles.status_code == 404


def test_per_user_active_job_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main, "MAX_CONCURRENT_JOBS", 0)
    monkeypatch.setattr(main, "MAX_ACTIVE_JOBS_PER_USER", 1)
    with TestClient(main.create_app()) as client:
        headers = _register(client, "active_limit")
        authorization = {"Authorization": headers["Authorization"]}
        first = client.post(
            "/v1/jobs",
            headers=authorization,
            files={"audio": ("one.wav", b"audio", "audio/wav")},
        )
        second = client.post(
            "/v1/jobs",
            headers=authorization,
            files={"audio": ("two.wav", b"audio", "audio/wav")},
        )
        assert first.status_code == 202
        assert second.status_code == 429
