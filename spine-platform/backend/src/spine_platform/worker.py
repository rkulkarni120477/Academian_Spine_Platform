"""Idle worker process with a heartbeat; never consumes jobs before Phase E."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import tempfile
import time
from pathlib import Path
from threading import Event

logger = logging.getLogger(__name__)
HEARTBEAT_SECONDS = 5
STALE_SECONDS = 30


def heartbeat_path() -> Path:
    return (
        Path(os.environ.get("SPINE_WORKER_HEARTBEAT", ""))
        if os.environ.get("SPINE_WORKER_HEARTBEAT")
        else Path(tempfile.gettempdir()) / "spine-worker.heartbeat"
    )


def healthy(path: Path, *, now: float | None = None) -> bool:
    try:
        age = (time.time() if now is None else now) - path.stat().st_mtime
        # Windows filesystem timestamps may lead time.time() by a fraction of
        # a second. Large future timestamps still fail closed.
        return -1 <= age <= STALE_SECONDS
    except OSError:
        return False


def run(stop: Event, path: Path, *, interval: float = HEARTBEAT_SECONDS) -> None:
    logger.info("Worker skeleton is idle; job consumption is disabled until Phase E")
    try:
        while not stop.is_set():
            path.touch()
            stop.wait(interval)
    finally:
        path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="check heartbeat without starting worker"
    )
    args = parser.parse_args()
    path = heartbeat_path()
    if args.check:
        return 0 if healthy(path) else 1
    logging.basicConfig(level=logging.INFO)
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    run(stop, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
