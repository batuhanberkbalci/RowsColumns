# Testing (NFR-06 · owner of the test setup: Batuhan)

Tests run with **pytest against a real PostgreSQL database** (never SQLite).

## Setup (once)

```bash
createdb equipment_test
# .env
TEST_DATABASE_URL=postgresql://postgres:<password>@localhost:5432/equipment_test
```

The suite **drops and re-creates every table** in `TEST_DATABASE_URL`. As a guard it refuses to run
if that database name does not contain `test` or equals `DATABASE_URL`. Your development data in
`equipment_db` is never touched.

## Run

```bash
python -m pytest -q                         # everything (~10 s)
python -m pytest -q tests/test_members_*    # one module
python -m pytest -q -k penalty              # by name
python -m pytest -q -x --lf                 # stop at first failure, rerun last failures
```

Everything must be green before you push.

## Fixtures (`tests/conftest.py`)

| Fixture | What it gives you |
|---|---|
| `conn`, `cur` | psycopg2 connection / cursor on the test DB; **all tables are truncated before each test** |
| `world` | small fixed dataset, committed: `org_a`, `org_b`, users `admin_a manager_a m1 m2 pending_a admin_b manager_b mb`, categories `laser` (training) `camera` `printer_b` (training, org B), items `laser1 camera1 printer1`, reservations `r_m1_past r_m1_future r_m2_future r_m2_camera r_mb_future`, plus `now`, `today`, `day(n)` (10:00 on today+n) |
| `app`, `client` | Flask app with `TestConfig` (CSRF off, dev login on) and its test client |
| `login(client, user_id)` | logs in through `/dev/login/<id>` |

Add fixture rows for your tables to `world` in a separate commit (it is shared), or create them
inside your own tests.

## What to test for your module (copy `tests/test_members_*.py`)

1. **Schema constraints** (`test_schema_<module>.py`): one test per important PK / FK / UNIQUE /
   CHECK / NOT NULL / ON DELETE action. Run the raw SQL, `pytest.raises(errors.CheckViolation)`,
   then `conn.rollback()`. These are your M3 report §3.3 evidence.
2. **Query functions** (`test_<module>_queries.py`): happy path + every `RuleViolation` +
   other-organization access returns `None` / `0` / `[]`. Complex query: build the exact rows
   that should and should not appear and assert the result set.
3. **Routes** (`test_<module>_routes.py`): anonymous → 302, wrong role → 403, other org → 404,
   POST changes the DB (call `conn.rollback()` before re-reading so you see the committed data),
   flashed error message on rule violation.
4. **Seed consistency** (`test_seed_consistency.py`): add SQL checks proving your seeded rows obey
   the business rules (no overlaps, same organization, …).

## Manual testing in the browser

```bash
python sql/init_db.py --reset --seed
flask --app run.py run --debug
```

Open http://127.0.0.1:5000 → **Dev login** → pick a user. Seeded e-mails (password `demo1234`):

| Organization | Admin | Lab managers | Members | Not approved |
|---|---|---|---|---|
| ITU Prototyping Lab | `admin@protolab.demo` | `manager1@…`, `manager2@protolab.demo` | `member1@…` … `member8@protolab.demo` | `pending1@…`, `rejected1@…` |
| Kadıköy Makers | `admin@makers.demo` | `manager1/2@makers.demo` | `member1…8@makers.demo` | `pending1`, `rejected1` |
| Galata Creative Studio | `admin@studio.demo` | `manager1/2@studio.demo` | `member1…8@studio.demo` | `pending1`, `rejected1` |

`GET /health/db` returns JSON with the PostgreSQL version and the row count of every table.
