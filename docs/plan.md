# Fumbo — Build plan

This plan says how Fumbo gets built: one feature at a time, each feature test-first, from an empty repository to a release. It follows the [functional spec](spec.md), the [architecture](architecture.md) and [`DESIGN.md`](../DESIGN.md). Where this plan and those documents disagree, they win, and the plan is corrected.

Spec items are cited as "spec 9" (item 9 of the spec's §2.1) and architecture sections as "§5.7"; links point to sections of this plan. Features are numbered F0 to F25, and each step inside a feature (F12.2) is one pull request.

---

## 1. How the work is organised

### 1.1 Feature by feature

- **Vertical slices.** Each feature delivers something a person can use, or a guarantee an admin can rely on, through every layer it needs: the migration, the agent, the service API and the screen, each with its tests. No feature is "all the models" or "all the screens".
- **Steps are pull requests.** Each feature is split into a few steps. Each step leaves `main` green: every check passes and nothing half-built can be reached from the interface.
- **Risk first, then value.** The extraction agent and its safeguards (F8 to F15) come before the exploring screens. The spec's hardest promises live there (nothing that needs approval runs without it, any run can be rolled back, every value can be traced), and everything explorers see is built from the tables the agent makes.
- **Screens appear with their feature.** A navigation item, button or header control is added by the feature that makes it work, never before: the header search arrives in F21 and the Ask button in F22.
- **Done means tested.** A feature is done when every spec "Done when" criterion it covers has a passing automated test ([traceability](#5-traceability)).

### 1.2 The test-first loop

Each step works from the outside in:

1. **Acceptance test first.** Take the spec's "Done when" criteria for the step and write each one as a test at the highest layer that can show it: an API test for the service, a Celery-task or agent-loop test for the agent, a Playwright journey for what a person sees. Run it and watch it fail for the right reason.
2. **Red, green, refactor, working inwards.** For each piece the acceptance test needs, write a failing unit test, write the least code that makes it pass, then tidy the code and the test while both stay green. Commit at each green.
3. **Close the step.** When the acceptance test passes, refactor across the step, run every check the way CI does, have it [reviewed](#14-branches-reviews-and-pull-requests) and open the pull request.

Rules that hold everywhere:

- No production code without a failing test that needs it. The few exceptions are covered another way: scaffolding and configuration (health checks and CI), Alembic migrations (constraint tests and `alembic check`), prompts ([evals](#24-language-models)) and pure styling (the design token test, and a check against `design/screens/`).
- One behaviour per test, named as a sentence: `test_a_second_run_waits_while_the_first_is_running`.
- Test through the public surface: API routes, tool functions, Celery task functions, and React components by role and text (Testing Library queries, never class names).
- Real PostgreSQL and Redis. Fakes only at the edges Fumbo doesn't own: the language model, SMTP, the Celery sender, the DNS resolver, the document converter and the clock.
- Every bug starts as a failing test that reproduces it.
- Wording is behaviour. Run states, approval outcomes, run names, approval titles and error messages are asserted word for word against DESIGN.md's "Voice & Content Strategy".

A first red test, from F5:

```python
# agent/tests/tasks/test_dispatch.py
def test_a_second_run_waits_while_the_first_is_running(make_task, make_run, sent_tasks, reload):
    task = make_task(trigger="recurring")
    make_run(task, status="running")
    waiting = make_run(task, status="queued")

    dispatch(task.id)

    assert sent_tasks == []
    assert reload(waiting).dispatched_at is None
```

And one for the web, from F4:

```ts
// web/__tests__/lib/utils/schedule.test.ts
it("describes a weekly schedule in plain words", () => {
  expect(describeSchedule({ cron: "30 15 * * 5", timezone: "Africa/Nairobi" }))
    .toBe("Every Friday at 15:30, Nairobi time");
});
```

### 1.3 Definition of done for a step

- [ ] Every "Done when" criterion the step covers has a test that failed before the change and passes after it.
- [ ] Role checks are router dependencies, and the [role matrix](#26-guard-tests-that-grow-with-the-code) covers every new route.
- [ ] Every new route that returns extracted data is in the [leak harness](#26-guard-tests-that-grow-with-the-code).
- [ ] New management tables have their migration, constraints and agent grants (§4.1), and `alembic check` passes.
- [ ] Interface text follows DESIGN.md: readable names only, the exact status words, sentence case, British spelling, figures in Geist Mono.
- [ ] Empty, loading and error states exist, and say what belongs there and what to do next.
- [ ] Every CI check passes locally: `ruff check`, `ruff format --check`, `mypy`, `pytest --cov`; `eslint`, `tsc --noEmit`, `vitest run`, `next build`; Playwright when the step touches a journey.
- [ ] The `pr-reviewer` agent reports no blockers.
- [ ] Decisions the step made are written into `spec.md`, `architecture.md` or `DESIGN.md` in the same pull request.

### 1.4 Branches, reviews and pull requests

- One short-lived branch per step, named as the create-pr skill says: 25 characters or fewer, for example `feat/run-dispatch`.
- Before opening the pull request, run the checks as CI does, then the `pr-reviewer` agent (`.claude/agents/pr-reviewer.md`), which checks the change against the spec and the architecture. Fix its blockers.
- Open the pull request with the create-pr skill (`.claude/skills/create-pr/`). Commit messages and pull requests carry no AI attribution.
- Questions the documents leave open are settled before the feature that needs them ([open questions](#61-questions-to-settle)), and the answer goes into the documents.

---

## 2. Test strategy

### 2.1 Layers

| Layer | service | agent | web |
|---|---|---|---|
| Pure units | SQL check, query builder, pagination, tokens and passwords | identifier and type checks, DDL translator, SQL check, address checks for fetching, summary builder | formatting, schedule builder, plain-language text, run view reducer, series colours, chart scales |
| Database | crud functions, constraints, role grants | tools, journal, dispatch, rollback | — |
| API | every route through httpx's `ASGITransport`, with a real database and Redis | — | — |
| Tasks and agent loop | — | Celery task functions called directly; the agent driven by scripted fake models | — |
| Components | — | — | Vitest and Testing Library in jsdom |
| End to end | Playwright against the Compose stack with [fake models](#24-language-models) | ← | ← |
| Evals | `service/evals/` | `agent/evals/` | — |

### 2.2 PostgreSQL in tests

- Tests run on PostgreSQL 18 with `deploy/postgres/init.sql` applied, so the four roles and four schemas are real. pytest-postgresql starts its own server locally and uses `noproc` against the CI service container or the Compose `db`.
- Once per test session a template database is built: the service's migrations, `cli.py bootstrap` and the [seed world](#27-the-seed-world). Each pytest-xdist worker clones it with `CREATE DATABASE … TEMPLATE`.
- **Default mode:** each test runs in a transaction that is rolled back afterwards. Code under test that opens a session joins it through a savepoint (SQLAlchemy's `join_transaction_mode="create_savepoint"`).
- **Committing mode** (`@pytest.mark.committing`): code that uses connections of its own (the reader role, advisory locks, races between two workers, Celery tasks) gets a fresh clone of the template, dropped afterwards.
- Tests connect with the same roles as production: the service as `fumbo_service` and `fumbo_reader`, the agent as `fumbo_agent` and `fumbo_reader`. A test that passes only as a database superuser proves nothing.
- The agent's test job applies the service's migrations first (§10.2), because the agent reflects the management tables.
- The agent's tests apply the service's migrations too, by running `alembic upgrade head` in the service's own environment. So both applications are always tested against the same tables.

### 2.3 Redis, Celery, email and time

- Redis is real: Compose locally, a service container in CI. Each test uses its own key prefix and channel names, so tests can run in parallel.
- The service never imports agent code. Its tests replace the Celery client with a recorder (`sent_tasks`) and assert the task name and arguments. The agent's tests call task functions directly, and one smoke test per task module runs through a real worker (`celery.contrib.testing.worker`). Each side pins the task names it sends or registers, so a rename fails both suites.
- The clock is frozen with time-machine wherever time matters: token expiry, schedules and time zones, approval timeouts, heartbeats, the sweep and countdowns.
- Email goes to a fake SMTP server in unit tests and to Mailpit in development and end-to-end runs.

### 2.4 Language models

- Both applications build their model from a `provider:model` string (§5.4). `fake:<fixture>` loads a scripted model: a JSON file listing each turn's message and tool calls, played back by a small subclass of LangChain's fake chat model that accepts bound tools. `fake:<folder>` holds several, each naming in `said` the messages it answers, so one stack can play every end-to-end journey. A turn's `seconds` makes it take that long, for journeys that watch a run or cancel it. `fake:` is refused when `ENVIRONMENT=production`.
- Agent-loop tests script whole runs: read the outline, write the plan, propose a table, insert rows, react to a rejection. Fixtures live in `agent/tests/fixtures/models/` and `service/tests/fixtures/models/`. End-to-end runs use the `journeys/` folder of each, mounted into the containers by `compose.e2e.yaml`.
- Unit tests of the graph use LangGraph's in-memory checkpointer; integration tests use the PostgreSQL checkpointer in the `langgraph` schema.
- Prompts are developed against evals, the test-first loop for model behaviour: write the expected tables for an agreed sample source (spec prerequisite 6), then change the prompt until the eval passes. Evals call a real provider, so they run nightly and before each release (§10.2), and by hand in step F12.4.

### 2.5 The web application

- Server Components stay thin: they fetch data and hand it to Client Components. Client Components, hooks, stores and utilities are tested with Vitest. Server Components, routing, redirects and the proxy are tested with Playwright, because Vitest can't render async Server Components (§10.1).
- Component tests mock the endpoint functions in `lib/api/` with `vi.mock`. Every fixture response is parsed with its zod schema first, so a fixture can't drift from its type.
- `EventSource` and streaming `fetch` bodies are replaced by small fakes that emit scripted chunks, including chunks split in the middle of an event.
- Fake timers cover debounced saving, polling (the bell, every 15 s), countdowns and the 5-second stop on looping motion. `prefers-reduced-motion` and window widths are set per test through `matchMedia`.
- Playwright runs against the production images of the Compose stack, with fake models. Journey files are named after the spec item they prove (`e2e/spec-09-approvals.spec.ts`), so the [traceability table](#5-traceability) can point at them.

### 2.6 Guard tests that grow with the code

Some tests guard a rule across the whole application, and each feature extends them:

- **Role matrix** (`service/tests/test_route_access.py`). Lists every route with the least role that may call it, and calls each one as nobody, an explorer, an admin and the superuser. A meta-test fails when a route is missing from the list, so no route ships without a decision about who may call it.
- **Leak harness** (`service/tests/test_access_leaks.py`). Calls every route that returns extracted data as an explorer with no grants, and checks the response holds no title, column title or value from the seed world's hidden table. A meta-test fails when a route in a data router (catalogue, data, dashboards, home, search, assistant) isn't registered. This is how spec 12's "Done when" is proved.
- **Appendix A pin** (`agent/tests/graph/test_approval_required.py`). Asserts that `APPROVAL_REQUIRED` is exactly the operations Appendix A marks "Yes". Changing it means changing the spec.
- **SQL check cases.** One file of accepted and rejected statements, each rejection with its reason, run against both applications' checks.
- **Design tokens** (`web/__tests__/design-tokens.test.ts`). Parses DESIGN.md's front matter and checks that every colour, radius, spacing and type token has the same value in `globals.css`.
- **Plain language on screen.** Playwright helpers used on every screen that shows data: `expectNoStoredNames(page)` fails if a physical table or column name from the seed world appears in the page text, and `expectPlainText(page)` fails on "null", "undefined", "NaN", "[object Object]", "SQL" or a stack trace.
- **Mirrored fixtures.** The SQL check cases (agent and service) and the widget spec examples (service and web) are kept in two places, because each application is built from its own folder. A CI step fails when the copies differ.

### 2.7 The seed world

A small, fixed world shared by tests, development and end-to-end runs. The names come from the design canvas.

- **People:** Amina Wanjiru (superuser), Brian Otieno (admin), an explorer given access to Domestic debt, and an explorer with no grants.
- **Settings:** set up; new tables hidden until access is granted.
- **Tasks:** CBK weekly bulletin (a web page, Fridays at 15:30, `Africa/Nairobi`) and KNBS CPI release (files that arrive, `knbs/*.pdf`).
- **Runs:** CBK weekly bulletin #146 and #147, completed, with events, operations, journal entries and a snapshot.
- **Data tables:** Exchange rates (visible to all explorers, linked to Currencies), Treasury bill auctions, and Domestic debt (only explorers given access), a few hundred rows each, every row with provenance.

`service/seed.py` builds it, for the service's tests (the `world` fixture), and through `cli.py seed` for development and end-to-end runs. A test of the agent's checks that it's a world the agent can work with. Data tables are created through the agent's database role with the system columns, keys and references of §4.3, so service tests see what production would.

### 2.8 Test tooling to add

These are test-only additions to the stack in §2, confirmed in F0:

- **Python:** pytest-asyncio (async tests and fixtures), pytest-xdist (parallel runs), time-machine (frozen clock), respx (stubbing httpx in the fetcher's unit tests), pytest-cov.
- **Web:** `@testing-library/user-event`, `@testing-library/jest-dom`, and `yaml` (to read DESIGN.md's front matter in the token test).
- **CI:** kubeconform (F24), and `@axe-core/playwright` for automated accessibility checks (F25).

### 2.9 Coverage and speed

- CI fails below 85% line coverage for each Python application and for `web/lib`, and below 95% for the modules that enforce safety: `agent/crud/ddl.py`, `agent/sql_guard.py`, `agent/utils.py`, `agent/sources/fetch.py`, `agent/graph/middleware.py`, `service/sql_guard.py`, `service/utils/sql_queries.py` and `service/dependencies.py`.
- Fast by default: a pure unit test takes well under a second, and each application's suite runs in under 3 minutes in CI with xdist. Tests that convert real PDFs with docling are marked `slow` and run in their own CI step, with docling's models cached.

---

## 3. Order of work

### 3.1 Milestones

| Milestone | Features | What is true at the end |
|---|---|---|
| **M1** Sign in and configure | F0–F3 | People sign in with the right role, the superuser manages users, and admins set Fumbo up. |
| **M2** Tasks run | F4–F7 | Admins create tasks. Runs start once, on a schedule or when a file arrives, one at a time per task, and admins are notified. Runs don't read anything yet. |
| **M3** Fumbo extracts, and asks first | F8–F12 | A run reads a source, builds and fills tables with provenance, and pauses for approval wherever Appendix A says. A first check with a real model against the CBK bulletin. |
| **M4** Runs can be watched, stopped and undone | F13–F15 | Live progress, summaries, cancelling, failure handling, re-runs, recovery from lost workers, and rollback. |
| **M5** Explorers explore | F16–F21 | Access control, the catalogue, raw rows, provenance, charts, starting layouts, dashboards, Home and search. |
| **M6** Explorers ask | F22 | The read-only assistant, with pinning. |
| **M7** Release | F23–F25 | Every "Done when" is automated, the evals pass, and Fumbo runs on Kubernetes. |

### 3.2 Dependencies

```mermaid
flowchart LR
    F0["F0 Foundations"] --> F1["F1 Sign in"]
    F1 --> F2["F2 Users"]
    F1 --> F3["F3 Settings and setup"]
    F3 --> F4["F4 Tasks"]
    F4 --> F5["F5 Runs"]
    F5 --> F6["F6 Triggers"]
    F6 --> F7["F7 Notifications"]
    F5 --> F8["F8 Structure changes"]
    F8 --> F9["F9 Rows and SQL check"]
    F4 --> F10["F10 Sources"]
    F9 --> F11["F11 Agent loop"]
    F10 --> F11
    F11 --> F12["F12 Approvals"]
    F7 --> F12
    F12 --> F13["F13 Live runs"]
    F12 --> F14["F14 Cancel and failure"]
    F14 --> F15["F15 Rollback"]
    F9 --> F16["F16 Access control"]
    F16 --> F17["F17 Catalogue"]
    F17 --> F18["F18 Charts"]
    F18 --> F19["F19 Table views"]
    F19 --> F20["F20 Dashboards"]
    F20 --> F21["F21 Home and search"]
    F13 --> F21
    F20 --> F22["F22 Ask"]
    F15 --> F23["F23 Acceptance and evals"]
    F21 --> F23
    F22 --> F23
    F5 -.-> F24["F24 Deployment"]
    F23 --> F25["F25 Hardening"]
    F24 --> F25
```

### 3.3 Working in parallel

- After F9, the explore track (F16 to F21) needs only data tables, which the seed world provides, so it can run alongside F10 to F15 when two people are working.
- F24 depends on no feature. Setting up staging after M2 catches deployment problems early.
- Inside a feature, the service and web halves of a step can be separate pull requests once the API's tests have fixed its shape.

---

## 4. Features

Each feature lists the spec items and architecture sections it builds, then its steps. Under each step, **Tests first** are the tests to write and watch fail, in roughly that order; **Then build** names what makes them pass where it isn't obvious. **Done when** maps the feature back to the spec.

### F0. Foundations

**Spec:** none directly; prerequisites 1, 4 and 5 shape the environment. **Architecture:** §2, §3, §4.1, §8, §10.

An empty stack in which every kind of test runs, locally and in CI, so every later step can start with a red test.

**F0.1 Repository and development environment**
- Replace the empty, untracked `.gitgnore` with `.gitignore`: `.env`, `.data/`, `.venv/`, `node_modules/`, `.next/`, `__pycache__/`, coverage output, `playwright-report/`, `test-results/`.
- `.env.example` with every variable in §8, plus `ENVIRONMENT` ([proposed additions](#62-small-additions-to-the-architecture)).
- `compose.yaml` with `db`, `redis` and `mailpit`; the application services join as their skeletons land. The files root holds `watched/`, `uploads/` and `snapshots/`.

**F0.2 Service skeleton and database roles**

Tests first:
- Role tests, connecting as each role:
  - `fumbo_reader` can read a table that `fumbo_agent` creates in `data`, with no extra grant.
  - `fumbo_reader` can't insert, update, delete or create anything, and an unqualified table name fails (empty `search_path`).
  - `fumbo_reader` can't read `management`, `data_archive` or `langgraph`; can't call `query_to_xml`, `table_to_xml`, `schema_to_xml`, `database_to_xml`, `cursor_to_xml` or `ts_stat`; and can't read `pg_stats` or `pg_stats_ext`.
  - `fumbo_agent` owns `data`, `data_archive` and `langgraph`.
- `GET /api/health` answers 200 without touching the database. `GET /api/ready` answers 200 when PostgreSQL and Redis answer, and 503 naming the one that doesn't.
- Start-up fails with a plain message when a required setting is missing.
- Alembic's autogenerate ignores tables in `data`, `data_archive` and `langgraph`: create one, and `alembic check` still passes.
- Unknown routes and validation errors answer in JSON with a plain `message`.

Then build: the uv project; `main.py`, `config.py`, `database.py` (management and reader engines); `models/base.py` with `schema="management"` and naming conventions; Alembic filtered with `include_name`; `deploy/postgres/init.sql`; ruff, strict mypy, and the pytest database fixtures described in [PostgreSQL in tests](#22-postgresql-in-tests); the multi-stage `Dockerfile` with `dev` and `prod` targets.

**F0.3 Agent skeleton**

Tests first:
- Celery settings: `acks_late`, prefetch 1, Redis `visibility_timeout` of 3 hours; `runs.execute`, `runs.resume` and `runs.rollback` routed to the `runs` queue and everything else to `default`.
- Reflection finds the management tables after migrations, and start-up stops with a plain message when they are missing.
- Log lines are JSON and carry `run_id` and `task_id` when they are bound.

Then build: the uv project; `main.py`, `config.py`, `database.py` (agent and reader engines, reflection of the management tables); the `Dockerfile`. Beat's schedule gains its entries as the tasks they start land (F6, F12 and F14).

**F0.4 Web skeleton and design foundations**

Tests first:
- The [design token test](#26-guard-tests-that-grow-with-the-code).
- `Logo` renders the mark alone or with the name, in `currentColor`, with the accessible name "Fumbo".
- `manifest.ts` returns the colours and icons listed in `design/brand/README.md`.
- The proxy's matcher skips `_next/*`, the icons, the manifest and `/healthz`, and matches everything else.
- ESLint rejects `dangerouslySetInnerHTML` (the test runs ESLint on a snippet).
- Playwright: `/healthz` answers 200, and responses carry the Content-Security-Policy of §7.3.

Then build: Next.js 16 with the App Router and strict TypeScript; the Tailwind CSS 4 theme from DESIGN.md; Geist and Geist Mono self-hosted, with a utility for `"zero" 1, "tnum" 1`; the icons from `design/brand/icons/`; `next.config.ts` with the CSP and the development rewrite; the Vitest and Playwright configuration and scripts (§10.1); the `Dockerfile`.

**F0.5 Continuous integration**
- `.github/workflows/ci.yml` with the `service`, `agent`, `web`, `docs` and `security` jobs of §10.2, and the mirrored-fixtures check. The `e2e` job arrives with the first journey in F1, and `images` in F24.

**Done when:** a pull request runs every job green; `docker compose up` starts `db`, `redis`, `mailpit`, `migrate`, `service`, `worker`, `beat` and `web`, and the health endpoints answer.

---

### F1. Sign in and sessions

**Spec:** 1 (log in and log out), assumption 1. **Architecture:** §6.1, §7.1, §7.2.

**F1.1 Users, passwords and sessions (service)**

Tests first:
- `cli.py bootstrap` creates the superuser from `SUPERUSER_EMAIL` and `SUPERUSER_PASSWORD` when there is none, and changes nothing the second time. The database refuses a second superuser.
- Emails are stored in lower case, and signing in ignores case.
- Passwords are stored as bcrypt hashes. Neither the password nor the hash appears in a response or a log line.
- `fumbo_agent` can read `users.id`, `email`, `role` and `is_active`, and not `password_hash`.
- `POST /auth/login` sets `fumbo_session`: HttpOnly, SameSite=Lax, Secure unless `ENVIRONMENT=development`, valid for 12 hours. The body holds the user.
- A wrong password and an unknown email get the same 401 and message, and a dummy hash is checked for unknown emails so the timing doesn't tell them apart.
- After 5 failed attempts for one email and address in 15 minutes, login answers 429 until the window passes ([open questions](#61-questions-to-settle)).
- `GET /auth/me` answers 401 with no cookie, a tampered token, an expired one, a `ver` that no longer matches `session_version`, or an inactive user.
- `POST /auth/logout` increments `session_version`, so the old cookie stops working everywhere.
- A request that changes something is refused with 403 when it has no `Origin` header or another site's. Reads need none.
- `require_role("admin")` admits admins and the superuser and refuses explorers; `require_superuser` admits only the superuser. The [role matrix](#26-guard-tests-that-grow-with-the-code) starts here.

Then build: `models/users.py` and its migration (the unique superuser index, the agent's column grants); `security.py`; `dependencies.py`; `api/auth.py`; the Redis counter for failed logins.

**F1.2 Sign-in screen and the app shell (web)**

Tests first:
- `LoginForm` needs both fields, marks a field in error with a red border and a sentence saying what to fix, disables its button while signing in, and shows the service's message as it is.
- The sidebar shows the admin section (the "ADMIN" eyebrow and its links) to admins and the superuser only, and Users to the superuser only. Under 1024 px it collapses to the mark.
- Signing out calls `/auth/logout` and lands on `/login`. The axios client sends any 401 to `/login`.
- Playwright (`spec-01-sign-in.spec.ts`): a visitor is sent to `/login`; the superuser signs in and sees the shell with the admin links; a wrong password shows the message; after signing out, the back button shows nothing from inside.

Then build: `(public)/login` as in `design/screens/sign-in.png` (its dot grid is the one decorative background); `proxy.ts`; `(app)/layout.tsx`, which calls `/api/auth/me` and builds the navigation by role; the session provider and SWR configuration; the `e2e` CI job with `compose.e2e.yaml`.

**Done when** (spec 1): users can log in and log out, and after logging in see only the screens their role allows. The navigation hides the rest and the service refuses it.

---

### F2. User management

**Spec:** 2. **Architecture:** §6.1.

**F2.1 Users API**

Tests first:
- `POST /users` (superuser) with an email and the admin or explorer role returns a temporary password once: 20 characters from `secrets`. Only its hash is stored, `must_change_password` is set, and `GET /users` never returns it.
- The superuser role can't be given (422), a taken email is refused (409), and admins and explorers get 403.
- A newly added user can sign in with the temporary password. Until they choose their own, every route except `/auth/me`, `/auth/password` and `/auth/logout` answers 403 with the code `password_change_required`.
- `POST /auth/password` checks the current password, applies the password rule ([open questions](#61-questions-to-settle)), clears `must_change_password`, increments `session_version` and sets a new cookie, so every other session stops working.
- `PATCH /users/{id}` moves a user between admin and explorer, effective on their next request: an explorer made admin can open `/tasks` straight away, and an admin made explorer gets 403. It can't touch the superuser, give the superuser role, or deactivate the caller. Deactivating a user revokes their sessions.
- `POST /users/{id}/password-reset` returns a new temporary password once; the old password stops working and every session is revoked. It doesn't apply to the superuser.

**F2.2 Users and change-password screens**

Tests first:
- `/users` lists email, role, status and last sign-in. Adding a user opens a dialog that shows the temporary password once, with a copy button and the words that it won't be shown again.
- Resetting a password and deactivating a user each ask for confirmation in a dialog whose confirming button is the danger button.
- A 403 with `password_change_required` sends the browser to `/change-password`, which leads to Home when done.
- Playwright (`spec-02-users.spec.ts`): the superuser adds an explorer; the explorer signs in with the temporary password, must choose a new one, and then sees the explorer navigation. After a reset, the old password fails.

**Done when** (spec 2): a newly added user can log in; after a reset the old password no longer works and the user is logged out everywhere; a role change takes effect on the user's next action. Sign-up being off is covered in F3.

---

### F3. Settings, first-time setup and self sign-up

**Spec:** 1 (sign up), 2 (the sign-up switch), 3, 4, assumption 2. **Architecture:** §4.2 (`system_settings`), §6.1, §6.2, §7.1.

**F3.1 Settings and setup API**

Tests first:
- The migration creates the single settings row (`CHECK (id = 1)`) with these defaults: not set up, sign-up off, a scan every 60 s, an approval timeout of 60 minutes, every email on, and new tables hidden until access is granted. `home_dashboard_id` arrives with dashboards in F20.
- `GET /settings` and `PATCH /settings` are for admins and the superuser; explorers get 403. `PATCH` validates each field (a scan interval of at least 15 s, beat's scan tick; an approval timeout between 1 minute and 7 days) and records `updated_by` and `updated_at`.
- Only the superuser can change `self_signup_enabled`. An admin trying gets 403 and nothing changes.
- `POST /setup/complete` marks the system set up, and keeps the first `setup_completed_at` if called again. It needs no tasks.
- `GET /auth/config` is public and says only whether self sign-up is on.
- `POST /auth/signup` answers 403 while sign-up is off. When it is on, it creates an explorer (assumption 2), signs them in, refuses a taken email and applies the password rule.
- Everything that reads the settings reads the live row. F6, F7 and F12 each test that a change applies from the next scan, notification or approval (spec 4).

**F3.2 Setup, settings and sign-up screens**

Tests first:
- Playwright (`spec-03-setup.spec.ts`): an admin's first sign-in to a system that isn't set up lands on `/setup`; finishing with no tasks leads Home; the next sign-in skips setup. An explorer is never sent to `/setup`.
- The settings form shows the sign-up switch to the superuser only. Switches are buttons with `role="switch"` and `aria-checked`. Saving shows a toast with `role="status"`.
- `/login` offers "Create an account" only when sign-up is on. With sign-up off, `/signup` says so in plain words and offers the way back.
- Playwright: the superuser turns sign-up on, a visitor signs up and lands on the explorer's Home; with sign-up off the page refuses.

Then build: `/setup` (the display headline and the settings form; "Create your first task" joins in F4), `/settings` and `/signup`.

**Done when:** spec 3 (the system is marked as set up, later logins skip setup, finishing with no tasks is allowed); spec 4 (changes are saved; their effect is tested in the features that read them); spec 1 sign-up; spec 2 "when self sign-up is off, only the superuser can create accounts".

---

### F4. Extraction tasks

**Spec:** 5 (tasks saved and listed). **Architecture:** §4.2 (`tasks`, `files`), §5.4 (sources), §6.2, §7.1. **Settle first:** issue #3.

**F4.1 Files and uploads**

Tests first:
- `resolve_inside_root()` refuses `../x`, absolute paths, `watched/../../x` and symlinks that lead out of the files root, and accepts ordinary relative paths.
- `POST /files` (admin) streams the upload to `uploads/<uuid>/<name>`, hashing as it goes, and records its size, SHA-256 and type. Names with `..`, slashes, NUL or too many characters are made safe. An upload over the size limit is refused with a plain message and leaves nothing on disk.
- Explorers get 403.

**F4.2 Tasks API**

Tests first:
- Each task rule in §4.2 is enforced twice, by the database (a direct insert fails) and by the API (422 with a sentence for the form): file arrival if and only if the source is the watched folder; the watched folder needs a pattern; recurring needs a schedule; a web page needs an address; a file needs exactly one of an upload or a path.
- A web address must be `http` or `https`. A file path outside the files root is refused when the task is saved.
- The schedule is checked with croniter, and the time zone must be a real IANA zone. With the clock frozen at Thursday 17 December 2026, 10:00 EAT, `30 15 * * 5` in `Africa/Nairobi` gives a next run of 18 December, 12:30 UTC. A zone with daylight saving (`Europe/London`) stays right across the change.
- A watch pattern is a relative glob with no `..`.
- Names are unique among tasks that aren't deleted, and a deleted task's name can be used again.
- `GET /tasks` lists the name, source, trigger, next run and the latest run's status. `PATCH` recomputes the next run when the schedule or zone changes. `DELETE` sets `deleted_at` and the task leaves the list. Cancelling its queued runs is tested in F5.
- Explorers get 403 on every task route.

**F4.3 Task screens**

Tests first:
- `toCron()` turns the form's schedule into cron: weekly on Friday at 15:30 → `30 15 * * 5`; daily at 06:00 → `0 6 * * *`; Monday, Wednesday and Friday → `30 15 * * 1,3,5`; monthly on the 1st → `0 6 1 * *`. `fromCron()` reads them back, and the two round-trip.
- `describeTask()` writes the "In plain words" panel of `design/screens/new-task.png` from the form and the settings: what Fumbo will read and when, that changes needing approval wait for an admin "up to 1 hour" (from the approval timeout), whether new tables stay hidden from explorers, and the first run ("Friday 25 December, 15:30 Nairobi time").
- Only valid pairs of source and trigger can be chosen: "Files that arrive" goes with "When a file arrives", and the other sources can't choose it.
- Suggestion chips add their sentence to the special instructions.
- The service's validation messages appear under the right field.
- Playwright (`spec-05-tasks.spec.ts`): create a recurring web-page task, see it listed with its next run, change its schedule, delete it.

Then build: `/tasks`, `/tasks/new` and `/tasks/[taskId]` (its runs join in F5); the setup screen gains "Create your first task".

**Done when** (spec 5, in part): tasks are saved and listed. F5 and F6 start them.

---

### F5. Runs: queue, numbers and dispatch

**Spec:** 5 (one-off tasks start right away; runs of a task never overlap), 11 (the run list, statuses and numbers). **Architecture:** §4.2 (`runs`, `run_events`), §5.1, §5.2, §5.3.

**F5.1 Runs and their numbers**

Tests first:
- Inserting a run numbers it in the same transaction, from `tasks.last_run_number`: 1, 2, 3. Two runs created at the same moment for one task get two consecutive numbers (a committing test with two connections). A cancelled run keeps its number, and the next run takes the one after.
- The database refuses a second active run of a task and a repeated number (the indexes in §4.2).
- Saving a one-off task queues run #1 (`one_off`, triggered by the admin) and sends `runs.dispatch(task_id)`.
- Deleting a task cancels its queued runs. A run in progress carries on, and the task's run history stays.

**F5.2 Dispatch and execute (agent)**

Tests first:
- With no active run, `runs.dispatch` marks the oldest queued run dispatched and sends `runs.execute(run_id)`. With a run that is running, awaiting approval, or queued and already dispatched, it sends nothing and the new run waits (spec 5's rule).
- Two dispatches of one task at the same moment send one `runs.execute` (the advisory lock; a committing test).
- `runs.execute` does nothing for a run that isn't queued and dispatched, so a redelivered message never runs a run twice.
- A run goes from running to completed, with `started_at`, `finished_at`, and status events numbered 1, 2, 3 with no gaps. Then the task is dispatched again, so its next queued run starts. The run reads nothing yet: F10 and F11 fill in the middle.
- Each event is published on `fumbo:runs:{id}` after it commits.

**F5.3 Runs API and screens**

Tests first:
- `GET /runs` (admin) lists newest first, filters by status and task, and pages. `GET /runs/{id}` and `GET /runs/{id}/events?after=` return a run and its events in order. Explorers get 403.
- `RunStatus` shows each state as its mark and its exact word: Waiting to start (an outlined circle), Running (a pulsing blue circle and three dots), Waiting for approval (an amber square), Completed (a green square), Failed (a red square), Rolled back (↺) and Cancelled (a grey dash). Looping motion stops after 5 seconds outside the live run, and at once with reduced motion.
- Formatting helpers: "18 Dec 2026", "Fri 18 Dec 2026, 15:30 EAT", "2m 14s", "42 min left", and runs named "CBK weekly bulletin #148".
- Playwright (`spec-11-runs.spec.ts`): saving a one-off task makes run #1 appear on the task and in the run list, and complete.

**Done when:** spec 5 "one-off tasks start right away", and runs of one task never overlap; spec 11's run list, with statuses and numbers that never change.

---

### F6. Triggers: the schedule and the watched folder

**Spec:** 5 (recurring and file-arrival tasks start; unhandled files are flagged), 4 (the scan interval). **Architecture:** §5.3.

**F6.1 The schedule**

Tests first, with the clock frozen:
- `schedule.tick` creates a `recurring` run for each enabled task, not deleted, whose next run has passed. It sends `runs.dispatch` and moves the next run on in the task's time zone.
- Two ticks in the same minute create one run.
- A task whose last run is still going gets its new run queued, and that run waits (F5).
- After beat has been down across several scheduled times, one catch-up run is created, not one per missed time ([open questions](#61-questions-to-settle)).
- Disabled and deleted tasks are skipped.

**F6.2 The watched folder**

Tests first, with a temporary files root:
- `watch.scan` does nothing until `watch_interval_seconds` has passed since the last scan. It reads the setting each time, so a change applies from the next check (spec 4).
- It ignores hidden files, partial downloads (`.part`, `.tmp`, `.crdownload`, `~$…`) and files whose size or modification time changed since the previous scan. Those are picked up once they settle.
- A new file is hashed and recorded (`watched`, `new`), then matched against the patterns of enabled file-arrival tasks with `PurePath.full_match`, so `cbk/*.pdf` and `**/*.xlsx` both work. Each match queues a `file_arrival` run with `trigger_file_id`, and the file becomes `handled`. A file that matches several tasks starts a run of each.
- A file no task handles becomes `unhandled`. F7 adds its notification.
- The same path with the same content is detected once; new content at the same path is a new file.
- A symlink in `watched/` that points out of the files root is ignored.
- The time of the last scan is kept in Redis, and losing it only makes the next scan early.

**F6.3 Unhandled files**

Tests first:
- `GET /files?status=unhandled` and `PATCH /files/{id}` (ignore), for admins only.
- The tasks page lists the files no task handles, with "Ignore" and "Create a task for it", which opens the task form with the pattern filled in.
- Playwright: a file dropped into `.data/files/watched/` (the end-to-end settings scan every 15 s) starts a run of the matching task, and an unmatched file is listed.

**Done when** (spec 5): recurring tasks start on schedule; file-arrival tasks start when a file they handle appears; unhandled files are flagged.

---

### F7. Notifications and email

**Spec:** 4 (which events email admins), 5 (unhandled files are flagged), 9 and 11 (later kinds). **Architecture:** §4.2 (`notifications`), §6.6.

**F7.1 Creating and emailing notifications (agent)**

Tests first:
- One notification per active admin, the superuser included. None for explorers or inactive users.
- `email_wanted` copies the kind's email setting at the moment the notification is created.
- Titles name runs by task and number ("CBK weekly bulletin #148 failed") and files by name.
- `notify.email` sends one message per notification, with a link built from `PUBLIC_BASE_URL`, and sets `emailed_at`. A notification already emailed is skipped. An SMTP failure is retried with backoff and leaves `emailed_at` empty.
- `watch.scan` now creates `unhandled_file` notifications.

**F7.2 The bell**

Tests first:
- `GET /notifications` returns the caller's own notifications, newest first and paged; `GET /notifications/unread-count` counts them; `POST /notifications/{id}/read` works only on the caller's own (another's is 404). Explorers get 403.
- The bell appears for admins only, polls the unread count every 15 s, opens a list, and marks an item read when it is opened.

**Done when:** an unhandled file reaches every admin in the app and, when its setting is on, by email. F12 adds "approval needed" and "approval timed out", and F14 "run failed", each with its own tests.

---

### F8. Data store: structure changes and the schema description

**Spec:** 7, 8. **Architecture:** §4.3, §4.4, §5.3 (locks), §5.5, §5.6. **Settle first:** issue #4.

The agent's structure tools as plain functions, before any model calls them. F12 puts approval in front of the ones that need it.

**F8.1 The DDL translator (pure)**

Tests first, one per operation and one per rejected input:
- Names match `^[a-z][a-z0-9_]{0,62}$`, and names starting with `_` are reserved. Refused: `_x`, `1a`, `Rates`, 64 characters, `a;drop`, `é`. Every identifier goes through `sql.Identifier`.
- Types: string → `TEXT`, string with `date` → `DATE`, with `date-time` → `TIMESTAMPTZ`, with `uuid` → `UUID`; number → `NUMERIC`; integer → `BIGINT`; boolean → `BOOLEAN`; object and array → `JSONB`. `x-sql-type` must be on the allow-list, such as `NUMERIC(12,4)` within sane bounds; `TEXT); DROP TABLE x; --` is refused.
- `create_table` needs a title, a description, at least one column and a primary key made of data columns. Its DDL adds the system columns (`_row_id`, `_run_id` referencing `management.runs`, `_source_section`, `_inserted_at`), the index on `_run_id`, a foreign key and an index for each `x-references`, and `COMMENT ON` for the table and its columns.
- `change_table` (description, rename), `add_column` (nullable when the table has rows), `change_column` (type, with an archive copy and `USING`; nullability; key; reference; description; rename), `remove_column` (archive, then drop) and `remove_table` (move to `data_archive`) each produce the right DDL, inverse DDL, JSON Patch and inverse patch.

**F8.2 Applying structure changes (PostgreSQL)**

Tests first:
- The service migration adds `data_tables`, `data_columns` and `schema_changes`, with the indexes in §4.2 and the agent's grants.
- Each tool runs its DDL, the schema description update and its `schema_changes` entry in one transaction. A failure injected after the DDL leaves no trace of any of them.
- A new table's visibility comes from `new_table_visibility` at the moment it is created.
- `render_json_schema()` of a fixture equals the example in §4.4.
- The search vector covers the table's title, name and description and its columns' titles, names and descriptions: searching "shilling" finds Exchange rates.
- Tools check the live schema description. Creating a table that now exists returns a plain "already exists" and changes nothing; referring to a removed column is refused.
- A structure change takes the exclusive advisory lock and a row write the shared one: a row write waits for a structure change, but not for another row write (a committing test with two connections).
- Each DDL statement runs with `lock_timeout = '5s'` and retries with backoff. A lock held briefly elsewhere is waited out; one held too long fails with a plain message.
- The drift check finds nothing after any sequence of tool calls, and lists the differences after an `ALTER TABLE` made outside the tools.
- Past the context budget, the agent's view of the schema becomes a list of names and descriptions plus `describe_table`.

**Done when** (spec 7 and 8, before approval): every structure operation in Appendix A works, journals itself, and keeps the schema description, with readable names, in step with the data.

---

### F9. Data store: rows, duplicates, revisions and the SQL check

**Spec:** 6 (no duplicates; revisions), 7, 10 (provenance). **Architecture:** §4.5, §5.5, §5.7 (frozen rows), §5.8, §6.3.

**F9.1 The SQL check (pure)**

Tests first, from the shared cases file:
- Accepted: one `SELECT`, with CTEs, joins, aggregates, window functions, and the date, number and text functions on the allow-list.
- Refused, each with its reason: two statements; `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `COPY` and DDL; `SELECT … INTO`; `FOR UPDATE` and `FOR SHARE`; any schema but `data`, quoted or not (`"pg_catalog"."pg_stats"`), including `information_schema`, `management`, `data_archive` and `langgraph`; tables the caller may not see; functions off the list (`query_to_xml`, `ts_stat`, `pg_read_file`, `set_config`, `pg_sleep`, `dblink`, `lo_import`); and comments or mixed case used to hide any of these.
- The SQL that runs is regenerated from the parsed tree, with every table written `data.<table>`, and a CTE's name is never mistaken for a table.

**F9.2 Row tools**

Tests first:
- The service migration adds `row_changes` and its indexes.
- `insert_row` and `insert_rows` stamp `_run_id` and `_source_section`. A section the source doesn't have is refused. A column the table doesn't have, or a value of the wrong type, is a tool error in plain words that tells the agent to change the structure first, and nothing is loaded.
- Inserting the same rows again stores nothing and counts them as already stored. A stored row with a different value comes back as a revision candidate (`key`, `column`, `stored`, `new`), and nothing is written. A value missing from the new data is not a revision.
- A row whose reference points at no stored row is refused by its foreign key, with a plain message.
- 5,000 rows are written in batches, not one statement per row (the statement count is asserted).
- `search_rows` supports `=`, `!=`, `<`, `<=`, `>`, `>=`, `LIKE` and `ILIKE`, escapes wildcards in values, refuses unknown columns and applies a row limit.
- `query_data` runs only checked SQL, through the reader role, in a read-only transaction with a statement timeout and a row limit.
- `update_rows` and `delete_rows` build a preview that freezes the matching rows (each `_row_id` and a hash of its values) and shows before → after for up to 20 of them. More than 10,000 matching rows is refused. Applying changes only the frozen rows: a matching row added later is untouched. If a frozen row changed after the preview, the operation fails with "rows changed since approval" and writes nothing. Updates journal the changed columns' before-images and flag revisions. Deletes need at least one filter and journal the full row, system columns included.
- Each row tool call writes one `values` event: the table, the section and its pages, and how many values were new, already stored, waiting for approval or revised. It never carries the values.
- Provenance: a value's run is named by the latest `row_changes` entry for its row and column that no rollback has reverted, and otherwise by the row's `_run_id`. Its section comes from the same place.

**Done when:** storing the same rows twice stores nothing new (end to end in F11); a revision can't change a stored value except through `update_rows`, which F12 gates; provenance resolves for every value.

---

### F10. Sources: fetch, snapshot and convert

**Spec:** 5 (sources), 6 (reads the source; records the part each value came from). **Architecture:** §4.5 (snapshots), §5.4 (sources), §5.12.

**F10.1 Fetching web pages safely**

Tests first, with a fake resolver and local test servers:
- Only `http` and `https`; `file:`, `ftp:`, `gopher:` and `data:` are refused.
- Every resolved address is checked, and any of these refuses the fetch: private (10/8, 172.16/12, 192.168/16), loopback, link-local, CGNAT (100.64/10), cloud metadata (169.254.169.254, `fd00:ec2::254`), unique-local and link-local IPv6, IPv4-mapped IPv6 (`::ffff:127.0.0.1`), and NAT64 (`64:ff9b::/96`) or 6to4 (`2002::/16`) wrapping a private address. One private address among public ones still refuses it.
- The connection goes to the checked address, with the original host name used for SNI and the `Host` header, so a resolver that answers differently the second time can't move the connection.
- Every redirect is checked the same way; a redirect to 127.0.0.1 is refused.
- Size and time limits apply. Timeouts and 5xx answers are retried with backoff; 4xx answers aren't. Errors are plain words: "The source page could not be reached."

**F10.2 Snapshots and source records**

Tests first:
- Content is stored at `snapshots/<sha256>`, written once and never changed.
- `sources` rows are unique by SHA-256 and origin, and a run points at its source.
- `GET /sources/{id}/snapshot` (service, admins only) streams the snapshot with its type.

**F10.3 Converting sources**

Tests first, with small fixture files in `agent/tests/fixtures/sources/`:
- CSV → one section holding the table; Excel → one section per sheet; HTML → sections by heading, tables kept as tables, scripts and styles dropped.
- PDF, through docling (`slow`): sections with titles and the pages each covers.
- Size and page limits apply, and a page that can't be read fails with a sentence naming the page.
- Every path resolves inside the files root.
- The converter sits behind a small interface, so the agent-loop tests use a fake one.

**F10.4 Wrapping sources for the model**

Tests first:
- The source is wrapped in a tag with a random suffix chosen per run (`<source-7f3a9c>`), and any text in the source that looks like the tag is escaped.
- The outline lists each section's index, title and pages. `read_source(i)` returns section *i* wrapped the same way, and an index out of range is a tool error.

**Done when:** a file or web page of each supported kind becomes sections with pages, snapshotted and recorded; a hostile address or path is never fetched or read.

---

### F11. The agent loop

**Spec:** 6, 11 (what a run records). **Architecture:** §5.1, §5.4, §5.9.

**F11.1 Building the agent**

Tests first:
- `make_model("fake:<fixture>")` plays a scripted model. `fake:` is refused when `ENVIRONMENT=production`, and an unknown provider stops start-up with a plain message.
- The first model call receives the system prompt; the run context (task name and description, the source, its retrieval time and hash, today's date); the schema description as JSON Schema; the wrapped outline and first section; and the special instructions.
- `APPROVAL_REQUIRED` is [pinned](#26-guard-tests-that-grow-with-the-code).
- The middleware runs in the order of §5.4. A tool that raises becomes an error message the model sees, and the run carries on.
- `write_todos` writes a `plan` event, with every step and its state, each time the plan changes.
- The checkpointer's thread ID is the run's ID.

**F11.2 Running a source end to end**

Tests first, with a scripted model, a fixture CSV and a table made through F8:
- A run reads the outline, writes a plan, inserts rows and completes: rows stored with their section and run; events in order (status, plan, tool calls and results, values, messages, summary); a clean drift check; status completed.
- Running the same source again inserts nothing and counts the rows as already stored (spec 6 "Done when").
- A source with a column the table lacks: the first insert is refused, the scripted model adds the column, and the retried insert loads every row. A source related to another table loads rows that reference it (spec 6 "missing columns are fixed before loading" and "related data is linked").
- A scheduled or file-arrival run whose source has the same SHA-256 as the task's last completed run completes as "source unchanged", without calling the model. A re-run always reads the source.
- A run that reaches the maximum number of model turns or tokens fails with a plain reason.
- A tool call already applied returns its recorded result when it is replayed, and writes nothing twice.
- Model tokens are published to Redis but not stored; each complete message is stored once.
- `runs.execute` now runs the agent.

**F11.3 The run log in words (web)**

Tests first:
- `logLine(event)` turns each event into a time, a glyph and a sentence (› reading, ✓ done, ! retrying, ⏸ waiting, + added, ± revised), such as "Added 62 rows to Exchange rates" or "4 values are already stored — skipped them". No stored names and no JSON.
- The run page shows the log of a finished run.

**Done when** (spec 6, before approval): the agent reads the task instructions, the source and the schema description; can't load data the structure doesn't fit until the structure is fixed; skips data already stored; and loads new rows linked to related data, each recording its source, section and run.

---

### F12. Approvals

**Spec:** 9, 7 (operations that need approval), 4 (the approval timeout and its emails). **Architecture:** §5.4 (the approval guard), §5.7. **Settle first:** issues #4 and #5, and the reason Fumbo gives ([proposed additions](#62-small-additions-to-the-architecture)).

**F12.1 Pausing, deciding and resuming (agent)**

Tests first:
- Each gated tool (`create_table`, `remove_table`, `change_column`, `remove_column`, `update_rows`, `delete_rows`) pauses the run before any write: no DDL runs and no row changes. Tools that don't need approval never pause.
- A pause stores an `approvals` row (pending, expiring after the live approval timeout) and an `operations` row per proposed call. Each operation has its `args_digest` (the SHA-256 of the canonical arguments, the same whatever the key order) and the preview listed in §5.7, naming the section and pages the change came from. A type change says that it rewrites the table, how many rows it has, and how many values wouldn't convert.
- The run goes to `awaiting_approval`, the worker returns, and admins get `approval_needed` notifications, emailed when the setting is on.
- On resume, an approved operation runs through the guard, which claims it in the write's own transaction. Changed arguments, or a second claim on the same approval, are refused and nothing is written.
- A rejection reaches the model as a rejection, carrying the admin's feedback word for word, and the scripted model carries on without the change.
- In an approval holding two operations, one approved and one rejected, only the approved one is applied.
- `approvals.expire` closes an approval past its time. Undecided operations become timed out, decided ones keep their decision, the model is told they timed out, and admins get `approval_timed_out`.
- `runs.resume` moves the run back to running with a conditional update, so a duplicate message does nothing.

**F12.2 Approvals API**

Tests first:
- `GET /approvals` lists pending approvals first, each with its run's name and the time left. `GET /approvals/{id}` returns its operations and previews, with tables and columns by readable name. Explorers get 403.
- `POST /approvals/{id}/decisions` records approve, reject, or feedback (which needs a message) on operations still proposed; deciding one twice is 409. `decided_by` and `decided_at` are recorded.
- The last decision closes the approval with the conditional update and sends exactly one `runs.resume`. Two admins deciding the last operation at the same moment still send one (a committing test).
- An admin's last decision racing `approvals.expire` ends with one resume and consistent statuses (§10.1).

**F12.3 Approval screens**

Tests first:
- `approvalTitle(operation)` writes the title in words: "Create a table: Foreign exchange reserves", "Store “Amount accepted” as a number", "Correct 4 exchange rates for 11 December", "Remove the Notes column from Domestic debt", "Delete 12 rows from Fuel pump prices". Kind labels include New table, Change a column, Revised figures and Remove data.
- The detail view of `design/screens/approval.png`: stored and new values side by side, with signed differences; the source section, with the changed figures highlighted; "If you approve" and "If you reject"; the countdown ("Treated as rejected in 47:12", with fake timers); "Approve change", "Reject", and "Give feedback", whose dialog needs a message; "0 of 3 decided".
- Outcomes use the exact words: Waiting for a decision, Approved, Rejected, Timed out, Cancelled.
- The sidebar shows the amber count of approvals waiting.
- Playwright (`spec-09-approvals.spec.ts`, fake model `create-and-load`): a one-off task on an uploaded CSV pauses to create a table; approving it lets the run create the table and load the rows. A second journey rejects with feedback, and the run completes without the change, with the feedback in its log.

**F12.4 First check with a real model (by hand)**
- Run the CBK weekly bulletin through a real provider and compare the stored tables with the agreed expected result (spec prerequisite 6). Write down what went wrong in `agent/evals/README.md` and adjust the prompt. This is the first eval, which F23 automates. It comes here because extraction quality is the project's largest risk, and it is cheaper to learn about it before the screens are built.

**Done when** (spec 9 and 7): no operation that needs approval ever runs without it; the run resumes once an admin decides or the approval timeout passes; feedback reaches the agent; admins are notified in the app and by email.

---

### F13. Live runs and run summaries

**Spec:** 11 (live progress, the plan, the page being read, values per page, the summary, the log). **Architecture:** §5.9, §7.2; DESIGN.md "The live run". **Settle first:** where "Latest rows stored" comes from ([proposed additions](#62-small-additions-to-the-architecture)).

**F13.1 The run stream (service)**

Tests first:
- `GET /runs/{id}/stream` sends the stored events after `Last-Event-ID`, then live ones. It subscribes before it reads the backlog, so an event published in between arrives once, and repeated sequence numbers are dropped.
- Tokens pass through without being stored. A heartbeat comment goes out every 15 s, and responses carry `Cache-Control: no-cache, no-transform`.
- Viewers in one process share one Redis subscription, and no database connection is held while streaming.
- The stream ends after a run's final event. Explorers get 403, and an unknown run is 404.

**F13.2 The run summary (agent)**

Tests first:
- At the end of every run, `runs.summary` holds, from the operations and the journal: tables and columns created, changed or removed; rows inserted, updated or deleted; duplicates skipped; revisions applied, rejected or timed out; and every operation that was rejected or timed out.

**F13.3 The live run screen (web)**

Tests first:
- `runView(state, event)`, a pure reducer tested on event recordings from F12's scripted runs, builds: the current action and the page or section being read; the plan and "Step 4 of 10"; the values on each page, by kind; and the counters (rows added, already stored, revised, needing approval).
- Sources without pages count sections instead.
- `useRunStream` reconnects with `Last-Event-ID` and never shows an event twice.
- The value chart draws a new value as a filled blue dot, one already stored as a hollow grey ring, a revised one as a filled amber square and one needing approval as a hollow amber square, with a legend: shape tells them apart as well as colour (DESIGN.md's correction to the screen).
- "Pause animation" stops the motion. With reduced motion, the screen shows a still snapshot and "Play the run".
- The sidebar shows "1 live" with a pulsing dot while a run is going.
- The summary view of `design/screens/run-summary.png`: the counters, what changed table by table, the decisions in the run with feedback quoted, and the log with Download.
- Playwright (`spec-11-live-run.spec.ts`): follow a scripted run live, reload halfway and pick up where it was, and see the summary when it finishes.

**Done when** (spec 11): progress appears live as the run happens; every run's log and summary are kept and can be read later.

---

### F14. Cancel, failure, re-run and recovery

**Spec:** 11 (cancel, failure, re-run), 5 (deleting a task). **Architecture:** §5.3 (sweep, prune), §5.11. **Settle first:** issue #6.

**F14.1 Cancelling**

Tests first:
- A run waiting to start is cancelled with a conditional update. If it was already dispatched, `runs.execute` won't start it.
- A running run gets `cancel_requested_at` and `cancelled_by`. The cancel check stops it before its next model or tool call: the step in progress finishes, the summary is written, the status becomes cancelled, and the task's next queued run is dispatched.
- For a run awaiting approval, one transaction records the request and closes the approval and its undecided operations as cancelled. The resume ends the run without calling the model.
- A finished run can't be cancelled (409).

**F14.2 Failure and re-run**

Tests first:
- An unhandled error fails the run with a reason in plain words, never a stack trace. The changes made so far stay, journaled and in the summary. Admins get `run_failed`, emailed when the setting is on, and the next queued run is dispatched.
- A run that reaches the 2-hour limit fails, and says so.
- `POST /runs/{id}/rerun` queues a new run with `rerun_of_id` and the `rerun` trigger: the same file for file runs, and a fresh fetch for web pages (or as issue #6 decides).

**F14.3 Recovery**

Tests first:
- A background thread updates `heartbeat_at` every 30 s, even during a slow conversion or model call.
- `runs.sweep`: a run with a stale heartbeat and a cancel request ends as cancelled. The first time a run's worker is lost, the run resumes from its checkpoint (`recoveries` becomes 1); the second time, it fails. The sweep re-sends `runs.dispatch`, `runs.execute` and `runs.resume` for runs stuck between steps, and `notify.email` for notifications still not emailed after 5 minutes. Each re-send is harmless when the work was already done.
- On shutdown, a worker stops after its current step, and the run resumes on another worker.
- `maintenance.prune` deletes the checkpoints of runs that finished more than 30 days ago, and keeps their events, summaries and journal.

**F14.4 Screens**

Tests first:
- "Cancel run" asks for confirmation and says what happens to the changes already made. "Re-run" starts a new run and opens it.
- A failed run shows the reason, the changes made before the failure, and "Re-run" and "Roll back run".
- Playwright (`spec-11-cancel.spec.ts`): cancel a scripted run while it is running and while it waits for approval; re-run a failed run.

**Done when** (spec 11): failed runs show their reason and the changes made so far, and can be re-run; a cancelled run stops within one step, keeps its log and summary, and can be rolled back (F15).

---

### F15. Rollback

**Spec:** 10 (rollback). **Architecture:** §5.10.

**F15.1 Planning**

Tests first:
- For a run with nothing after it, the plan reverts everything.
- A later run blocks a change when it inserted into a table or column the run created, or changed that structure; updated or deleted rows the run inserted or updated; or inserted rows that reference rows the run inserted. The plan lists each blocked change and the run blocking it.
- A later run that only skipped the run's rows as already stored doesn't block. The plan lists it as a warning, so it can be re-run afterwards.
- Runs that are running or awaiting approval can't be rolled back (409).

**F15.2 Rolling back**

Tests first:
- Rolling back run A, which created a table, added a column, and inserted, updated and deleted rows, restores everything: inserted rows deleted; updated rows restored from their before-images; deleted rows back with their original `_row_id`, `_run_id` and `_inserted_at`; structure changes reverted newest first, with archived data restored; the schema description restored and the drift check clean; journal entries marked with the rollback; the run rolled back, with the rollback in its log.
- It all happens in one transaction: a failure injected halfway changes nothing, and the rollback fails with its reason.
- A plan that went stale between planning and confirmation is found when the rollback runs, which stops and asks for confirmation again.
- When some changes are blocked, the run keeps its status and is "Partly rolled back". After the blocking run is rolled back, rolling back again finishes the job and the run becomes rolled back.
- `runs.dispatch` treats a running rollback as an active run of its task, and a rollback waits while a run of its task is active.
- Rollbacks send heartbeats; `runs.sweep` fails lost ones and re-sends stuck ones.

**F15.3 API and screens**

Tests first:
- `POST /runs/{id}/rollbacks`, `GET /rollbacks/{id}`, `POST /rollbacks/{id}/confirm` and `POST /rollbacks/{id}/cancel`, for admins only, follow the states in §4.2.
- "Roll back run" is a secondary button on the run page. Its dialog shows the plan (what will be reverted, what stays and which run blocks it, and any warnings) and confirms with the danger button.
- The run page shows "Rolling back" while it runs, and "Partly rolled back" with what stays and a link to roll back each blocking run first.
- Playwright (`spec-10-rollback.spec.ts`): runs A and then B change one table; rolling back A is partial and names B; rolling back B, then A, completes.

**Done when** (spec 10): after a rollback the stored data is as it was before the run, except for changes later runs depend on, which are listed; completed, failed and cancelled runs can be rolled back; a rollback is confirmed first and recorded in the run's log.

---

### F16. Data access control

**Spec:** 12. **Architecture:** §6.3.

Tests first:
- `allowed_tables(user)`: admins and the superuser see every table not removed; explorers see the tables visible to all plus their grants; a removed table is never allowed.
- The service migration adds `table_grants`.
- `GET /access` lists explorers and their grants, and `PUT /access/{user_id}` replaces an explorer's grants. Admins and the superuser can't be given grants (422). Admins only.
- `PATCH /catalogue/{id}` sets a table's visibility, for admins only.
- A table the agent creates follows the visibility setting, end to end with a scripted run.
- The [leak harness](#26-guard-tests-that-grow-with-the-code) and its meta-test start here. Every data route from F17 to F22 joins it in the step that adds the route.
- `/access` shows explorers against tables, with a visibility switch per table ("All explorers" or "Only explorers given access"), and saves them together.

**Done when** (spec 12): admins choose which tables each explorer can see, and new tables follow the setting. "An explorer never sees data from a table they have no access to" is proved route by route in F17 to F22.

---

### F17. Data tables: catalogue, rows and provenance

**Spec:** 13 (find and view tables), 8 (readable names), 10 (provenance). **Architecture:** §4.5, §6.2, §6.3, §7.1. **Settle first:** how "Filled by" is worked out ([open questions](#61-questions-to-settle)).

**F17.1 Catalogue and rows API**

Tests first:
- `GET /catalogue?q=` returns only allowed tables, searched by title, description and column titles, filterable by the task that fills them, with row and column counts and the time of the last change.
- `GET /catalogue/{id}` returns the table's columns (titles, descriptions, and how each is written) and its related tables in both directions, only those allowed. A table the caller can't see answers 404, not 403, so its existence isn't revealed.
- `GET /data/{id}/rows?before=&limit=` pages by `_row_id`, newest first, at most 200 rows a page, columns in order and system columns hidden.
- `GET /data/{id}/rows/{row_id}/provenance?column_id=` returns the run (its task, number and time), the source and when it was retrieved, the section with its pages, and whether the value was revised. Admins also get a link to the run and any revision waiting for approval.
- All four routes join the leak harness.

**F17.2 Catalogue and table screens**

Tests first:
- `describeColumn()` says how a column is written: "number, 4 decimals", "date", "text", "yes or no".
- The catalogue of `design/screens/data-tables.png`: search; the source chips; grid and list views; a card per table with its description, "Filled by", counts in Geist Mono and the date of the last change; "Hidden from explorers" and "Manage access" for admins only. Card sparklines arrive in F18.
- The table page's header and its Rows, Columns and History tabs (Overview arrives in F19). Rows are paged, with figures right-aligned. Hovering over, focusing or clicking a value opens its provenance; explorers see no link to the run.
- Playwright (`spec-13-catalogue.spec.ts`): an explorer finds a table, pages through its rows and opens a value's provenance. A table they can't see is in no list, and its address shows "not found". `expectNoStoredNames` passes on every screen.

**Done when:** every table a user has access to can be found and viewed as paged raw data (spec 13, in part); any stored value can be traced to its source, the part of the source, and its run (spec 10); screens show readable names, never stored ones (spec 8).

---

### F18. Widgets, queries and charts

**Spec:** 13 (chart and table types suit the data). **Architecture:** §6.4, §7.3; DESIGN.md "Charts".

**F18.1 Widget specs and queries (service)**

Tests first:
- The widget spec model accepts and refuses the shared examples, which the web's zod schema also uses.
- Stored specs hold table and column IDs, and the resolver names them as they are now, so a widget keeps working after the agent renames its table or column.
- The query builder compiles selects, `count`, `sum`, `avg`, `min` and `max`, time buckets, filters, grouping, ordering and a limit into SQLAlchemy Core with bound values. Unknown columns and aggregates answer 422.
- `POST /data/query` checks access (a table not allowed answers 404), runs on the reader engine with a 10 s statement timeout, caps the number of points, and returns column titles and formats. It joins the leak harness.

**F18.2 Charts (web)**

Tests first:
- Formatting: "KES 129.41", commas for thousands, a real minus sign, a plus sign on changes, a fixed number of decimals per column, "7.910%", percentage points, and dates.
- `seriesColours(entities)` hands out the eight hues in order by entity. Hiding one never recolours the others; a ninth folds into "Other"; ordered categories, such as Treasury bill tenors, take the blue ramp; status colours are never used.
- Scales give about four grid lines at round values. Bars take 56% of their slot up to 14 bars, and the full slot less 2 px above that; the latest bar can be highlighted with the others at 60% opacity.
- Line, area, bar, scatter, heatmap, stat, sparkline and table widgets draw their marks from fixture data. Two or more series get a legend, and up to four are labelled at the end of their lines. Hovering shows the crosshair and a tooltip. Every chart can switch to a table. With reduced motion nothing animates.
- Stat tiles show the label, the figure, a change with ↗ or ↘ and a sign, and a line of context.
- `WidgetRenderer` validates the spec and replaces an invalid one with a plain notice. Loading shows a skeleton; errors say what to do.
- Catalogue cards gain their sparkline, from a small aggregated query.

**Done when:** every widget kind renders from a spec, with data that respects access and survives renames.

---

### F19. Table views and starting layouts

**Spec:** 13 (the AI proposes a starting layout; a table and its related tables, as charts and tables next to the raw data). **Architecture:** §6.4 (starting layout).

Tests first:
- The first time a user opens a table, the service uses its `suggested_layout` when that is newer than the table's last structure change, and otherwise asks the model (scripted in tests) for one.
- The model gets the descriptions, column types and row counts of the table and its related tables, and sample rows from the table itself only: no related table's values are in the prompt.
- The model's widgets are validated. When that fails, rules choose instead: a date and a number make a line chart, a category and a number a bar chart, two numbers a scatter plot, the latest value a stat, and there is always a raw-rows table.
- The layout is filtered to the user's allowed tables and saved as their personal dashboard for that table, and opening the table again returns the saved layout. `GET /catalogue/{id}/view` joins the leak harness.
- The Overview tab of `design/screens/table.png`: "Fumbo picked these views for the data in this table. Change them on a dashboard.", stat tiles, charts, related tables, "Add to a dashboard", and "Ask about this table" once F22 lands.

**Done when** (spec 13, in part): opening a table shows it and its related tables as charts and tables suited to the data, next to its raw data, starting from Fumbo's layout.

---

### F20. Dashboards

**Spec:** 13 (arranging; personal and shared dashboards; pinned answers), 4 (the home dashboard). **Architecture:** §6.2 (ownership), §6.4. **Settle first:** the dashboard time range ([open questions](#61-questions-to-settle)).

**F20.1 Dashboards API**

Tests first:
- The service migration adds `dashboards`, `widgets` and `widget_tables`, and `system_settings.home_dashboard_id` (`ON DELETE SET NULL`).
- Personal dashboards belong to their owner. Anyone else, admins included, gets 404 from the dashboard and widget routes, even with IDs swapped between users (§10.1).
- Shared dashboards are readable by everyone, without the widgets built on tables the reader can't see. Only admins edit, publish, unpublish or delete them.
- `widget_tables` follows each widget's spec when the widget is created or changed.
- Each user has at most one default dashboard, where pinned answers go, created when first needed.
- Layout changes (x, y, w and h for many widgets) save in one request.
- `PATCH /settings` accepts as the home dashboard only a published shared dashboard.
- Every route joins the leak harness and the role matrix.

**F20.2 Dashboard screens**

Tests first:
- `dashboard-store` saves a burst of layout changes as one request after the debounce (fake timers), and shows them at once.
- The dashboard of `design/screens/dashboard.png`: "Shared with everyone", the author and the time of the last change, the time range, the Shared switch (admins), "Edit layout" with drag, resize and remove, adding a widget from a table, and "Pinned from Ask" on pinned widgets.
- Settings gain the choice of home dashboard.
- Playwright (`spec-13-dashboards.spec.ts`): rearrange a dashboard, sign out and in again, and find it as it was. An admin publishes a dashboard, and an explorer sees it without the widget built on a table hidden from them.

**Done when** (spec 13, in part): layout changes show at once and are still there at the user's next login; shared dashboards appear for every user, limited to the data each can see.

---

### F21. Home and search

**Spec:** 13 (the home page, search). **Architecture:** §6.2 (home, search), §7.1.

Tests first:
- `GET /home` for an explorer holds the home dashboard's widgets they can see, the recently updated tables they can see, and their dashboards, with no runs, approvals or files in the response at all.
- For admins it adds the active runs with their progress, the approvals waiting (how many, and the soonest to close), files no task handles, and recent activity: runs started, waiting, completed and failed, and rollbacks.
- `GET /search?q=` finds tables (allowed ones only) and dashboards (the caller's own and shared ones), and for admins also tasks, and runs by task and number ("bulletin 148"). Explorers never get tasks or runs. Both routes join the leak harness.
- `greeting(time)` says good morning, good afternoon or good evening by East Africa Time.
- Home as in `design/screens/home.png` for admins, and the explorer's version with their dashboards and a way into Ask.
- The header search (with ⌘K) groups results by kind and works from the keyboard.
- Playwright (`spec-13-home.spec.ts`): an admin sees a live run on Home and follows "Watch live"; an explorer's Home and search show nothing from tasks, runs or hidden tables.

**Done when** (spec 13, in part): Home shows the chosen dashboard's figures and the recently updated tables, plus runs and activity for admins; search finds tables and dashboards for everyone, and tasks and runs for admins only.

---

### F22. Ask

**Spec:** 14, 13 (pinned answers appear on the dashboard). **Architecture:** §6.5.

**F22.1 The assistant (service)**

Tests first, with a scripted assistant model:
- The service migration adds `conversations`, `messages` and `message_tables`. Conversations belong to their owner, and anyone else gets 404.
- `list_tables` and `describe_table` cover only the asker's allowed tables. `run_query` checks every statement against those tables and runs it through the reader role in a read-only transaction with a statement timeout. At most 1,000 rows reach the model, and each call has its own short database session.
- A scripted model that tries `INSERT`, `UPDATE`, DDL, `query_to_xml` or a hidden table is refused, and the data is unchanged (spec 14 "Done when").
- An answer may make at most 10 tool calls within a fixed token budget; past them, it ends with a plain notice. More than 20 questions in 10 minutes answers 429.
- Table descriptions and query results reach the model marked as data.
- The answer is a list of typed parts, and a part that fails validation becomes a short text notice. Chart and table parts carry a query, never baked-in figures. SQL parts store table and column IDs, so they survive renames, and they are checked again with the viewer's access each time they are shown.
- `message_tables` is recorded per part, and reopening a conversation hides the parts built on tables the user can no longer see.
- `POST /conversations/{id}/messages` streams tokens, then trace lines ("Looked in Treasury bill auctions", "Read 27 rows"), then the validated parts.
- `POST /messages/{id}/parts/{n}/pin` copies the part into a widget (`pinned_answer`) on the user's default dashboard; another user's message answers 404.
- Every route joins the leak harness.

**F22.2 Ask screens**

Tests first:
- The stream parser handles chunks split in the middle of an event and data spread over several lines.
- `assistant-store` shows tokens as they arrive, then swaps in the parts.
- Text is rendered with react-markdown with raw HTML off, no images, and links as plain text: an answer containing `<script>`, `<img>` or a link renders inert.
- The generated-interface registry renders only `MetricCard`, `Comparison`, `Timeline`, `KeyValueList`, `Callout`, `Chart` and `DataTable`, with valid props. Anything else becomes a notice.
- The screen of `design/screens/ask.png`: conversations grouped into Today, This week and Earlier; the trace; "Pin to dashboard", with a toast; "Used: Exchange rates · 52 weekly values"; follow-up chips; mentioning a table with @; the read-only note.
- The header gains the Ask button, and the table page "Ask about this table".
- Playwright (`spec-14-ask.spec.ts`): an explorer asks a question, gets a chart, pins it and finds it on their dashboard. Asking about a hidden table gets an answer that says Fumbo can't see that data.

**F22.3 Assistant evals**
- `service/evals/` holds the agreed sample questions with their expected answers (spec prerequisite 6), and a runner that scores answers against the stored data.

**Done when** (spec 14): answers come back in the most suitable form; pinned answers appear on the dashboard; no question can change stored data or reveal data the user can't access; the sample answers match the stored data (evals).

---

### F23. Acceptance suite and evals

**Spec:** every "Done when"; prerequisite 6.

- Audit the [traceability table](#5-traceability): every "Done when" criterion has an automated test, named in the table. Fill any gap, test first.
- `agent/evals/` holds each agreed sample source, starting with the CBK weekly bulletin, with its expected tables, and a runner that compares the stored data with them and checks that a second run stores nothing new. The sources include a later edition that adds a column, changes a type and revises figures, so the evals also cover adapting the structure and asking for approval.
- A scheduled workflow runs both applications' evals nightly against a real provider, and before each release. Results are kept as build artefacts.
- A performance check on a seeded table of a million rows: raw-row pages, chart queries and catalogue searches answer within agreed times, and the run stream holds 50 viewers.

---

### F24. Production deployment

**Architecture:** §8 (images), §9. Can start any time after M2.

Tests first:
- `kustomize build` of each overlay passes kubeconform, and the `migrate` Job runs before the Deployments roll.
- The `prod` images run as a non-root user with a read-only root filesystem (a smoke test with `docker run --read-only`), and the agent image holds docling's models.
- On staging: the probes answer, the NetworkPolicies block worker traffic to cluster and metadata addresses, and a Playwright smoke test signs in and opens a table.

Then build: hardened `prod` image targets, `deploy/k8s/` (base and overlays) and the `images` CI job.

---

### F25. Release hardening

- Run the `pr-reviewer` agent across the whole codebase, and `/security-review`, and fix the findings test-first.
- Audit accessibility against WCAG 2.1 AA (focus rings, contrast, keyboard paths, names for screen readers), automated with axe in Playwright where it can be.
- `EXPLAIN` the hot queries (dispatch, the run list, catalogue search, row pages, provenance) on the large seed, and add indexes where they help.
- A clean dependency audit, pinned versions, and the README's status brought up to date.

---

## 5. Traceability

### 5.1 Spec items

| Spec item | Built in | Main acceptance tests |
|---|---|---|
| 1 Sign up and log in | F1, F3 | `spec-01-sign-in`, sign-up in `spec-02-users`; auth API tests |
| 2 User and role management | F2, F3 | `spec-02-users`; users API tests; sign-up off in F3 |
| 3 First-time setup | F3, F4 | `spec-03-setup` |
| 4 System settings | F3; their effects in F6, F7, F12, F16, F20 | settings API tests; a "reads the live setting" test in each feature |
| 5 Extraction task management | F4, F5, F6, F7 | `spec-05-tasks`; dispatch, schedule and scan tests |
| 6 Autonomous extraction | F9, F10, F11, F12, F23 | agent-loop tests on scripted runs; agent evals |
| 7 Schema adaptation | F8, F9, F12 | tool tests; the Appendix A pin; gating tests |
| 8 Schema description sync | F8, F17 | drift check tests; `expectNoStoredNames` |
| 9 HITL approval | F12, F7 | `spec-09-approvals`; decision and timeout race tests |
| 10 Provenance and run rollback | F9, F15, F17 | `spec-10-rollback`; provenance API tests |
| 11 Run management and monitoring | F5, F11, F13, F14 | `spec-11-runs`, which also follows a run live and cancels one |
| 12 Data access control | F16, then every data route in F17–F22 | the leak harness and its meta-test |
| 13 Data exploration dashboard | F17–F21 | `spec-13-catalogue`, `spec-13-dashboards`, `spec-13-home` |
| 14 AI-powered data interaction | F22 | `spec-14-ask`; assistant evals |

### 5.2 Appendix A

| Operation | Tool | Built in | Approval |
|---|---|---|---|
| Create a table | `create_table` | F8.2 | Pauses: F12.1 |
| Change a table | `change_table` | F8.2 | Never pauses: F12.1 |
| Remove a table | `remove_table` | F8.2 | Pauses: F12.1 |
| Add a column | `add_column` | F8.2 | Never pauses: F12.1 |
| Change a column | `change_column` | F8.2 | Pauses: F12.1 (issue #4) |
| Remove a column | `remove_column` | F8.2 | Pauses: F12.1 |
| Query existing data | `query_data` | F9.2 | Never pauses: F12.1 |
| Search data | `search_rows` | F9.2 | Never pauses: F12.1 |
| Insert a single row | `insert_row` | F9.2 | Never pauses: F12.1 |
| Insert multiple rows | `insert_rows` | F9.2 | Never pauses: F12.1 |
| Update one or more rows | `update_rows` | F9.2 | Pauses: F12.1 |
| Delete one or more rows | `delete_rows` | F9.2 | Pauses: F12.1 |

---

## 6. Open questions and proposed additions

### 6.1 Questions to settle

Each needs an answer before the feature named. The recommendation is what the plan assumes if nobody decides otherwise.

| Question | Needed before | Recommendation |
|---|---|---|
| [#3](https://github.com/PeterKahenya/fumbo/issues/3) Shared volume or object storage for files | F4 | A shared volume, as the architecture says, with all file access behind one module so a later change stays contained. |
| [#4](https://github.com/PeterKahenya/fumbo/issues/4) Should a change to a column's description alone need approval? | F8 | Follow the spec as written: it needs approval. |
| [#5](https://github.com/PeterKahenya/fumbo/issues/5) What "give feedback" on an approval means | F12 | A rejection that carries a message, as the architecture says. |
| [#6](https://github.com/PeterKahenya/fumbo/issues/6) Does re-running a web-page task fetch the page again? | F14 | Fetch again, as the architecture says. |
| The agreed sample sources with expected results, and sample questions with expected answers (spec prerequisite 6) | F12.4, F22.3, F23 | No default: at least the CBK weekly bulletin and ten questions are needed. |
| The rule for passwords people choose | F2 | At least 12 characters, with no other composition rules. |
| The limit on failed logins | F1 | 5 failures per email and address in 15 minutes. |
| Scheduled times missed while beat was down | F6 | One catch-up run. |
| What an explorer sees before setup is finished | F3 | The normal Home, with its empty states. |
| Where the catalogue's "Filled by" comes from | F17 | The tasks whose run summaries list the table. |
| The time range on the dashboard screen (1M to 2Y) | F20 | A date filter per dashboard, saved with it and applied to every widget with a date column. |
| DESIGN.md uses "Run now" as a label, but no spec item or route starts a saved task by hand | F5 | Built: `POST /tasks/{id}/runs`, for tasks that don't wait for files. |

### 6.2 Small additions to the architecture

The plan relies on these. Each is written into `architecture.md` by the pull request that builds it.

- **`ENVIRONMENT`** (`development`, `test` or `production`): decides the session cookie's Secure flag, and refuses `fake:` models in production. (F0, F1, F11)
- **A required `reason` argument on the tools that need approval:** the plain sentence the approval screen shows under "Why Fumbo asks". (F12)
- **`GET /runs/{id}/rows?limit=`** (admins): the latest rows a run stored, for the live run's "Latest rows stored" card, because values events never carry values. The alternative is to drop the card. (F13)
- **`compose.e2e.yaml`:** the end-to-end stack, with fake models and their fixtures mounted. (F1)
- **The [test-only tools](#28-test-tooling-to-add).** (F0)
- **Mirrored fixture files** and the CI step that compares them. (F0, F9, F18)

---

## 7. Risks

| Risk | How the plan handles it |
|---|---|
| The model extracts badly or designs tables poorly | A check with a real model at F12.4, before the screens are built; prompts changed against evals; approvals and rollback limit the damage of a wrong change. |
| A change that needs approval slips through | Approval is enforced in code by the guard and tested per tool, the Appendix A pin, and race tests for decisions and timeouts. |
| Data leaks to an explorer | One `allowed_tables`, the leak harness and its meta-test, the SQL check in both applications, and the reader role tested at the database. |
| Concurrency bugs in dispatch, approvals and rollback | Committing tests with real parallel connections, and every Celery task tested for redelivery. |
| docling is slow and heavy | It sits behind a converter interface, its tests run in their own CI step, and its models are baked into the image. |
| The SQL check exists in two applications and drifts | One shared cases file, compared in CI. |
| Fast-moving libraries (Next.js 16, LangChain 1.x) change under the code | Versions pinned with lockfiles, and upgrades in their own pull requests with the full suite. |
| Scope creep | Each step names the spec items it builds, and the `pr-reviewer` agent checks for anything in spec §2.2 (Out of Scope). |
