---
paths:
  - "**/*.py"
---

# Python files

The full conventions are in the Python section of `AGENTS.md`. Check these on every Python change:

- **Test first.** Write or extend a test, run it, and see it fail for the right reason before you write the production code. If you're fixing a bug, first write a test that reproduces it.
- **Types everywhere.** Type every parameter and return, tests included. Use `dict`, `list` and `X | None`, not `typing.Dict`, `List` or `Optional`. Don't use `# type: ignore` unless it has an error code and a reason.
- **Docstrings.** Public functions, classes and modules get a Google-style docstring: an imperative summary line, then `Args`, plus `Returns` and `Raises` where they apply. If the docstring is read by something other than a person, such as a tool description for a language model or an API schema, spell out the expected input shape and naming rules.
- **Formatting is automatic.** A hook runs `ruff format` and sorts imports after every edit, so don't hand-format. Before you say the work is done, run `make check` in the project's folder and report what it printed.
