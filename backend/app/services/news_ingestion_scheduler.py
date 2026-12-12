"""Standalone PostgreSQL RSS ingestion scheduler.

Run explicitly with: python -m app.services.news_ingestion_scheduler
It is intentionally not started by the FastAPI application.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import socket
import uuid

from app.core.config import settings
from app.repositories.news_ingestion import PostgresNewsIngestionStore
from app.services.news_ingestion_worker import NewsIngestionWorker

logger = logging.getLogger("sk_gov360.news_ingestion_scheduler")


async def run_scheduler(
    *, concurrency: int, poll_seconds: float, stop_event: asyncio.Event,
) -> None:
    if not 1 <= concurrency <= 8:
        raise ValueError("concurrency must be between 1 and 8")
    if not 1 <= poll_seconds <= 60:
        raise ValueError("poll_seconds must be between 1 and 60")

    store = PostgresNewsIngestionStore()
    instance = f"{socket.gethostname()}-{os.getpid()}"[:60]
    workers = [
        NewsIngestionWorker(store, worker_id=f"{instance}-{index}-{uuid.uuid4().hex[:8]}")
        for index in range(concurrency)
    ]

    async def worker_loop(worker: NewsIngestionWorker) -> None:
        while not stop_event.is_set():
            try:
                processed = await worker.process_one()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("RSS ingestion worker iteration failed")
                processed = False
            if not processed:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds)
                except asyncio.TimeoutError:
                    pass

    async def recovery_loop() -> None:
        while not stop_event.is_set():
            try:
                recovered = await store.recover_expired(limit=100)
                if recovered:
                    logger.warning("Recovered %s expired RSS ingestion leases", recovered)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("RSS ingestion lease recovery failed")
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=30)
            except asyncio.TimeoutError:
                pass

    tasks = [asyncio.create_task(worker_loop(worker)) for worker in workers]
    recovery = asyncio.create_task(recovery_loop())
    try:
        await stop_event.wait()
    finally:
        for task in tasks:
            task.cancel()
        recovery.cancel()
        await asyncio.gather(*tasks, recovery, return_exceptions=True)


async def _main(args) -> None:
    if not settings.NEWS_INGESTION_WORKER_ENABLED:
        raise SystemExit(
            "RSS worker is disabled. Set NEWS_INGESTION_WORKER_ENABLED=true "
            "only after the reviewed migration is applied to the intended database."
        )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except (NotImplementedError, RuntimeError):
            # Windows uses KeyboardInterrupt for Ctrl+C.
            pass
    await run_scheduler(
        concurrency=args.concurrency,
        poll_seconds=args.poll_seconds,
        stop_event=stop_event,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="SK-GOV360 RSS ingestion scheduler")
    parser.add_argument("--concurrency", type=int, default=settings.NEWS_INGESTION_WORKER_CONCURRENCY)
    parser.add_argument("--poll-seconds", type=float, default=settings.NEWS_INGESTION_POLL_SECONDS)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        asyncio.run(_main(args))
    except KeyboardInterrupt:
        logger.info("RSS ingestion scheduler stopped")


if __name__ == "__main__":
    main()
