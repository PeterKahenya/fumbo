# AGENTS.md

Instructions for coding agents working in this repository. People are welcome to read it too.

## The project

Fumbo has an AI agent that pulls data from documents and web pages into a relational schema it adapts as it goes. Admins approve risky changes, any run can be rolled back, and every value can be traced to its source. Explorers browse dashboards and ask questions in plain language.

Read these before changing behaviour. If they disagree with this file, they win:

- [`docs/spec.md`](docs/spec.md): what Fumbo does and when each feature is done
- [`docs/architecture.md`](docs/architecture.md): how it's built
- [`docs/plan.md`](docs/plan.md): the order it's built in, and the test-first loop
- [`DESIGN.md`](DESIGN.md): the interface's tokens, components and words

| Folder | What's in it |
|---|---|
| `agent/` | Extraction agent (Celery worker) and scheduler (Celery beat). Python. |
| `service/` | FastAPI JSON API, SSE and the AI assistant. Python. |
| `web/` | Next.js frontend. |
| `deploy/` | Compose, Kubernetes and PostgreSQL setup. |
| `design/` | Brand assets, and PNG snapshots of the main screens. |

## How work is done

- **One step of the plan per pull request.** Each one leaves `main` green.
- **Tests first, always.** See [Tests come first](#tests-come-first) and [`docs/plan.md` §1.2](docs/plan.md#12-the-test-first-loop).
- **Run every check before saying something is done.** Each project's `Makefile` has a `check` target that runs what CI runs.
- **Review before the PR.** Run the `pr-reviewer` agent. Then open the PR with the `create-pr` skill.
- **No AI attribution.** Commits, PR titles, PR bodies and branch names never mention Claude, an AI or an assistant. That means no `Co-Authored-By` trailers, no "Generated with" footers and no `claude/` branches.
- **Never commit secrets.** That includes `.env` files, keys and tokens.

## UI design

Before you build or change a screen, read its full design. Don't work from the PNGs in `design/screens/` alone, because they show only the main screens in one state.

The full screen details are in the **Fumbo visual direction** design artifact: <https://claude.ai/artifact/USop8P66p85kZfkLsthPsk>. It holds every screen with its layout, states and copy, one file per screen:

`Main`, `Home`, `SignIn`, `SignUp`, `ChangePassword`, `Setup`, `Tasks`, `Task`, `TaskNew`, `Runs`, `RunLive`, `RunSummary`, `RunFailed`, `Approvals`, `Approval`, `Catalogue`, `Table`, `Dashboards`, `Dashboard`, `Ask`, `Users`, `Access`, `Settings`, `Logo`

To read a screen with the claude-artifacts tools:

1. Call `list_files` on the artifact link to get the current file list.
2. Call `read_file` with path `project/<Screen>.dc.html`, for example `project/RunLive.dc.html`.

Use the artifact for what's on each screen and how it behaves. Use [`DESIGN.md`](DESIGN.md) for the design tokens, the component rules and the exact wording. If they disagree, ask before you build. Don't pick one.

The artifact is private to the repository owner. If you can't open it, say so rather than guessing the layout from the PNGs.

## Python

These conventions apply to every Python project in the repository. Project-specific rules belong in that project's docs, not here.

### Tooling

- Use **uv** for environments and dependencies. Add a dependency with `uv add` (or `uv add --dev`) so `uv.lock` stays in step, and run tools with `uv run`. The Python version is the one the project's `pyproject.toml` asks for.
- **ruff** formats and lints, configured in `pyproject.toml`. A Claude Code hook runs `ruff format` and sorts imports after every edit to a `.py` file, so don't hand-format or hand-align code.
- **mypy** runs in strict mode. Code must type-check without `Any` leaking from your own code. Don't use `# type: ignore` unless it's truly needed, such as for an untyped third-party library. Then give the error code and a reason: `# type: ignore[import-untyped]  # the library ships no stubs`.
- **pytest** runs the tests.
- Before you call something done, run `make check` from the project's folder. It runs the same checks as CI: lock check, `ruff format --check`, `ruff check`, `mypy` and `pytest`.

### Tests come first

No production code without a failing test that needs it:

1. **Write the test first.** Test the behaviour at the highest layer that can show it, such as an HTTP route, a task or a public function.
2. **Run it and watch it fail for the right reason.** A failing import or a typo doesn't count.
3. **Write the least code that makes it pass.** Then tidy the code and the test while both stay green.
4. **A bug fix starts as a failing test** that reproduces the bug.

How to write tests:

- **One behaviour per test, named as a sentence:** `test_an_empty_list_is_rejected`, not `test_insert_2`.
- **Test through the public surface.** Don't test private `_helpers` directly.
- **Use the real database and broker the code runs against.** Fake only what the project doesn't own, such as third-party APIs, email, the clock and language models.
- **Type tests too:** `def test_...(client: TestClient) -> None:`.
- **Use pytest idioms:** `pytest.raises(ValueError, match="...")`, `@pytest.mark.parametrize` and fixtures in `conftest.py`. Don't use unittest classes.

### Functions

Every function and method is fully typed, including private helpers and tests:

```python
def insert_many(table: str, rows: list[dict[str, Any]]) -> InsertResult:
```

- Use built-in generics and `|`: `dict[str, Any]`, `list[str]`, `str | None`. Don't use `typing.Dict`, `List` or `Optional`.
- When the shape of the data is known, use a pydantic model, dataclass or `TypedDict` instead of `dict[str, Any]`.
- Keep each function to one job, and short enough to read without scrolling. For several related operations, write one function each rather than one function with a mode flag.
- Name private helpers with a leading underscore: `_sanitize_filename`.
- Don't write a function that wraps a single statement or is called only once. Inline it.

### Docstrings

Every public function, class and module has a docstring, and so does any private helper whose purpose isn't obvious from its name. Use Google style:

```python
def fetch_page(url: str, max_chars: int = MAX_PAGE_CHARS) -> PageResult:
    """Fetch a web page and return its text, following redirects.

    Script and style tags are stripped. Pages longer than `max_chars` are
    truncated, and the result says so.

    Args:
        url: The http(s) URL to fetch. Other schemes are rejected.
        max_chars: The most characters of page text to return.

    Returns:
        The final URL after redirects, the page text, and whether it was
        truncated.

    Raises:
        ValueError: If the URL's scheme isn't http or https.
        httpx.HTTPStatusError: If the server answers with an error status.
    """
```

- **Summary line.** Write it in the imperative ("Fetch …", not "Fetches …"), put it on the first line and end it with a full stop.
- **Body.** Explain what the reader can't see from the signature, such as limits, side effects, what gets written where and what happens next. If the docstring is read by something other than a person, such as a tool description for a language model or an API schema, spell out the expected input shape and naming rules.
- **Args** lists every parameter. Add **Returns** when the type alone doesn't explain the result, and **Raises** for every exception a caller should handle.
- **Audience.** Write for the long-term reader. Never mention "this change", "the fix" or the current task.

### Errors and validation

- **Validate at the boundary with pydantic,** then trust the data inside. Don't add defensive checks for what was already validated upstream.
- **When you translate an exception, name the operation and chain it:**

  ```python
  try:
      user = UserCreate.model_validate(payload)
  except ValidationError as e:
      raise ValueError(f"Invalid payload for `create_user`: {e}") from e
  ```

- **Put guard clauses at the top for preconditions,** with a message that names the parameter in backticks: ``raise ValueError("`rows` must not be empty")``.
- **Catch specific exceptions,** never bare `except:` or `except Exception:`. The one exception is cleanup that re-raises, such as removing a partly written file before `raise`.
- **Release resources with `with` or `try/finally`.**

### Constants and module layout

- **Name limits and magic numbers as module constants,** with the unit in the name and a comment saying why the limit exists:

  ```python
  MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024  # the URL comes from untrusted input
  DOWNLOAD_TIMEOUT_SECONDS = 30
  ```

- **Compile regexes once,** as private module constants ending in `_RE`: `_SCRIPT_STYLE_RE = re.compile(...)`.
- **Order a module as follows:**
  1. Imports.
  2. Constants.
  3. Public functions grouped by purpose, with each private helper next to the function that uses it.
  4. Any exported collections at the bottom.

  In long modules, separate the groups with a short section comment.
- **Use `pathlib` for paths** and **timezone-aware datetimes.** Use **httpx** for HTTP.

### Security

- **SQL:** always use bound parameters for values. Quote any identifier that doesn't come from the code itself. Never build SQL with an f-string around input.
- **Network calls:** allow only the schemes you expect, set a timeout, cap the response size and stream large bodies.
- **Files:** strip directory components and unsafe characters from any filename you're given. Never write outside the intended folder, and remove a partial file if writing fails.
- **Untrusted input:** treat anything from a user, a document, a web page or a language model as untrusted. Cap what you return, and say when you truncated something.

### Return values

- **Return a named, typed result rather than a bare tuple or list,** for example `{"rows": rows, "count": len(rows)}` or a small model. It reads better at the call site, and fields can be added later without breaking callers.

### Comments

- **Comments explain why,** for example a non-obvious constraint, a library quirk or a security reason. They don't restate what the code does.
- **Don't write comments about recent edits** such as "changed X to Y" or "fixed bug". That's what commit messages are for.
- **Log only for real operational use,** never to narrate progress. Never use `print()` in application code.

### What not to write

- Placeholder implementations (TODO stubs, hard-coded example returns) presented as finished.
- Backward-compatibility shims or fallback paths for code with no other callers.
- Config flags, env vars or class hierarchies for behaviour that has one use.
- A new helper when the standard library or an existing project utility already does it.
- A parallel `new_x.py` next to `x.py`. Edit the file in place.
