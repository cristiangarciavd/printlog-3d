"""`ui/inflight.py`: the in-flight guard of spec §5 *No double submit* (#25)."""

import asyncio

import pytest

from printlog.ui.inflight import InFlightGuard


class FakeButton:
    def __init__(self):
        self.enabled = True
        self.calls = []

    def disable(self):
        self.enabled = False
        self.calls.append("disable")

    def enable(self):
        self.enabled = True
        self.calls.append("enable")


class Boom(Exception):
    pass


@pytest.mark.anyio
async def test_concurrent_calls_run_the_action_once():
    button = FakeButton()
    guard = InFlightGuard(button)
    runs = []
    seen_enabled = []

    async def action():
        runs.append(1)
        await asyncio.sleep(0)
        seen_enabled.append(button.enabled)
        await asyncio.sleep(0)
        return "done"

    results = await asyncio.gather(guard.run(action), guard.run(action))

    assert len(runs) == 1
    assert results == ["done", None]
    assert seen_enabled == [False]
    assert button.enabled
    assert button.calls == ["disable", "enable"]
    assert not guard.in_flight


@pytest.mark.anyio
async def test_button_disabled_before_the_first_await():
    button = FakeButton()
    guard = InFlightGuard(button)
    started = asyncio.Event()
    release = asyncio.Event()

    async def action():
        started.set()
        await release.wait()

    task = asyncio.ensure_future(guard.run(action))
    await started.wait()
    assert guard.in_flight
    assert not button.enabled
    # A queued click while in flight: returns at once, button untouched.
    assert await guard.run(action) is None
    assert button.calls == ["disable"]
    release.set()
    await task
    assert button.enabled
    assert not guard.in_flight


@pytest.mark.anyio
async def test_sequential_calls_run_twice():
    guard = InFlightGuard(FakeButton())
    runs = []

    async def action(value, *, extra):
        await asyncio.sleep(0)
        runs.append((value, extra))
        return value

    assert await guard.run(action, 1, extra="a") == 1
    assert await guard.run(action, 2, extra="b") == 2
    assert runs == [(1, "a"), (2, "b")]


@pytest.mark.anyio
async def test_exception_propagates_and_clears_the_flag():
    button = FakeButton()
    guard = InFlightGuard(button)

    async def failing():
        await asyncio.sleep(0)
        raise Boom

    with pytest.raises(Boom):
        await guard.run(failing)
    assert button.enabled
    assert not guard.in_flight

    async def ok():
        return "ran"

    assert await guard.run(ok) == "ran"
    assert button.calls == ["disable", "enable", "disable", "enable"]


@pytest.mark.anyio
async def test_cancellation_clears_the_flag():
    button = FakeButton()
    guard = InFlightGuard(button)
    started = asyncio.Event()

    async def hangs():
        started.set()
        await asyncio.Event().wait()

    task = asyncio.ensure_future(guard.run(hangs))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert button.enabled
    assert not guard.in_flight


@pytest.mark.anyio
async def test_without_a_button_only_the_flag():
    guard = InFlightGuard()
    runs = []

    async def action():
        runs.append(1)
        await asyncio.sleep(0)

    await asyncio.gather(guard.run(action), guard.run(action))
    assert runs == [1]
    await guard.run(action)
    assert runs == [1, 1]


@pytest.mark.anyio
async def test_separate_guards_do_not_block_each_other():
    row_a, row_b = InFlightGuard(FakeButton()), InFlightGuard(FakeButton())
    runs = []

    async def action(name):
        await asyncio.sleep(0)
        runs.append(name)

    await asyncio.gather(row_a.run(action, "a"), row_b.run(action, "b"))
    assert sorted(runs) == ["a", "b"]
