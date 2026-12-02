# Architecture

## Request flow

```
Browser ──HTTP──> Flask route (app/<module>/routes.py)
                    │  @login_required, @role_required(...)   -> 302 login / 403
                    │  parse + validate form values
                    ▼
                  with transaction() as cur:          (app/db.py, one psycopg2 connection per request)
                    q.some_write(cur, current_org_id(), ...)   (app/<module>/queries.py, raw SQL)
                        ├─ SELECT checks (same org, rules)  -> raise RuleViolation -> ROLLBACK
                        └─ INSERT / UPDATE / DELETE          -> COMMIT
                    ▼
                  flash(...) + redirect   |   render_template("<module>/page.html", rows=...)
```

Example (implemented): `POST /members/penalties/new` → `members.routes.create_penalty()` →
`members.queries.create_penalty()` → `SELECT users …` (member of org?), `SELECT reservations …`
(reservation of that member?) → `INSERT INTO penalties … RETURNING penalty_id` → COMMIT →
redirect to `/members/penalties`.

## Database access — `app/db.py`

| Function | Use |
|---|---|
| `connect(dsn)` | new connection (RealDictCursor, timezone Europe/Istanbul). Used by app, `sql/init_db.py`, seed, tests |
| `get_db()` | the request's connection (stored in `flask.g`, closed on teardown) |
| `cursor()` | context manager for reads; ends the read transaction afterwards |
| `transaction()` | context manager for writes; COMMIT on success, ROLLBACK on **any** exception |

Query functions never commit themselves; the caller decides the transaction boundary. This lets
one module's check (e.g. `check_certification_for_booking`) run inside another module's
transaction.

Catching database errors: `psycopg2.errors.UniqueViolation`, `ForeignKeyViolation`,
`CheckViolation` — catch them in the route (outside the `with transaction()` block, which has
already rolled back) and flash a friendly message, or pre-check with a SELECT and raise
`RuleViolation`.

## Authentication and roles — `app/auth_utils.py`

- Flask-Login stores only `user_id` in the session; `load_user()` runs `SELECT … FROM users JOIN
  organizations` and builds a plain `SessionUser` object (not an ORM model).
- `current_user` attributes: `user_id, organization_id, organization_name, tier_id, full_name,
  email, role, status, account_active`, plus `is_staff`, `has_role(*roles)`.
- `SessionUser.is_active` = `status == 'approved' and is_active` (BR-7): pending, rejected and
  deactivated users cannot log in and are logged out on their next request.
- `@role_required(*roles)` → 403 for other roles. `STAFF_ROLES = ("org_admin", "lab_manager")`.
- `current_org_id()` → organization of the logged-in user; `or_404(row)` → 404 when an
  org-scoped SELECT returned nothing.
- Login page: `login_manager.login_view = "auth.login"` (Beytullah). Until FR-01 is done,
  `/auth/login` redirects to the temporary **`/dev/login`** ("log in as", only when `DEV_LOGIN=1`).
  When the real login is merged: set `DEV_LOGIN=0` in `.env`; for the final demo delete `app/dev/`.
- CSRF: Flask-WTF `CSRFProtect` is global. Every POST form needs
  `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`. Tests disable CSRF.

## Cross-module interfaces (call these instead of duplicating SQL)

| Function | Provided by | Used by | Status |
|---|---|---|---|
| `members.queries.check_certification_for_booking(cur, user_id, equipment_id, end_time)` — raises `RuleViolation` if a training-required item lacks a valid certificate | Batuhan | Malek (FR-10 booking + reschedule) | ✅ |
| `members.queries.has_valid_certification(cur, user_id, category_id, on_date)` → bool | Batuhan | anyone | ✅ |
| `members.queries.total_penalty_points(cur, user_id)` → int | Batuhan | Beytullah (user list), anyone | ✅ |
| `equipment.queries.is_under_maintenance(cur, equipment_id, start, end)` → bool | Abdullah | Malek (FR-10), İsmail (Q-01) | TODO |
| `catalog.queries.list_categories(cur, org_id)` / `list_locations(cur, org_id)` | İsmail | Abdullah (equipment form) | TODO |
| `auth.queries.list_users(cur, org_id, ...)` | Beytullah | others' forms (or write a small read query in your own module) | TODO |

Reading another member's table inside **your own** `queries.py` (e.g. a dropdown of members) is
fine — it is your SQL. Writing to another member's table is not: call their function.

## Templates

- Every page extends `base.html` (Bootstrap 5 CDN, navbar, flashed messages).
- `_todo.html` is the placeholder page for unimplemented modules.
- Filter `|dt` formats `TIMESTAMP`/`DATE` as `dd.mm.yyyy HH:MM` (NFR-03).
- Module templates live in `app/templates/<module>/`; `app/templates/members/_macros.html`
  shows reusable macros (validity badge, CSRF field, table rows).

## Seed

`python sql/init_db.py --reset --seed` runs `sql/seed/{auth,catalog,equipment,reservations,members}.py`
in that order inside **one** transaction. Each module only SELECTs what it needs, so it can be
replaced independently. Randomness is seeded (`SEED = 302`) — same data on every machine.
All seeded accounts use the password `demo1234`.
