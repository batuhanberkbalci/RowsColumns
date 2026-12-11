# Shared Workspace Equipment Booking Platform

BBF 302E Database Systems · ITU · Fall 2026 · Team **Rows & Columns**

A Flask + PostgreSQL web application where universities, maker spaces and creative studios let
their members reserve shared equipment (3D printers, laser cutters, cameras, recording gear, lab
devices). Several independent organizations share the platform; each one's members, locations,
equipment, tiers and rules are kept separate. All database access is **raw SQL through psycopg2**
— no ORM, no SQLite.

| Member | Module | Tables |
|---|---|---|
| Abdullah Khanji (team leader) | equipment & maintenance | equipment, maintenance_records |
| Malek Al Soufi | reservations & usage | reservations, usage_sessions |
| İsmail Al Hamdosh | catalog, locations, categories | locations, equipment_categories |
| Beytullah Kaan Baba | auth, users, membership tiers | organizations, users, membership_tiers |
| Batuhan Berk Balcı | certifications & penalties, testing, docs | user_certifications, penalties |

## Status (Milestone 3)

| Part | Status |
|---|---|
| Schema — 12 tables, keys, constraints, indexes, exclusion constraint, cross-table rule triggers, certificate history | ✅ |
| Sample data — M2 targets (108 users, 60 items, ~1,050 reservations, ~700 sessions), all rules respected | ✅ |
| Flask app, psycopg2 connection, blueprints, `/health/db` | ✅ |
| Auth, registration, users, tiers (FR-01–03) + Q-03 | ✅ |
| Locations, categories, catalog (FR-04–06) + Q-01 | ✅ |
| Equipment & maintenance (FR-07–09) + Q-02, Q-04 | ✅ |
| Reservations, check-in/out, usage (FR-10–12) + Q-05 | ✅ |
| Certifications & penalties (FR-13–15) + Q-06 | ✅ |

**Full setup and usage instructions (every role, every page, troubleshooting): [`docs/user-guide.md`](docs/user-guide.md).**
Answers to the TA meeting questions, with the evidence for each: [`docs/ta-feedback.md`](docs/ta-feedback.md).

## Requirements

- Python 3.10+
- PostgreSQL 16 (local install, `psql` and `createdb` on your PATH; the standard `btree_gist`
  extension is created by the schema)

## Setup

```bash
git clone https://github.com/batuhanberkbalci/RowsColumns.git
cd RowsColumns
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                 # then edit DATABASE_URL / TEST_DATABASE_URL / SECRET_KEY
createdb equipment_db                # Windows: createdb -U postgres equipment_db
createdb equipment_test

python sql/init_db.py --reset --seed # create the 12 tables and insert sample data
flask --app run.py run --debug       # http://127.0.0.1:5000
```

`sql/init_db.py` options: `--reset` (drop first), `--seed`, `--seed-only`, `--database-url URL`.
With psql instead: `psql "$DATABASE_URL" -f sql/schema.sql`.

## Trying it out

Log in at `/auth/login` with a seeded account below; every seeded account uses the password
`demo1234`. (`DEV_LOGIN=1` in `.env` additionally enables the temporary "log in as" page `/dev/login`;
keep it `0` for the demo.)

| Organization | Admin | Lab manager | Member |
|---|---|---|---|
| ITU Prototyping Lab | `admin@protolab.demo` | `manager1@protolab.demo` | `member1@protolab.demo` |
| Kadıköy Makers | `admin@makers.demo` | `manager1@makers.demo` | `member1@makers.demo` |
| Galata Creative Studio | `admin@studio.demo` | `manager1@studio.demo` | `member1@studio.demo` |

Useful pages: `/health/db` (JSON: DB version + row count per table) · `/catalog/search` (Q-01) ·
`/equipment/maintenance/<id>/conflicts` (Q-02) · `/auth/quota` (Q-03) · `/equipment/due` (Q-04) ·
`/reservations/utilization` (Q-05) · `/members/certifications/risk` (Q-06) · `/reservations/manage` (check-in/out).
`flask --app run.py routes` lists every route.

## Tests

```bash
python -m pytest -q        # 331 tests: constraints, database rules, concurrency, routes, seed consistency
```

Runs against the real PostgreSQL database in `TEST_DATABASE_URL` (its tables are dropped and
re-created; the suite refuses to run on a database whose name lacks `test`). See `docs/testing.md`.

## Project structure

```
app/            Flask app: core (db.py, auth_utils.py, main/, dev/) + one blueprint per member
sql/schema/     one CREATE TABLE file per table (FK order);  sql/init_db.py, sql/seed/
tests/          pytest suite
docs/           user guide, requirements, schema, architecture, testing, M3 report guide, per-member tasks
docs/contributing.md   team rules, module ownership, coding conventions
```

## Contributing (team)

1. Pull, then read `docs/contributing.md` and your `docs/tasks/<name>.md`.
2. Work only in your own module/files (ownership table in `docs/contributing.md`).
3. `python -m pytest -q` must pass.
4. Commit from **your own GitHub account** with a clear message, e.g.
   `catalog: add category create/edit routes (FR-05)`, then push.
