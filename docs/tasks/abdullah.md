# Tasks — Abdullah Khanji (team leader) · equipment module

| | |
|---|---|
| Package / URL | `app/equipment/` · `/equipment` |
| Tables | `equipment`, `maintenance_records` |
| Requirements | FR-07, FR-08, FR-09, NFR-04 · complex queries **Q-02**, **Q-04** |
| Your files | `app/equipment/*`, `app/templates/equipment/*`, `sql/schema/06_…`, `07_…`, `sql/seed/equipment.py`, `tests/test_equipment_*.py` |
| Reference | finished module `app/members/` + `tests/test_members_*.py` |

**Already there:** tables + indexes (NFR-04), dev-size seed (24 items, 15 maintenance records),
`/equipment/` placeholder (staff only), function stubs in `app/equipment/queries.py`.

## 0 · Before the TA meeting (30.11–04.12) — required
- [ ] One CRUD operation in raw SQL, e.g. `list_equipment` + `create_equipment`
- [ ] A test in `tests/test_equipment_queries.py`; commit + push from **your** account
- [ ] As team leader: collect each member's GitHub username into the ownership table in `CLAUDE.md`

## 1 · Queries (`app/equipment/queries.py`) — an item's organization = its location's
- [ ] equipment CRUD; category and location must be in the same org; retire = `status = 'retired'`; delete only without history — FR-07
- [ ] `schedule_maintenance` + **Q-02** `conflicting_reservations` — FR-08
- [ ] `complete_maintenance`, `cancel_maintenance`, `maintenance_history` — FR-09
- [ ] **interface for Malek:** `is_under_maintenance(cur, equipment_id, start, end)` — do this early
- [ ] **Q-04** `maintenance_due(org_id)` — correlated subquery on `MAX(actual_end)`, SUM of usage hours since then

## 2 · Routes (list in `app/equipment/routes.py` docstring) — lab_manager + org_admin

## 3 · NFR-04 — check with `EXPLAIN ANALYZE` that the overlap/maintenance queries use the indexes; screenshot for the report

## 4 · Seed (`sql/seed/equipment.py`) — grow to ~60 items, ~100 maintenance records (past 6 months + future)

## 5 · Tests — schema (unique serial, status CHECK, `planned_end > planned_start`, RESTRICT), queries (Q-02, Q-04, cross-org), routes

## 6 · M3 report: you submit it — collect everyone's rows (`docs/m3-report-guide.md`)

**Start Claude Code with:** *"Read CLAUDE.md and docs/tasks/abdullah.md. Implement section 0, following app/members as the reference. Only edit my files."*
