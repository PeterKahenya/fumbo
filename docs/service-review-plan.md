# Service: what was built, for review

A guide to reading `service/`: what each part does, the rules that must hold, the decisions made on the way, and what is still open. It's the companion of [`agent-review-plan.md`](agent-review-plan.md).

- **Design it follows:** [`architecture.md`](architecture.md) §3.3, §4 and §6. Section numbers below refer to it.
- **Commits:** one per phase on `feat/service`. Read the files as they are now, and use the commits for the story.

## 1. How to review it

The first four are where a mistake would show someone what isn't theirs, or change data nobody approved.

| Order | Read | Because |
|---|---|---|
| 1 | `dependencies.py`, `security.py`, `api/allowed.py`, `crud/access.py` | They decide who is asking and what they may see |
| 2 | `sql_guard.py`, `utils/sql_queries.py`, `utils/reader.py` | SQL written by a model, or sent by a browser, passes through here |
| 3 | `crud/conversations.py`, `crud/dashboards.py`, `crud/table_views.py` | What is saved and shown again later has to be checked again |
| 4 | `crud/approvals.py`, `crud/rollbacks.py`, `crud/runs.py` | Two admins, a timeout and the agent can all act at once |
| 5 | `alembic/versions/`, `models/` | The agent works on these tables too |
| 6 | `utils/files.py`, `utils/live.py`, `utils/run_stream.py` | Untrusted files, and connections that stay open |
| 7 | `assistant/`, with its prompts | How good answers are, which the tests can't judge |
| 8 | Everything else | Smaller, and easier to fix later |

To run every check (it needs `docker compose up -d redis`, and PostgreSQL 18's `pg_ctl` on the `PATH`):

```bash
cd service && make check
```

## 2. Rules that must always hold

| # | Rule | Enforced in | Main test |
|---|---|---|---|
| 1 | Every route says who may call it | `require_role` and `CurrentUser` | `test_route_access.py`; a route missing from its list fails |
| 2 | A table someone can't see looks like one that doesn't exist | `allowed_tables` in `crud/access.py`, the only place that decides | `test_access_leaks.py`; a data route missing from its list fails |
| 3 | Dashboards and conversations are their owner's, for admins too | `get_dashboard`, `get_conversation` | `test_someone_elses_conversation_is_not_found_even_by_admins` |
| 4 | A change comes from Fumbo's own pages | `require_same_origin` | `test_auth.py` |
| 5 | A task reaches the agent only after the commit | `unit_of_work` in `runtime.py` | `test_work.py` |
| 6 | The last decision on an approval resumes the run once | `crud/approvals.py` | `test_two_admins_deciding_the_last_two_at_once_resume_the_run_once` |
| 7 | A rollback is confirmed as it was shown | The plan's digest in `crud/rollbacks.py` | `test_rollbacks.py` |
| 8 | Extracted data is read as `fumbo_reader`, for 10 s at most | `utils/reader.py` | `test_queries.py` |
| 9 | Kept SQL is checked again each time, for whoever looks | `prepare_sql` in `utils/sql_queries.py` | `test_sql_queries.py` |
| 10 | What a part of an answer draws on is recorded, and hides it when access is lost | `message_tables` | `test_answers_about_a_table_that_is_now_hidden_are_hidden` |
| 11 | No database connection waits for a model, a password check, an upload or a stream | A commit before the wait | `test_no_database_connection_is_held_while_*` |

## 3. The phases

| Commit | What it adds | Look closely at |
|---|---|---|
| Set up the service | Settings, errors, units of work, health | One JSON shape for every error |
| Create the management schema | Migrations, and the agent's tests on top of them | The grants at the end of `0001` |
| Add sign-in, users, settings | The JWT cookie, roles, temporary passwords | Failed attempts are counted before the password is checked |
| Add files and extraction tasks | Uploads, the watched folder, tasks | Names and paths in `utils/files.py` |
| Add runs and notifications | Runs, cancel, re-run, snapshots | Snapshots are always downloads |
| Stream runs live | Server-sent events | One Redis subscription for all viewers |
| Add approvals and rollbacks | Decisions, the plan of a rollback | The order locks are taken in |
| Add access, the catalogue, rows and provenance | Grants, search, where a value came from | Columns are followed by ID through renames |
| Add widget specs and queries | Charts of one table | Names only ever come from the schema description |
| Add starting layouts | The charts a table opens with | A model-written title may name a hidden table |
| Add dashboards, Home and search | Personal and shared dashboards | Explorers' answers have no trace of runs or tasks |
| Answer questions about the data | The assistant, pins, evals | What is recorded in `message_tables` |

## 4. Decisions made on the way

- **The first migration makes every table the agent needs**, because the agent was finished first.
- **The SQL check lists what is allowed, down to each kind of syntax.** So a query can be refused for something harmless that isn't on the list, such as `TABLESAMPLE`. Add it to the list and to the shared cases, once its text is known to be written back unchanged.
- **Three things are copied, not shared,** between the applications: the SQL check, the scripted model, and the cases that test the SQL check. `tests/test_mirrored_files.py` fails if they differ.
- **The assistant's charts are always SQL.** The structured queries of §6.4 can only ask about one table. Both can be drawn on a dashboard.
- **Words count as drawing on everything that was read.** So losing access to one table can hide a whole answer about several. The other way round would leak.
- **An answer is given up when nobody is waiting for it.** The question stays, without an answer.
- **A dashboard's time range doesn't apply to pinned SQL,** which says itself which dates it covers.
- **Asking is limited in windows,** which start at the first question. So 40 questions are possible around the end of one.

## 5. Tried by hand

- **The whole way round in Compose,** with the real worker and scripted models: upload a file, run the task, approve its table over HTTP, follow the run, open the table's view, ask, pin the answer, and roll the run back. The pinned chart and the answer are then gone with their table.
- **Speed** with a table of 2 million rows, 20,000 runs and 100,000 operations: every read answered within 0.13 s, the slowest being an average per year over the whole table (0.12 s) and Home (0.11 s).

## 6. Not covered yet

- **No real model has answered anything.** The prompts, and how OpenAI takes the answer's format, are untested. `make evals` asks eight questions about the seed world and compares the answers with the data. It needs an API key. The agreed sample questions (spec, prerequisite 6) should replace them. See [issue 21](https://github.com/PeterKahenya/fumbo/issues/21).
- **A file already marked as unhandled isn't picked up** when an admin creates a task that would match it. It has to be added again. See [issue 18](https://github.com/PeterKahenya/fumbo/issues/18).
- **A shared dashboard's title is shown to everyone,** even if it's the title of a table some of them can't see. Its widgets are left out. See [issue 17](https://github.com/PeterKahenya/fumbo/issues/17).
- **Many slow queries at once make other data wait.** Each process has 15 reader connections, and a query can hold one for 10 s. Charts and answers hold no second connection meanwhile, but pages of rows and Home do while they wait for a reader, so enough of them can slow down everything else. It hasn't been measured with several processes. See [issue 19](https://github.com/PeterKahenya/fumbo/issues/19).
- **A body over 1 MB** is refused in plain text, not as JSON. Only a program would send one. See [issue 20](https://github.com/PeterKahenya/fumbo/issues/20).
- **Limits per network address** for sign-in and sign-up: [issue 16](https://github.com/PeterKahenya/fumbo/issues/16).
