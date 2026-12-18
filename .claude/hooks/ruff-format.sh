#!/usr/bin/env bash
# PostToolUse hook: format a Python file Claude just wrote or edited.
#
# Uses the ruff pinned in the file's own uv project (the nearest pyproject.toml), so the
# result matches `make format-check` in CI; falls back to a ruff on PATH outside a project.
# Only import sorting is applied from the linter: a full `ruff check --fix` would delete an
# import added in one edit before the edit that uses it lands.
set -u

file=$(jq -r '.tool_response.filePath // .tool_input.file_path // empty')
case "$file" in
  *.py | *.pyi) ;;
  *) exit 0 ;;
esac
[ -f "$file" ] || exit 0

project=$(dirname "$file")
while [ "$project" != "/" ] && [ ! -f "$project/pyproject.toml" ]; do
  project=$(dirname "$project")
done

if [ -f "$project/pyproject.toml" ] && [ -f "$project/uv.lock" ] && command -v uv >/dev/null; then
  ruff=(uv run --quiet --locked --project "$project" ruff)
elif command -v ruff >/dev/null; then
  ruff=(ruff)
else
  exit 0
fi

"${ruff[@]}" format --quiet "$file"
"${ruff[@]}" check --quiet --fix --select I "$file"
exit 0
