# Tasks — Malek Al Soufi · reservations module

| | |
|---|---|
| Package / URL | `app/reservations/` · `/reservations` |
| Tables | `reservations`, `usage_sessions` |
| Requirements | FR-10, FR-11, FR-12, NFR-05 · complex query **Q-05** |
| Your files | `app/reservations/*`, `app/templates/reservations/*`, `sql/schema/08_…`, `09_…`, `sql/seed/reservations.py`, `tests/test_reservations_*.py` |
| Reference | finished module `app/members/` + `tests/test_members_*.py` |

**Already there:** tables + indexes, dev-size seed (~340 reservations, ~210 sessions, already
obeying every booking rule — read it, the same logic goes into your booking check),
`/reservations/` placeholder, function stubs with the full booking-check list in
`app/reservations/queries.py`.

## 0 · Before the TA meeting (30.11–04.12) — required
- [x] One CRUD operation in raw SQL, e.g. `list_my_reservations` + `cancel_reservation`
- [x] A test in `tests/test_reservations_queries.py`; commit + push from **your** account

## 1 · Queries (`app/reservations/queries.py`)
- [x] `create_reservation` — **one transaction** (NFR-05), checks in the order listed in the module docstring:
      item in org & available → duration ≤ `max_session_hours` → no overlap (`SELECT … FOR UPDATE` on the item) →
      no maintenance (`equipment.queries.is_under_maintenance`, Abdullah) → tier limits →
      **certification: call `app.members.queries.check_certification_for_booking(cur, user_id, equipment_id, end_time)`** (ready) — FR-10
- [x] `list_my_reservations`, `list_location_reservations`, `reschedule_reservation` (same checks, excluding itself), `cancel_reservation` — FR-11
- [x] `check_in` (INSERT usage_sessions + status `checked_in`), `check_out` (`checked_out_at`, `return_condition`, status `completed`), `usage_history` — FR-12
- [x] **Q-05** `utilization_report(org_id)` — `RANK() OVER (PARTITION BY category)`

## 2 · Routes (list in `app/reservations/routes.py` docstring)
- [x] after check-out with `damaged` or a late return, offer a link to
      `/members/penalties/new?user_id=<id>&reservation_id=<id>` (Batuhan's form pre-fills from the query string)

## 3 · Seed (`sql/seed/reservations.py`) — grow to ~1,000 reservations, ~700 sessions; keep every rule.
`sql/seed/members.py` (Batuhan) derives certificates and penalties from your data — after changing your seed, run `python -m pytest -q tests/test_seed_consistency.py`.

## 4 · Tests — schema (`end_time > start_time`, status CHECK, UNIQUE session per reservation), queries (each rejected case of FR-10, concurrency-free overlap check), routes

## 5 · M3 report rows — see `docs/m3-report-guide.md`


## M3 integrity follow-up (Malek)
- Validate both old and new reservation IDs when a usage session is reassigned.
- Serialize check-in/out, cancellation and no-show operations with the equipment row lock.
- Reject a check-in if an earlier physical usage session for the item remains open.
- Recheck booked status in the rescheduling UPDATE after booking locks are acquired.
- Add regression tests for session reassignment, overdue return and Q-05 ranking ties.
- Run schema, query, route and seed consistency tests; record actual results in the report.
