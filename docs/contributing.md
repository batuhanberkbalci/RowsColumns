# Contributing — team rules, ownership and conventions

Team **Rows & Columns** · ITU BBF 302E Database Systems · Fall 2026 · repo `batuhanberkbalci/RowsColumns`

Flask + PostgreSQL web app where universities, maker spaces and studios let their members reserve
shared equipment. The platform hosts **multiple independent organizations**; each one's data is
kept separate. This is a graded **database course project**: keep the app simple and the SQL explicit.

**Current phase: Milestone 3** (DB implementation + Flask app, report due **11.12.2026 23:59**;
mandatory TA meeting 30.11–04.12.2026). See `docs/milestones.md`.

## Read these before working

| File | What it tells you |
|---|---|
| `docs/tasks/<your-name>.md` | **Your** task list: tables, routes, queries, seed, tests, done-criteria |
| `docs/requirements.md` | FR/NFR with owners, business rules BR-0…BR-9, complex queries Q-01…Q-06 |
| `docs/schema.md` | All 11 tables as implemented (matches `sql/schema/*.sql`), changes vs M2 |
| `docs/architecture.md` | Request flow, `app/db.py` API, auth/roles, org scoping, **cross-module interfaces** |
| `docs/testing.md` | How to run and write tests (real PostgreSQL test DB) |
| `docs/m3-report-guide.md` | Which file/test/screenshot answers which section of the M3 report |

`app/members/` (Batuhan) is the **finished reference module**. Copy its patterns
(`queries.py` → `routes.py` → templates → tests) when implementing another module.

## Hard rules from the course (never break these)

1. **No ORM, no query builders** (no SQLAlchemy, Flask-SQLAlchemy, Peewee, …). Hand-written SQL via `psycopg2`.
2. **No SQLite.** PostgreSQL 16 only — also in tests.
3. **No auto code generators** for the DB layer or CRUD.
4. Python + Flask are mandatory. UI = Jinja2 templates + Bootstrap. Functionality over looks.
5. All demo inserts/updates/deletes happen **through the web app**. Exception: organizations and
   their first admins come from the seed script.
6. Every member commits **their own** work from **their own GitHub account**. Do not edit another
   member's module in your commits (see ownership table). Small commits, clear messages.

## Ownership — stay inside your own files

| Member | GitHub | Package / URL prefix | Tables | FR / NFR | Complex queries | Seed module | Task file |
|---|---|---|---|---|---|---|---|
| Beytullah Kaan Baba | _TBD_ | `app/auth/` `/auth` | organizations, membership_tiers, users | FR-01–03, NFR-01 | Q-03 | `sql/seed/auth.py` | `docs/tasks/beytullah.md` |
| İsmail Al Hamdosh | _TBD_ | `app/locations/` `/locations`, `app/categories/` `/categories`, `app/catalog/` `/catalog` | locations, equipment_categories | FR-04–06, NFR-02, NFR-03 | Q-01 | `sql/seed/catalog.py` | `docs/tasks/ismail.md` |
| Abdullah Khanji (lead) | _TBD_ | `app/equipment/` `/equipment` | equipment, maintenance_records | FR-07–09, NFR-04 | Q-02, Q-04 | `sql/seed/equipment.py` | `docs/tasks/abdullah.md` |
| Malek Al Soufi | _TBD_ | `app/reservations/` `/reservations` | reservations, usage_sessions | FR-10–12, NFR-05 | Q-05 | `sql/seed/reservations.py` | `docs/tasks/malek.md` |
| Batuhan Berk Balcı | batuhanberkbalci | `app/members/` `/members` | user_certifications, penalties | FR-13–15, NFR-06 | Q-06 | `sql/seed/members.py` | `docs/tasks/batuhan.md` |

Each member also owns their files in `sql/schema/NN_<table>.sql`, `app/templates/<package>/` and
`tests/test_<package>_*.py`.

İsmail's `app/locations/` and `app/categories/` use a `repository.py` file for their SQL and import
`current_user()` / `roles_required` from `app/auth_stub.py`, a thin layer over the shared
Flask-Login setup. Both styles are fine; keep each module consistent with itself.

**Shared core** (change only when needed, in a separate commit, and tell the team):
`app/__init__.py`, `app/db.py`, `app/auth_utils.py`, `app/errors.py`, `app/main/`, `app/dev/`,
`app/templates/base.html`, `config.py`, `sql/init_db.py`, `sql/seed/__init__.py`,
`sql/seed/common.py`, `tests/conftest.py`, `app/auth_stub.py`. In `base.html`, only edit **your own** nav `<li>` block.

## Project layout

```
app/
  __init__.py        create_app(): blueprints, Flask-Login, CSRF, |dt filter, 403/404 pages
  db.py              connect(), get_db(), cursor(), transaction()   <- the only DB entry point
  auth_utils.py      SessionUser, load_user, role_required(), current_org_id(), or_404()
  errors.py          RuleViolation (business-rule failure -> rollback + flash)
  main/              home page + /health/db JSON (core)
  dev/               TEMPORARY "log in as" page, only when DEV_LOGIN=1 (core)
  auth/ catalog/ equipment/ reservations/ members/     one package per member:
      __init__.py    Blueprint
      routes.py      thin views (parse form -> call queries -> flash/redirect/render)
      queries.py     ALL SQL of the module, as functions taking a cursor first
  templates/         base.html, _todo.html, errors/, <package>/...
sql/
  schema/NN_<table>.sql   one CREATE TABLE (+ indexes) per file, FK dependency order
  schema.sql              psql \ir wrapper that includes the 11 files
  drop.sql
  init_db.py              python sql/init_db.py --reset --seed
  seed/                   one seed module per owner + common.py
tests/                    pytest against a real PostgreSQL test DB
docs/                     requirements, schema, architecture, testing, report guide, tasks/
```

## Coding conventions

- SQL lives **only** in `<package>/queries.py` (or `sql/`). Never in routes or templates.
- Query functions take `cur` first: `def list_penalties(cur, org_id, user_id=None): ...` —
  callable from routes, seed and tests without Flask.
- **Parameterized SQL only**: `cur.execute("... WHERE user_id = %s", (user_id,))`.
  Never f-strings / `+` with user input. Optional filters: `(%(x)s::int IS NULL OR col = %(x)s)`.
- Rows are dicts (`RealDictCursor`): `row["full_name"]`.
- Reads: `with cursor() as cur:`. Writes: `with transaction() as cur:` (commit on success,
  rollback on any exception). Multi-step writes (check → insert) go in **one** transaction.
- Business-rule failure → `raise RuleViolation("message for the user")`; the route catches it and
  `flash(str(e), "danger")`. Constraint-level rules stay in the DB (PK, FK, UNIQUE, NOT NULL, CHECK);
  cross-table rules (overlap, maintenance, tier limits, certification, same organization) are SQL
  checks inside the transaction.
- **Organization scoping (BR-0)**: every query on organization data filters by
  `current_org_id()` directly or through a join. Fetch a record *with* the org filter; if it is
  `None`, `or_404(row)` → 404. Never trust an id from the URL/form.
- Routes: `@login_required` then `@role_required("org_admin", "lab_manager")`. Wrong role → 403.
- Deletes and state changes are `POST` only, with a JS `confirm()` and `{{ csrf_token() }}` in the form.
- Status / role / reason columns: `VARCHAR` + `CHECK (col IN (...))`, not Postgres ENUM.
- Timestamps: `TIMESTAMP` without time zone, Europe/Istanbul (the connection sets it). Display with `|dt`.
- Table / column names: `snake_case`, plural tables. If you change `sql/schema/*.sql`, update
  `docs/schema.md` in the same commit and record the change under "Changes from M2".

## Roles (`users.role`)

`org_admin` (manages own organization, approves registrations, edits/removes penalties) ·
`lab_manager` (equipment, maintenance, check-in/out, certifications, records penalties) ·
`member` (after approval: browse, reserve, own usage / certifications / penalties) ·
guest (not logged in: register, log in, read-only catalog).

## Run and test

```bash
cp .env.example .env          # set DATABASE_URL, TEST_DATABASE_URL, SECRET_KEY
pip install -r requirements.txt
createdb equipment_db && createdb equipment_test
python sql/init_db.py --reset --seed
flask --app run.py run --debug        # http://127.0.0.1:5000  -> "Dev login"
python -m pytest -q                   # must stay green before every push
```

## When working on a task

1. Open `docs/tasks/<member>.md`; work only on that member's items and files.
2. Implement in this order: `queries.py` → test in `tests/` → `routes.py` → templates → nav link.
3. Run `python -m pytest -q`; everything must pass (others' tests too).
4. Tick the item in the task file, and update `docs/schema.md` / `docs/requirements.md` if behavior changed.
5. Commit with a message like `members: add penalty edit route (FR-14)`.
6. Do not scaffold other members' modules or "helpfully" finish their TODOs.
