# Tasks — İsmail Al Hamdosh · locations, categories, catalog

| | |
|---|---|
| Packages / URLs | `app/locations/` `/locations` (FR-04) · `app/categories/` `/categories` (FR-05) · `app/catalog/` `/catalog` (FR-06) |
| Tables | `locations`, `equipment_categories` (+ read-only catalog over `equipment`) |
| Requirements | FR-04, FR-05, FR-06, NFR-02, NFR-03 · complex query **Q-01** |
| Your files | `app/locations/*`, `app/categories/*`, `app/catalog/*`, their templates, `sql/schema/04_…`, `05_…`, `app/seed.py` (your sample data lists), `sql/seed/catalog.py`, `tests/test_catalog_*.py` |
| Reference | finished module `app/members/` + `tests/test_members_*.py` |

## Done ✅ (your commits of 02.12, merged with the shared base)
- [x] FR-04 locations CRUD with same-organization manager check (`app/locations/`)
- [x] FR-05 categories CRUD, delete blocked while equipment uses a category (`app/categories/`)
- [x] Schema files `04_locations.sql`, `05_equipment_categories.sql` (your versions kept)
- [x] Sample data: your `LOCATIONS` / `CATEGORIES` lists in `app/seed.py` are now inserted by `sql/seed/catalog.py` (`python sql/init_db.py --reset --seed`)

**What changed when your work was merged with the shared base** (so both run together):
- `app/auth_stub.py` kept your interface for a while on top of the shared Flask-Login user; in M4 it was removed and your
  routes use `login_required`, `role_required` and `current_org_id()` directly (`app/auth_utils.py`).
- Your `db.py`, `config.py`, `__init__.py`, `base.html`, `.env.example` were replaced by the shared ones
  (same `get_db()`; database `equipment_db`; your blueprints are registered in `create_app()`).
- Every `<form method="post">` in your templates got the CSRF token (`{{ csrf_token() }}`) — CSRF is on globally (NFR-02).
- `sql/dev/00_stub_dependencies.sql` was removed: the real `organizations` / `users` tables exist now.
- `.env` was removed from the repo again and `.env.example` restored: `.env` holds each person's own password and is in `.gitignore`. Copy `.env.example` to `.env` locally.
- Setup is the README's: `python sql/init_db.py --reset --seed` (your `flask init-db` / `seed-my-tables` commands are no longer registered).

## 0 · Before the TA meeting (30.11–04.12) — required
- [x] CRUD operations in raw SQL on your tables (locations, categories) ✅
- [x] Tests for them, e.g. `tests/test_locations.py`, `tests/test_categories.py` (copy `tests/test_members_*.py`)

## 1 · Catalog queries, FR-06 (`app/catalog/queries.py`)
- [x] locations CRUD — done in `app/locations/repository.py` (FR-04)
- [x] categories CRUD — done in `app/categories/repository.py` (FR-05)
- [x] `browse_items(org_id, category_id, location_id)` — read-only catalog, guests allowed — FR-06
- [x] **Q-01** `availability_search(org_id, start, end, …)` — `status = 'available'`, `NOT EXISTS` overlapping `booked/checked_in` reservation, `NOT EXISTS` `planned/in_progress` maintenance — FR-06
- [x] item availability calendar: reservations + maintenance of one item for the next 14 days

## 2 · Routes (list in `app/catalog/routes.py` docstring)
- [x] `/catalog/` (public; guest picks an organization with `?org=`), `/catalog/search` (approved members), `/catalog/items/<id>`
- [x] locations and categories pages — done at `/locations/…` and `/categories/…`

## 3 · NFR-02 / NFR-03 (you own these across the app)
- [x] review that every form has `csrf_token()` and every query is parameterized (grep for f-strings with user input)
- [x] clear flash messages on invalid input; dates via `|dt`

## 4 · Seed — ✅ 8 locations, 15 categories from your `app/seed.py` lists (M2 §7 target reached)

## 5 · Tests — schema (unique name per org, `closing_time > opening_time`, RESTRICT), queries (Q-01 with overlap / maintenance / other-org cases), routes

## 6 · M3 report rows — see `docs/m3-report-guide.md`

## M4 ✅
- [x] Normalization (1NF–BCNF) for `locations` and `equipment_categories`: `docs/normalization-ismail.md`, evidence `tests/test_normalization_catalog.py`
- [x] `app/auth_stub.py` removed; `app/locations/` and `app/categories/` use the shared helpers in `app/auth_utils.py`
- [x] Stale seed TODOs removed (8 locations, 15 categories reached)
- [x] Final UI pass: every page of the module checked as guest / member / lab manager / admin (no errors, correct 403/404)
- [x] Documentation of the module: `docs/m4-ismail.md`; live demo script and viva answers: `docs/demo-ismail.md`
