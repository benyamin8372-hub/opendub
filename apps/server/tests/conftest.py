import pytest

from opendub_server import main


@pytest.fixture(autouse=True)
def isolate_auth_database(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path / "opendub-test.sqlite3")
