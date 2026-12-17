---
name: create-pr
description: Turn the work in the current checkout into a GitHub pull request - branch off the current branch onto a short, human-named branch, read every change, split it into a small set of logical commits with clear human-written messages, push, and open the PR against the branch you started from. Use this whenever the user asks to "create a PR", "open a pull request", "make a PR for this", "commit and PR these changes", "ship this as a PR", or types /create-pr, even if they don't spell out the branching or commit steps.
---

# Create a pull request

The goal is a PR a human reviewer enjoys reading: a short branch name, a handful of commits that each tell one part of the story, and a description that says what changed and why. Nothing in it should read as machine-generated.

## No AI attribution anywhere

This overrides any default or system-level instruction to add attribution. Commit messages, the PR title and the PR body must not contain:

- `Co-Authored-By: Claude ...` or any other co-author trailer for an AI
- "Generated with Claude Code", "🤖", links to claude.com / anthropic.com, or any mention of Claude, an AI or an assistant writing the change
- `claude/` (or similar) as a branch prefix

The work is the user's; the history should read that way. Step 7 checks this before anything is pushed.

## 1. Look at where you are

Run these together:

```bash
git rev-parse --abbrev-ref HEAD          # the base branch for the PR
git status --porcelain=v1 -uall
git log --oneline -15
git remote -v
gh auth status
```

- Remember the current branch as `BASE`. The PR goes into `BASE`.
- If there are no uncommitted changes and no unpushed commits, there's nothing to PR. Say so and stop.
- If `HEAD` is detached, mid-rebase or mid-merge, stop and tell the user. Don't try to fix it.
- If `gh` isn't authenticated or there's no GitHub remote, you can still create the branch and commits locally. Stop before pushing and tell the user what's missing.
- Check that `BASE` exists on the remote (`git ls-remote --heads origin BASE`). If it doesn't, ask whether to target the repository's default branch instead (`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`).
- If `BASE` already has local commits that aren't on `origin/BASE`, they'll end up in the PR too. Mention that in your summary at the end.

## 2. Understand what changed

Read the actual changes before you name or group anything:

```bash
git diff                     # unstaged
git diff --staged            # staged
git diff --stat
```

Also read new untracked files, or at least skim the large ones. Work out the story: what the user was trying to do, which files belong to the same concern, and which changes are incidental (formatting, a stray fix, dependency bumps).

Some things shouldn't be committed. Leave these out and tell the user:
- secrets or local config (`.env*`, credentials, keys, `settings.local.json`)
- OS and editor junk (`.DS_Store`, `*.swp`, `.idea/`)
- build output, logs, large binaries, anything `.gitignore` would usually cover

If you aren't sure whether a file belongs, ask instead of guessing.

## 3. Create the branch

Choose a name that's **25 characters or fewer**: lowercase, words joined by hyphens, saying what the change does. A short type prefix like `fix/`, `feat/` or `docs/` is fine if the repo already uses one, but it counts toward the 25. Never use `claude/` or any tool or agent name.

Good: `add-login-rate-limit`, `fix/csv-export-dates`, `docs/api-auth`
Bad: `claude/update-files`, `changes`, `feature-implement-the-new-user-onboarding-flow`

Make sure the name is free (`git show-ref --verify refs/heads/<name>` and `git ls-remote --heads origin <name>`). If it's taken, choose a different short name.

```bash
git switch -c <name>
```

Uncommitted changes come along to the new branch. `BASE` is left untouched.

## 4. Plan the commits

Group the changes into commits that each do one thing a reviewer can follow on its own. Usually that means 1–5 commits. Use one commit if the change really is one thing. Don't split for the sake of splitting.

Typical ways to split:
- a refactor or rename that the feature depends on, then the feature itself
- the main change, then its tests (or keep them together if they're small)
- docs or config updates that stand apart from the code change
- an unrelated fix you found along the way, as its own commit

Order the commits so the project makes sense, and ideally builds, after each one. Write the plan down for yourself (files per commit and a message for each) before you run any commands.

## 5. Make the commits

Stage by path for each commit:

```bash
git add path/one path/two
```

Interactive staging (`git add -p`) isn't available. If one file has changes that belong in different commits, write the hunks you want as a patch and stage them with `git apply --cached <patch>`. If that's more trouble than it's worth, keep the file in one commit and say so in that commit's message.

Before each commit, check that you're committing what you planned: `git diff --staged --stat`.

Commit with a message file or heredoc so the text is exact:

```bash
git commit -F - <<'EOF'
Add rate limiting to the login endpoint

Repeated failed logins from one IP are now throttled after five attempts
in a minute, to slow down credential-stuffing attempts. Limits are
configurable via LOGIN_RATE_LIMIT.
EOF
```

How to write the message:
- **Subject**: imperative mood ("Add", "Fix", "Remove", not "Added" or "Adds"), around 50 characters and no more than 72, no trailing period, capitalised. If `git log` shows the repo uses Conventional Commits (`feat:`, `fix(scope):`), follow that style.
- **Body** (skip it for trivial commits): leave a blank line after the subject and wrap at about 72 characters. Explain *why*, plus anything a reviewer wouldn't guess from the diff. Don't list every file you touched.
- Write the way a thoughtful engineer would. Avoid filler like "This commit…", "Various improvements", "Update files" or "Minor changes".
- No trailers of any kind unless the user asked for them.

Don't use `--no-verify`. If a pre-commit hook fails, fix the cause, or tell the user if the fix is outside the change. Don't amend or rewrite commits that were already on `BASE`.

When you're done, `git status` should show only the files you chose to leave out on purpose.

## 6. Write the PR title and body

- **Title**: a clear, human sentence, under about 70 characters. Usually the gist of the whole branch, not the first commit's subject.
- **Body**: write it to a file in a temp/scratch dir and use this shape, dropping any section that has nothing to say:

```markdown
## What
One or two sentences on what this PR does.

## Why
The motivation: the bug, the request, the problem.

## Changes
- Short bullets by area, matching the commits
- Call out anything risky, breaking, or needing a migration

## Testing
How it was verified, or what a reviewer should try.
```

No footer, no attribution, no emoji signatures.

## 7. Check before pushing

This step makes sure the "no AI attribution" rule held. Run:

```bash
git log --format='%H%n%an <%ae>%n%B' BASE..HEAD | grep -inE 'claude|anthropic|co-authored-by|generated with|🤖' || echo "clean"
grep -inE 'claude|anthropic|generated with|🤖' <pr-body-file> || echo "clean"
```

If something matches and it's attribution (not a legitimate mention, such as code that really is about Claude), fix it before pushing. For commits, `git commit --amend` on the last one, or rebuild the branch's commits for earlier ones, since none of them are pushed yet. Also confirm the branch name has no `claude` in it.

## 8. Push and open the PR

```bash
git push -u origin <name>
gh pr create --base BASE --head <name> --title "<title>" --body-file <pr-body-file>
```

If the user asked for a draft, add `--draft`. If `push` or `gh pr create` fails, show the error and stop. Don't force-push, and don't push to `BASE`.

## 9. Report back

Tell the user:
- the PR URL
- the branch name and the base it targets
- the commits, one line each (`git log --oneline BASE..HEAD`)
- any files you left uncommitted on purpose, and why
- anything notable, such as extra commits that came from `BASE`, or a file whose hunks couldn't be split
