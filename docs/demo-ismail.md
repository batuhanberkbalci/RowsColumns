# Live demo script and viva questions — İsmail Al Hamdosh

Duration about 6 minutes. Prepare: `python sql/init_db.py --reset --seed`, `flask --app run.py run`, three browser windows
(guest / `member1@protolab.demo` / `admin@protolab.demo`, password `demo1234`). Check the result of every step once before the presentation.

## Script

| # | Show | Say | Expected result |
|---|---|---|---|
| 1 | Guest: open `/catalog/`, choose **ITU Prototyping Lab**, filter by category *Laser Cutter*, open one item | "A visitor can browse the catalog of any organization read-only (FR-06). Member names are hidden in the calendar." | list of items with status; item page with 14-day calendar, no names |
| 2 | Member: `/catalog/search`, pick a weekday 3 days ahead, **10:00–11:00**, search | "This is Q-01: two `NOT EXISTS` subqueries — no overlapping booking, no overlapping maintenance." | about 15 free items (Laser Cutters included) |
| 3 | Same day **10:00–13:00** (3 hours) | "The window is longer than the Laser Cutter's 2-hour maximum, so those items disappear; 3D printers (6 h) stay." | 0 laser cutters |
| 4 | **07:00–08:00** | "Outside opening hours — nothing can be booked." | "No free item for that window." |
| 5 | End earlier than start | "Validation message, no crash." | "The end time must be after the start time." |
| 6 | Click **Book** on a result | "The booking form is pre-filled; the booking itself is Malek's transaction." | `/reservations/new` pre-filled |
| 7 | Admin: `/locations/`, **Delete** *Electronics Lab* | "Equipment is housed here, the foreign key is RESTRICT; the transaction is rolled back and the reason shown." | "Cannot delete: equipment is still housed at this location." |
| 8 | Admin: *New location* with the name *Electronics Lab* | "Unique (organization, name)." | "A location with this name already exists." |
| 9 | Admin: *New location*, closing before opening | "Checked in Flask and by `chk_locations_hours`." | "Closing time must be after opening time." |
| 10 | Admin: `/categories/`, delete *Laser Cutter* | "Items use it." | "Cannot delete: equipment still uses this category." |
| 11 | Admin: create category *Demo*, then delete it | "Create and delete work when nothing depends on it." | created, then removed |
| 12 | Admin: open `/locations/4/edit` (a location of another organization) | "Organization isolation: not found for me." | 404 |
| 13 | Terminal: `psql equipment_db -c "UPDATE locations SET manager_id = 38 WHERE location_id = 1;"` | "Even raw SQL cannot assign a manager of another organization — composite foreign key." | `violates foreign key constraint "fk_locations_manager_same_org"` |
| 14 | Terminal: `python -m pytest -q tests/test_catalog.py tests/test_locations_categories.py tests/test_normalization_catalog.py` | "My tests run against the real PostgreSQL." | all green |

## Likely questions and answers

**Why raw SQL and not an ORM?** The course forbids ORMs; raw parameterized SQL (psycopg2) also lets me show JOINs, `NOT EXISTS` and interval logic explicitly.

**Why `NOT EXISTS` and not `LEFT JOIN … IS NULL` or `NOT IN`?** `NOT EXISTS` expresses "no overlapping row", stops at the first match, never multiplies rows and is NULL-safe (`NOT IN` breaks when the subquery returns NULL).

**How do you test overlap?** `existing.start < new.end AND existing.end > new.start` for half-open intervals. A booking ending at 11:00 and one starting at 11:00 do not overlap.

**Can Q-01 return an item that the booking then refuses?** Rarely: only if someone books it between the search and the booking. The booking transaction locks the item row (`SELECT … FOR UPDATE`) and the exclusion constraint `excl_reservation_overlap` makes a double booking impossible.

**Why must the window be on one day?** Opening hours are one time range per location, so a booking across midnight cannot lie inside them; the booking trigger rejects it as well.

**Where does the organization separation come from?** Every query filters by the user's organization; foreign keys such as `(manager_id, organization_id) → users(user_id, organization_id)` and the BEFORE triggers also reject cross-organization references written with raw SQL.

**What happens when you delete a location that has equipment?** The database refuses (`equipment.location_id … ON DELETE RESTRICT`); the route catches `ForeignKeyViolation`, rolls back and shows a message. Items with history are retired, never deleted.

**What does `ON DELETE SET NULL` on the manager do?** If a lab manager account is removed, the location stays and has no manager.

**Is the schema normalized?** Yes, BCNF: the only determinants are the primary key and `UNIQUE (organization_id, name)`. Nothing derived is stored (item counts, hours since maintenance are computed). See `docs/normalization-ismail.md`.

**How do you prevent CSRF and SQL injection?** Flask-WTF tokens on every POST form; psycopg2 placeholders — values are never concatenated into SQL.

**What is the time zone handling?** The connection sets `timezone=Europe/Istanbul`; TIMESTAMP columns are local time; templates use the `dt` filter.

**What did you change in Milestone 4?** Normalization proof and tests, removed the temporary `auth_stub.py` (now the shared auth helpers), cleaned the seed notes, wrote this documentation.

**Which part is yours and which is a teammate's?** Mine: locations, categories, catalog, Q-01, the base template and CSRF review. Booking transaction and usage sessions: Malek. Equipment and maintenance: Abdullah. Login, users, tiers: Beytullah. Certificates, penalties, tests and docs: Batuhan.
