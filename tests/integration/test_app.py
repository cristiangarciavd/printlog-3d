"""The module-level app through the session-scoped `client` (AC-CFG-10, M1.1c)."""

import os
import subprocess
import sys

import pytest

from printlog.config import default_home


def test_image_route_is_not_shadowed_by_nicegui(client):
    response = client.get("/api/v1/jobs/1/image")
    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}


def test_second_client_request_succeeds(client):
    assert client.get("/api/v1/jobs/2/image").json() == {"detail": "Not authenticated"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_are_not_served(client, path):
    # AC-CFG-10. Without a session the auth middleware redirects to `/login`
    # (M1.2b); `test_app_has_docs_disabled` proves the routes do not exist.
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 404 or response.headers["location"] == "/login"
    assert "swagger" not in response.text.lower()
    assert '"openapi"' not in response.text


def test_app_has_docs_disabled():
    from printlog.main import app

    assert (app.docs_url, app.redoc_url, app.openapi_url) == (None, None, None)


def test_import_opens_no_database_and_runs_no_migration(tmp_path):
    code = (
        "import printlog.main\n"
        "from printlog import database\n"
        "assert database._engine is None\n"
    )
    env = {
        **os.environ,
        "PRINTLOG_HOME": str(tmp_path),
        "NICEGUI_STORAGE_PATH": str(tmp_path / ".nicegui"),
    }
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=default_home(),
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "data").exists()
