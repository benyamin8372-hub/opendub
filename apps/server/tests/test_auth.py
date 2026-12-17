from fastapi.testclient import TestClient

from opendub_server import main


def test_registration_login_me_and_logout():
    with TestClient(main.create_app()) as client:
        created = client.post(
            "/v1/auth/register",
            json={"username": "ben_test", "password": "a-very-strong-test-password"},
        )
        assert created.status_code == 201
        payload = created.json()
        assert payload["username"] == "ben_test"
        assert payload["token_type"] == "bearer"
        assert len(payload["access_token"]) >= 40

        headers = {"Authorization": f"Bearer {payload['access_token']}"}
        me = client.get("/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["user_id"] == payload["user_id"]

        duplicate = client.post(
            "/v1/auth/register",
            json={"username": "BEN_TEST", "password": "a-very-strong-test-password"},
        )
        assert duplicate.status_code == 409

        bad_login = client.post(
            "/v1/auth/login",
            json={"username": "ben_test", "password": "incorrect-password"},
        )
        assert bad_login.status_code == 401

        good_login = client.post(
            "/v1/auth/login",
            json={"username": "BEN_TEST", "password": "a-very-strong-test-password"},
        )
        assert good_login.status_code == 200
        new_headers = {"Authorization": f"Bearer {good_login.json()['access_token']}"}
        assert client.get("/v1/auth/me", headers=new_headers).status_code == 200

        logged_out = client.post("/v1/auth/logout", headers=headers)
        assert logged_out.status_code == 200
        assert client.get("/v1/auth/me", headers=headers).status_code == 401


def test_register_rejects_weak_password_and_invalid_username():
    with TestClient(main.create_app()) as client:
        weak = client.post(
            "/v1/auth/register",
            json={"username": "short", "password": "123"},
        )
        assert weak.status_code == 422

        invalid = client.post(
            "/v1/auth/register",
            json={"username": "bad username", "password": "a-very-strong-test-password"},
        )
        assert invalid.status_code == 422


def test_job_endpoints_require_authentication():
    with TestClient(main.create_app()) as client:
        upload = client.post(
            "/v1/jobs",
            files={"audio": ("sample.wav", b"audio", "audio/wav")},
        )
        assert upload.status_code == 401
        status_response = client.get("/v1/jobs/unknown-job")
        assert status_response.status_code == 401
        subtitle_response = client.get("/v1/jobs/unknown-job/subtitles")
        assert subtitle_response.status_code == 401
