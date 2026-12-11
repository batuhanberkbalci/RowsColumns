# Requirements

Sources: Milestone 1 proposal (scope, roles, FR/NFR, owners) and Milestone 2 report (data
requirements, CRUD plan, complex queries Q-01…Q-06). Team **Rows & Columns**, topic
**Shared Workspace Equipment Booking Platform**.

## Scope

A Flask + PostgreSQL (raw SQL, no ORM) web app used by **multiple independent organizations**
(universities, maker spaces, studios). Each organization has its own members, administrators,
locations, equipment and booking rules; all organization data is kept separate. Organizations and
their first admins are created by the seed script — there is no platform-wide admin UI. Users pick
an organization when registering and can reserve only after approval.

In scope: per-organization accounts (Org Admin, Lab Manager, Member; guests register and log in);
equipment listed by location and category; reservations with availability checks, no overlaps,
no maintenance conflicts and tier limits; check-in/out with usage records; maintenance
scheduling and history; training certifications; penalties.

Out of scope: payments, notifications, mobile apps, physical-device integration, advanced policies,
platform-wide admin UI.

**Decided in M2 (catalog visibility):** guests see a read-only catalog of a chosen organization;
the free-time-window search and booking are only for approved members.

## Roles

| Role | `users.role` | Can do |
|---|---|---|
| Organization Admin | `org_admin` | Approves registrations; manages users, tiers, locations, categories, equipment of own organization; edits/removes penalties |
| Lab Manager | `lab_manager` | Equipment, maintenance, check-in/out, grants/renews/revokes certifications, records penalties |
| Member | `member` | After approval: browses, reserves, manages own reservations, views own usage, certifications, penalties |
| Guest | — (not stored) | Selects an organization to register; logs in; read-only catalog |

## Functional requirements

| ID | Requirement | Roles | Owner |
|---|---|---|---|
| FR-01 | A visitor selects an organization and registers; the account stays pending until an admin approves it and it receives the organization's default tier. Approved users log in and out. | Guest, Member | Beytullah |
| FR-02 | A member views/updates profile and password. An admin approves/rejects registrations, changes a user's role or tier, deactivates or deletes an account. | Member, Admin | Beytullah |
| FR-03 | An admin creates, edits, deletes membership tiers (max active reservations, max hours/week, max days in advance). | Admin | Beytullah |
| FR-04 | An admin creates, edits, deletes locations with address, opening hours and an assigned lab manager. | Admin | İsmail |
| FR-05 | An admin or lab manager manages equipment categories (max session length, training flag, maintenance interval). | Admin, Lab Manager | İsmail |
| FR-06 | Users browse/search the catalog by category, location and free time window; each item shows its availability calendar. | Guest, Member | İsmail |
| FR-07 | A lab manager adds, edits, retires, deletes equipment items. | Lab Manager, Admin | Abdullah |
| FR-08 | A lab manager schedules a maintenance period; the item is unbookable then and conflicting reservations are listed. | Lab Manager | Abdullah |
| FR-09 | A lab manager completes or cancels a maintenance record (actual end, cost, notes) and views an item's maintenance history. | Lab Manager, Admin | Abdullah |
| FR-10 | A member reserves an item for a time slot; overlaps, maintenance periods, tier-limit violations and missing certifications are rejected. | Member | Malek |
| FR-11 | A member views, reschedules and cancels own upcoming reservations; a lab manager views and cancels reservations at their location. | Member, Lab Manager | Malek |
| FR-12 | A lab manager checks members in and out (actual times, returned condition); usage histories per user and per item. | Lab Manager, Member | Malek |
| FR-13 | A lab manager grants, renews and revokes a member's certification for a training-required category, with an expiry date. | Lab Manager, Member | Batuhan |
| FR-14 | A lab manager records penalties (no-show, late return, damage, misuse) with points; admins edit or remove them. | Lab Manager, Admin, Member | Batuhan |
| FR-15 | A member views own certifications (with expiry) and penalty history; a lab manager lists the certified members of a category. | Member, Lab Manager | Batuhan |

## Non-functional requirements

| ID | Category | Requirement | Owner |
|---|---|---|---|
| NFR-01 | Security | Passwords stored only as salted hashes (Werkzeug). All pages except login, register and public catalog require login; role-protected routes return 403. | Beytullah |
| NFR-02 | Security | Every SQL statement is parameterized; every form carries a CSRF token. | İsmail |
| NFR-03 | Usability | Clear form error messages; all dates/times shown in Istanbul local time. | İsmail |
| NFR-04 | Performance | Indexes on frequently searched FKs and time columns. | Abdullah |
| NFR-05 | Reliability | No double bookings: overlap check and insert in one transaction, rolled back on any violation. | Malek |
| NFR-06 | Maintainability | Blueprints per module, SQL in data-access modules; schema, seed, requirements.txt and README allow setup from scratch. | Batuhan |

## Business rules

- **BR-0 Organization isolation** — organization data is reached only by the user's own organization; references never cross organizations.
- **BR-1** E-mail unique platform-wide; student number unique per organization; tier/location/category names unique per organization; serial number unique.
- **BR-2** Reservation `end_time > start_time`; duration ≤ category `max_session_hours`.
- **BR-3** Active reservations (`booked`, `checked_in`) of one item never overlap: `a.start_time < b.end_time AND a.end_time > b.start_time`.
- **BR-4** No reservation during `planned`/`in_progress` maintenance or while the item is `out_of_service`/`retired`.
- **BR-5** Tier limits: active reservations, hours per week, days in advance.
- **BR-6** Training-required categories need a valid certificate: `status = 'active' AND (expires_at IS NULL OR expires_at >= reservation end date)`. Implemented once in `app.members.queries.has_valid_certification` / `check_certification_for_booking`.
- **BR-7** Only `approved` and `is_active` users can log in to member features or reserve.
- **BR-8** At most one usage session per reservation; `checked_out_at > checked_in_at`.
- **BR-9** Users/equipment with history are deactivated/retired, not deleted (FK RESTRICT); locations/categories with equipment cannot be deleted.
- **BR-10** Penalties: points 1–10; the penalized user is a member; the optional reservation was made by that member; issuer is staff of the same organization.

## CRUD plan (from M2 section 8)

| Operation | CRUD | Role | Tables | FR | Owner |
|---|---|---|---|---|---|
| Register for an organization | C | Guest | users | FR-01 | Beytullah ✅ |
| Approve / reject registration | U | Admin | users, membership_tiers | FR-01/02 | Beytullah ✅ |
| Edit profile / password | U | Member | users | FR-02 | Beytullah ✅ |
| Change a user's role or tier (M2 feedback) | U | Admin | users, membership_tiers | FR-02 | Beytullah ✅ |
| Deactivate / delete user | U/D | Admin | users | FR-02 | Beytullah ✅ |
| Manage tiers | CRUD | Admin | membership_tiers | FR-03 | Beytullah ✅ |
| Manage locations | CRUD | Admin | locations | FR-04 | İsmail ✅ |
| Manage categories | CRUD | Admin, Lab Mgr | equipment_categories | FR-05 | İsmail ✅ |
| Browse / search catalog | R | Guest, Member | equipment, categories, locations, reservations, maintenance | FR-06 | İsmail ✅ |
| Add / edit / retire / delete equipment | CUD | Lab Mgr, Admin | equipment | FR-07 | Abdullah ✅ |
| Schedule / complete / cancel maintenance | CU | Lab Mgr | maintenance_records | FR-08/09 | Abdullah ✅ |
| View an item's maintenance history (M2 feedback) | R | Lab Mgr, Admin | maintenance_records | FR-09 | Abdullah ✅ |
| Make reservation | C | Member | reservations (+ reads) | FR-10 | Malek ✅ |
| View / reschedule / cancel reservations | RU | Member, Lab Mgr | reservations | FR-11 | Malek ✅ |
| Check in / out, mark no-show | CU | Lab Mgr | usage_sessions, reservations | FR-12 | Malek ✅ |
| Usage history per user and per item (M2 feedback) | R | Lab Mgr, Member | usage_sessions, reservations | FR-12 | Malek ✅ |
| Grant / renew / revoke (admin: delete) certification | CRUD | Lab Mgr, Admin | user_certifications | FR-13 | Batuhan ✅ |
| Record / edit / remove penalty | CRUD | Lab Mgr, Admin | penalties | FR-14 | Batuhan ✅ |
| View own certifications and penalties | R | Member, Lab Mgr | user_certifications, penalties | FR-15 | Batuhan ✅ |
| Certificate history (every grant / renewal / revocation / deletion) | R | Lab Mgr, Admin, Member (own) | certification_history | FR-13, FR-15 | Batuhan ✅ |
| Delete a reservation made by mistake (booked / cancelled only) | D | Admin | reservations | FR-11 | Malek ✅ |

## Complex queries (M2 section 9) — shown in the UI in Milestone 4

Each query has one owner (M2 feedback: state the owner of each query in M3).

| ID | Purpose | Techniques | FR | Owner | Function | Status |
|---|---|---|---|---|---|---|
| Q-01 | Availability search: free items of a category/location in a time window | JOINs + two `NOT EXISTS` (overlapping reservations, maintenance) | FR-06, FR-10 | İsmail | `catalog.queries.availability_search` | ✅ `/catalog/search` |
| Q-02 | Maintenance conflicts: reservations overlapping a new maintenance period | JOIN + interval-overlap condition | FR-08 | Abdullah | `equipment.queries.conflicting_reservations` | ✅ `/equipment/maintenance/<id>/conflicts` |
| Q-03 | Quota check: members above 80% of weekly hours | JOIN, SUM of `EXTRACT(EPOCH …)`, GROUP BY, HAVING | FR-03, FR-10 | Beytullah | `auth.queries.quota_report` | ✅ `/auth/quota` |
| Q-04 | Maintenance due: usage hours since last maintenance > interval | correlated subquery `MAX(actual_end)`, SUM | FR-05, FR-09 | Abdullah | `equipment.queries.maintenance_due` | ✅ `/equipment/due` |
| Q-05 | Utilization report: hours and no-show rate per item, ranked within category | LEFT JOIN, COUNT/SUM + CASE, `RANK() OVER (PARTITION BY …)` | FR-12 | Malek | `reservations.queries.utilization_report` | ✅ `/reservations/utilization` |
| Q-06 | Certification risk: upcoming training bookings with missing/revoked/expiring certificate + penalty points | multi-table JOIN, LEFT JOIN, nested aggregate subquery | FR-13, FR-15 | Batuhan | `members.queries.certification_risk` | ✅ `/members/certifications/risk` |
