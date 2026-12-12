"""Operational tests for the standalone News ingestion scheduler."""
import asyncio

import pytest

from app.services.news_ingestion_scheduler import run_scheduler


@pytest.mark.anyio
async def test_scheduler_rejects_invalid_concurrency_before_starting():
    with pytest.raises(ValueError, match="concurrency"):
        await run_scheduler(
            concurrency=0, poll_seconds=5, stop_event=asyncio.Event()
        )


@pytest.mark.anyio
async def test_scheduler_rejects_invalid_poll_interval_before_starting():
    with pytest.raises(ValueError, match="poll_seconds"):
        await run_scheduler(
            concurrency=1, poll_seconds=0, stop_event=asyncio.Event()
        )


@pytest.mark.anyio
async def test_scheduler_exits_cleanly_when_shutdown_is_already_requested():
    stop = asyncio.Event()
    stop.set()
    await asyncio.wait_for(
        run_scheduler(concurrency=1, poll_seconds=1, stop_event=stop),
        timeout=1,
    )
