---
name: run-bugbot
description: >-
  Runs Bugbot on branch or uncommitted changes, reports findings, and proposes
  concrete fixes for the user to accept or reject. Use when the user asks to
  run-bugbot, /run-bugbot, or wants a Bugbot review with proposed fixes before
  any implementation.
---

# Run Bugbot

Run Bugbot on the local changes, **report findings**, and **propose fixes**. Do **not** implement any fix until the user explicitly chooses which findings (or all) to apply.

## Diff scope

Default: `branch changes` (merge-base with the repo default/`main`, including committed + staged + unstaged).

Optional `$ARGUMENTS` / user wording:

- `uncommitted` → `Diff: uncommitted changes`
- a PR URL / branch name → check out that target first (same rules as below), then review
- custom review focus → pass as `Custom Instructions`

## Launch Bugbot

Before launching, decide which path you are on.

Review **in this same turn** (do not launch a subagent) when either:

- `bugbot` is not an available subagent type (Task / Subagent tool missing `bugbot` in `subagent_type`)
- This run is already the Bugbot reviewer (task description `Bugbot`, or prompt already has the Bugbot review shape with `Full Repository Path:` and `Diff:`)

When reviewing in place: compute the same diff the subagent would, and produce the report below yourself.

Otherwise launch **exactly one** `bugbot` subagent:

- `run_in_background: false` unless the user asked for background
- `description: "Bugbot"`
- `subagent_type: "bugbot"`

Do **not** pre-compute the diff for the subagent. Set Full Repository Path to the absolute path of the git repository that contains the changes (may be a subfolder of the workspace). Do not move the workspace root just to review a reachable repo.

By default omit `Base Branch` (subagent infers `main` / default). Only set it when reviewing against a known non-default base.

### PR / branch target

If the user names a PR or branch:

1. Resolve to the head / named branch
2. If it is not checked out, try to switch
3. If Git refuses (would overwrite local files, conflicts, …), explain and ask whether to stash — stash only after confirmation
4. Launch only after the target is checked out

### Prompt shape

```text
Full Repository Path: <absolute repository path>
Diff: <one of: "branch changes", "uncommitted changes", "natural language">
Base Branch: <only when reviewing branch changes against a known specific base>
Change Description: <required only when Diff is "natural language"; one block per file>
Custom Instructions: <only when the user gave specific review instructions>
```

### Retries

If the subagent fails:

- Wrong invocation (missing path/diff, wrong type) → fix once and retry
- Could not compute diff → retry once with `Diff: natural language` + `Change Description` (omit `Base Branch`). Describe each file as `<path> (added|modified|deleted|renamed)` with bullets of what changed
- Any other failure → retry once with the same prompt
- Still failing → stop; tell the user the short blocker. Do not keep retrying

## Report to the user (required)

After Bugbot finishes (or after in-place review):

1. If no diff → one sentence, stop
2. If no issues → one line: `Bugbot found no bugs`
3. If issues → deliver **both**:

### A. Findings table

Compact markdown table, one row per finding, severity highest first:

| # | Severity | Location | Finding |
| --- | --- | --- | --- |
| 1 | … | `file:line` | … |

### B. Proposed fixes

For **each** finding, a short proposal the user can accept or skip:

```markdown
### Fix 1 — <short title>
- **Finding:** <one line>
- **Location:** `path:line`
- **Proposed change:** what to edit (files / approach). Be concrete enough to implement without re-investigating; include a tiny code sketch only when it clarifies the fix.
- **Risk / notes:** side effects, tests to update, or “none”
```

Number proposals to match the table `#` column.

End with an explicit choice prompt, e.g.:

> Reply with the fix numbers to apply (e.g. `1 3`, `all`, or `none`).

## After the user chooses

Only then implement the selected fixes. Stay inside AGENTS / coding-conventions (no migrations unless asked; rename proposals wait for an explicit pick; do not weaken tests silently).

Do **not** auto-apply fixes in the same turn as the report. Do **not** re-run Bugbot unless the user asks.
