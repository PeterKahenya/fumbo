"""Showing that a worker is alive while it works, however long one step takes (§5.11)."""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.exc import SQLAlchemyError

from runtime import Runtime, Work, unit_of_work

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS: float = 30


@contextmanager
def heartbeat(runtime: Runtime, beat: Callable[[Work], None]) -> Iterator[None]:
    """Call `beat` in its own transaction every 30 seconds while the block runs.

    It runs in a thread, so a slow conversion or model call doesn't stop it. A beat
    that fails is logged and the next one tried: a short database outage mustn't end
    the work.

    Args:
        runtime: The worker's runtime.
        beat: Writes the heartbeat.
    """
    done = threading.Event()

    def _keep_beating() -> None:
        while not done.wait(HEARTBEAT_SECONDS):
            try:
                with unit_of_work(runtime) as work:
                    beat(work)
            except SQLAlchemyError as e:
                logger.warning("A heartbeat failed: %s", e)

    thread = threading.Thread(target=_keep_beating, name="heartbeat", daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()
