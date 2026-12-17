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


def _register(client):
    response = client.post(
        "/v1/auth/register",
        json={"username": "subtitle_test", "password": "a-very-strong-test-password"},
    )
    assert response.status_code == 201
    return response.json()["user_id"], {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def test_subtitle_download_endpoint_and_pending_state():
    with TestClient(main.create_app()) as client:
        user_id, headers = _register(client)
        pending = main.Job(
            id="pending-job",
            filename="sample.wav",
            size_bytes=10,
            audio_path="/tmp/nonexistent",
            owner_id=user_id,
            status="processing",
        )
        client.app.state.jobs[pending.id] = pending
        response = client.get(
            f"/v1/jobs/{pending.id}/subtitles?format=srt",
            headers=headers,
        )
        assert response.status_code == 409

        completed = main.Job(
            id="completed-job",
            filename="sample.wav",
            size_bytes=10,
            audio_path="/tmp/nonexistent",
            owner_id=user_id,
            status="completed",
            transcript=TRANSCRIPT,
        )
        client.app.state.jobs[completed.id] = completed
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
