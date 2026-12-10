# Tasks — Abdullah Khanji (team leader) · equipment module

| | |
|---|---|
| Package / URL | `app/equipment/` · `/equipment` |
| Tables | `equipment`, `maintenance_records` |
| Requirements | FR-07, FR-08, FR-09, NFR-04 · complex queries **Q-02**, **Q-04** |
| Your files | `app/equipment/*`, `app/templates/equipment/*`, `sql/schema/06_…`, `07_…`, `sql/seed/equipment.py`, `tests/test_equipment_*.py` |
| Reference | finished module `app/members/` + `tests/test_members_*.py` |

**Status:** implemented — tables + indexes (NFR-04), seed (60 items, ~117 maintenance records), all queries,
routes and templates, 80 tests (`tests/test_schema_equipment.py`, `test_equipment_queries.py`, `test_equipment_routes.py`,
seed checks in `test_seed_consistency.py`). Remaining: the two team-leader items and the report (marked below).

## 0 · Before the TA meeting (30.11–04.12) — required
- [x] One CRUD operation in raw SQL, e.g. `list_equipment` + `create_equipment`
- [x] A test in `tests/test_equipment_queries.py`; commit + push from **your** account
- [ ] As team leader: collect each member's GitHub username into the ownership table in `docs/contributing.md`

## 1 · Queries (`app/equipment/queries.py`) — an item's organization = its location's
- [x] equipment CRUD; category and location must be in the same org; retire = `status = 'retired'`; delete only without history — FR-07
- [x] `schedule_maintenance` + **Q-02** `conflicting_reservations` — FR-08
- [x] `complete_maintenance`, `cancel_maintenance`, `maintenance_history` — FR-09
- [x] **interface for Malek:** `is_under_maintenance(cur, equipment_id, start, end)` — do this early
- [x] **Q-04** `maintenance_due(org_id)` — correlated subquery on `MAX(actual_end)`, SUM of usage hours since then

## 2 · Routes (list in `app/equipment/routes.py` docstring) — lab_manager + org_admin
- [x] 11 routes + `/equipment/due`; only `lab_manager` schedules maintenance (FR-08), admin may view / complete / cancel

## 3 · NFR-04 — check with `EXPLAIN ANALYZE` that the overlap/maintenance queries use the indexes; screenshot for the report
- [ ] screenshot: `SET enable_seqscan = off; EXPLAIN ANALYZE SELECT * FROM maintenance_records WHERE equipment_id = 5 AND status IN ('planned','in_progress') AND planned_start < NOW() + INTERVAL '30 days' AND planned_end > NOW();` → `idx_maintenance_equipment_start` (tables are tiny, so PostgreSQL only prefers the index when seq scans are disabled)

## 4 · Seed (`sql/seed/equipment.py`) — grow to ~60 items, ~100 maintenance records (past 6 months + future)
- [x] 60 items, ~117 records; 2 out-of-service items (in-progress repair), 1 retired item per organization

## 5 · Tests — schema (unique serial, status CHECK, `planned_end > planned_start`, RESTRICT), queries (Q-02, Q-04, cross-org), routes
- [x] done, `python -m pytest -q` is green

## 6 · M3 report: you submit it — collect everyone's rows (`docs/m3-report-guide.md`)
