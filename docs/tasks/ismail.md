# Tasks — İsmail Al Hamdosh · catalog module

| | |
|---|---|
| Package / URL | `app/catalog/` · `/catalog` |
| Tables | `locations`, `equipment_categories` (+ read-only catalog over `equipment`) |
| Requirements | FR-04, FR-05, FR-06, NFR-02, NFR-03 · complex query **Q-01** |
| Your files | `app/catalog/*`, `app/templates/catalog/*`, `sql/schema/04_…`, `05_…`, `sql/seed/catalog.py`, `tests/test_catalog_*.py` |
| Reference | finished module `app/members/` + `tests/test_members_*.py` |

**Already there:** tables, dev-size seed (6 locations, 12 categories), `/catalog/` placeholder
page, function stubs in `app/catalog/queries.py`.

**Your FR-04 work from 22.11 (12 commits) is kept** in `app/locations/` and
`app/templates/locations/`. It is **not registered** in `create_app()` yet because it was written
against your own stand-in tables, which differ from the approved M2 schema. Your commits stay in
the history as contribution evidence. Your stand-in core files (`dev_auth.py`, `extensions.py`,
`seed.py`, `create_db.py`, `db/`) were replaced by the shared core.

### Port `app/locations` → `app/catalog` (do this first)
| Your stand-in | Shared schema (M2) |
|---|---|
| `organization`, `app_user`, `location` | `organizations`, `users`, `locations` (plural) |
| `app_user.membership_status` | `users.status` |
| `location.lab_manager_id` | `locations.manager_id` |
| `location_opening_hours` (one row per weekday) | `locations.opening_time`, `closing_time` |
| `location_type`, `description`, `created_at`, `updated_at` | not in M2 |
| `dev_auth.User` (`current_user.membership_status`) | `app.auth_utils.SessionUser` (`current_user.status`, `.is_active`) |
| `get_db().cursor()` + manual `commit()` | `with cursor()` / `with transaction()` from `app/db.py` |

**Team decision needed — weekly opening hours.** Your per-weekday table is a real improvement
over M2's single `opening_time`/`closing_time`. If the team adopts it:
- edit `sql/schema/04_locations.sql` (add the columns, drop `opening_time`/`closing_time`) and
  add `sql/schema/04b_location_opening_hours.sql`
- record it under "Changes from Milestone 2" in `docs/schema.md` (M3 report §2.4)
- update `sql/seed/catalog.py` to insert the hours
- tell Malek: `sql/seed/reservations.py` and the booking check read `opening_time`/`closing_time`
  (Batuhan can adjust the seed)
If not, keep M2 and drop the hours table. Either way, move the code into `app/catalog/`, delete
`app/locations/`, and point the navbar entry at your routes.

Note: `users`/`organizations` belong to **Beytullah** (FR-01–03), not Batuhan.

## 0 · Before the TA meeting (30.11–04.12) — required
- [ ] One CRUD operation in raw SQL, e.g. `list_categories` + `create_category`
- [ ] A test for it in `tests/test_catalog_queries.py`; commit + push from **your** account

## 1 · Queries (`app/catalog/queries.py`)
- [ ] locations CRUD — manager must be a `lab_manager` of the same org (SELECT check); delete blocked by RESTRICT while equipment exists (catch `ForeignKeyViolation`) — FR-04
- [ ] categories CRUD (`max_session_hours > 0`, training flag, interval) — FR-05
- [ ] `browse_items(org_id, category_id, location_id)` — read-only catalog, guests allowed — FR-06
- [ ] **Q-01** `availability_search(org_id, start, end, …)` — `status = 'available'`, `NOT EXISTS` overlapping `booked/checked_in` reservation, `NOT EXISTS` `planned/in_progress` maintenance — FR-06
- [ ] item availability calendar: reservations + maintenance of one item for the next 14 days

## 2 · Routes (list in `app/catalog/routes.py` docstring)
- [ ] `/catalog/` (public; guest picks an organization with `?org=`), `/catalog/search` (approved members), `/catalog/items/<id>`
- [ ] `/catalog/locations…` (org_admin), `/catalog/categories…` (org_admin, lab_manager)

## 3 · NFR-02 / NFR-03 (you own these across the app)
- [ ] review that every form has `csrf_token()` and every query is parameterized (grep for f-strings with user input)
- [ ] clear flash messages on invalid input; dates via `|dt`

## 4 · Seed (`sql/seed/catalog.py`) — grow to ~8 locations, ~15 categories (M2 §7)

## 5 · Tests — schema (unique name per org, `closing_time > opening_time`, RESTRICT), queries (Q-01 with overlap / maintenance / other-org cases), routes

## 6 · M3 report rows — see `docs/m3-report-guide.md`

**Start Claude Code with:** *"Read CLAUDE.md and docs/tasks/ismail.md. Implement section 0, following app/members as the reference. Only edit my files."*
