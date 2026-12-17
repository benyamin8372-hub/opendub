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


def test_rate_limiter_restricts_requests_and_bounds_key_memory():
    limiter = main.RateLimiter()
    assert limiter.allow("user-a", limit=1, window_seconds=60) is True
    assert limiter.allow("user-a", limit=1, window_seconds=60) is False

    limiter.MAX_TRACKED_KEYS = 2
    limiter.allow("user-b", limit=5, window_seconds=60)
    limiter.allow("user-c", limit=5, window_seconds=60)
    assert len(limiter._events) <= 2


def test_forwarded_ip_is_ignored_unless_proxy_is_trusted(monkeypatch):
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"203.0.113.42, 10.0.0.1")],
        "client": ("192.0.2.10", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
        "query_string": b"",
    }
    request = Request(scope)
    monkeypatch.setattr(main, "TRUSTED_PROXY_IPS", set())
    assert main._client_ip(request) == "192.0.2.10"

    monkeypatch.setattr(main, "TRUSTED_PROXY_IPS", {"192.0.2.10", "10.0.0.1"})
    assert main._client_ip(request) == "203.0.113.42"


def _create_account_job(client, username, job_id, status):
    response = client.post(
        "/v1/auth/register",
        json={"username": username, "password": "a-very-strong-test-password"},
    )
    assert response.status_code == 201
    payload = response.json()
    job = main.Job(
        id=job_id,
        filename=f"{job_id}.wav",
        size_bytes=123,
        audio_path="/tmp/nonexistent",
        owner_id=payload["user_id"],
        status=status,
    )
    client.app.state.job_store.create(job)
    client.app.state.job_store.update(job_id, status)
    if status in {"queued", "processing"}:
        client.app.state.jobs[job_id] = job
    return payload, {"Authorization": f"Bearer {payload['access_token']}"}


def test_account_deletion_requires_password_and_removes_account_sessions_and_jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    with TestClient(main.create_app()) as client:
        payload, headers = _create_account_job(
            client,
            "delete_account",
            "delete-account-completed-job",
            "completed",
        )

        wrong_password = client.request(
            "DELETE",
            "/v1/auth/account",
            headers=headers,
            json={"password": "incorrect-password"},
        )
        assert wrong_password.status_code == 401
        assert client.get("/v1/auth/me", headers=headers).status_code == 200
        assert client.app.state.job_store.get("delete-account-completed-job") is not None
        orphaned_audio = tmp_path / "delete-account-completed-job.wav"
        orphaned_audio.write_bytes(b"temporary audio")

        deleted = client.request(
            "DELETE",
            "/v1/auth/account",
            headers=headers,
            json={"password": "a-very-strong-test-password"},
        )
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "account_deleted"
        assert client.get("/v1/auth/me", headers=headers).status_code == 401
        assert client.app.state.job_store.get("delete-account-completed-job") is None
        assert client.app.state.auth_store.authenticate(payload["access_token"]) is None
        assert not orphaned_audio.exists()

        # The username becomes available again after account deletion.
        recreated = client.post(
            "/v1/auth/register",
            json={"username": "delete_account", "password": "another-strong-password"},
        )
        assert recreated.status_code == 201


def test_account_deletion_is_blocked_while_jobs_are_active():
    with TestClient(main.create_app()) as client:
        _, headers = _create_account_job(
            client,
            "delete_active",
            "delete-account-active-job",
            "queued",
        )
        response = client.request(
            "DELETE",
            "/v1/auth/account",
            headers=headers,
            json={"password": "a-very-strong-test-password"},
        )
        assert response.status_code == 409
        assert client.get("/v1/auth/me", headers=headers).status_code == 200
        assert client.app.state.job_store.get("delete-account-active-job") is not None


def _make_account_with_job(client, username, job_id, status):
    registration = client.post(
        "/v1/auth/register",
        json={"username": username, "password": "a-very-strong-test-password"},
    )
    assert registration.status_code == 201
    payload = registration.json()
    job = main.Job(
        id=job_id,
        filename=f"{job_id}.wav",
        size_bytes=123,
        audio_path="/tmp/nonexistent",
        owner_id=payload["user_id"],
        status=status,
    )
    client.app.state.job_store.create(job)
    client.app.state.job_store.update(job_id, status)
    if status in {"queued", "processing"}:
        client.app.state.jobs[job_id] = job
    return payload, {"Authorization": f"Bearer {payload['access_token']}"}


def test_account_deletion_requires_password_and_cascades_user_data(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    with TestClient(main.create_app()) as client:
        payload, headers = _make_account_with_job(
            client,
            "delete_account",
            "delete-account-completed-job",
            "completed",
        )

        wrong_password = client.request(
            "DELETE",
            "/v1/auth/account",
            headers=headers,
            json={"password": "incorrect-password"},
        )
        assert wrong_password.status_code == 401
        assert client.get("/v1/auth/me", headers=headers).status_code == 200
        assert client.app.state.job_store.get("delete-account-completed-job") is not None

        deleted = client.request(
            "DELETE",
            "/v1/auth/account",
            headers=headers,
            json={"password": "a-very-strong-test-password"},
        )
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "account_deleted"
        assert client.get("/v1/auth/me", headers=headers).status_code == 401
        assert client.app.state.job_store.get("delete-account-completed-job") is None
        assert client.app.state.auth_store.authenticate(payload["access_token"]) is None

        recreated = client.post(
            "/v1/auth/register",
            json={"username": "delete_account", "password": "another-strong-password"},
        )
        assert recreated.status_code == 201


def test_account_deletion_is_blocked_while_jobs_are_active():
    with TestClient(main.create_app()) as client:
        _, headers = _make_account_with_job(
            client,
            "delete_active",
            "delete-account-active-job",
            "queued",
        )
        response = client.request(
            "DELETE",
            "/v1/auth/account",
            headers=headers,
            json={"password": "a-very-strong-test-password"},
        )
        assert response.status_code == 409
        assert client.get("/v1/auth/me", headers=headers).status_code == 200
        assert client.app.state.job_store.get("delete-account-active-job") is not None
