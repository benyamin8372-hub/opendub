import time

from opendub_server.auth import AuthStore
from opendub_server.job_store import JobStore
from opendub_server.main import Job


def _job(job_id, owner_id, status):
    return Job(
        id=job_id,
        filename=f"{job_id}.wav",
        size_bytes=123,
        audio_path="/tmp/nonexistent",
        owner_id=owner_id,
        status=status,
    )


def test_retention_starts_when_job_reaches_terminal_state(tmp_path):
    database = tmp_path / "jobs.sqlite3"
    user = AuthStore(database).create_user("retention_user", "a-very-strong-test-password")
    store = JobStore(database, retention_seconds=3600)

    job = _job("finished-job", user["id"], "queued")
    store.create(job)
    with store._connect() as connection:
        connection.execute(
            "UPDATE jobs SET expires_at = ? WHERE id = ?",
            (time.time() - 10, job.id),
        )

    store.update(job.id, "completed", transcript={"translated_text": "سلام"})
    saved = store.get(job.id)
    assert saved is not None
    assert saved["expires_at"] > time.time()


def test_expiration_never_removes_active_jobs(tmp_path):
    database = tmp_path / "active.sqlite3"
    user = AuthStore(database).create_user("active_user", "a-very-strong-test-password")
    store = JobStore(database, retention_seconds=3600)

    active = _job("active-job", user["id"], "processing")
    finished = _job("finished-job", user["id"], "completed")
    store.create(active)
    store.create(finished)
    store.update(active.id, "processing")
    store.update(finished.id, "completed", transcript={"translated_text": "سلام"})

    with store._connect() as connection:
        connection.execute(
            "UPDATE jobs SET expires_at = ? WHERE id IN (?, ?)",
            (time.time() - 10, active.id, finished.id),
        )

    deleted = store.cleanup_expired()
    assert deleted == [finished.id]
    assert store.get(active.id) is not None
    assert store.get(finished.id) is None
