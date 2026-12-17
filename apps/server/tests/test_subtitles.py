from fastapi.testclient import TestClient

from opendub_server import main
from opendub_server.subtitles import render_subtitles


TRANSCRIPT = {
    "translated_text": "سلام. به OpenDub خوش آمدید.",
    "translated_segments": [
        {"start": 0.0, "end": 1.25, "text": "سلام."},
        {"start": 1.25, "end": 2.5, "text": "به OpenDub خوش آمدید."},
    ],
    "target_language": "fa",
}


def test_render_srt():
    content, media_type = render_subtitles(TRANSCRIPT, "srt")
    assert media_type.startswith("application/x-subrip")
    assert "1\n00:00:00,000 --> 00:00:01,250\nسلام." in content
    assert "2\n00:00:01,250 --> 00:00:02,500\nبه OpenDub خوش آمدید." in content


def test_render_vtt():
    content, media_type = render_subtitles(TRANSCRIPT, "vtt")
    assert media_type.startswith("text/vtt")
    assert content.startswith("WEBVTT\n")
    assert "00:00:00.000 --> 00:00:01.250" in content


def test_render_txt():
    content, media_type = render_subtitles(TRANSCRIPT, "txt")
    assert media_type.startswith("text/plain")
    assert content == "سلام. به OpenDub خوش آمدید.\n"


def _register(client, username="subtitle_test"):
    response = client.post(
        "/v1/auth/register",
        json={"username": username, "password": "a-very-strong-test-password"},
    )
    assert response.status_code == 201
    return response.json()["user_id"], {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def _persist_job(client, job_id, owner_id, status, transcript=None):
    job = main.Job(
        id=job_id,
        filename="sample.wav",
        size_bytes=10,
        audio_path="/tmp/nonexistent",
        owner_id=owner_id,
        status=status,
        transcript=transcript,
    )
    client.app.state.job_store.create(job)
    client.app.state.job_store.update(job_id, status, transcript=transcript)
    return job


def test_subtitle_download_endpoint_and_pending_state():
    with TestClient(main.create_app()) as client:
        user_id, headers = _register(client)
        pending = _persist_job(client, "pending-job", user_id, "processing")
        response = client.get(
            f"/v1/jobs/{pending.id}/subtitles?format=srt",
            headers=headers,
        )
        assert response.status_code == 409

        completed = _persist_job(
            client,
            "completed-job",
            user_id,
            "completed",
            TRANSCRIPT,
        )
        response = client.get(
            f"/v1/jobs/{completed.id}/subtitles?format=srt",
            headers=headers,
        )
        assert response.status_code == 200
        assert response.headers["content-disposition"].endswith(
            'filename="opendub-completed-job.srt"'
        )
        assert "سلام." in response.text

        invalid = client.get(
            f"/v1/jobs/{completed.id}/subtitles?format=pdf",
            headers=headers,
        )
        assert invalid.status_code == 422

        running_delete = client.delete(f"/v1/jobs/{pending.id}", headers=headers)
        assert running_delete.status_code == 409
        deleted = client.delete(f"/v1/jobs/{completed.id}", headers=headers)
        assert deleted.status_code == 200
        assert client.get(f"/v1/jobs/{completed.id}", headers=headers).status_code == 404


def test_completed_job_and_session_survive_app_restart():
    with TestClient(main.create_app()) as first_client:
        owner_id, headers = _register(first_client, "restart_test")
        job = _persist_job(
            first_client,
            "durable-job",
            owner_id,
            "completed",
            TRANSCRIPT,
        )

    with TestClient(main.create_app()) as second_client:
        status_response = second_client.get(
            f"/v1/jobs/{job.id}",
            headers=headers,
        )
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "completed"
        assert status_response.json()["transcript"]["translated_text"] == TRANSCRIPT["translated_text"]

        subtitle_response = second_client.get(
            f"/v1/jobs/{job.id}/subtitles?format=vtt",
            headers=headers,
        )
        assert subtitle_response.status_code == 200
        assert subtitle_response.text.startswith("WEBVTT")


def test_interrupted_job_is_marked_failed_after_restart():
    with TestClient(main.create_app()) as first_client:
        owner_id, headers = _register(first_client, "interrupted_test")
        job = _persist_job(first_client, "interrupted-job", owner_id, "queued")

    with TestClient(main.create_app()) as second_client:
        response = second_client.get(
            f"/v1/jobs/{job.id}",
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["status"] == "failed"
        assert "restarted" in response.json()["error"]
