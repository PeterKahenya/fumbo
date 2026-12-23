# Agent: detailed plan, for review

This is the plan `agent/` was built from (phases A0 to A10), brought up to date with what was actually built. Use it next to the code. For each phase it gives the goal, the steps, the decisions, the files, the tests that prove it, and what to check by hand.

- **Design it follows:** [`architecture.md`](architecture.md) §3.4, §4 and §5. Section numbers below refer to it.
- **Size:** A0 and A1 are already in `main`. The rest is the ten commits on `feat/agent`: about 18,000 added lines, tests and docs included.

## Contents

1. [How to review it](#1-how-to-review-it)
2. [The design in one page](#2-the-design-in-one-page)
3. [Rules that must always hold](#3-rules-that-must-always-hold)
4. [The phases](#4-the-phases)
5. [Where the build departed from the plan](#5-where-the-build-departed-from-the-plan)
6. [Open problems and untested parts](#6-open-problems-and-untested-parts)
7. [Decisions that need you](#7-decisions-that-need-you)

## 1. How to review it

**Read the files as they are now, and use the commits for the story.** The last commit (`1f8661a`) changed locking, naming and approvals in files that earlier commits introduced, so an old commit can show code that has since been replaced.

If time is short, read in this order. The first four are where a mistake would lose or corrupt data.

| Order | Read | Because |
|---|---|---|
| 1 | `runtime.py`, `crud/locks.py` | Every write depends on the transaction and lock rules here |
| 2 | `crud/operations.py`, `tools/calls.py`, `graph/middleware.py` | They enforce approvals and make sure a write happens once |
| 3 | `crud/ddl.py`, `crud/structure.py`, `crud/rows.py` | They change the stored data |
| 4 | `crud/rollback_plan.py`, `crud/rollback.py`, `tasks/rollback.py` | The hardest logic, and it deletes data |
| 5 | `sql_guard.py`, `sources/fetch.py`, `sources/wrap.py` | They handle untrusted SQL, addresses and text |
| 6 | `tasks/runs.py`, `tasks/sweep.py`, `graph/agent.py` | The life of a run, and recovery |
| 7 | `graph/prompts/extraction.md` | Decides extraction quality, which the tests can't judge |
| 8 | Everything else | Smaller, and easier to fix later |

To see one phase's original change:

```bash
git show 945d43e
```

To run every check (it needs `docker compose up -d db redis mailpit`, and PostgreSQL 18's `pg_ctl` on the `PATH`):

```bash
cd agent && make check
```

## 2. The design in one page

**One run, from start to finish**

1. A trigger inserts a `queued` run: a schedule, a new file, or the service (one-off and re-run).
2. `runs.dispatch` marks the task's oldest queued run as dispatched, if no other run of that task is active, and sends `runs.execute`.
3. `runs.execute` moves the run to `running`, then fetches or reads the source, keeps a copy and converts it into numbered sections.
4. An automatic run whose source hasn't changed ends here, without calling the model.
5. The model gets the prompt, the current schema, the source's outline and its first section. It then works only through 14 data and reading tools, plus a planning tool.
6. An ungated tool writes straight away. A gated one is previewed and recorded, the run becomes `awaiting_approval`, and the worker is freed.
7. Once the approval is closed, `runs.resume` carries on from the saved checkpoint.
8. At the end, the tables are compared with their description, a summary is written, and the task's next run is dispatched.

**Layers**

| Layer | Folder | Job |
|---|---|---|
| Entry points | `tasks/`, `main.py` | Celery tasks, each guarded by a status so that a repeated message does nothing |
| Agent | `graph/`, `tools/` | The model loop, its middleware, and thin tools |
| Data | `crud/`, `schema/` | All SQL and every rule about the data |
| Sources | `sources/` | Fetching, keeping, converting and wrapping what is read |
| Shared | `runtime.py`, `config.py`, `database.py`, `mail.py`, `logs.py`, `shutdown.py`, `sql_guard.py`, `utils.py` | Settings, connections and transactions |

**Starting point: the old prototype.** The JSON Patch operations, the DDL translator's type and key rules, and the prompt's modelling rules were carried over and adapted. These parts were designed again:

| Old prototype | Now |
|---|---|
| Schema kept in a JSON file with a file lock | In `data_tables` and `data_columns`, changed in the same transaction as the tables |
| SQL built with f-strings | Quoted identifiers and bound values |
| Whole file sent to the model | Sections, read as needed |
| Three operations gated | Appendix A's six, enforced in code |
| Its own scheduler and one worker process | Beat ticks, with one active run per task |
| No undo | Every change stores its inverse |

## 3. Rules that must always hold

A break in any of these is a serious bug, so they make a good checklist.

| # | Rule | Enforced in | Main test |
|---|---|---|---|
| 1 | A transaction that changes or previews stored data takes the data store lock before anything else | `lock_rows` and `lock_structure` in `crud/locks.py`; `Work.changed_at` raises if there's no lock | `test_concurrency.py` |
| 2 | Tables, their description and the journal change together or not at all | `change_structure` in `crud/structure.py` | `test_a_failure_after_the_ddl_leaves_no_trace` |
| 3 | A gated change needs an approval for exactly those arguments, used once | `claim_operation` in `crud/operations.py` | `test_the_guard_refuses_changed_arguments_and_a_second_claim` |
| 4 | An approved change touches only what the admin saw | Frozen rows in `crud/rows.py`; `check_still_as_approved` in `crud/previews.py` | `test_rows_that_changed_since_approval_are_left_alone` |
| 5 | A replayed tool call writes nothing twice | `recorded_result`, used in `tools/calls.py` | `test_an_applied_call_returns_its_recorded_result_when_replayed` |
| 6 | An insert never changes a stored value | `ON CONFLICT DO NOTHING` in `insert_rows` | `test_a_stored_row_with_a_different_value_is_a_revision_candidate_and_is_not_written` |
| 7 | Every value leads back to a run and a source section | System columns, and `row_changes` | `test_a_values_run_is_the_inserting_run_until_a_later_update_changes_it` |
| 8 | One active run per task | `dispatch_task` in `tasks/runs.py` | `test_two_dispatches_at_the_same_moment_send_one_run` |
| 9 | Events and messages go out only after the commit | `unit_of_work` in `runtime.py` | `test_an_event_whose_transaction_rolls_back_is_neither_stored_nor_published` |
| 10 | SQL written by the model only reads, and only from `data` | `check_sql` in `sql_guard.py`, and the reader role | `test_sql_check.py`, `test_database_roles.py` |
| 11 | A rollback does everything it planned, or nothing | `apply_rollback` in `crud/rollback.py` | `test_a_failure_halfway_changes_nothing` |

## 4. The phases

Each phase was meant to go: write the tests from the build plan's list, see them fail, write the code, run `make check`, update the docs, commit. §5 says where that didn't happen.

### A0. Development and test database (in `main`)

**Goal:** the real roles and schemas exist before any code relies on them.

**Steps**
1. `compose.yaml` runs PostgreSQL 18, Redis and Mailpit.
2. `deploy/postgres/init.sql` creates the roles and four schemas. The reader gets `SELECT` on `data` only, and loses the functions that can run SQL or dump tables.
3. Tests start a throwaway PostgreSQL and load the real `init.sql`, then the service's migrations. Each test gets a fresh copy of that database.

**Check by hand**
- The grants at the end of `service/alembic/versions/0001_management_schema.py`: the agent reads four columns of `users` and updates two of `tasks`.
- The tables of that migration against §4.2.

### A1. Skeleton (in `main`)

**Goal:** a worker that starts, or stops with a plain reason.

**Steps**
1. `config.py` reads the settings and never shows an invalid value.
2. `main.py` sets up Celery: messages acknowledged after the work, one at a time, a `runs` queue for long work and `default` for the rest.
3. `database.py` opens one engine per role and reflects the management tables. The agent never creates them.
4. `graph/model.py` builds `openai:<model>`, or a scripted `fake:` model for tests, which production refuses.
5. `logs.py` writes JSON lines carrying the run and task.

**Check by hand**
- Redis redelivers after 3 hours, which must stay longer than the 2-hour run limit.
- OpenAI is called with `use_responses_api=True`, which has never been tried for real.

### A2. Runs, dispatch and events (`4f91899`)

**Goal:** runs start once, in order, one at a time per task.

**Steps**
1. `crud/runs.py` numbers a run from `tasks.last_run_number` in the transaction that inserts it.
2. `tasks/runs.py` dispatches under an advisory lock per task, and `execute` starts only a run that is queued and dispatched.
3. `crud/events.py` gives each run's events numbers without gaps.
4. `runtime.py` adds the unit of work, which holds back messages and events until the commit.

**Decision:** a Redis outage while publishing is logged and doesn't fail the run, because viewers read missed events from the database.

**Tests:** `tasks/test_runs.py`, `crud/test_runs.py`, `crud/test_events.py`, and `tasks/test_runs_worker.py` with a real worker.

**Check by hand:** each status change is a conditional `UPDATE … WHERE status = …`.

### A3. Schedules, watched files and email (`4ccc1ca`)

**Goal:** runs start by themselves, and admins hear about what needs them.

**Steps**
1. `tasks/schedule.py` queues due tasks, then works out the next time from now in the task's time zone.
2. `tasks/watch.py` picks a file up once its size and time match across two scans, hashes it, and starts a run for each matching task. A file no task handles is flagged.
3. `crud/notifications.py` and `tasks/notify.py` tell every active admin, and email them if that kind's setting is on.

**Decisions**
- Downtime gives one catch-up run, not one for each time missed.
- A matched file is copied before its run is created, so overwriting it straight away is safe.

**Tests:** `tasks/test_schedule.py`, `tasks/test_watch.py`, `tasks/test_notify.py`, `crud/test_notifications.py`.

**Check by hand:** what `_candidates` skips in `tasks/watch.py` (hidden, partial and Office lock files, and links out of the files root), against how your files really arrive.

### A4. Structure changes (`b8b837a`)

**Goal:** the agent can change tables safely, and every change can be undone.

**Steps**
1. `schema/operations.py` checks each JSON Patch operation: names, titles, types from an allow-list, no unknown keys.
2. `crud/ddl.py` turns an operation into its DDL, the DDL that undoes it, and the description before and after. It never touches the database.
3. `crud/structure.py` applies it in one transaction: lock, claim, check, DDL, description, journal.
4. `crud/schema_description.py` stores and renders the description, and finds drift.

**Decisions**
- Removed tables move to `data_archive`. Removed columns and type changes copy the old values there first.
- A table lock is waited for at most 5 seconds, with 4 attempts, so dashboards aren't stalled.
- Past 60,000 characters of schema, the model gets a list of tables and describes the ones it needs.

**Tests:** `schema/test_operations.py`, `crud/test_ddl.py`, `crud/test_structure.py`, `crud/test_schema_description.py`.

**Check by hand**
- For each operation in `ddl.py`, does the inverse really restore the original, including the key, references, indexes and comments?
- `_rename_statements` and `object_name`: names mustn't collide, or be cut at 63 characters.

### A5. Rows and the SQL check (`75221c4`)

**Goal:** the same source twice stores nothing new, and a stored figure never changes silently.

**Steps**
1. `insert_rows` in `crud/rows.py` checks every row first, inserts new keys, counts duplicates, and returns differing values as possible revisions.
2. `preview_update` and `preview_delete` freeze the matching rows with a hash of each. `apply_update` and `apply_delete` touch only those.
3. Before-images go to `row_changes`.
4. `check_sql` in `sql_guard.py` parses the model's SQL, checks it and writes it out again. The reader role then runs it, read-only and with a time limit.

**Decisions**
- New numbers are rounded as their column would round them before they're compared, so extra decimals aren't taken for a revision.
- A value missing from the new source isn't a revision.
- An update or delete of more than 10,000 rows is refused. Key columns can't be updated.

**Tests:** `crud/test_rows.py`, and `test_sql_check.py` with its cases in `tests/fixtures/sql_check_cases.json`.

**Check by hand**
- `ALLOWED_FUNCTIONS` in `sql_guard.py`, one by one.
- `_coerce` and `_same_value` in `rows.py`: they decide what counts as a duplicate.

### A6. Sources (`887bb12`)

**Goal:** read documents and pages safely, and keep exactly what was read.

**Steps**
1. `sources/fetch.py` resolves the host once, refuses any address that isn't public, and connects to the checked address. It does the same for every redirect.
2. `sources/snapshot.py` keeps the content, and its sections, under its hash. Neither is ever replaced.
3. `sources/convert.py` reads CSV and Excel directly and everything else through docling, then splits by heading.
4. `sources/wrap.py` puts the text inside a tag with a suffix the source can't guess.

**Limits:** 50 MB for a page, 200 MB for a file, 500 PDF pages, 2 million table cells, 40,000 characters in a section.

**Tests:** `tests/sources/`. Reading a PDF with docling's own models is marked `slow` and hasn't been run.

**Check by hand:** `is_public_address`, and `_pinned_request`, which must keep the original name for TLS and the `Host` header.

### A7. The agent loop and summary (`c40d6ac`)

**Goal:** a scripted model takes a file all the way to stored, traceable rows.

**Steps**
1. `graph/agent.py` builds the agent and its first message, and saves a checkpoint after every step under the run's ID.
2. `tools/` holds thin wrappers. `tools/calls.py` records each write with its tool call.
3. `graph/middleware.py` limits a run to 200 turns and 5 million tokens, and turns refusals into messages the model can act on. Anything unexpected fails the run.
4. `graph/streaming.py` stores whole messages and only publishes tokens.
5. `crud/summary.py` builds the summary from the operations and the journal.

**Decisions**
- With OpenAI, the model makes one tool call at a time.
- Past about 100,000 tokens, all but the 6 latest reading answers are cleared from what the model sees. The stored conversation keeps them.

**Tests:** `graph/test_agent.py`, `graph/test_model.py`.

**Check by hand**
- The whole prompt, against a real bulletin. No test measures whether a real model follows it.
- The tool docstrings: the model reads them as instructions.

### A8. Approvals (`945d43e`)

**Goal:** no gated change happens without an admin, even if the model misbehaves.

**Steps**
1. `Proposals` in `graph/middleware.py` previews each gated call and records it. One that could never work goes straight back to the model.
2. The run pauses. Once the pause is saved, `open_approval` in `crud/approvals.py` stores the approval and notifies admins.
3. On resume, `claim_operation` uses the approval up inside the write's own transaction.
4. `tasks/approvals.py` closes overdue approvals. What nobody decided counts as timed out, and decisions already made stand.

**Gated:** `create_table`, `remove_table`, `change_column`, `remove_column`, `update_rows`, `delete_rows`.

**Not gated:** `change_table` (renames included), `add_column`, `insert_row`, `insert_rows`.

**Tests:** `graph/test_approvals.py`, `graph/test_approval_required.py`.

**Check by hand**
- That the gated list is what you want.
- That `crud/previews.py` gives an admin enough to decide on.

### A9. Cancelling, failing and recovering (`377f925`)

**Goal:** no run is stuck, and none loses its work.

**Steps**
1. `StopCheck` looks for a cancel request before each model call and each tool call.
2. `tasks/heartbeat.py` beats every 30 seconds from its own thread.
3. `tasks/sweep.py` recovers a run after 5 minutes of silence, once. The second loss fails it. It also sends lost messages again.
4. `shutdown.py` lets a stopping worker finish its step and hand the run over.
5. `tasks/maintenance.py` deletes checkpoints 30 days after a run ends.

**Decision:** `runs.recoveries` shows who owns a run. A worker that was only frozen sees that the number moved on, and leaves the run alone.

**Tests:** `tasks/test_cancel.py`, `tasks/test_recovery.py`.

**Check by hand:** each way out of `_work_on` in `tasks/runs.py` leaves the run finished, waiting or handed over.

### A10. Rollback (`6ac8ee2`)

**Goal:** undo a run without harming what later runs built on it.

**Steps**
1. `plan_rollback` loads the run's inserted rows, row changes and structure changes, and those of other runs.
2. It marks what must stay, then repeats its rules until nothing new is marked. The rules are `_block_rows`, `_block_references` and `_block_structure`.
3. The admin confirms the plan. `tasks/rollback.py` plans again under the lock, and asks again if the answer changed.
4. `apply_rollback` undoes everything free in one transaction, newest first, then checks for drift.

**What makes a change stay:** a later run stored data in it, changed it, refers to it, reused its name or key, or would need it for its own rollback.

**Tests:** `crud/test_rollback.py` and `tasks/test_rollback.py`. The first also replays random histories of three runs that must leave no trace. To try 200 more:

```bash
cd agent && ROLLBACK_SEEDS=200 uv run pytest tests/crud/test_rollback.py -n 4
```

Expect one failure, seed 35 (see §6).

**Check by hand:** start from the scenarios in `crud/test_rollback.py`, then read the three `_block_` rules. `_Undo` in `rollback.py` must see each table as it was just after the change being undone.

### Hardening after a review of the whole branch (`1f8661a`)

**Goal:** fix the 18 findings of that review.

- **Locks:** the data store lock now comes first everywhere, and changes are stamped with a time read under it. Lost deadlocks are retried.
- **Names:** constraints, indexes and sequences follow their table, so a name can be archived more than once.
- **Approvals:** an approved structure change is previewed again just before it runs.
- **Input:** unstorable characters are cleaned, and absurd numbers are refused.

**Tests:** mostly `crud/test_concurrency.py`, with additions across the other files.

**Check by hand:** this commit was the last and touches 38 files, so it has had the least scrutiny.

## 5. Where the build departed from the plan

| Planned | What happened |
|---|---|
| Wait for a go-ahead after each phase, one PR each | From A2 on, everything went onto `feat/agent`, one commit per phase, as you asked |
| Every test seen failing first | Not for all of the last commit. The tests for unstorable characters, clearing old reading, the cap on listed revisions, huge numbers and JSON keys were written with their code. Some for watched files, email and queries were only partly seen failing |
| A real-worker smoke test for each task module | Only one, which covers `runs.dispatch` and `runs.execute` |
| Most tests in a rolled-back transaction, with a `committing` marker for the rest | Every test gets its own copy of the database. The marker is still in `pyproject.toml`, unused |
| A manual run against OpenAI at A8 | Not done; it needs your API key |
| Not in the plan | Added: old reading is cleared from long conversations |

## 6. Open problems and untested parts

**Known problems**
- **Rare rollback failure (seed 35).** After several rollbacks that reuse a key, the last can be refused, and that run can't be rolled back. Nothing is changed or lost. The likely cause is the order in which `_Undo.delete_inserted` deletes a row that was stored, deleted and stored again.
- **Rollback planning reads a lot.** It loads every row change of the tables involved.
- Preview queries have no time limit.
- Changing the key of a table that others refer to isn't refused at preview.
- Archived tables are never cleaned up.
- Converted sections are reused by content alone, so an improved converter won't be applied to a source already kept.
- The 120-second page limit is only checked while the body downloads.

**Never run**
- A real OpenAI model.
- `make test-slow`, which downloads docling's PDF models. The production image doesn't include them.
- CI: `.github/workflows/` is empty, so the checks have only run locally.

**What the service must do**
- Create the tables the agent needs, including the index `operations_result_table`. (Done: `service/alembic/versions/0001_management_schema.py`.)
- Lock an approval before its operations when an admin decides, or it can deadlock with `approvals.expire`.
- Send the task names in §5.3 exactly.

## 7. Decisions that need you

The first three are assumptions the code already makes.

1. Changing only a column's wording needs approval, but changing a table's wording, or renaming a table, doesn't.
2. "Give feedback" is a rejection with a message.
3. Re-running a web page task fetches the page again.
4. Forty revised figures with different values need forty approvals, because `update_rows` sets the same values on every row it matches. Is that what you want?
