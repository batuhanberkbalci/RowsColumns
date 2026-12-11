# M3 report guide — where each section's evidence comes from

Template: `BBF302E_Milestone3_Template.docx`. Report **actual implementation**, not plans.
Each member fills the rows for their own tables/routes and sends them to Abdullah.

| § | Section (points) | Source in the repo | Evidence to capture |
|---|---|---|---|
| 1 | Team info | M2 report §1; DBMS = PostgreSQL 16 | — |
| 2.1 | Implemented tables (20) | `docs/schema.md` table list, owner column | status per table (all 12 *Implemented*; certification_history added in M3) |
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

## Beytullah's rows (ready to copy)

**Tables:** `organizations`, `membership_tiers`, `users` (all Implemented). Constraints worth listing in §3.2:
`organizations.type` CHECK, `uq_tier_name_per_org`, tier limits CHECK (> 0), partial unique index
`uq_one_default_tier_per_org`, `users.email` UNIQUE + `uq_users_email_lower`, `uq_student_no_per_org`,
role / status CHECKs, `users.organization_id` RESTRICT, `users.tier_id` RESTRICT.

**Queries through Flask (§6.2):**

| Query | FR | Tables | Op | File |
|---|---|---|---|---|
| Organizations for registration | FR-01 | organizations | SELECT | `app/auth/queries.py::list_organizations_for_registration` |
| Register (pending, no tier) | FR-01 | users | INSERT (SAVEPOINT for duplicate e-mail / student no) | `register_user` |
| Login lookup | FR-01 | users, organizations | SELECT, JOIN | `get_user_by_email` |
| Users of the organization (status filter) | FR-02 | users, membership_tiers | SELECT, LEFT JOIN | `list_users` |
| Approve (default tier) / reject | FR-01/02 | users, membership_tiers | SELECT + UPDATE | `approve_user`, `reject_user` |
| Change role / tier (same-org tier, last-admin guard) | FR-02 | users, membership_tiers | SELECT + UPDATE | `update_user_role_tier` |
| Deactivate (cancels upcoming bookings) / activate | FR-02 | users, reservations | UPDATE | `deactivate_user`, `activate_user` |
| Delete user without history | FR-02 | users | DELETE (FK RESTRICT → message) | `delete_user` |
| Edit profile / password | FR-02 | users | UPDATE | `update_profile`, `update_password` |
| Tiers CRUD (single default in one transaction) | FR-03 | membership_tiers, users | SELECT, INSERT, UPDATE, DELETE, LEFT JOIN + COUNT | `list_tiers`, `create_tier`, `update_tier`, `delete_tier` |
| **Q-03** weekly quota > 80 % | FR-03, FR-10 | users, membership_tiers, reservations | JOIN, SUM(EXTRACT(EPOCH …)), GROUP BY, HAVING | `quota_report` |

**Routes (§7.1):** all *Implemented* — `app/auth/routes.py`: `GET|POST /auth/register` · `GET|POST /auth/login` ·
`POST /auth/logout` · `GET|POST /auth/profile` · `GET|POST /auth/password` · `GET /auth/users` ·
`POST /auth/users/<id>/approve|reject|deactivate|activate|delete` · `GET|POST /auth/users/<id>/edit` ·
`GET /auth/tiers` · `GET|POST /auth/tiers/new` · `GET|POST /auth/tiers/<id>/edit` · `POST /auth/tiers/<id>/delete` · `GET /auth/quota`.

**Tests:** `tests/test_schema_auth.py`, `tests/test_auth_queries.py`, `tests/test_auth_routes.py`.

## Malek's rows (ready to copy)

**Tables:** `reservations`, `usage_sessions` (Implemented). Constraints for §3.2: `chk_reservation_period`, status CHECK,
**`excl_reservation_overlap`** (exclusion constraint, M2 feedback), `usage_sessions.reservation_id` UNIQUE (1:1),
`chk_session_period`, `chk_session_return`, **`trg_reservation_session_consistency`** (deferred constraint trigger, M2 feedback).

**Queries through Flask (§6.2):**

| Query | FR | Tables | Op | File |
|---|---|---|---|---|
| Book a slot: 6 checks + insert in ONE transaction, rows locked `FOR UPDATE` | FR-10, NFR-05 | reservations, users, membership_tiers, equipment, equipment_categories, locations, maintenance_records, user_certifications | SELECT … FOR UPDATE, aggregates, INSERT | `app/reservations/queries.py::create_reservation` (+ `_check_booking`) |
| Own reservations | FR-11 | reservations, users, equipment, equipment_categories, locations, usage_sessions | SELECT, 5 JOINs + LEFT JOIN | `list_my_reservations` |
| Reservations at the manager's locations (status / day filter) | FR-11 | same | SELECT | `list_location_reservations` |
| Reschedule (same checks, excluding itself) / cancel | FR-11 | reservations (+ reads) | UPDATE | `reschedule_reservation`, `cancel_reservation` |
| Check-in / check-out / no-show | FR-12 | usage_sessions, reservations | INSERT + UPDATE / UPDATE + UPDATE | `check_in`, `check_out`, `mark_no_show` |
| Usage history per user / per item | FR-12 | usage_sessions, reservations, users, equipment, equipment_categories, locations | SELECT, LEFT JOIN | `usage_history` |
| **Q-05** utilization report | FR-12 | equipment, equipment_categories, locations, reservations, usage_sessions | CTE, LEFT JOIN, COUNT/SUM + CASE, `RANK() OVER (PARTITION BY …)` | `utilization_report` |

**Routes (§7.1):** all *Implemented* — `app/reservations/routes.py`: `GET /reservations/` · `GET /reservations/manage` ·
`GET|POST /reservations/new` · `GET|POST /reservations/<id>/reschedule` · `POST /reservations/<id>/cancel` ·
`POST /reservations/<id>/check-in` · `GET|POST /reservations/<id>/check-out` · `POST /reservations/<id>/no-show` ·
`GET /reservations/usage` · `GET /reservations/utilization`.

**Application flow (§7.3):** `POST /reservations/new → create_reservation() → SELECT … FOR UPDATE + checks → INSERT →
COMMIT → redirect /reservations/` ; check-out with `damaged` → banner linking the pre-filled penalty form (FR-14).

**Tests:** `tests/test_schema_reservations.py` (incl. two real concurrent transactions), `tests/test_reservations_queries.py`
(one test per rejected booking rule, concurrency, row lock), `tests/test_reservations_routes.py`.

## İsmail's rows (ready to copy)

**Tables:** `locations`, `equipment_categories` (Implemented). Constraints: `uq_locations_org_name`, `chk_locations_hours`,
`uq_categories_org_name`, `chk_categories_session`, `chk_categories_interval`, FKs (organization CASCADE, manager SET NULL).

**Queries through Flask (§6.2):**

| Query | FR | Tables | Op | File |
|---|---|---|---|---|
| Locations CRUD (manager must be an active lab manager of the org) | FR-04 | locations, users | SELECT, INSERT, UPDATE, DELETE | `app/locations/repository.py` |
| Categories CRUD (delete blocked while equipment uses it) | FR-05 | equipment_categories | SELECT, INSERT, UPDATE, DELETE | `app/categories/repository.py` |
| Browse catalog (guests: chosen organization) | FR-06 | equipment, equipment_categories, locations | SELECT, JOIN | `app/catalog/queries.py::browse_items` |
| **Q-01** availability search | FR-06, FR-10 | equipment, equipment_categories, locations, reservations, maintenance_records | JOINs + two `NOT EXISTS` | `availability_search` |
| Item availability calendar (14 days) | FR-06 | reservations, users, maintenance_records | SELECT … UNION ALL | `item_calendar` |

**Routes (§7.1):** all *Implemented*: `/locations/` (+ `new`, `<id>/edit`, `<id>/delete`), `/categories/` (same),
`GET /catalog/` (public, `?org=`), `GET /catalog/search` (Q-01), `GET /catalog/items/<id>`.

**Tests:** `tests/test_locations_categories.py`, `tests/test_catalog.py`.

## Whole-app evidence

* `python -m pytest -v` — all tests green (screenshot the summary line).
* Constraint violations a module does not catch become a **400 "change not saved" page** with a plain message;
  the constraint name is written to the server log (`app/__init__.py`,
  safety net), never a 500 — `tests/test_core.py::test_database_error_safety_net_returns_400_not_500`.

## Added after the TA meeting (all members can cite these in §2.4 / §3)

* `docs/ta-feedback.md` — every TA question with the answer, the database object and the test.
* New table **`certification_history`** (Batuhan, `sql/schema/12_certification_history.sql`) — list it in §2.1 as
  *Implemented (added in M3)* and in §2.4 "Changes from M2".
* `sql/schema/13_integrity_rules.sql` — one trigger per module; each owner lists theirs in §3.2
  (Beytullah: composite FK `fk_users_tier_same_org`; İsmail: `fk_locations_manager_same_org`,
  `trg_locations_manager_role`; Abdullah: `trg_equipment_same_org`, `trg_maintenance_technician`;
  Malek: `trg_reservation_rules`, `trg_reservation_keep_history`, `trg_session_staff`;
  Batuhan: `trg_certification_rules`, `trg_penalty_rules`, `trg_certification_history`).
* §3.3 evidence: `python -m pytest -v tests/test_db_rules.py` — each test writes raw SQL and gets the named constraint.
