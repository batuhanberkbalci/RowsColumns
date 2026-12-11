# User guide — Shared Workspace Equipment Booking Platform

How to install the application, start it, and use every feature by role. For the database design
see `docs/schema.md`; for the requirements see `docs/requirements.md`.

---

## 1. Installation

### 1.1 What you need

| Software | Version | Check with |
|---|---|---|
| Python | 3.10 or newer | `python --version` |
| PostgreSQL | 16 | `psql --version` |
| Git | any | `git --version` |

PostgreSQL must be running locally and you need a database user with a password (on Windows the
installer creates the user `postgres` and asks for its password).

### 1.2 Get the code and the Python packages

```bash
git clone https://github.com/batuhanberkbalci/RowsColumns.git
cd RowsColumns
python -m venv .venv
source .venv/bin/activate            # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 1.3 Create the two databases

```bash
createdb -U postgres equipment_db     # the application's data
createdb -U postgres equipment_test   # used only by the test suite
```

Alternative inside `psql -U postgres`: `CREATE DATABASE equipment_db;` and `CREATE DATABASE equipment_test;`

The schema uses the PostgreSQL extension `btree_gist` (part of the standard PostgreSQL
installation). It is created automatically by `sql/schema/08_reservations.sql`; the database user
must own the database (true when you created it as above).

### 1.4 Configure `.env`

```bash
cp .env.example .env                  # Windows: copy .env.example .env
```

Edit `.env`:

```
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/equipment_db
TEST_DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/equipment_test
SECRET_KEY=any-long-random-string
DEV_LOGIN=0
```

`.env` holds your own password and is never committed (`.gitignore`).

### 1.5 Create the tables and the sample data

```bash
python sql/init_db.py --reset --seed
```

Expected output (the counts are the Milestone 2 data targets):

```
Creating tables ...  (13 files: 12 tables + the rule triggers)
Seeding ...
  seeded    auth          organizations=3, membership_tiers=10, users=108
  seeded    catalog       locations=8, equipment_categories=15
  seeded    equipment     equipment=60, maintenance_records=117
  seeded    reservations  reservations=1050, usage_sessions=702
  seeded    members       user_certifications=..., penalties=...
Done.
```

Run the same command again at any time to return to a clean demo state. Options:
`--reset` (drop all tables first), `--seed`, `--seed-only`, `--database-url URL`.
The sample data is generated relative to today's date (8 weeks of history, 2 weeks ahead).

### 1.6 Start the application

```bash
flask --app run.py run --debug
```

Open <http://127.0.0.1:5000>. For developers, `http://127.0.0.1:5000/health/db` (not linked in the app)
shows the PostgreSQL version and the row count of every table.

### 1.7 Run the tests

```bash
python -m pytest -q                   # whole suite (348 tests), about 40 s
python -m pytest -v tests/test_schema_reservations.py   # one file, one line per test
```

The tests use `equipment_test` only; your `equipment_db` data is never touched.

### 1.8 Troubleshooting

| Problem | Fix |
|---|---|
| `connection refused` | PostgreSQL is not running — start the service (Windows: *Services → postgresql-x64-16*). |
| `password authentication failed` | Wrong password in `DATABASE_URL` / `TEST_DATABASE_URL`. |
| `database "equipment_db" does not exist` | Run step 1.3. |
| `relation ... already exists` | Use `--reset`: `python sql/init_db.py --reset --seed`. |
| `permission denied to create extension "btree_gist"` | Create the database as its owner (step 1.3) or run `CREATE EXTENSION btree_gist;` once as `postgres` in that database. |
| `createdb: command not found` (Windows) | Add `C:\Program Files\PostgreSQL\16\bin` to PATH, or use `psql` / pgAdmin. |
| Tests refuse to run | `TEST_DATABASE_URL` must point to a database whose name contains `test` and differs from `DATABASE_URL`. |

---

## 2. Demo accounts

Every seeded account uses the password **`demo1234`**.

| Organization | Admin | Lab manager | Member |
|---|---|---|---|
| ITU Prototyping Lab (university) | `admin@protolab.demo` | `manager1@protolab.demo` | `member1@protolab.demo` |
| Kadıköy Makers (maker space) | `admin@makers.demo` | `manager1@makers.demo` | `member1@makers.demo` |
| Galata Creative Studio (studio) | `admin@studio.demo` | `manager1@studio.demo` | `member1@studio.demo` |

Each organization also has `manager2@…`, `manager3@…`, `member2@…` … `member28@…` (member28 is
deactivated), three pending registrations `pending1@…`–`pending3@…` and one rejected `rejected1@…`.
Organizations are completely separate: a user only ever sees their own organization's data.

---

## 3. Using the system

### 3.1 Guest (not logged in)

| Task | Where |
|---|---|
| Browse an organization's equipment (read-only) | **Catalog** → choose an organization |
| See when an item is busy in the next 14 days | Catalog → click an item |
| Register | **Register** → choose the organization, name, e-mail, optional student number, password (min. 8 characters) |
| Log in | **Log in** |

A new registration is **pending**: logging in is refused until an administrator approves it.

### 3.2 Member

| Task | Where | Rules checked |
|---|---|---|
| Find a free item for a time window (Q-01) | **Catalog → Find a free time slot** | only available items with no booking / maintenance in the window, inside opening hours and the category's session limit |
| Book | **Book** button in the search results, an item page, or **Reservations → New reservation** | see below |
| See, reschedule, cancel own bookings | **Reservations** | only upcoming bookings that have not started |
| Own usage sessions | **Reservations → Usage history** | |
| Own certificates (with their change history) and penalty points | your name (top right) → **My certificates & penalties** | |
| Change name / e-mail / password | your name (top right) → **My profile** | e-mail must be unused; current password required |

A booking is accepted only if **all** of these hold (otherwise the reason is shown and nothing is saved):

1. the start is in the future and the end is after the start;
2. the item belongs to your organization and is *available* (not out of service / retired);
3. the length is at most the category's maximum session hours, inside the location's opening hours of one day;
4. no other active booking of the item overlaps (back-to-back is fine);
5. the item is not under planned / in-progress maintenance;
6. your tier limits: days in advance, number of active bookings, hours per week;
7. training equipment (e.g. laser cutters): you hold a certificate valid until the booking ends.

### 3.3 Lab manager

Everything a member can do, plus:

| Task | Where |
|---|---|
| Bookings at my locations (today and upcoming by default; *All* shows history); check in, check out, no-show, cancel | **Reservations → My locations** |
| Check out with the returned condition | **Check out** on a checked-in booking; a *damaged* or *late* return offers a pre-filled penalty form |
| Usage history per member or per item | **Reservations → Usage history** |
| Utilization report (Q-05) | **Reservations → Utilization** |
| Equipment: add, edit, retire, delete (only without history) | **Equipment** |
| Maintenance: schedule, start, complete, cancel, history; conflicting bookings (Q-02); items due (Q-04) | **Equipment** → item → **Maintenance** · **Equipment → Maintenance due (Q-04)** |
| Categories (session length, training flag, maintenance interval) | **Categories** |
| Certificates: grant, renew, revoke; certified members of a category; full change history; risk report (Q-06) | **Certificates & penalties** menu |
| Record penalties | **Certificates & penalties → Penalties → Record penalty** |
| Weekly quota report (Q-03) | `/auth/quota` |

Check-in is possible from 15 minutes before the start until the end; a booking can be marked as a
no-show 15 minutes after its start.

### 3.4 Organization admin

Everything a lab manager can do at **all** locations of the organization, plus:

| Task | Where |
|---|---|
| Approve / reject registrations (approval assigns the default tier) | **Users & tiers → Users** (pending users are listed first) |
| Change a user's role or tier | **Users → Role / tier** |
| Deactivate / activate an account (deactivation cancels the user's upcoming bookings) | **Users** |
| Delete a user (only without history; otherwise deactivate) | **Users** |
| Membership tiers: create, edit, delete, choose the default | **Users & tiers → Membership tiers** |
| Weekly quota report (Q-03) | **Users & tiers → Weekly quota** |
| Locations (address, opening hours, lab manager) | **Locations** |
| Edit / delete penalties, delete certificates | **Certificates & penalties** |
| Delete a reservation made by mistake (booked / cancelled only; used ones are kept as history) | **Reservations → All locations** |

Every list shows its Edit / Delete buttons on every row, also when the action is not allowed — trying it
shows why (e.g. a user with history can only be deactivated). An admin cannot deactivate, delete or demote their own account, and the last active admin of an
organization cannot be removed. The default tier cannot be deleted; a tier still assigned to users
cannot be deleted.

---

## 4. Where to see the six complex queries

| Query | Page | Role |
|---|---|---|
| Q-01 availability search | `/catalog/search` | member |
| Q-02 reservations conflicting with a maintenance period | `/equipment/maintenance/<id>/conflicts` | lab manager |
| Q-03 members above 80 % of their weekly hours | `/auth/quota` | admin, lab manager |
| Q-04 items due for maintenance | `/equipment/due` | lab manager |
| Q-05 utilization report with `RANK()` | `/reservations/utilization` | lab manager |
| Q-06 certification risk | `/members/certifications/risk` | lab manager |

The pages show only the results. For the report, the SQL of each query is in the owner's `queries.py`
(see `docs/requirements.md` for owners and function names).

---

## 5. How the database protects the data

Rules are enforced by PostgreSQL itself, so they hold even for SQL typed directly in `psql`:

| Rule | Constraint |
|---|---|
| No overlapping active bookings of one item | exclusion constraint `excl_reservation_overlap` |
| Reservation status matches its usage session (checked in ⇔ open session, completed ⇔ closed session) | deferred constraint triggers `trg_reservation_session_consistency` |
| End after start (reservations, maintenance, sessions), closing after opening | `chk_*_period`, `chk_locations_hours` |
| Completed maintenance has an actual end, other statuses do not | `chk_maintenance_actual_end` |
| One default tier per organization | partial unique index `uq_one_default_tier_per_org` |
| E-mail unique (case-insensitive), student number unique per organization | `uq_users_email_lower`, `uq_student_no_per_org` |
| Users / items / locations / categories with history cannot be deleted | foreign keys `ON DELETE RESTRICT` |
| Tier, location manager, item, technician, certificate, penalty, booking never mix organizations | composite FKs + triggers in `sql/schema/13_integrity_rules.sql` |
| Booking rules (available item, session length, opening hours, maintenance, tier limits, certificate) | trigger `trg_reservation_rules` |
| Used / missed reservations cannot be deleted | trigger `trg_reservation_keep_history` |
| Every certificate change is kept (who, when, what) | trigger `trg_certification_history` → table `certification_history` |

If a request still breaks a database rule, the application rolls the transaction back and shows a
plain "your change was not saved" page instead of crashing; the technical details go to the server log.
