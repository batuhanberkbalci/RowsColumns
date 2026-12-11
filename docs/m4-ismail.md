# Milestone 4 documentation — Locations, Categories and Catalog (İsmail Al Hamdosh)

Module owner: İsmail Al Hamdosh · GitHub `esmailhamdosh8` · Requirements FR-04, FR-05, FR-06, NFR-02, NFR-03 · Complex query **Q-01**
Tables: `locations`, `equipment_categories` (plus the read-only catalog over `equipment`).
Code: `app/locations/`, `app/categories/`, `app/catalog/`, `app/templates/{locations,categories,catalog}/`,
`sql/schema/04_locations.sql`, `05_equipment_categories.sql`, `sql/seed/catalog.py`, tests `tests/test_locations_categories.py`,
`tests/test_catalog.py`, `tests/test_normalization_catalog.py`.

## 1. What this module does

| Part | Who uses it | What it gives the platform |
|---|---|---|
| **Locations** (FR-04) | organization admin manages; every logged-in user can view | The labs / studios of an organization with address, opening and closing time and an assigned lab manager. Bookings are only possible inside opening hours. |
| **Equipment categories** (FR-05) | org admin and lab manager manage; all logged-in users can view | The equipment types of an organization with their rules: maximum session length, whether a training certificate is required, and the maintenance interval in usage hours. |
| **Catalog** (FR-06) | guests (read-only, they choose an organization), approved members (search + calendar) | Browse items by category / location, find items that are free in a time window (Q-01), see a 14-day availability calendar and go on to book. |

## 2. Data model of the module

Mapping from the ER diagram (Milestone 2 §5): both entity sets become one table each with a surrogate `SERIAL` primary key.
The 1:N relationships *Organization owns Location*, *Organization defines EquipmentCategory*, *Location houses Equipment* and
*EquipmentCategory classifies Equipment* are foreign keys on the N side; *User manages Location* is an optional foreign key.

```
locations(location_id PK, organization_id FK→organizations CASCADE, manager_id,
          name, address, opening_time, closing_time)
  UNIQUE (organization_id, name)                       uq_locations_org_name
  CHECK  (closing_time > opening_time)                 chk_locations_hours
  FK     (manager_id, organization_id) → users(user_id, organization_id) ON DELETE SET NULL (manager_id)
                                                       fk_locations_manager_same_org
  TRIGGER trg_locations_manager_role                   manager must be an approved, active lab manager

equipment_categories(category_id PK, organization_id FK→organizations CASCADE, name, description,
                     max_session_hours, requires_training, maintenance_interval_hours)
  UNIQUE (organization_id, name)                       uq_categories_org_name
  CHECK  (max_session_hours > 0)                       chk_categories_session
  CHECK  (maintenance_interval_hours IS NULL OR > 0)   chk_categories_interval
```

Referenced by `equipment.location_id` and `equipment.category_id` (both `ON DELETE RESTRICT`), so a location or category that
still holds items can never be deleted. Normal form: **BCNF** for both tables — see `docs/normalization-ismail.md`.

## 3. CRUD through the web interface

Every SQL statement is hand-written and parameterized (`%s` / `%(name)s`) in `repository.py` / `queries.py`; the route only
parses and validates the form and calls the function. Every query is filtered by the logged-in user's organization.

| Operation | Route | Role | SQL (`app/.../repository.py`) | How a bad request is handled |
|---|---|---|---|---|
| List locations | `GET /locations/` | any logged-in user | `SELECT … FROM locations l LEFT JOIN users u … WHERE organization_id = %s` | — |
| Create location | `GET/POST /locations/new` | org_admin | `INSERT INTO locations … RETURNING location_id` | empty / too long name or address, closing ≤ opening, manager of another organization → form shown again with a message; duplicate name (`UniqueViolation`) → "A location with this name already exists." |
| Edit location | `GET/POST /locations/<id>/edit` | org_admin | `UPDATE locations SET … WHERE location_id = %s AND organization_id = %s` | id of another organization → 404 |
| Delete location | `POST /locations/<id>/delete` | org_admin | `DELETE FROM locations WHERE … AND organization_id = %s` | equipment still housed → `ForeignKeyViolation` → rolled back, "Cannot delete: equipment is still housed at this location." |
| List categories | `GET /categories/` | any logged-in user | `SELECT … FROM equipment_categories WHERE organization_id = %s` | — |
| Create / edit category | `GET/POST /categories/new`, `/<id>/edit` | org_admin, lab_manager | `INSERT … RETURNING category_id` / `UPDATE … WHERE … AND organization_id = %s` | session hours must be a positive whole number, interval positive or empty, name limits; duplicate name message |
| Delete category | `POST /categories/<id>/delete` | org_admin, lab_manager | `DELETE FROM equipment_categories WHERE …` | items use it → "Cannot delete: equipment still uses this category." (certificates of an unused category are removed by `ON DELETE CASCADE`) |
| Browse catalog | `GET /catalog/` (`?org=` for guests, `category_id`, `location_id`) | guest, member | `browse_items` — 3-table JOIN, retired items hidden | unknown organization → 404 |
| Item page + calendar | `GET /catalog/items/<id>` | guest (with `?org=`), member | `get_item`, `item_calendar` (`UNION ALL` of reservations and maintenance, next 14 days) | item of another organization → 404; guests do not see member names |

Delete and edit buttons are shown on every row; when the database refuses a change, the transaction is rolled back and the
reason is shown as a flash message (no error page).

## 4. Complex query Q-01 — availability search (FR-06, FR-10)

**Question answered:** *Which items of my organization can I book for the time window [start, end)?*
Screen: `GET /catalog/search` (`app/catalog/routes.py::search`, query `app/catalog/queries.py::availability_search`),
with a **Book** button that opens the booking form pre-filled with the item and the window.

```sql
SELECT e.equipment_id, e.name, e.model, e.serial_no,
       c.category_id, c.name AS category_name, c.max_session_hours, c.requires_training,
       l.location_id, l.name AS location_name, l.opening_time, l.closing_time
FROM equipment e
JOIN equipment_categories c ON c.category_id = e.category_id
JOIN locations l            ON l.location_id = e.location_id
WHERE l.organization_id = %(org)s
  AND e.status = 'available'
  AND (%(cat)s::int IS NULL OR e.category_id = %(cat)s)
  AND (%(loc)s::int IS NULL OR e.location_id = %(loc)s)
  AND EXTRACT(EPOCH FROM (%(end)s::timestamp - %(start)s::timestamp)) / 3600 <= c.max_session_hours
  AND %(start)s::timestamp::date = %(end)s::timestamp::date
  AND %(start)s::timestamp::time >= l.opening_time
  AND %(end)s::timestamp::time   <= l.closing_time
  AND NOT EXISTS (SELECT 1 FROM reservations r
                  WHERE r.equipment_id = e.equipment_id AND r.status IN ('booked','checked_in')
                    AND r.start_time < %(end)s AND r.end_time > %(start)s)
  AND NOT EXISTS (SELECT 1 FROM maintenance_records m
                  WHERE m.equipment_id = e.equipment_id AND m.status IN ('planned','in_progress')
                    AND m.planned_start < %(end)s AND m.planned_end > %(start)s)
ORDER BY c.name, l.name, e.name
```

**How to explain it, line by line**

1. *Three-table JOIN* gives every item with its category rules and its location's hours; the organization is reached through the
   location (`l.organization_id`), so one organization never sees another's items.
2. *`e.status = 'available'`* removes items that are out of service or retired.
3. *Optional filters* — `(%(cat)s::int IS NULL OR …)` turns a filter off when the parameter is NULL, so one statement serves all combinations.
4. *Business rules in the WHERE clause* — the length of the window must not exceed the category's `max_session_hours`, the window must be on one
   day and inside the location's opening hours. Every row returned can therefore really be booked (the booking trigger enforces the same rules).
5. *First `NOT EXISTS`* — no active (`booked` / `checked_in`) reservation overlaps the window. Overlap test for half-open intervals:
   `existing.start < new.end AND existing.end > new.start`. A booking that ends exactly when the window starts does **not** overlap
   (back-to-back slots are allowed, as in the exclusion constraint `excl_reservation_overlap`).
6. *Second `NOT EXISTS`* — no planned or running maintenance period overlaps the window.
7. `NOT EXISTS` is used instead of `LEFT JOIN … IS NULL` because it states the intent ("there is no such row"), cannot multiply rows, and stops at
   the first overlapping row; the index `idx_reservations_equipment_start (equipment_id, start_time)` supports the lookup.

Techniques: multi-table JOIN, two correlated `NOT EXISTS` subqueries, interval overlap, date/time casts, `EXTRACT(EPOCH …)`, NULL-able optional filters.
Tests: `tests/test_catalog.py` — free window, overlap vs. touching, cancelled booking frees the item, maintenance and status, session length,
opening hours, filters, invalid window, other organizations.

## 5. Security and organization isolation (NFR-01 … NFR-03)

* **Parameterized SQL only** — no value is ever formatted into a SQL string (psycopg2 placeholders); checked by reading every statement of the module.
* **CSRF (NFR-02)** — Flask-WTF protects every POST; each form of this module contains `csrf_token()`. A POST without a token is refused with 400.
* **Roles** — `@login_required` / `@role_required(...)` from `app/auth_utils.py`; a wrong role gets 403, a logged-out visitor is sent to the login page.
* **Organization isolation (BR-0)** — all queries carry `organization_id = <logged-in user's organization>`; ids of another organization return 404
  (verified for locations, categories and items). The composite foreign key also makes it impossible for a location to be managed by a user of
  another organization, even with raw SQL.
* **Time (NFR-03)** — the connection session time zone is `Europe/Istanbul`; times are shown with the `dt` template filter.
* **Guests** only see the read-only catalog of an organization they choose; they cannot search by time window and do not see member names in the calendar.

## 6. Design decisions and challenges

| Topic | Decision / problem | Result |
|---|---|---|
| Rules in the database, not only in Flask (TA meeting) | The manager of a location used to be any user id. | Composite FK `(manager_id, organization_id)` + trigger `trg_locations_manager_role`; the Flask check only gives a friendlier message. |
| Deleting used locations / categories | Deleting would orphan items and history. | `ON DELETE RESTRICT` from `equipment`; the route catches `ForeignKeyViolation`, rolls back and explains. |
| Q-01 and booking must agree | A search result the booking later refuses is confusing. | Q-01 applies the same checks as the booking trigger (status, overlap, maintenance, session length, opening hours). A search window must lie within one day. |
| Guest access without leaking data | Guests need the catalog but not member information. | `?org=` selects the organization; names in the calendar are only returned for logged-in users (`CASE WHEN %(names)s THEN u.full_name END`). |
| Shared login | The first version of the module used its own temporary login helper. | Replaced by the shared Flask-Login setup (`app/auth_utils.py`); the compatibility file `app/auth_stub.py` was removed in M4. |
| Normalization | Show that no information is stored twice. | `docs/normalization-ismail.md` + executable tests. |

## 7. How to run and check this module

```bash
python sql/init_db.py --reset --seed          # 8 locations, 15 categories, 60 items, 3 organizations
flask --app run.py run --debug                # http://127.0.0.1:5000   (all demo passwords: demo1234)
python -m pytest -q tests/test_locations_categories.py tests/test_catalog.py tests/test_normalization_catalog.py
python -m pytest -q                           # whole suite
```

Demo accounts: admin `admin@protolab.demo`, lab manager `manager1@protolab.demo`, member `member1@protolab.demo`
(ITU Prototyping Lab); the other two organizations use `@makers.demo` and `@studio.demo`.
