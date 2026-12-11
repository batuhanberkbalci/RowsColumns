# Schema (PostgreSQL 16) — as implemented

Source of truth: `sql/schema/NN_<table>.sql` (one file per table, numeric = FK dependency
order). This file summarizes them and must be kept in sync. Approved design: Milestone 2,
sections 5–6. 11 tables from the M2 design + `certification_history` (added in M3 after the TA meeting),
all **implemented**. Cross-table rules are enforced by triggers in `sql/schema/13_integrity_rules.sql`
(answers to the TA questions: `docs/ta-feedback.md`).

Create: `python sql/init_db.py --reset --seed` (or `psql "$DATABASE_URL" -f sql/schema.sql`).

**Organization scoping:** `organization_id` is stored only on the root tables (`users`,
`membership_tiers`, `locations`, `equipment_categories`); everything else reaches its
organization through FKs (e.g. `equipment → locations.organization_id`,
`penalties → users.organization_id`). Same-organization consistency is checked in SQL inside the
write transaction.

## Relationships

| A | Relationship | B | Cardinality | Implemented by |
|---|---|---|---|---|
| organizations | has member / defines / owns / defines | users, membership_tiers, locations, equipment_categories | 1:N | `organization_id NOT NULL` FK on the N side |
| membership_tiers | assigned to | users | 1:N (optional) | `users.tier_id` nullable FK |
| users (lab manager) | manages | locations | 1:N (optional) | `locations.manager_id` SET NULL |
| locations / equipment_categories | house / classify | equipment | 1:N | `equipment.location_id`, `category_id` NOT NULL, RESTRICT |
| users / equipment | make / booked in | reservations | 1:N | `reservations.user_id`, `equipment_id` NOT NULL, RESTRICT |
| reservations | results in | usage_sessions | **1:1** | `usage_sessions.reservation_id NOT NULL UNIQUE`, CASCADE |
| users (staff) | checks in / performs | usage_sessions / maintenance_records | 1:N (optional) | `checked_in_by`, `technician_id` SET NULL |
| equipment | undergoes | maintenance_records | 1:N | `maintenance_records.equipment_id` NOT NULL, RESTRICT |
| users | certified for | equipment_categories | **M:N** | junction `user_certifications`, PK `(user_id, category_id)` |
| users / users (staff) | receives / issues | penalties | 1:N / 1:N | `penalties.user_id` RESTRICT, `issued_by` SET NULL |
| reservations | causes | penalties | 1:N (optional) | `penalties.reservation_id` SET NULL |

## Tables

### 1. organizations — Beytullah · `sql/schema/01_organizations.sql`
| Column | Type | Constraints |
|---|---|---|
| organization_id | SERIAL | PK |
| name | VARCHAR(120) | NOT NULL, UNIQUE |
| type | VARCHAR(20) | NOT NULL, CHECK IN ('university','maker_space','studio','other') |
| contact_email | VARCHAR(120) | |
| created_at | TIMESTAMP | NOT NULL DEFAULT NOW() |

### 2. membership_tiers — Beytullah · `02_membership_tiers.sql`
| Column | Type | Constraints |
|---|---|---|
| tier_id | SERIAL | PK |
| organization_id | INT | NOT NULL, FK → organizations ON DELETE CASCADE |
| name | VARCHAR(50) | NOT NULL, `uq_tier_name_per_org` UNIQUE (organization_id, name) |
| max_active_reservations / max_hours_per_week / max_advance_days | INT | NOT NULL, CHECK (> 0) |
| description | TEXT | |
| is_default | BOOLEAN | NOT NULL DEFAULT FALSE; partial unique index `uq_one_default_tier_per_org` ON (organization_id) WHERE is_default |

### 3. users — Beytullah · `03_users.sql`
| Column | Type | Constraints |
|---|---|---|
| user_id | SERIAL | PK |
| organization_id | INT | NOT NULL, FK → organizations ON DELETE RESTRICT |
| tier_id | INT | FK → membership_tiers ON DELETE RESTRICT (NULL while pending) |
| full_name | VARCHAR(100) | NOT NULL |
| email | VARCHAR(120) | NOT NULL, UNIQUE |
| password_hash | VARCHAR(255) | NOT NULL |
| role | VARCHAR(20) | NOT NULL DEFAULT 'member', CHECK IN ('org_admin','lab_manager','member') |
| student_no | VARCHAR(20) | `uq_student_no_per_org` UNIQUE (organization_id, student_no) |
| status | VARCHAR(20) | NOT NULL DEFAULT 'pending', CHECK IN ('pending','approved','rejected') |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |
| created_at | TIMESTAMP | NOT NULL DEFAULT NOW() |
| approved_at | TIMESTAMP | |
Index `idx_users_organization (organization_id)`; unique index `uq_users_email_lower (lower(email))`
(e-mail unique regardless of letter case). Composite FK `fk_users_tier_same_org (tier_id, organization_id) →
membership_tiers (tier_id, organization_id)` (target `uq_tier_id_org`): the tier is of the user's organization.
`uq_user_id_org (user_id, organization_id)` is the target of `fk_locations_manager_same_org`.

### 4. locations — İsmail · `04_locations.sql`
| Column | Type | Constraints |
|---|---|---|
| location_id | SERIAL | PK |
| organization_id | INT | NOT NULL, FK → organizations ON DELETE CASCADE |
| manager_id | INT | FK → users ON DELETE SET NULL |
| name | VARCHAR(100) | NOT NULL, `uq_locations_org_name` UNIQUE (organization_id, name) |
| address | VARCHAR(255) | NOT NULL |
| opening_time / closing_time | TIME | NOT NULL, `chk_locations_hours` CHECK (closing_time > opening_time) |
Index `idx_locations_org (organization_id)`. App check: manager is a lab_manager of the same organization.

### 5. equipment_categories — İsmail · `05_equipment_categories.sql`
| Column | Type | Constraints |
|---|---|---|
| category_id | SERIAL | PK |
| organization_id | INT | NOT NULL, FK → organizations ON DELETE CASCADE |
| name | VARCHAR(80) | NOT NULL, `uq_categories_org_name` UNIQUE (organization_id, name) |
| description | TEXT | |
| max_session_hours | INT | NOT NULL, CHECK (> 0) |
| requires_training | BOOLEAN | NOT NULL DEFAULT FALSE |
| maintenance_interval_hours | INT | `chk_categories_interval` CHECK (NULL or > 0), NULL = none |
Index `idx_categories_org (organization_id)`.

### 6. equipment — Abdullah · `06_equipment.sql`
| Column | Type | Constraints |
|---|---|---|
| equipment_id | SERIAL | PK |
| category_id | INT | NOT NULL, FK → equipment_categories ON DELETE RESTRICT |
| location_id | INT | NOT NULL, FK → locations ON DELETE RESTRICT |
| name | VARCHAR(100) | NOT NULL |
| model | VARCHAR(100) | |
| serial_no | VARCHAR(50) | NOT NULL, UNIQUE |
| status | VARCHAR(20) | NOT NULL DEFAULT 'available', CHECK IN ('available','out_of_service','retired') |
| purchase_date | DATE | |
Indexes `idx_equipment_category`, `idx_equipment_location`. App check: category and location in the same organization.

### 7. maintenance_records — Abdullah · `07_maintenance_records.sql`
| Column | Type | Constraints |
|---|---|---|
| maintenance_id | SERIAL | PK |
| equipment_id | INT | NOT NULL, FK → equipment ON DELETE RESTRICT |
| technician_id | INT | FK → users ON DELETE SET NULL |
| type | VARCHAR(20) | NOT NULL, CHECK IN ('preventive','repair','calibration') |
| planned_start / planned_end | TIMESTAMP | NOT NULL, `chk_maintenance_period` CHECK (planned_end > planned_start) |
| actual_end | TIMESTAMP | |
| cost | NUMERIC(10,2) | CHECK (cost >= 0) |
| status | VARCHAR(20) | NOT NULL DEFAULT 'planned', CHECK IN ('planned','in_progress','completed','cancelled') |
| notes | TEXT | |
Table CHECKs: `chk_maintenance_actual_end` ((status = 'completed') = (actual_end IS NOT NULL)),
`chk_maintenance_actual_after_start` (actual_end ≥ planned_start).
Index `idx_maintenance_equipment_start (equipment_id, planned_start)`.

### 8. reservations — Malek · `08_reservations.sql`
| Column | Type | Constraints |
|---|---|---|
| reservation_id | SERIAL | PK |
| user_id | INT | NOT NULL, FK → users ON DELETE RESTRICT |
| equipment_id | INT | NOT NULL, FK → equipment ON DELETE RESTRICT |
| start_time / end_time | TIMESTAMP | NOT NULL, `chk_reservation_period` CHECK (end_time > start_time) |
| status | VARCHAR(20) | NOT NULL DEFAULT 'booked', CHECK IN ('booked','checked_in','completed','cancelled','no_show') |
| purpose | VARCHAR(255) | |
| created_at | TIMESTAMP | NOT NULL DEFAULT NOW() |
Exclusion constraint `excl_reservation_overlap`: `EXCLUDE USING gist (equipment_id WITH =,
tsrange(start_time, end_time, '[)') WITH &&) WHERE (status IN ('booked','checked_in'))` — BR-3 enforced
by the database (needs the `btree_gist` extension, created in the same file). Back-to-back slots are allowed.
Indexes `idx_reservations_equipment_start (equipment_id, start_time)`, `idx_reservations_user (user_id)`.

### 9. usage_sessions — Malek · `09_usage_sessions.sql`
| Column | Type | Constraints |
|---|---|---|
| session_id | SERIAL | PK |
| reservation_id | INT | NOT NULL, **UNIQUE**, FK → reservations ON DELETE CASCADE |
| checked_in_by | INT | FK → users ON DELETE SET NULL |
| checked_in_at | TIMESTAMP | NOT NULL |
| checked_out_at | TIMESTAMP | `chk_session_period` CHECK (checked_out_at > checked_in_at) |
| return_condition | VARCHAR(20) | CHECK IN ('good','minor_issue','damaged'); `chk_session_return` ((checked_out_at IS NULL) = (return_condition IS NULL)) |
| notes | TEXT | |

Constraint triggers `trg_reservation_session_consistency` (on reservations) and
`trg_session_reservation_consistency` (on usage_sessions), `DEFERRABLE INITIALLY DEFERRED`, function
`check_reservation_session_consistency()`: at COMMIT, `checked_in` ⇔ open session, `completed` ⇔ closed
session, `booked`/`cancelled`/`no_show` ⇒ no session (SQLSTATE 23514 check_violation).

### 10. user_certifications — Batuhan · `10_user_certifications.sql`
Junction table of the M:N relationship CERTIFIED_FOR.
| Column | Type | Constraints |
|---|---|---|
| user_id | INT | NOT NULL, FK → users ON DELETE CASCADE |
| category_id | INT | NOT NULL, FK → equipment_categories ON DELETE CASCADE |
| granted_at | DATE | NOT NULL DEFAULT CURRENT_DATE |
| expires_at | DATE | `chk_certification_expiry` CHECK (expires_at > granted_at); NULL = no expiry |
| status | VARCHAR(20) | NOT NULL DEFAULT 'active', CHECK IN ('active','revoked') |
| | | `pk_user_certifications` PRIMARY KEY (user_id, category_id) |
Index `idx_certifications_category (category_id)`. App checks: same organization, category requires training,
user is an approved active member. Validity (`valid` / `expired` / `revoked`) is derived in SQL, not stored.

### 11. penalties — Batuhan · `11_penalties.sql`
| Column | Type | Constraints |
|---|---|---|
| penalty_id | SERIAL | PK |
| user_id | INT | NOT NULL, FK → users ON DELETE RESTRICT |
| reservation_id | INT | FK → reservations ON DELETE SET NULL |
| issued_by | INT | FK → users ON DELETE SET NULL |
| reason | VARCHAR(20) | NOT NULL, CHECK IN ('no_show','late_return','damage','misuse') |
| points | INT | NOT NULL, CHECK (points BETWEEN 1 AND 10) |
| issued_at | TIMESTAMP | NOT NULL DEFAULT NOW() |
| notes | TEXT | |
Index `idx_penalties_user (user_id)`. App checks (BR-10): target is a member of the issuer's
organization; the optional reservation was made by that member.

## Changes from Milestone 2

Record every change here (M3 report section 2.4 is copied from this table).

| Table / component | M2 design | Implemented | Reason |
|---|---|---|---|
| all tables | unnamed table-level constraints | named constraints (`uq_…`, `chk_…`, `pk_user_certifications`) | readable error messages and report evidence |
| locations, equipment_categories | — | indexes `idx_locations_org`, `idx_categories_org` (İsmail) | NFR-04: every list is filtered by organization |
| users | — | index `idx_users_organization` | NFR-04: every query filters by organization |
| equipment | — | indexes on `category_id`, `location_id` | NFR-04: catalog filters |
| user_certifications | — | index `idx_certifications_category` | FR-15: certified members of a category (PK index starts with user_id) |
| penalties | — | index `idx_penalties_user` | FR-15 / Q-06: penalty history and totals per member |
| user_certifications | validity rule "expires_at later than the reservation end" | `expires_at >= reservation end date` (certificate valid through its expiry day) | `expires_at` is a DATE; makes the rule unambiguous |
| user_certifications (CRUD) | grant / renew / revoke | + delete by org_admin | remove certificates entered by mistake (full CRUD for M4) |
| reservations | overlap rule BR-3 checked with a SELECT in the booking transaction | + `SELECT … FOR UPDATE` on the equipment row (and on the user row for tier limits) + exclusion constraint `excl_reservation_overlap` (`btree_gist`) | **M2 feedback (−0.5)**: two concurrent requests could both pass the SELECT check (NFR-05) |
| reservations ↔ usage_sessions | `checked_in` / `completed` statuses duplicate the session row | deferred constraint triggers `trg_reservation_session_consistency` / `trg_session_reservation_consistency` keep both in agreement; check-in / check-out change both in one transaction | **M2 feedback (−0.5)**: the two tables could become inconsistent. Status kept because `booked` / `cancelled` / `no_show` have no session and Q-05 counts by status |
| maintenance_records | no rule between status and actual_end | `chk_maintenance_actual_end`, `chk_maintenance_actual_after_start` | **M2 feedback (−0.25)** |
| usage_sessions | — | `chk_session_return`: return condition recorded exactly at check-out | a checked-out session always says how the item came back |
| users | `email` UNIQUE | + unique index on `lower(email)` | `Ali@x.com` and `ali@x.com` must be one account (BR-1) |
| users, locations | same-organization checks in the app | composite FKs `fk_users_tier_same_org`, `fk_locations_manager_same_org` | TA: rules must be in the database |
| all tables | cross-table rules only in the Flask code | triggers in `13_integrity_rules.sql` (see above) | TA: rules must be in the database |
| **certification_history** (new table) | renew / revoke overwrote the certificate row | append-only log written by `trg_certification_history`; shown on the history page, member pages and Q-06 | TA: the old record must not be lost on renew / revoke |
| reservations | — | admin can delete booked / cancelled reservations; `trg_reservation_keep_history` refuses used ones | TA: every CRUD action has a button and refused deletes show the error |
| seed | dev-size data | M2 §7 targets: 3 orgs, 10 tiers, 108 users, 8 locations, 15 categories, 60 items, 117 maintenance records, ~1,050 reservations, ~700 sessions | — |

### Decided
| Proposal | Decision |
|---|---|
| Per-weekday opening hours (İsmail, 22.11) | Not adopted: İsmail rebuilt locations on the M2 design (single `opening_time` / `closing_time`) on 02.12 |

### 12. certification_history — Batuhan · `12_certification_history.sql` (added in M3)
| Column | Type | Constraints |
|---|---|---|
| history_id | SERIAL | PK |
| user_id | INT | NOT NULL, FK → users ON DELETE CASCADE |
| category_id | INT | NOT NULL, FK → equipment_categories ON DELETE CASCADE |
| action | VARCHAR(20) | NOT NULL, CHECK IN ('granted','renewed','updated','revoked','deleted') |
| granted_at / expires_at | DATE | state of the certificate after the change |
| status | VARCHAR(20) | CHECK IN ('active','revoked') |
| changed_by | INT | FK → users ON DELETE SET NULL (from the transaction setting `app.user_id`) |
| changed_at | TIMESTAMP | NOT NULL DEFAULT NOW() |
Written only by the trigger `trg_certification_history` (AFTER INSERT/UPDATE/DELETE on user_certifications).
Index `idx_cert_history_pair (user_id, category_id, changed_at)`.

### Cross-table rules — `13_integrity_rules.sql` (BEFORE triggers, SQLSTATE 23514, constraint name = trigger name)
| Trigger | Table | Rule |
|---|---|---|
| `trg_locations_manager_role` | locations | manager is an approved, active lab manager (same org via `fk_locations_manager_same_org`) |
| `trg_equipment_same_org` | equipment | category and location of the same organization |
| `trg_maintenance_technician` | maintenance_records | technician is staff of the item's organization |
| `trg_reservation_rules` | reservations | same organization; for a new / rescheduled / re-activated booking: member approved & active, item available, ≤ max session, inside opening hours, no maintenance; future bookings: tier limits and valid certificate; locks item and member rows |
| `trg_reservation_keep_history` | reservations | checked_in / completed / no_show reservations cannot be deleted |
| `trg_session_staff` | usage_sessions | check-in by staff of the item's organization |
| `trg_certification_rules` | user_certifications | member and category of the same organization; category requires training |
| `trg_penalty_rules` | penalties | issuer is staff of the member's organization; linked reservation is the member's |

## Normalization note (Milestone 4)

Every non-key column depends only on its table's key; derived values (usage hours, penalty totals,
certificate validity, an item's organization) are computed in queries, not stored → target BCNF.
Re-check after any schema change.
