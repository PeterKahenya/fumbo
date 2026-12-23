"""The tables the caller may see, which every route that returns extracted data asks for."""

from typing import Annotated

from fastapi import Depends

from crud.access import AllowedTables, allowed_tables
from dependencies import CurrentUser, WorkDep


async def get_allowed_tables(user: CurrentUser, work: WorkDep) -> AllowedTables:
    """Return the tables the caller may see (architecture §6.3)."""
    return await allowed_tables(work.session, user)


type Allowed = Annotated[AllowedTables, Depends(get_allowed_tables)]
