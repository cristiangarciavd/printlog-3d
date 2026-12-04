"""AC-UIT-11: outside `tests/ui/`, async tests run under anyio, not pytest-asyncio."""

import asyncio

import pytest


@pytest.mark.anyio
async def test_anyio_marked_test_runs_under_anyio(request):
    await asyncio.sleep(0)
    assert request.node.get_closest_marker("asyncio") is None
    assert "anyio_backend" in request.fixturenames
