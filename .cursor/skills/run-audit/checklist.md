# Coding-convention checklist

Source of truth: [`.cursor/rules/coding-conventions.mdc`](../../rules/coding-conventions.mdc) and [`AGENTS.md`](../../../AGENTS.md). Mark every item while auditing the diff. Skip only when the section cannot apply to any changed file (note why).

**After every fix:** re-check the edited lines against this whole list. A convention fix that introduces another violation (wrong `get_`/`list_` return shape, >60-line body, unauthorized `# pyright: ignore`, stiff naming, bad docstring, …) is not done — rewrite it.

## AGENTS / process

- [ ] No legacy / multi-environment shims or dual encodings
- [ ] No migrations created/edited/run unless user asked; stop and ask if schema sync is required
- [ ] Domain vs `data_visualization` ownership respected (ingest/API vs UI assembly)
- [ ] Management `ENDPOINTS` updated when JSON routes change; Postman only if user asked
- [ ] Missing required values raise (no silent `""` / `0` / empty stand-ins)
- [ ] Convention fixes themselves introduce no new checklist violations

## UI / HTML / CSS / JS

- [ ] Page display data comes from Django template context (template vars / JSON embeds) — no client `fetch`/XHR of domain **GET** APIs for tables, charts, recaps, analysis modals, dropdowns, or similar
- [ ] Filter / as-of changes navigate (full page or form GET) so the HTML view rebuilds context; no front-end data client for page content
- [ ] Allowed `fetch` only for: operator POST generate/queue, delayed-job poll, management console `@open_api`, chat send
- [ ] Touched pages that still GET display data via `fetch` migrate that payload into context in the same change
- [ ] Static assets under `data_visualization/static/`; bump template `?v=` when loaded CSS/JS changes

## Django models

- [ ] New/changed fields have plain-English `help_text=`
- [ ] Sibling undocumented fields on edited models brought up to the same bar
- [ ] `models/` package layout (`common.py` / domain modules / empty `__init__.py` / `AppConfig.ready()`) when split

## App / API structure

- [ ] Concern lives in the right place (models, services, cache, scrapers, config, views, open_api, tasks, urls, tests, data_sources)
- [ ] Redis helpers only in `<app>/services/cache.py` (+ `core.services.cache`)
- [ ] Scrapers one module per source under `services/scrapers/` (holidays exception)
- [ ] Static config in `config.py` / `config/` — data only; mappers not `get_*` / `match` wrappers for static tables
- [ ] Settings/secrets only via `django.conf.settings` (env load only in `core/settings.py`)
- [ ] Dates/timezones: store UTC-aware; display Paris; no naive strip; no hardcoded local→UTC hours
- [ ] Every REST endpoint `@open_api` with complete `error_responses` (non-empty messages; no 500 in OpenAPI)
- [ ] Request/response serializers under `<app>/open_api/`; `*ValidatedData` in the view module
- [ ] Views thin; no `_views` / `_services` module suffixes
- [ ] Domain `urlpatterns` alphabetical + by derivation (parent then children); skip `data_visualization/urls.py`

## Naming

- [ ] Names are clear, plain English, and goal-oriented (intent/outcome obvious at the call site)
- [ ] Plain casual wording (no stiff/abstract verbs; no “row”/“print” stand-ins for domain nouns)
- [ ] Intention obvious; no `resolve`; purpose over mechanism
- [ ] Prefer raise over silent fallbacks
- [ ] Verb-led function names; `get_` / `list_` return noun immediately after the verb
- [ ] Variables/parameters explicit; AnnAssign once per name; no cryptic one-letter names
- [ ] Void functions annotate `-> None`
- [ ] Keyword arguments at every call site (incl. `date`/`datetime`/constructors/`TypeAdapter`)
- [ ] Indexed/sliced access has a full-sentence why-comment
- [ ] Function bodies ≤ 60 lines
- [ ] No passthrough helpers that only forward into an existing function with the same job (call the real function at the use site)

## Module layout

- [ ] Docstring → imports → module globals → public clusters
- [ ] Public-vs-public order: **usage** first (callee before caller), then **complexity** (simpler before more complex when no call edge); complexity still bands independents above later complex publics
- [ ] Per public cluster: types used first by that public → private helpers in **call order** → public (do **not** park all TypedDicts/NamedTuples at module top; do **not** leave helpers below a later public)
- [ ] All imports at module top; absolute only (no `from .` / `from ..`); import symbols used (no first-party `import mod as alias` / `from pkg import mod` then `mod.fn()`); no circular imports; no lazy-import-to-break-cycles
- [ ] Leading `_` only for module-private; promote when imported from non-test production code
- [ ] Closed sets use StrEnum / IntEnum / TextChoices (not free-form `str`)
- [ ] Prefer builtin / `collections.abc` typing; no deprecated `typing` aliases
- [ ] No `Any` / bare `dict` / bare `tuple` except documented `# Usage of dict:` / `# Usage of tuple:` cases
- [ ] TypedDict vs Pydantic vs Django model used correctly; TypedDict/NamedTuple constructors (not bare `{}`)
- [ ] Dead code removed
- [ ] No dummy `_ = …` / silencing aliases; no unauthorized `# pyright: ignore` / hand-written stubs
- [ ] Docstrings required (complete sentences; single quotes for identifiers); empty `__init__.py`

## Tests (when test files change, or production contract change updates tests)

- [ ] Same production conventions apply under `**/tests/**`
- [ ] Test file path mirrors the origin package (`services/x/y.py` → `tests/services/x/test_y.py`; no flatten / `test_x_y.py`)
- [ ] JSON API tests use `APITestCase`
- [ ] Test names verb-led after `test_`; no `test__` for private helpers
- [ ] Docstrings GIVEN / WHEN / THEN
- [ ] Full expected payload in one equality; TypedDict/NamedTuple constructors
- [ ] `@patch` as decorators only; configure mocks inside the test; annotate `MagicMock`
- [ ] Failing existing tests after intentional convention-only fixes → stop and raise (do not silently rewrite)

## Tooling gate (Phase B)

- [ ] `make audit` → `audit OK` (ruff, ruff format --check, pyright, npm lint, tests)
