"""Home and search (spec 13)."""

from typing import Annotated

from fastapi import APIRouter, Query

from api.allowed import Allowed
from crud.home import read_home, search
from dependencies import CurrentUser, RuntimeDep, WorkDep
from schema.home import Found, Home

MAX_QUERY_CHARS = 200

router = APIRouter(tags=["Home"])


# What was never set is left out, so an explorer's answer doesn't even name runs.
@router.get("/home", response_model_exclude_unset=True)
async def read_the_home_page(
    user: CurrentUser, allowed: Allowed, work: WorkDep, runtime: RuntimeDep
) -> Home:
    """Return the chosen dashboard and what changed lately, and for admins what's running."""
    return await read_home(work.session, runtime, user, allowed)


@router.get("/search", response_model_exclude_unset=True)
async def find(
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    q: Annotated[str, Query(max_length=MAX_QUERY_CHARS)],
) -> Found:
    """Find tables and dashboards by a few words, and for admins tasks and runs."""
    return await search(work.session, user, allowed, q)
