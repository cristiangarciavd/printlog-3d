"""Fixtures for the integration tests."""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="package")
def client():
    """One `TestClient` on the module-level app, entered once (NiceGUI starts once).

    Package scope, not session (#118): entering the `TestClient` starts NiceGUI
    on its own event loop in a portal thread. Left running into `tests/ui`, its
    `Slot.prune_stacks` timer deletes the slot stacks of the `User` tests' tasks
    (they are not on its loop), so an `await` in a page handler can come back
    with an empty slot stack. Closing it here stops that loop first.
    """
    from printlog.main import app

    with TestClient(app) as test_client:
        yield test_client
