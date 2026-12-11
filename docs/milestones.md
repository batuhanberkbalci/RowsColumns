# Milestones — BBF 302E Fall 2026 (team Rows & Columns)

All submissions via Ninova; only the team leader (Abdullah Khanji) submits.

## M1 — Proposal ✅ submitted 16.10.2026
Scope, roles, FR-01…FR-15, NFR-01…NFR-06, one owner per requirement.

## M2 — ER diagram & data model ✅ submitted 22.11.2026
ER diagram (Chen; 10 entity sets, 18 relationship sets, 1:1 + 1:N + M:N), mapping to 11 tables,
full column/type/constraint tables, data population plan, CRUD plan, complex queries Q-01…Q-06,
PostgreSQL 16.

## Mandatory TA meeting — 30.11 – 04.12.2026 (absence = −50% of the whole project grade)
Everyone attends and demonstrates their own part. Expected:
- [x] ER diagram + relational schema from M2 (bring the M2 report; changes in `docs/schema.md`)
- [x] Tables implemented with PKs, FKs, constraints (`sql/schema/`)
- [x] Initial realistic, consistent sample data (`python sql/init_db.py --reset --seed`)
- [x] Running Flask app with DB connection (`/`, `/health/db`)
- [x] At least one raw SQL query executed through Flask
- [ ] **At least one CRUD operation in raw SQL by each member for their own tables**
      (Flask integration not required yet) — Batuhan ✅, others: first item in your task file
- [ ] Progress on the complex queries — Q-06 ✅, others TODO
- [ ] GitHub repo up to date with **everyone's own commits**
- [ ] Work plan for finishing M3 (the task files in `docs/tasks/`)

## M3 — Database queries & web app — report due 11.12.2026 23:59
Rubric (template sections): schema implementation 20 · keys/relationships/constraints 15 ·
data population 10 · Flask structure/config 10 · DB connectivity + raw SQL 15 · routes/endpoints 20 ·
report/evidence 5 · individual contributions 5.
- [x] Schema for all 11 tables + certification_history, indexes, constraints, rule triggers (TA feedback)
- [ ] Data populated to the M2 targets (members.py ✅; others grow their seed modules)
- [x] Flask app structure (blueprints), psycopg2 connection, config via `.env`
- [ ] Main routes per module connected to the DB with raw SQL (members ✅)
- [ ] Report: each member fills their rows — see `docs/m3-report-guide.md`
Technical rules: Python + Flask mandatory; **no SQLite, no ORM**; raw SQL only.
"The complete and fully integrated application is expected in Milestone 4."

## M4 — Final demo & documentation — due 22.12.2026 23:59
- [ ] Normalization: show schema is 3NF/BCNF
- [ ] All six complex queries visible in the UI and explainable
- [ ] Full CRUD through the web UI for all main entities
- [ ] Real authentication (registration approval, login/logout, roles, organization isolation); remove `app/dev/`
- [ ] Live demo; documentation (overview, ER + mapping, normalization, CRUD, complex queries,
      routes with their SQL, auth, setup instructions, challenges)
