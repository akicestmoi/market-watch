---
name: run-audit
description: >-
  Audits implemented code (diff vs main) against every coding-convention rule,
  applies fixes, then runs make audit until it passes. Use when the user asks
  to run-audit, /run-audit, audit conventions, or fix coding-convention
  violations on branch or local changes.
---

# Run Audit

Audit **implemented code that differs from `main`**, fix every coding-convention violation, then make `make audit` succeed. Do **not** stop after a partial pass of the checklist.

## Scope

1. Resolve the git repo root (workspace may already be it).
2. **Read-only git is allowed for this skill** (`status`, `diff`, `log`, `merge-base`, `rev-parse`). Do **not** `add` / `commit` / `push` / `checkout` / rewrite history unless the user separately asks.
3. Diff vs `main` (or `origin/main` if local `main` is missing):
   - `git merge-base HEAD main` (or `origin/main`)
   - Include committed branch changes **and** staged / unstaged / untracked files that belong to the work
4. If the diff is empty, say so in one sentence and stop (skip `make audit` unless the user still wants it).
5. Review **only changed / added files** (and nearby call sites you must touch to fix a violation). Do not drive-by-refactor untouched files.

Optional `$ARGUMENTS`:

- `uncommitted` — limit to working-tree changes only
- a path / app name — narrow the convention review to matching paths; still run full `make audit` afterward

## Required reading (every run)

Before judging or editing, **read in full**:

1. [`.cursor/rules/coding-conventions.mdc`](../../rules/coding-conventions.mdc)
2. [`AGENTS.md`](../../../AGENTS.md) (git, migrations, Postman, management tab)
3. [checklist.md](checklist.md) — walk **every** item; do not skip sections that “probably don’t apply” without checking the diff

`AGENTS.md` and coding-conventions win over habit. Hard stops (ask the user, do not invent workarounds):

- Schema / migration needed → **stop and ask** (never `makemigrations` / edit migration files here)
- Rename of an existing public name → **propose options and wait** (coding-conventions rename rule)
- Convention fix causes existing tests to fail in a way that is **not** an intentional contract update the user already directed → **stop and raise** the failing-test recap; do not silently rewrite tests

## Phase A — Convention audit and fix

1. Copy the checklist from [checklist.md](checklist.md) into the working notes and mark each item as you go.
2. For every changed file, apply **all** relevant rules from coding-conventions (layout, naming — clear plain-English goal-oriented names, typing, `@open_api` / `error_responses`, scrapers/cache/config placement, **UI / HTML / CSS / JS** — Django context, no client GET `fetch` for page content, tests GIVEN/WHEN/THEN, full-payload asserts, keyword-only calls, AnnAssign, docstrings, dead code, …). **Module layout is mandatory:** each public sits in a cluster with its types and call-ordered `_helpers` immediately above it; publics ordered by usage then complexity (callee before caller; simpler before more complex when independent); reject “all types at top” / helpers dumped after later publics.
3. **Implement fixes** for every clear violation in scope. Prefer minimal edits that restore the convention.
4. **Fixes must not introduce new convention violations.** After every edit, re-check the changed lines against the full checklist (naming, `get_`/`list_` return shape, ≤60-line bodies, authorized `# pyright: ignore` only, docstrings, typing, dead code, …). A “fix” that trades one rule break for another (for example extracting a `list_*` helper that returns a `dict`, or silencing pyright with an unauthorized ignore) is still a fail — rewrite until the result is clean. Do not treat Phase B tooling green as proof that conventions hold.
5. New / changed JSON API routes in the diff must also keep management `ENDPOINTS` in sync (`data_visualization/static/js/management/endpoints.js`). Do **not** sync Postman unless the user asked.
6. After convention fixes, briefly list what you changed (paths + rule themes). If anything was deferred (rename wait, migration ask, test failure raise), say so explicitly and **do not** pretend the audit is complete.

## Phase B — `make audit`

`make audit` runs (via Compose / Makefile): ruff check, ruff format --check, pyright, npm lint, and tests. It must end with `audit OK`.

1. Ensure the stack can run the target (Compose `webapp` up as the Makefile expects). If containers are down and `make audit` cannot run, say so and how to start — then stop, or start if the user already asked you to.
2. Run: `make audit`
3. On failure: fix the reported issues (ruff / format / pyright / npm lint / tests) under the same AGENTS / conventions constraints, then re-run `make audit`. Tooling fixes are also convention fixes — they must obey step 4 in Phase A (no new naming / typing / ignore violations while chasing green).
4. Loop until `audit OK`, or until you hit a hard stop (migration, rename approval, ambiguous test failure) — then report blockers and do not weaken checks to force green.
5. Prefer `make audit` / `make test` inside Compose (`DB_HOST=postgres`). Do not “fix” by switching host DB assumptions.

## Done criteria

- Every checklist section was considered against the diff
- Convention violations in scope are fixed (or explicitly blocked waiting on the user)
- Those fixes themselves introduce **no** new convention violations
- Latest `make audit` printed `audit OK`

## Report shape (final message)

Keep it short:

1. Scope (base ref + file count / key paths)
2. Convention fixes applied (bullets)
3. Deferred / needs user decision (if any)
4. `make audit` result
