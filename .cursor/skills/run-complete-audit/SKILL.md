---
name: run-complete-audit
description: >-
  Audits the entire project against every coding-convention rule, applies fixes,
  then runs make audit until it passes. Use when the user asks to run-complete-audit,
  /run-complete-audit, complete convention audit, or audit the whole codebase (not
  only the diff vs main).
---

# Run Complete Audit

Same goal as [run-audit](../run-audit/SKILL.md): fix every coding-convention violation, then make `make audit` succeed. **Scope is the whole project**, not the diff vs `main`.

Do **not** stop after a partial pass of the checklist.

## Scope

1. Resolve the git repo root (workspace may already be it).
2. **Read-only git is allowed** (`status`, `diff`, `log`, `rev-parse`) only if useful for context. Do **not** `add` / `commit` / `push` / `checkout` / rewrite history unless the user separately asks.
3. Audit **all first-party project code**, not only branch / working-tree changes:
   - Django apps and packages under the repo (Python services, models, views, open_api, tasks, tests, …)
   - First-party static JS/CSS and management console code under `data_visualization/static/`
   - Project docs/rules only when a convention fix must mention them — do not rewrite docs as the audit goal
4. **Exclude** from drive-by edits (still note a violation if you must touch them for a real fix elsewhere):
   - `*/migrations/*` — never create/edit/run migrations here; **stop and ask** if a convention fix needs schema sync
   - `.venv/`, `node_modules/`, build/collectstatic output, vendored third-party assets
   - Generated or lockfile-only trees
5. Prefer **mechanical sweeps** (ripgrep / Glob per checklist theme) plus targeted reads; do not claim a section is clean without searching for that rule’s failure patterns across apps.
6. Work **app-by-app or theme-by-theme** so every checklist section is covered; keep a running list of touched paths.

Optional `$ARGUMENTS`:

- a path / app name — start with (or limit convention review to) that subtree; still run full `make audit` afterward unless the user says otherwise

## Required reading (every run)

Before judging or editing, **read in full**:

1. [`.cursor/rules/coding-conventions.mdc`](../../rules/coding-conventions.mdc)
2. [`AGENTS.md`](../../../AGENTS.md) (git, migrations, Postman, management tab)
3. [../run-audit/checklist.md](../run-audit/checklist.md) — walk **every** item against the **whole** project; do not skip sections that “probably don’t apply” without searching

`AGENTS.md` and coding-conventions win over habit. Hard stops (ask the user, do not invent workarounds):

- Schema / migration needed → **stop and ask** (never `makemigrations` / edit migration files here)
- Rename of an existing public name → **propose options and wait** (coding-conventions rename rule)
- Convention fix causes existing tests to fail in a way that is **not** an intentional contract update the user already directed → **stop and raise** the failing-test recap; do not silently rewrite tests

## Phase A — Convention audit and fix

1. Copy the checklist from [../run-audit/checklist.md](../run-audit/checklist.md) into the working notes and mark each item as you go (whole-repo, not diff-only).
2. For each checklist section, **search the tree** for violations (examples: missing `help_text`, relative imports, bare `dict` / `Any`, positional call sites, field-by-field test asserts, missing GIVEN/WHEN/THEN, `@open_api` without `error_responses`, scrapers outside `services/scrapers/`, page JS `fetch(` of domain GETs under `data_visualization/static/` for display data instead of Django context, …). Then open and fix the hits.
3. Apply **all** relevant rules from coding-conventions (including **clear plain-English goal-oriented naming**). **Module layout is mandatory:** each public sits in a cluster with its types and call-ordered `_helpers` immediately above it; publics ordered by usage then complexity (callee before caller; simpler before more complex when independent); reject “all types at top” / helpers dumped after later publics.
4. **Implement fixes** for every clear violation in scope. Prefer minimal edits that restore the convention; batch by app when many files share the same issue.
5. **Fixes must not introduce new convention violations.** After every edit, re-check the changed lines against the full checklist (naming, `get_`/`list_` return shape, ≤60-line bodies, authorized `# pyright: ignore` only, docstrings, typing, dead code, …). A “fix” that trades one rule break for another is still a fail — rewrite until the result is clean. Do not treat Phase B tooling green as proof that conventions hold.
6. JSON API routes must keep management `ENDPOINTS` in sync (`data_visualization/static/js/management/endpoints.js`). Do **not** sync Postman unless the user asked.
7. After convention fixes, briefly list what you changed (paths + rule themes). If anything was deferred (rename wait, migration ask, test failure raise), say so explicitly and **do not** pretend the audit is complete.

## Phase B — `make audit`

Same as run-audit. `make audit` runs (via Compose / Makefile): ruff check, ruff format --check, pyright, npm lint, and tests. It must end with `audit OK`.

1. Ensure the stack can run the target (Compose `webapp` up as the Makefile expects). If containers are down and `make audit` cannot run, say so and how to start — then stop, or start if the user already asked you to.
2. Run: `make audit`
3. On failure: fix the reported issues (ruff / format / pyright / npm lint / tests) under the same AGENTS / conventions constraints, then re-run `make audit`. Tooling fixes are also convention fixes — they must obey step 5 in Phase A (no new naming / typing / ignore violations while chasing green).
4. Loop until `audit OK`, or until you hit a hard stop (migration, rename approval, ambiguous test failure) — then report blockers and do not weaken checks to force green.
5. Prefer `make audit` / `make test` inside Compose (`DB_HOST=postgres`). Do not “fix” by switching host DB assumptions.

## Done criteria

- Every checklist section was considered against the **full** project (with searches / reads to back that claim)
- Convention violations in scope are fixed (or explicitly blocked waiting on the user)
- Those fixes themselves introduce **no** new convention violations
- Latest `make audit` printed `audit OK`

## Report shape (final message)

Keep it short:

1. Scope (full project, or narrowed path / app if `$ARGUMENTS` set)
2. Convention fixes applied (bullets; group by theme / app if long)
3. Deferred / needs user decision (if any)
4. `make audit` result

## vs run-audit

| | run-audit | run-complete-audit |
| --- | --- | --- |
| Scope | Diff vs `main` (+ local changes) | Entire first-party tree |
| Empty scope | Stop if no diff | Always audit |
| Checklist | [checklist.md](../run-audit/checklist.md) | Same file |
| Phase B | `make audit` → `audit OK` | Same |
