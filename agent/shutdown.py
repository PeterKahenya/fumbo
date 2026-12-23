"""Whether this worker was told to stop, as seen by all its processes (architecture §5.11).

Celery tells only a worker's main process that it is shutting down, while runs go on
in processes forked from it. The flag is in memory they share. Importing this module
before the fork, as `main` does, is what shares it.
"""

from multiprocessing.sharedctypes import RawValue

_stopping = RawValue("b", 0)  # without a lock, because it's set inside a signal handler


def request_stop() -> None:
    """Ask every run on this worker to stop after its current step."""
    _stopping.value = 1


def is_stopping() -> bool:
    """Tell whether the worker is shutting down."""
    return bool(_stopping.value)


def clear() -> None:
    """Forget a request to stop."""
    _stopping.value = 0
