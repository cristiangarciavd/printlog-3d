"""`User`-fixture setup (spec §1.1 *App lifecycle*, §7 *UI tests*; D3, D9).

NiceGUI 3.19's plugin `user` fixture is a plain `@pytest.fixture` async
generator, which pytest-asyncio does not run in `strict` mode. This module
redefines `user` as a `pytest_asyncio` fixture with the same body: it runs
`user_simulation()`, which resets NiceGUI's globals (`nicegui_reset_globals`:
routes, middleware, storage, clients) and calls `ui.run()` in simulation mode.
The autouse fixture requests it, so `register_ui()` runs after that reset.

No other NiceGUI event loop may run during these tests (#118): a `TestClient`
left open (its portal thread) runs NiceGUI's `Slot.prune_stacks` timer on its
own loop, which deletes the slot stacks of this loop's tasks. `user` fails fast
if one is still running.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from nicegui import core
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation

from printlog.services import user as user_service
from printlog.ui.pages import register_ui
from tests.helpers import ANA_PASSWORD


@pytest_asyncio.fixture
async def user(caplog: pytest.LogCaptureFixture) -> AsyncIterator[User]:
    if core.is_loop_running() and core.loop is not asyncio.get_running_loop():
        pytest.fail(
            "Another NiceGUI event loop is still running (a TestClient left open?); "
            "it would prune this test's slot stacks (#118).",
            pytrace=False,
        )
    async with user_simulation() as simulated_user:
        yield simulated_user
        if any(r.levelname == "ERROR" for r in caplog.get_records("call")):
            pytest.fail("There were unexpected ERROR logs.", pytrace=False)


@pytest.fixture(autouse=True)
def _register_ui_after_reset(user, db):
    register_ui()


@pytest.fixture
def ana(db):
    """User `ana`, created through `services/user.py`."""
    return user_service.create_user(db, "ana", ANA_PASSWORD)
