"""The auth middleware through the module-level app (spec §7 *Middleware*).

AC-AUTH-05, 06, 13, 18; AC-USR-01 (`/account`); with UI test (1), AC-UIT-07.
"""

import pytest

from printlog.ui import messages


@pytest.mark.parametrize("path", ["/", "/catalogs", "/account"])
def test_pages_without_session_redirect_to_login(client, path):
    # AC-AUTH-05
    response = client.get(path, follow_redirects=False)
    assert 300 <= response.status_code < 400
    assert response.headers["location"] == "/login"


def test_login_page_is_public(client):
    # AC-AUTH-06
    response = client.get("/login", follow_redirects=False)
    assert response.status_code == 200
    assert messages.LOGIN_BUTTON in response.text


@pytest.mark.parametrize(
    "path",
    ["/_nicegui_ws/socket.io/?EIO=4&transport=polling", "/favicon.ico"],
)
def test_nicegui_paths_are_not_redirected(client, path):
    # AC-AUTH-06, AC-AUTH-13
    response = client.get(path, follow_redirects=False)
    assert not 300 <= response.status_code < 400, response.status_code


def test_image_route_is_not_redirected(client):
    # AC-AUTH-13: `/api/` is public; the route itself answers `401`, never a redirect
    response = client.get("/api/v1/jobs/1/image", follow_redirects=False)
    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}


def test_login_prefix_path_is_public_but_has_no_page(client):
    # AC-AUTH-18
    response = client.get("/login-help", follow_redirects=False)
    assert response.status_code == 404
    for text in (messages.NAV_JOBS, messages.NAV_LOGOUT, messages.LOGIN_BUTTON):
        assert text not in response.text
