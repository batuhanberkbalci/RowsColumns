# M3 report guide — where each section's evidence comes from

Template: `BBF302E_Milestone3_Template.docx`. Report **actual implementation**, not plans.
Each member fills the rows for their own tables/routes and sends them to Abdullah.

| § | Section (points) | Source in the repo | Evidence to capture |
|---|---|---|---|
| 1 | Team info | M2 report §1; DBMS = PostgreSQL 16 | — |
| 2.1 | Implemented tables (20) | `docs/schema.md` table list, owner column | status per table (all 11 *Implemented*) |
| 2.2 | SQL schema | `sql/schema/NN_<table>.sql` — paste your files, name the file | — |
| 2.3 | Structure evidence | `psql equipment_db -c '\d+ <table>'` | screenshot per table you own |
| 2.4 | Changes from M2 | `docs/schema.md` → "Changes from Milestone 2" | copy the table |
| 3.1 | Keys & relationships (15) | `docs/schema.md` Relationships + your files | PK/FK rows for your tables |
| 3.2 | Constraints & business rules | CHECK/UNIQUE/NOT NULL + `docs/requirements.md` BR-x | one row per constraint |
| 3.3 | Constraint verification | `tests/test_schema_<module>.py` — each test = one row (SQL, expected, actual) | screenshot of `pytest -v tests/test_schema_<module>.py` and/or the psql error |
| 4.1 | Data sources & counts (10) | `sql/seed/<module>.py` docstring; counts from `/health/db` | planned (M2 §7) vs inserted |
| 4.2 | Population implementation | `sql/seed/<module>.py`, `sql/init_db.py` | code excerpt + console output of `init_db.py --reset --seed` |
| 4.3 | Consistency evidence | `tests/test_seed_consistency.py` + a JOIN query on your tables | query output screenshot |
| 5.1 | Tech stack (10) | `requirements.txt` | Flask, PostgreSQL 16, psycopg2, Jinja2, Bootstrap 5, Flask-Login, Flask-WTF, Faker, pytest |
| 5.2 | Project structure | `docs/contributing.md` → Project layout | `tree -L 2` output |
| 5.3 | Configuration | `config.py`, `.env.example`, `app/__init__.py` | no secrets |
| 6.1 | DB connection (15) | `app/db.py` | code excerpt |
| 6.2 | Raw SQL through Flask | your `queries.py` functions + the route calling them | table: Query ID, FR, tables, operation, file |
| 6.3 | Connectivity verification | `/health/db` JSON, your list page with DB data, flash after a write | browser screenshots (not psql-only!) |
| 7.1 | Routes (20) | your `routes.py` docstring / `flask --app run.py routes` | route table with status |
| 7.2 | Route code | one route + its query function | code excerpt |
| 7.3 | Application flow | e.g. `POST /members/penalties/new → create_penalty() → INSERT → redirect → list` | screenshots before/after |
| 9 | Contributions (5) | your task file (done / remaining), `git log --author` | GitHub username |

`flask --app run.py routes` prints every registered route with its methods — handy for §7.1.

## Batuhan's rows (ready to copy)

**Tables:** `user_certifications` (Implemented), `penalties` (Implemented).

**Queries through Flask (§6.2):**

| Query | FR | Tables | Op | File |
|---|---|---|---|---|
| List certifications with derived validity | FR-13, FR-15 | user_certifications, users, equipment_categories | SELECT | `app/members/queries.py::list_certifications` |
| Grant certificate (same-org + training checks, then insert) | FR-13 | user_certifications, users, equipment_categories | SELECT + INSERT | `grant_certification` |
| Renew / revoke certificate | FR-13 | user_certifications | UPDATE … FROM | `renew_certification`, `revoke_certification` |
| Delete certificate (admin) | FR-13 | user_certifications | DELETE … USING | `delete_certification` |
| Certified members of a category | FR-15 | user_certifications, users, equipment_categories | SELECT | `certified_members` |
| Record penalty (member/reservation checks, then insert) | FR-14 | penalties, users, reservations | SELECT + INSERT | `create_penalty` |
| Edit / delete penalty (admin) | FR-14 | penalties | UPDATE / DELETE … USING | `update_penalty`, `delete_penalty` |
| Penalty totals per member | FR-14, FR-15 | penalties, users | SELECT, LEFT JOIN, GROUP BY, HAVING | `penalty_totals` |
| Own certifications and penalties | FR-15 | user_certifications, penalties, … | SELECT | `my_certifications`, `my_penalties` |
| **Q-06** certification risk | FR-13, FR-15 | reservations, users, equipment, equipment_categories, user_certifications, penalties | SELECT, LEFT JOIN, nested aggregate | `certification_risk` |

**Routes (§7.1):** all *Implemented* — see `app/members/routes.py`:
`GET /members/me` · `GET /members/users/<id>` · `GET /members/certifications` ·
`GET|POST /members/certifications/new` · `GET|POST /members/certifications/<u>/<c>/renew` ·
`POST …/revoke` · `POST …/delete` · `GET /members/categories/<id>/certified` ·
`GET /members/certifications/risk` · `GET /members/penalties` · `GET|POST /members/penalties/new` ·
`GET|POST /members/penalties/<id>/edit` · `POST /members/penalties/<id>/delete`.

**Shared work (§9):** app skeleton (factory, `db.py`, auth utils, dev login, base template),
11 schema files from the M2 design, init/seed runner, pytest setup, README and `docs/`.

## Abdullah's rows (ready to copy)

**Tables:** `equipment` (Implemented), `maintenance_records` (Implemented). Indexes (NFR-04):
`idx_equipment_category`, `idx_equipment_location`, `idx_maintenance_equipment_start`.

**Queries through Flask (§6.2):**

| Query | FR | Tables | Op | File |
|---|---|---|---|---|
| List / filter equipment (category, location, status, search) with next maintenance | FR-07 | equipment, equipment_categories, locations, maintenance_records | SELECT, JOIN, correlated subquery | `app/equipment/queries.py::list_equipment` |
| Add / edit item (same-organization + unique serial checks, then write) | FR-07 | equipment, equipment_categories, locations | SELECT + INSERT / UPDATE | `create_equipment`, `update_equipment` |
| Retire item (cancels planned maintenance) | FR-07 | equipment, maintenance_records | UPDATE … FROM | `retire_equipment` |
| Delete item without history | FR-07 | equipment, reservations, maintenance_records | DELETE … USING + NOT EXISTS | `delete_equipment` |
| Schedule maintenance (overlap, technician, status checks, then insert) | FR-08 | maintenance_records, equipment, users | SELECT … FOR UPDATE + INSERT | `schedule_maintenance` |
| **Q-02** conflicting reservations | FR-08 | maintenance_records, equipment, locations, reservations, users | SELECT, 4-table JOIN, interval overlap | `conflicting_reservations` |
| Start / complete / cancel maintenance | FR-09 | maintenance_records | SELECT … FOR UPDATE + UPDATE | `start_maintenance`, `complete_maintenance`, `cancel_maintenance` |
| Maintenance history of an item | FR-09 | maintenance_records, users, reservations | SELECT, LEFT JOIN, correlated COUNT | `maintenance_history` |
| Unbookable check for the booking transaction | FR-08, FR-10 | maintenance_records | SELECT EXISTS | `is_under_maintenance` |
| **Q-04** maintenance due | FR-09 | equipment, equipment_categories, locations, maintenance_records, usage_sessions, reservations | nested correlated subqueries (`MAX(actual_end)`, `SUM`) | `maintenance_due` |

**Routes (§7.1):** all *Implemented* — see `app/equipment/routes.py`:
`GET /equipment/` · `GET|POST /equipment/new` · `GET|POST /equipment/<id>/edit` · `POST …/retire` · `POST …/delete` ·
`GET /equipment/<id>/maintenance` · `GET|POST /equipment/<id>/maintenance/new` ·
`GET /equipment/maintenance/<mid>/conflicts` · `POST …/start` · `GET|POST …/complete` · `POST …/cancel` ·
`GET /equipment/due`.

**Tests (§3.3, §4.3):** `tests/test_schema_equipment.py` (constraints), `tests/test_equipment_queries.py` (rules, Q-02, Q-04),
`tests/test_equipment_routes.py` (roles, isolation, flow), seed checks at the end of `tests/test_seed_consistency.py`.

**Note for §4.3 / Q-04 demo:** with the dev-size usage data (about 28 days of sessions) no item exceeds its category's
maintenance interval, so `/equipment/due` is empty on the seed. Lower one category's `maintenance_interval_hours`
(e.g. CNC Router to 5) on `/categories` as admin, then open `/equipment/due`.
