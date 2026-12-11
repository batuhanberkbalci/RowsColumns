# TA meeting feedback — questions, answers and where they are implemented

Notes from the mandatory TA meeting (30.11–04.12) and the Milestone 2 feedback, with the answer we
give and the evidence (file / test) for each. Every test named here runs with `python -m pytest -v`.

---

### 1. "Aynı ekipmana iki kişi aynı saat diliminde rezervasyon yaparsa ne olur? Nasıl bir kontrol uygulanmalı?"
*(Two people book the same item for the same time slot — what happens, which control is needed?)*

Exactly one booking succeeds; the other gets "already booked". Three layers:

1. **Row lock** — the booking transaction runs `SELECT … FROM equipment WHERE equipment_id = %s FOR UPDATE`
   (and locks the member's `users` row for the tier limits), so two bookings of one item are processed
   one after the other; the second one sees the first one's row in its overlap check
   (`app/reservations/queries.py::_check_booking`).
2. **Overlap check + insert in ONE transaction** (NFR-05); any failure rolls everything back.
3. **Exclusion constraint in the database** —
   `EXCLUDE USING gist (equipment_id WITH =, tsrange(start_time, end_time, '[)') WITH &&) WHERE (status IN ('booked','checked_in'))`
   (`sql/schema/08_reservations.sql`). Even two raw `INSERT`s from two `psql` sessions cannot both commit.

Evidence: `tests/test_reservations_queries.py::test_concurrent_bookings_of_one_slot_only_one_succeeds` (two real
threads/connections), `::test_row_lock_makes_a_second_booking_wait`,
`tests/test_schema_reservations.py::test_concurrent_overlapping_inserts_only_one_commits`,
`::test_exclusion_constraint_blocks_overlapping_active_bookings`, `::test_exclusion_allows_back_to_back_…`.

### 2. "Organizasyon farklı organizasyonları görüntüleyebilir mi?"
*(Can an organization see other organizations?)*

No. Every query filters by the logged-in user's `organization_id` (directly or through joins); an id of
another organization in a URL returns **404**. The home page of a logged-in user shows only their own
organization. Guests see only organization names (to choose one when registering) and a read-only
catalog — a decision from Milestone 2.
The database also refuses cross-organization references: a member cannot book another organization's
item, a tier / location manager / category / technician / penalty issuer / certificate cannot come from
another organization (see §4).

Evidence: `tests/test_core.py::test_logged_in_users_see_only_their_own_organization`,
`*_routes.py::test_other_organization_*` / `test_admin_of_other_org_gets_404`,
`tests/test_db_rules.py::test_booking_member_and_item_same_org`.

### 3. "Check-in yapıldıktan sonra usage_sessions'a bir satır ekliyor; tek bir transaction'da olması lazım, status tekrarı riski."
*(Check-in inserts a usage_sessions row — must be one transaction; risk of duplicated status.)*

- Check-in = `INSERT usage_sessions` + `UPDATE reservations SET status = 'checked_in'` in **one transaction**;
  check-out = `UPDATE usage_sessions` + `UPDATE reservations SET status = 'completed'` in one transaction
  (`app/reservations/queries.py::check_in`, `check_out`).
- `usage_sessions.reservation_id` is `UNIQUE` → at most one session per reservation (1:1).
- The duplicated information can never disagree: the **deferred constraint trigger**
  `trg_reservation_session_consistency` checks at COMMIT that `checked_in` ⇔ open session,
  `completed` ⇔ closed session, and `booked / cancelled / no_show` ⇒ no session
  (`sql/schema/09_usage_sessions.sql`). It is deferred so the two statements of one transaction are allowed.

Evidence: `tests/test_schema_reservations.py::test_completed_reservation_needs_a_closed_session`,
`::test_checked_in_reservation_needs_an_open_session`, `::test_check_in_in_one_transaction_passes_at_commit`,
`tests/test_reservations_queries.py::test_check_in_and_out_full_flow`.

### 4. "Restriction'lar sadece backend'de olmamalı, database'de olması lazım."
*(Restrictions must be in the database, not only in the backend.)*

Every rule is now enforced by PostgreSQL; the Flask code checks the same rules first only to give friendly
messages. A rule a module forgets to catch shows a plain "your change was not saved" page (the constraint name
goes to the server log), never a 500 error.

| Rule | Database object | File |
|---|---|---|
| Keys, NOT NULL, value lists, positive limits, end > start, closing > opening | PK / FK / UNIQUE / CHECK | `sql/schema/01…11` |
| E-mail unique (case-insensitive), student no. per org, one default tier per org | unique indexes | 02, 03 |
| A user's tier is of the user's organization | composite FK `fk_users_tier_same_org` | 03 |
| A location's manager is of the same organization / is an active lab manager | composite FK `fk_locations_manager_same_org` / trigger `trg_locations_manager_role` | 04, 13 |
| Item category and location of the same organization | trigger `trg_equipment_same_org` | 13 |
| Maintenance technician is staff of the item's organization; completed ⇔ actual end | trigger `trg_maintenance_technician`; `chk_maintenance_actual_end` | 13, 07 |
| No overlapping active bookings | exclusion constraint `excl_reservation_overlap` | 08 |
| Booking: same organization, member approved & active, item available, ≤ max session, inside opening hours, no maintenance, tier limits (days ahead, active bookings, hours / week), valid training certificate | trigger `trg_reservation_rules` (also locks the item and member rows) | 13 |
| Used / missed reservations are history and cannot be deleted | trigger `trg_reservation_keep_history` | 13 |
| Reservation status ⇔ usage session | deferred constraint trigger `trg_reservation_session_consistency` | 09 |
| Check-in by staff of the item's organization; return condition only at check-out | trigger `trg_session_staff`; `chk_session_return` | 13, 09 |
| Certificate: member and category of the same organization, category requires training | trigger `trg_certification_rules` | 13 |
| Penalty: issuer is staff of the member's organization; linked reservation is the member's | trigger `trg_penalty_rules` | 13 |
| Users / items / locations / categories / tiers with history cannot be deleted | FKs `ON DELETE RESTRICT` | 03–08, 11 |
| Certificate changes are never lost | trigger `trg_certification_history` → table `certification_history` | 12 |

Rules that compare "now" (booking in the future, tier limits, certificate valid until the end) are checked
when a booking is **created, rescheduled or re-activated**. Later changes (a certificate revoked, a tier
lowered) do not delete existing bookings — Q-06 lists exactly those reservations for the lab manager.

Evidence: `tests/test_db_rules.py` (every test writes raw SQL, bypassing Flask, and expects the named
constraint), `tests/test_schema_*.py`, `tests/test_core.py::test_database_error_safety_net_returns_400_not_500`.

### 5. "Lokasyona başka bir organizasyonun lab manager'ını atamayı denesek ne olur? Organizasyon kontrolü, açılış-kapanış saatleri nerede kontrol edilir?"
*(Assign another organization's lab manager to a location? Where are organization and opening hours checked?)*

- In the form, the manager list only contains active lab managers of the admin's own organization; a forged
  form value is refused by the route ("Manager must be a lab manager of your organization").
- In the database, the composite foreign key `(manager_id, organization_id) → users (user_id, organization_id)`
  rejects a user of another organization, and `trg_locations_manager_role` rejects a user of the same
  organization who is not an active lab manager.
- Opening hours: `CHECK (closing_time > opening_time)` on `locations`; every booking must lie inside them —
  checked in the booking transaction and by `trg_reservation_rules`; Q-01 only returns windows inside them.

Evidence: `tests/test_db_rules.py::test_location_manager_of_other_org_is_rejected`,
`::test_location_opening_hours_checked_by_database`, `::test_booking_rules_in_the_database`,
`tests/test_locations_categories.py::test_location_crud_and_validation`.

### 6. "Belge planında CRUD — rol değiştirme belgede yok; değiştirme mekanizması?"
*(The CRUD plan did not include changing a user's role.)*

Added: **Users & tiers → Users → Role / tier** (`GET/POST /auth/users/<id>/edit`,
`app/auth/queries.py::update_user_role_tier`). Rules: only approved users; the tier must be of the same
organization (composite FK); an admin cannot demote themselves and the last active admin cannot be demoted.
The CRUD plan in `docs/requirements.md` now lists it, together with the maintenance history (FR-09) and the
usage history per user / per item (FR-12) that the M2 feedback also asked for.

Evidence: `tests/test_auth_routes.py::test_change_role_and_tier_through_flask`,
`::test_admin_cannot_lock_out_themselves_or_the_last_admin`.

### 7. "Sertifika revoke edildiğinde eski kayda ne olur? Renew / revoke edilirse geçmiş certification risk'te tutulmalı."
*(What happens to the old record on revoke? History must be kept and visible in certification risk.)*

`user_certifications` holds the current certificate (one row per member and category). Every insert,
renewal, revocation, change and deletion is now copied by the trigger `trg_certification_history` into the
new table **`certification_history`** (action, dates and status after the change, who did it, when). The
history is append-only and survives deleting the certificate.

Shown in: **Certificates & penalties → Certificate history**, the member detail page, the member's own
page, and **Q-06 certification risk** — which now has a "Last certificate change" column
(revoked / updated / deleted, when and by whom; `LEFT JOIN LATERAL` on the history).

Evidence: `tests/test_db_rules.py::test_certificate_history_is_written_by_the_database`,
`tests/test_members_routes.py::test_certificate_history_pages_and_revoking_twice`,
`::test_q06_shows_the_last_certificate_change`.

### 8. "Complex query'leri kimin yazacağını belirtin."
*(State who writes each complex query.)*

| Query | Owner | Page |
|---|---|---|
| Q-01 availability search | İsmail Al Hamdosh | `/catalog/search` |
| Q-02 maintenance conflicts | Abdullah Khanji | `/equipment/maintenance/<id>/conflicts` |
| Q-03 weekly quota > 80 % | Beytullah Kaan Baba | `/auth/quota` |
| Q-04 maintenance due | Abdullah Khanji | `/equipment/due` |
| Q-05 utilization with `RANK()` | Malek Al Soufi | `/reservations/utilization` |
| Q-06 certification risk | Batuhan Berk Balcı | `/members/certifications/risk` |

Also in `docs/requirements.md`. The SQL of each query is in the owner's `queries.py` (constant `SQL_Q0x_…`
or the function named above); the pages show only the results, as a real application would.

### 9. "CRUD operasyonlarının butonları olmalı; silinmemesi gereken bir şeyi silmeye çalışıp hata almalıyız."
*(Every CRUD operation needs a button; deleting something that must not be deleted should give an error.)*

Every list has its Edit / Delete (and Retire, Revoke, Cancel, Deactivate) buttons on every row, also when the
action will be refused — the refusal comes from the database and is shown as a message:

| Try to delete … | Result | Enforced by |
|---|---|---|
| a user with reservations or penalties | "has history … Deactivate instead" | FK `ON DELETE RESTRICT` |
| your own account / the last admin | "You cannot delete your own account" | app rule |
| a tier still assigned / the default tier | "users are still assigned" / "default tier cannot be deleted" | FK RESTRICT / app rule |
| a location that houses equipment | "equipment is still housed at this location" | FK RESTRICT |
| a category used by equipment | "equipment still uses this category" | FK RESTRICT |
| an item with reservations or maintenance | "cannot be deleted. Retire it instead." | FK RESTRICT |
| a completed / checked-in / no-show reservation (admin) | "the database refuses to delete it" | trigger `trg_reservation_keep_history` |
| revoking an already revoked certificate | "already revoked" | app rule |

Evidence: `tests/test_auth_routes.py::test_delete_user_with_history_is_refused_…`,
`::test_tier_crud_through_flask`, `tests/test_locations_categories.py`, `tests/test_equipment_routes.py`,
`tests/test_reservations_routes.py::test_admin_delete_reservation_history_is_refused_by_the_database`.

---

### Milestone 2 written feedback (for completeness)

| Deduction | Fix | Automated proof (pytest) |
|---|---|---|
| No row lock / exclusion constraint for overlapping bookings (−0.5) | §1 | `test_schema_reservations.py::test_concurrent_overlapping_inserts_only_one_commits`, `test_reservations_queries.py::test_concurrent_bookings_of_one_slot_only_one_succeeds` |
| `reservations.status` duplicates `usage_sessions` (−0.5) | §3 | `test_schema_reservations.py::test_completed_reservation_needs_a_closed_session` and the following session tests |
| No CHECK between maintenance status and `actual_end` (−0.25) | `chk_maintenance_actual_end` | `test_schema_equipment.py::test_maintenance_status_and_actual_end_must_agree` (all four statuses), `test_completing_without_actual_end_is_rejected_by_update` |
| CRUD plan missing role/tier change, maintenance history, usage histories (−0.5) | §6; "Usage history" buttons on the item and member pages | `test_ta_feedback.py::test_usage_history_filters_per_member_and_per_item`, `test_role_tier_and_maintenance_history_reachable` |
| Query owners not stated | §8 | `test_ta_feedback.py::test_each_complex_query_names_its_owner` |
