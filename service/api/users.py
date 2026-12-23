"""Managing users, which only the superuser does (spec 2)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from crud.users import (
    create_user,
    end_sessions,
    get_changeable_user,
    get_user,
    list_users,
    set_password,
)
from dependencies import WorkDep, require_superuser
from models import User
from schema.users import NewUser, TemporaryPassword, UserChange, UserList, UserOut
from security import hash_password_async, new_temporary_password

router = APIRouter(prefix="/users", tags=["Users"], dependencies=[Depends(require_superuser)])


@router.get("")
async def read_users(work: WorkDep) -> UserList:
    """List every user, by email."""
    users = await list_users(work.session)
    return UserList(users=[UserOut.model_validate(user) for user in users])


@router.post("", status_code=201)
async def add_user(body: NewUser, work: WorkDep) -> TemporaryPassword:
    """Add an admin or explorer. The temporary password is shown only in this answer."""
    password = new_temporary_password()
    user = await create_user(
        work.session,
        name=body.name,
        email=body.email,
        password_hash=await hash_password_async(password),
        role=body.role,
        must_change_password=True,
    )
    return TemporaryPassword(user=UserOut.model_validate(user), temporary_password=password)


@router.patch("/{user_id}", response_model=UserOut)
async def change_user(user_id: UUID, body: UserChange, work: WorkDep) -> User:
    """Change a user's name or role, or deactivate or reactivate them, from their next request.

    The superuser's name is all that can be changed about them.
    """
    only_name = body.changes().keys() <= {"name"}
    user = await (get_user if only_name else get_changeable_user)(work.session, user_id)
    if body.name is not None:
        user.name = body.name
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
        if not body.is_active:
            end_sessions(user)
    await work.session.flush()
    return user


@router.post("/{user_id}/password-reset")
async def reset_password(user_id: UUID, work: WorkDep) -> TemporaryPassword:
    """Replace a user's password with a temporary one, shown only in this answer."""
    user = await get_changeable_user(work.session, user_id)
    password = new_temporary_password()
    await set_password(work.session, user, password, is_temporary=True)
    return TemporaryPassword(user=UserOut.model_validate(user), temporary_password=password)
