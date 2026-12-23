"""What routes ask for: the runtime, a transaction, and who is calling."""

from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Request

from runtime import Runtime, Work, unit_of_work


def get_runtime(request: Request) -> Runtime:
    """Return the running service's connections and settings."""
    return cast("Runtime", request.app.state.runtime)


type RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


async def get_work(runtime: RuntimeDep) -> AsyncIterator[Work]:
    """Open the request's transaction. It commits before the response is sent."""
    async with unit_of_work(runtime) as work:
        yield work


# "function": otherwise FastAPI would commit after answering, when it's too late to say
# that the commit failed.
type WorkDep = Annotated[Work, Depends(get_work, scope="function")]
