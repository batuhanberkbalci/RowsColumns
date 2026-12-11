"""Cross-table rules enforced by PostgreSQL itself (sql/schema/13_integrity_rules.sql, TA feedback:
"restrictions must not live only in the backend").

Every test writes SQL directly — bypassing the Flask code and its friendly checks — and shows the
database still refuses the change. Each rule is also checked in the application first; these tests
prove the database is the final guarantee.
"""
from datetime import datetime, time, timedelta

import pytest
from psycopg2 import errors


def expect_rule(conn, cur, rule, sql, params=()):
    with pytest.raises(errors.CheckViolation) as exc:
        cur.execute(sql, params)
    assert exc.value.diag.constraint_name == rule
    conn.rollback()


def at(w, days, hour):
    return datetime.combine(w["today"] + timedelta(days=days), time(hour))


INSERT_RES = "INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status) VALUES (%s, %s, %s, %s, %s)"


# ------------------------------------- same organization ----------------------------------

def test_user_tier_must_be_of_own_org(conn, cur, world):
    cur.execute("SELECT tier_id FROM membership_tiers WHERE organization_id = %s", (world["org_b"],))
    tier_b = cur.fetchone()["tier_id"]
    with pytest.raises(errors.ForeignKeyViolation) as exc:   # composite FK fk_users_tier_same_org
        cur.execute("UPDATE users SET tier_id = %s WHERE user_id = %s", (tier_b, world["m1"]))
    assert exc.value.diag.constraint_name == "fk_users_tier_same_org"


def test_location_manager_of_other_org_is_rejected(conn, cur, world):
    """TA: 'what if we assign another organization's lab manager to a location?'"""
    with pytest.raises(errors.ForeignKeyViolation) as exc:   # composite FK fk_locations_manager_same_org
        cur.execute("UPDATE locations SET manager_id = %s WHERE organization_id = %s", (world["manager_b"], world["org_a"]))
    assert exc.value.diag.constraint_name == "fk_locations_manager_same_org"
    conn.rollback()
    # a member (not a lab manager) of the same organization is rejected by the trigger
    expect_rule(conn, cur, "trg_locations_manager_role",
                "UPDATE locations SET manager_id = %s WHERE organization_id = %s", (world["m1"], world["org_a"]))
    # a lab manager of the same organization is fine
    cur.execute("UPDATE locations SET manager_id = %s WHERE organization_id = %s", (world["manager_a"], world["org_a"]))


def test_location_opening_hours_checked_by_database(conn, cur, world):
    """TA: 'where are opening / closing hours checked?' — CHECK chk_locations_hours, and bookings
    outside them are refused by trg_reservation_rules (next test file section)."""
    with pytest.raises(errors.CheckViolation) as exc:
        cur.execute("UPDATE locations SET opening_time = '18:00', closing_time = '09:00' WHERE organization_id = %s",
                    (world["org_a"],))
    assert exc.value.diag.constraint_name == "chk_locations_hours"


def test_equipment_category_and_location_same_org(conn, cur, world):
    cur.execute("SELECT location_id FROM locations WHERE organization_id = %s", (world["org_b"],))
    loc_b = cur.fetchone()["location_id"]
    expect_rule(conn, cur, "trg_equipment_same_org",
                "INSERT INTO equipment (category_id, location_id, name, serial_no) VALUES (%s, %s, 'X', 'X-1')",
                (world["laser"], loc_b))
    expect_rule(conn, cur, "trg_equipment_same_org",
                "UPDATE equipment SET location_id = %s WHERE equipment_id = %s", (loc_b, world["camera1"]))


def test_maintenance_technician_is_staff_of_items_org(conn, cur, world):
    sql = """INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end)
             VALUES (%s, %s, 'repair', %s, %s)"""
    for tech in (world["manager_b"], world["m1"]):          # other org / not staff
        expect_rule(conn, cur, "trg_maintenance_technician", sql, (world["camera1"], tech, at(world, 20, 9), at(world, 20, 10)))
    cur.execute(sql, (world["camera1"], world["manager_a"], at(world, 20, 9), at(world, 20, 10)))


def test_certificate_same_org_and_training_category(conn, cur, world):
    sql = "INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s)"
    expect_rule(conn, cur, "trg_certification_rules", sql, (world["mb"], world["laser"]))   # org B member, org A category
    expect_rule(conn, cur, "trg_certification_rules", sql, (world["m1"], world["camera"]))  # no training needed
    cur.execute(sql, (world["m1"], world["laser"]))


def test_penalty_issuer_and_reservation_rules(conn, cur, world):
    sql = "INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points) VALUES (%s, %s, %s, 'misuse', 2)"
    expect_rule(conn, cur, "trg_penalty_rules", sql, (world["m1"], None, world["manager_b"]))      # other org issuer
    expect_rule(conn, cur, "trg_penalty_rules", sql, (world["m1"], None, world["m2"]))             # issuer not staff
    expect_rule(conn, cur, "trg_penalty_rules", sql, (world["m1"], world["r_m2_camera"], world["manager_a"]))  # m2's booking
    cur.execute(sql, (world["m1"], world["r_m1_past"], world["manager_a"]))


def test_check_in_by_staff_of_the_items_org(conn, cur, world):
    expect_rule(conn, cur, "trg_session_staff",
                "UPDATE usage_sessions SET checked_in_by = %s WHERE reservation_id = %s", (world["manager_b"], world["r_m1_past"]))


# ----------------------------------- reservations (FR-10) ---------------------------------

def test_booking_member_and_item_same_org(conn, cur, world):
    """TA: 'can an organization see / use another organization?' — not even with raw SQL."""
    expect_rule(conn, cur, "trg_reservation_rules", INSERT_RES,
                (world["mb"], world["camera1"], at(world, 3, 10), at(world, 3, 11), "booked"))
    expect_rule(conn, cur, "trg_reservation_rules", INSERT_RES,   # even as history
                (world["mb"], world["camera1"], at(world, -3, 10), at(world, -3, 11), "cancelled"))


def test_booking_rules_in_the_database(conn, cur, world):
    cases = [
        ((world["pending_a"], world["camera1"], at(world, 3, 10), at(world, 3, 11)), "approved, active"),
        ((world["m2"], world["camera1"], at(world, 3, 9), at(world, 3, 14)), "longer than the category maximum"),
        ((world["m2"], world["camera1"], at(world, 3, 7), at(world, 3, 9)), "outside the opening hours"),
        ((world["m2"], world["camera1"], at(world, 3, 17), at(world, 3, 19)), "outside the opening hours"),
        ((world["m2"], world["camera1"], at(world, 20, 10), at(world, 20, 11)), "further ahead"),
        ((world["m1"], world["laser1"], at(world, 3, 13), at(world, 3, 14)), "training certificate"),
    ]
    for params, message in cases:
        with pytest.raises(errors.CheckViolation, match=message):
            cur.execute(INSERT_RES, (*params, "booked"))
        conn.rollback()


def test_booking_item_status_and_maintenance(conn, cur, world):
    cur.execute("UPDATE equipment SET status = 'out_of_service' WHERE equipment_id = %s", (world["camera1"],))
    expect_rule(conn, cur, "trg_reservation_rules", INSERT_RES,
                (world["m1"], world["camera1"], at(world, 3, 10), at(world, 3, 11), "booked"))
    cur.execute("""INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end)
                   VALUES (%s, 'repair', %s, %s)""", (world["camera1"], at(world, 3, 9), at(world, 3, 12)))
    expect_rule(conn, cur, "trg_reservation_rules", INSERT_RES,
                (world["m1"], world["camera1"], at(world, 3, 10), at(world, 3, 11), "booked"))


def test_booking_tier_active_and_weekly_limits(conn, cur, world):
    # m2 has 2 active bookings; Student tier allows 3
    cur.execute(INSERT_RES, (world["m2"], world["camera1"], at(world, 1, 9), at(world, 1, 10), "booked"))
    with pytest.raises(errors.CheckViolation, match="at most 3 active"):
        cur.execute(INSERT_RES, (world["m2"], world["camera1"], at(world, 2, 9), at(world, 2, 10), "booked"))
    conn.rollback()
    cur.execute("UPDATE membership_tiers SET max_active_reservations = 50, max_hours_per_week = 3")
    cur.execute("DELETE FROM reservations WHERE user_id = %s", (world["m2"],))
    cur.execute(INSERT_RES, (world["m2"], world["camera1"], at(world, 8, 9), at(world, 8, 12), "booked"))   # 3 h
    with pytest.raises(errors.CheckViolation, match="h per week"):
        cur.execute(INSERT_RES, (world["m2"], world["camera1"], at(world, 8, 13), at(world, 8, 14), "booked"))


def test_reactivating_or_rescheduling_rechecks_but_check_in_does_not(conn, cur, world):
    # rescheduling outside the opening hours is refused
    expect_rule(conn, cur, "trg_reservation_rules",
                "UPDATE reservations SET start_time = %s, end_time = %s WHERE reservation_id = %s",
                (at(world, 7, 19), at(world, 7, 20), world["r_m2_camera"]))
    # a later change of the item does not invalidate existing bookings (cancel still works)
    cur.execute("UPDATE equipment SET status = 'out_of_service' WHERE equipment_id = %s", (world["camera1"],))
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (world["r_m2_camera"],))
    # ...but re-activating the cancelled booking checks the rules again
    expect_rule(conn, cur, "trg_reservation_rules",
                "UPDATE reservations SET status = 'booked' WHERE reservation_id = %s", (world["r_m2_camera"],))


# --------------------------------------- history kept -------------------------------------

def test_certificate_history_is_written_by_the_database(conn, cur, world):
    """TA: 'what happens to the old record when a certificate is renewed / revoked?' — every change is
    logged in certification_history by trg_certification_history, also for raw SQL."""
    t = world["today"]
    cur.execute("SELECT set_config('app.user_id', %s, true)", (str(world["manager_a"]),))
    cur.execute("INSERT INTO user_certifications (user_id, category_id, expires_at) VALUES (%s, %s, %s)",
                (world["m1"], world["laser"], t + timedelta(days=30)))
    cur.execute("UPDATE user_certifications SET status = 'revoked' WHERE user_id = %s", (world["m1"],))
    cur.execute("UPDATE user_certifications SET status = 'active', expires_at = %s WHERE user_id = %s",
                (t + timedelta(days=90), world["m1"]))
    cur.execute("UPDATE user_certifications SET expires_at = %s WHERE user_id = %s", (t + timedelta(days=10), world["m1"]))
    cur.execute("UPDATE user_certifications SET expires_at = expires_at WHERE user_id = %s", (world["m1"],))  # no change
    cur.execute("DELETE FROM user_certifications WHERE user_id = %s", (world["m1"],))
    cur.execute("SELECT action, status, expires_at, changed_by FROM certification_history ORDER BY history_id")
    rows = cur.fetchall()
    assert [r["action"] for r in rows] == ["granted", "revoked", "renewed", "updated", "deleted"]
    assert rows[1]["status"] == "revoked" and rows[2]["expires_at"] == t + timedelta(days=90)
    assert all(r["changed_by"] == world["manager_a"] for r in rows)


def test_history_rows_go_with_a_deleted_user(conn, cur, world):
    cur.execute("""INSERT INTO users (organization_id, tier_id, full_name, email, password_hash, status)
                   SELECT organization_id, tier_id, 'Tmp', 'tmp@a.test', 'x', 'approved' FROM users WHERE user_id = %s
                   RETURNING user_id""", (world["m1"],))
    uid = cur.fetchone()["user_id"]
    cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s)", (uid, world["laser"]))
    cur.execute("DELETE FROM users WHERE user_id = %s", (uid,))     # cascades certificate + its history
    cur.execute("SELECT COUNT(*) AS n FROM certification_history WHERE user_id = %s", (uid,))
    assert cur.fetchone()["n"] == 0


def test_history_cannot_reference_unknown_rows(conn, cur, world):
    with pytest.raises(errors.CheckViolation):
        cur.execute("""INSERT INTO certification_history (user_id, category_id, action) VALUES (%s, %s, 'stolen')""",
                    (world["m1"], world["laser"]))
    conn.rollback()
    with pytest.raises(errors.ForeignKeyViolation):
        cur.execute("INSERT INTO certification_history (user_id, category_id, action) VALUES (9999, %s, 'granted')",
                    (world["laser"],))
