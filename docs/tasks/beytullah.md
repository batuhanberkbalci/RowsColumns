# Tasks — Beytullah Kaan Baba · auth module

| | |
|---|---|
| Package / URL | `app/auth/` · `/auth` |
| Tables | `organizations` (read only; rows from seed), `membership_tiers`, `users` |
| Requirements | FR-01, FR-02, FR-03, NFR-01 · complex query **Q-03** |
| Your files | `app/auth/*`, `app/templates/auth/*`, `sql/schema/01_…`, `02_…`, `03_…`, `sql/seed/auth.py`, `tests/test_auth_*.py` |
| Reference | finished module `app/members/` + `tests/test_members_*.py` |

**Already there:** tables created (schema files from M2), dev-size seed (3 orgs, 9 tiers, 39 users),
`/auth/logout` works, `/auth/login` redirects to the temporary `/dev/login`, function stubs with
docstrings in `app/auth/queries.py`. The session user loader is in `app/auth_utils.py` (core).

## 0 · Before the TA meeting (30.11–04.12) — required
- [ ] One CRUD operation in raw SQL on your tables, e.g. `list_tiers` + `create_tier` in `queries.py`
- [ ] A test for it in `tests/test_auth_queries.py`; commit + push from **your** GitHub account

## 1 · Queries (`app/auth/queries.py`) — every query scoped by `org_id`
- [ ] `list_organizations_for_registration`, `register_user` (status `pending`, role `member`, tier NULL) — FR-01
- [ ] `get_user_by_email` (login) — FR-01
- [ ] `list_users(org_id, status)`, `approve_user` (default tier via `is_default`, `approved_at = NOW()`), `reject_user` — FR-01/02
- [ ] `update_user_role_tier` (tier must be of the same org), `deactivate_user`, `delete_user` (catch `ForeignKeyViolation` → "deactivate instead") — FR-02
- [ ] `update_profile`, `update_password` — FR-02
- [ ] tiers CRUD: `list_tiers`, `create_tier`, `update_tier`, `delete_tier` (blocked while assigned) — FR-03
      Note the partial unique index: setting a new default must first unset the old one **in the same transaction**.
- [ ] **Q-03** `quota_report(org_id)` — members > 80 % of `max_hours_per_week` this week

## 2 · Routes (`app/auth/routes.py`, list is in its docstring)
- [ ] `GET/POST /auth/register` (public) · `GET/POST /auth/login` (Werkzeug `check_password_hash`, `login_user(SessionUser)`; reuse `fetch_session_user` from `app/auth_utils.py`)
- [ ] `GET/POST /auth/profile`, `/auth/password`
- [ ] admin: `/auth/users` (+ pending list, Q-03 column), approve / reject / edit / deactivate / delete (POST)
- [ ] admin: `/auth/tiers` CRUD
- [ ] when login works: set `DEV_LOGIN=0` in your `.env` and tell the team; for M4 remove `app/dev/`

## 3 · Templates — `app/templates/auth/…`; your nav `<li>` in `base.html` is already there (`auth.index`)

## 4 · Seed (`sql/seed/auth.py`) — grow to M2 targets
- [ ] ~100 users: per org 1 admin, 2–3 lab managers, ~30 members, a few pending, one rejected; ~10 tiers
- [ ] keep `admin@protolab.demo`, `manager1@…`, `member1@…` e-mails (README / tests use them); password `demo1234`
- [ ] password hashes with `werkzeug.security.generate_password_hash`

## 5 · Tests
- [ ] `tests/test_schema_auth.py`: unique e-mail, unique (org, student_no), one default tier per org, role/status CHECK, RESTRICT on organization delete
- [ ] `tests/test_auth_queries.py`, `tests/test_auth_routes.py` (pending user cannot log in, admin of org B cannot approve a user of org A → 404, member → 403)

## 6 · M3 report rows — see `docs/m3-report-guide.md`

**Start Claude Code with:** *"Read CLAUDE.md and docs/tasks/beytullah.md. Implement section 0, following app/members as the reference. Only edit my files."*
