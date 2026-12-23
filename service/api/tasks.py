"""Managing extraction tasks (spec 5)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends

from crud.runs import cancel_waiting_runs, read_run
from crud.tasks import change_task, create_task, list_tasks, lock_task, read_task, run_now
from dependencies import CurrentUser, RuntimeDep, WorkDep, require_role
from schema.runs import RunOut
from schema.tasks import NewTask, TaskChange, TaskList, TaskOut

router = APIRouter(prefix="/tasks", tags=["Tasks"], dependencies=[Depends(require_role("admin"))])


@router.get("")
async def read_tasks(work: WorkDep) -> TaskList:
    """List the tasks by name, each with its next run and how its latest run went."""
    return TaskList(tasks=await list_tasks(work.session))


@router.post("", status_code=201)
async def add_task(body: NewTask, user: CurrentUser, work: WorkDep, runtime: RuntimeDep) -> TaskOut:
    """Save a task. A one-off task starts straight away."""
    task = await create_task(work, runtime.settings.files_root, body, user.id)
    return await read_task(work.session, task.id)


@router.get("/{task_id}")
async def read_one_task(task_id: UUID, work: WorkDep) -> TaskOut:
    """Return everything about a task."""
    return await read_task(work.session, task_id)


@router.patch("/{task_id}")
async def edit_task(
    task_id: UUID, body: TaskChange, user: CurrentUser, work: WorkDep, runtime: RuntimeDep
) -> TaskOut:
    """Change a task. Fields left out stay as they are."""
    task = await lock_task(work.session, task_id)
    await change_task(work, runtime.settings.files_root, task, body, user.id)
    return await read_task(work.session, task_id)


@router.post("/{task_id}/runs", status_code=201)
async def start_run(task_id: UUID, user: CurrentUser, work: WorkDep) -> RunOut:
    """Queue a run now, besides those its schedule starts. A task that waits for files can't."""
    run = await run_now(work, task_id, user.id)
    return await read_run(work.session, run.id)


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: UUID, user: CurrentUser, work: WorkDep) -> None:
    """Delete a task and cancel its waiting runs. Its runs stay in the history."""
    task = await lock_task(work.session, task_id)
    task.deleted_at = datetime.now(UTC)
    await cancel_waiting_runs(work.session, task_id, user.id)
