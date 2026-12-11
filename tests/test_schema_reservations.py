"""Schema-level integrity constraints of reservations and usage_sessions (owner: Malek).

Each test runs SQL directly and checks that PostgreSQL itself accepts or rejects it (M3 report 3.3),
including the exclusion constraint against double bookings and the deferred consistency trigger
between reservations.status and usage_sessions (both added after the M2 feedback).
"""
import threading
from datetime import timedelta

import pytest
from psycopg2 import errors

from app.db import connect


def expect_error(conn, cur, exc, sql, params=()):
    with pytest.raises(exc):
        cur.execute(sql, params)
    conn.rollback()


INSERT_RES = """INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status)
                VALUES (%s, %s, %s, %s, %s) RETURNING reservation_id"""
INSERT_SESSION = """INSERT INTO usage_sessions (reservation_id, checked_in_at, checked_out_at, return_condition)
                    VALUES (%s, %s, %s, %s)"""


def certify_and_relax(conn, cur, w, user="m2"):
    """Booking rules (trg_reservation_rules) run before the exclusion constraint; satisfy them so the
    test isolates the overlap rule: a laser certificate and generous tier limits."""
    cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (w[user], w["laser"]))
    cur.execute("UPDATE membership_tiers SET max_active_reservations = 50, max_hours_per_week = 100")
    conn.commit()  # survives the rollback after each expected error


def immediate(cur):
    """Run the deferred consistency trigger now instead of at COMMIT."""
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


# --------------------------------------- reservations -------------------------------------

def test_end_must_be_after_start(conn, cur, world):
    s = world["day"](10)
    expect_error(conn, cur, errors.CheckViolation, INSERT_RES, (world["m1"], world["camera1"], s, s, "booked"))
    expect_error(conn, cur, errors.CheckViolation, INSERT_RES,
                 (world["m1"], world["camera1"], s, s - timedelta(hours=1), "booked"))


def test_status_check_and_default(conn, cur, world):
    s = world["day"](10)
    expect_error(conn, cur, errors.CheckViolation, INSERT_RES, (world["m1"], world["camera1"], s, s + timedelta(hours=1), "pending"))
    cur.execute("""INSERT INTO reservations (user_id, equipment_id, start_time, end_time)
                   VALUES (%s, %s, %s, %s) RETURNING status, created_at""",
                (world["m1"], world["camera1"], s, s + timedelta(hours=1)))
    row = cur.fetchone()
    assert row["status"] == "booked" and row["created_at"] is not None


def test_fk_user_and_equipment(conn, cur, world):
    s = world["day"](10)
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_RES, (9999, world["camera1"], s, s + timedelta(hours=1), "booked"))
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_RES, (world["m1"], 9999, s, s + timedelta(hours=1), "booked"))
    expect_error(conn, cur, errors.NotNullViolation, INSERT_RES, (None, world["camera1"], s, s + timedelta(hours=1), "booked"))


def test_exclusion_constraint_blocks_overlapping_active_bookings(conn, cur, world):
    certify_and_relax(conn, cur, world)
    s = world["day"](5)  # r_m1_future: laser1, day 5, 10:00–12:00, booked
    for start, end in [(s, s + timedelta(hours=2)),                          # identical
                       (s + timedelta(hours=1), s + timedelta(hours=3)),     # overlaps the end
                       (s - timedelta(hours=1), s + timedelta(minutes=1)),   # overlaps the start
                       (s + timedelta(minutes=30), s + timedelta(hours=1)),  # inside
                       (s - timedelta(hours=1), s + timedelta(hours=3))]:    # around
        expect_error(conn, cur, errors.ExclusionViolation, INSERT_RES, (world["m2"], world["laser1"], start, end, "booked"))


def test_exclusion_allows_back_to_back_other_items_and_inactive_rows(conn, cur, world):
    certify_and_relax(conn, cur, world)
    s = world["day"](5)
    cur.execute(INSERT_RES, (world["m2"], world["laser1"], s + timedelta(hours=2), s + timedelta(hours=3), "booked"))  # touches end
    cur.execute(INSERT_RES, (world["m2"], world["laser1"], s - timedelta(hours=1), s, "booked"))                       # touches start
    cur.execute(INSERT_RES, (world["m2"], world["camera1"], s, s + timedelta(hours=2), "booked"))                      # other item
    cur.execute(INSERT_RES, (world["m2"], world["laser1"], s, s + timedelta(hours=2), "cancelled"))                    # inactive
    cur.execute(INSERT_RES, (world["m2"], world["laser1"], s, s + timedelta(hours=2), "no_show"))


def test_exclusion_applies_when_a_cancelled_booking_is_reactivated(conn, cur, world):
    certify_and_relax(conn, cur, world)
    s = world["day"](5)
    cur.execute(INSERT_RES, (world["m2"], world["laser1"], s, s + timedelta(hours=1), "cancelled"))
    rid = cur.fetchone()["reservation_id"]
    expect_error(conn, cur, errors.ExclusionViolation,
                 "UPDATE reservations SET status = 'booked' WHERE reservation_id = %s", (rid,))


def test_concurrent_overlapping_inserts_only_one_commits(world, db_url):
    """Two transactions insert the same slot at the same time: the second waits, then fails."""
    s = world["day"](9)
    results = []
    barrier = threading.Barrier(2)

    def book(user):
        c = connect(db_url)
        try:
            with c.cursor() as cur:
                barrier.wait()
                cur.execute(INSERT_RES, (world[user], world["camera1"], s, s + timedelta(hours=2), "booked"))
            c.commit()
            results.append("ok")
        except errors.ExclusionViolation:
            c.rollback()
            results.append("rejected")
        finally:
            c.close()

    threads = [threading.Thread(target=book, args=(u,)) for u in ("m1", "m2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert sorted(results) == ["ok", "rejected"]


def test_equipment_and_user_with_reservations_cannot_be_deleted(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM equipment WHERE equipment_id = %s", (world["laser1"],))
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM users WHERE user_id = %s", (world["m2"],))


def test_used_or_missed_reservations_cannot_be_deleted(conn, cur, world):
    """trg_reservation_keep_history: completed / checked-in / no-show reservations are history."""
    expect_error(conn, cur, errors.CheckViolation, "DELETE FROM reservations WHERE reservation_id = %s",
                 (world["r_m1_past"],))
    cur.execute("UPDATE reservations SET status = 'no_show' WHERE reservation_id = %s", (world["r_m2_camera"],))
    expect_error(conn, cur, errors.CheckViolation, "DELETE FROM reservations WHERE reservation_id = %s",
                 (world["r_m2_camera"],))


def test_deleting_a_cancelled_reservation_unlinks_its_penalty(conn, cur, world):
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (world["r_m2_camera"],))
    cur.execute("INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points) VALUES (%s, %s, %s, 'misuse', 1)",
                (world["m2"], world["r_m2_camera"], world["manager_a"]))
    cur.execute("DELETE FROM reservations WHERE reservation_id = %s", (world["r_m2_camera"],))
    cur.execute("SELECT reservation_id FROM penalties")
    assert cur.fetchone()["reservation_id"] is None  # ON DELETE SET NULL


# -------------------------------------- usage_sessions ------------------------------------

def test_one_session_per_reservation(conn, cur, world):
    s = world["day"](-5)
    expect_error(conn, cur, errors.UniqueViolation, INSERT_SESSION,
                 (world["r_m1_past"], s, s + timedelta(hours=1), "good"))


def test_session_checks(conn, cur, world):
    s = world["now"]
    rid = world["r_m2_camera"]
    for checked_in, checked_out, condition, exc in [
        (s, s, "good", errors.CheckViolation),                              # out must be after in
        (s, s - timedelta(hours=1), "good", errors.CheckViolation),
        (s, s + timedelta(hours=1), "broken", errors.CheckViolation),       # condition list
        (s, s + timedelta(hours=1), None, errors.CheckViolation),           # out without condition
        (s, None, "good", errors.CheckViolation),                           # condition without out
        (None, None, None, errors.NotNullViolation),                        # checked_in_at required
    ]:
        expect_error(conn, cur, exc, INSERT_SESSION, (rid, checked_in, checked_out, condition))
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_SESSION, (9999, s, None, None))


# --------------------------- status <-> usage_sessions consistency ------------------------

def test_completed_reservation_needs_a_closed_session(conn, cur, world):
    immediate(cur)
    s = world["day"](-3)
    expect_error(conn, cur, errors.CheckViolation, INSERT_RES.replace(" RETURNING reservation_id", ""),
                 (world["m2"], world["camera1"], s, s + timedelta(hours=1), "completed"))


def test_checked_in_reservation_needs_an_open_session(conn, cur, world):
    immediate(cur)
    expect_error(conn, cur, errors.CheckViolation,
                 "UPDATE reservations SET status = 'checked_in' WHERE reservation_id = %s", (world["r_m2_camera"],))


def test_session_for_a_booked_or_cancelled_reservation_is_rejected(conn, cur, world):
    immediate(cur)
    expect_error(conn, cur, errors.CheckViolation, INSERT_SESSION, (world["r_m2_camera"], world["now"], None, None))
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (world["r_m2_camera"],))
    expect_error(conn, cur, errors.CheckViolation, INSERT_SESSION, (world["r_m2_camera"], world["now"], None, None))


def test_reopening_or_deleting_a_completed_session_is_rejected(conn, cur, world):
    immediate(cur)
    expect_error(conn, cur, errors.CheckViolation,
                 "UPDATE usage_sessions SET checked_out_at = NULL, return_condition = NULL WHERE reservation_id = %s",
                 (world["r_m1_past"],))
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    expect_error(conn, cur, errors.CheckViolation, "DELETE FROM usage_sessions WHERE reservation_id = %s",
                 (world["r_m1_past"],))


def test_check_in_in_one_transaction_passes_at_commit(conn, cur, world):
    """Deferred: INSERT session and UPDATE status are two statements; the check runs at COMMIT."""
    rid = world["r_m2_camera"]
    cur.execute(INSERT_SESSION, (rid, world["now"], None, None))           # inconsistent for a moment
    cur.execute("UPDATE reservations SET status = 'checked_in' WHERE reservation_id = %s", (rid,))
    conn.commit()                                                           # consistent at COMMIT
    cur.execute("UPDATE usage_sessions SET checked_out_at = %s, return_condition = 'good' WHERE reservation_id = %s",
                (world["now"] + timedelta(hours=1), rid))
    with pytest.raises(errors.CheckViolation):
        conn.commit()                                                       # forgot status 'completed'



def test_reassigning_session_cannot_orphan_completed_reservation(conn, cur, world):
    """M2 feedback: the deferred trigger must validate the OLD reservation too."""
    s = world["day"](-3)
    cur.execute(INSERT_RES, (world["m2"], world["camera1"], s,
                             s + timedelta(hours=1), "completed"))
    new_id = cur.fetchone()["reservation_id"]
    cur.execute("UPDATE usage_sessions SET reservation_id = %s WHERE reservation_id = %s",
                (new_id, world["r_m1_past"]))
    with pytest.raises(errors.CheckViolation):
        conn.commit()
    conn.rollback()
    cur.execute("SELECT reservation_id FROM usage_sessions WHERE reservation_id = %s",
                (world["r_m1_past"],))
    assert cur.fetchone() is not None
