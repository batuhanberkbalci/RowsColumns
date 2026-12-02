# Tasks — Batuhan Berk Balcı · members module + testing & documentation

| | |
|---|---|
| Package / URL | `app/members/` · `/members` |
| Tables | `user_certifications`, `penalties` |
| Requirements | FR-13, FR-14, FR-15, NFR-06 (+ testing & documentation) · complex query **Q-06** |
| Your files | `app/members/*`, `app/templates/members/*`, `sql/schema/10_…`, `11_…`, `sql/seed/members.py`, `tests/test_members_*.py`, `tests/test_schema_members.py`; shared core + `docs/` + README (first push) |

## Done in the first push ✅
- [x] Shared core: app factory, `db.py`, `auth_utils.py`, `errors.py`, `main/` (home, `/health/db`), temporary `dev/` login, `base.html`, error pages
- [x] All 11 schema files from the M2 design, `schema.sql`, `drop.sql`, `init_db.py`
- [x] Seed runner + dev-size placeholder seed for every module; complete `sql/seed/members.py`
- [x] FR-13: grant / renew / revoke (+ admin delete) certifications, all same-org and training checks
- [x] FR-14: record (lab manager / admin), edit and delete (admin) penalties, BR-10 checks
- [x] FR-15: `/members/me`, certified members per category, member detail page, penalty totals
- [x] Q-06 certification risk page with the SQL shown
- [x] Interface for Malek: `check_certification_for_booking`, `has_valid_certification`, `total_penalty_points`
- [x] pytest setup + 76 tests (schema constraints, queries, routes, seed consistency, core)
- [x] README, docs/ (contributing guide, requirements, schema, architecture, testing), task files for everyone

## Remaining
- [ ] TA meeting: demo `/members/*`, run `pytest -v tests/test_schema_members.py` for constraint evidence
- [ ] When Malek's check-out exists: link "record penalty" from check-out (pre-fill already supported via `?user_id=&reservation_id=`)
- [ ] When Beytullah's user list exists: show `total_penalty_points` there (offer the function, he adds the column)
- [ ] Keep `docs/` in sync as teammates finish; review that every module has tests (NFR-06)
- [ ] Expand seed checks in `tests/test_seed_consistency.py` as others grow their seed
- [ ] M3 report: my rows are prepared in `docs/m3-report-guide.md`; take screenshots (`/members/certifications`, `/members/penalties`, `/members/certifications/risk`, `/health/db`, pytest output)
- [ ] M4: normalization argument for my tables; final README; remove `app/dev/` once real login exists
