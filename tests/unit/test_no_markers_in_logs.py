"""No customer data or credentials in logs (spec §1.1; AC-LOG-01).

One parametrized test; M3.3a (job save) and M4.1 (PDF generation) add their cases.
"""

import logging

import pytest

from printlog.services import user as user_service
from printlog.ui import login
from tests.helpers import assert_no_markers

USERNAME_MARKER = "markeruser-q7x"
PASSWORD_MARKER = "MARKER-pass-Z9k"


def _failed_logins(db) -> list[str]:
    user_service.create_user(db, USERNAME_MARKER, "right-password-0")
    # Wrong password for an existing user, then an unknown user.
    assert login.login_session_values(USERNAME_MARKER, PASSWORD_MARKER) is None
    assert login.login_session_values(USERNAME_MARKER + "-x", PASSWORD_MARKER) is None
    return [USERNAME_MARKER, PASSWORD_MARKER]


@pytest.mark.parametrize("run_case", [_failed_logins], ids=["failed_login"])
def test_no_markers_in_logs(db, caplog, run_case):
    # Everything from our own loggers; third-party loggers at their production level.
    caplog.set_level(logging.DEBUG, logger="printlog")
    markers = run_case(db)
    assert any(r.name.startswith("printlog") for r in caplog.records)
    assert_no_markers(caplog, markers)
