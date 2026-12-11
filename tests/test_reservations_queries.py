
import pytest

from app.errors import RuleViolation
from app.reservations.queries import (
    list_my_reservations,
    cancel_reservation,
    utilization_report
)


def test_list_my_reservations(cur, world):
    rows = list_my_reservations(cur, world["m1"])
    assert len(rows) == 2
    assert all(r["user_id"] == world["m1"] for r in rows)


def test_upcoming_reservations(cur, world):
    rows = list_my_reservations(cur, world["m1"], True)
    assert len(rows) == 1
    assert rows[0]["reservation_id"] == world["r_m1_future"]


def test_cancel_reservation(cur, world):
    row = cancel_reservation(
        cur, world["org_a"],
        world["r_m1_future"], world["m1"]
    )
    assert row["status"] == "cancelled"


def test_unauthorized_cancellation(cur, world):
    with pytest.raises(RuleViolation):
        cancel_reservation(
            cur, world["org_a"],
            world["r_m2_future"], world["m1"]
        )


def test_utilization_report(cur, world):
    rows = utilization_report(cur, world["org_a"])

    assert len(rows) == 2
    assert {r["equipment_id"] for r in rows} == {
        world["laser1"], world["camera1"]
    }
    assert all(r["category_rank"] == 1 for r in rows)


# =============================================================================================
# FR-10 booking rules (one test per rejected case) — added for M3
# =============================================================================================
import threading  # noqa: E402
from datetime import datetime, time, timedelta  # noqa: E402

from psycopg2 import errors as pg_errors  # noqa: E402

from app.db import connect  # noqa: E402
from app.reservations import queries as q  # noqa: E402


def at(w, days, hour, minute=0):
    return datetime.combine(w["today"] + timedelta(days=days), time(hour, minute))


def book(cur, w, user="m2", item="camera1", days=2, start=10, hours=2, purpose=None):
    s = at(w, days, start)
    return q.create_reservation(cur, w["org_a"], w[user], w[item], s, s + timedelta(hours=hours), purpose)


def grant(cur, w, user="m1", category="laser", expires_days=None):
    cur.execute("INSERT INTO user_certifications (user_id, category_id, expires_at) VALUES (%s, %s, %s)",
                (w[user], w[category], w["today"] + timedelta(days=expires_days) if expires_days else None))


def relax_limits(cur):
    """Tests about one rule raise the other tier limits so they do not interfere."""
    cur.execute("UPDATE membership_tiers SET max_active_reservations = 50, max_hours_per_week = 100")


def test_valid_booking_is_inserted_as_booked(cur, world):
    row = book(cur, world, purpose="  Thesis shoot  ")
    assert row["status"] == "booked" and row["purpose"] == "Thesis shoot"
    assert row["user_id"] == world["m2"] and row["equipment_id"] == world["camera1"]


def test_time_validation(cur, world):
    s = at(world, 2, 10)
    for start, end, msg in [(None, s, "Choose a start"), (s, s, "after the start"),
                            (s, s - timedelta(hours=1), "after the start"),
                            (at(world, -1, 10), at(world, -1, 11), "in the future")]:
        with pytest.raises(RuleViolation, match=msg):
            q.create_reservation(cur, world["org_a"], world["m2"], world["camera1"], start, end)
    with pytest.raises(RuleViolation, match="at most 255"):
        book(cur, world, purpose="x" * 256)


def test_item_must_exist_in_org_and_be_available(cur, world):
    s = at(world, 2, 10)
    with pytest.raises(RuleViolation, match="does not exist in your organization"):
        q.create_reservation(cur, world["org_a"], world["m2"], world["printer1"], s, s + timedelta(hours=1))  # org B item
    with pytest.raises(RuleViolation, match="does not exist"):
        q.create_reservation(cur, world["org_a"], world["m2"], 99999, s, s + timedelta(hours=1))
    for status in ("out_of_service", "retired"):
        cur.execute("UPDATE equipment SET status = %s WHERE equipment_id = %s", (status, world["camera1"]))
        with pytest.raises(RuleViolation, match="cannot be booked"):
            book(cur, world)


def test_user_must_be_approved_active_and_of_the_org(cur, world):
    with pytest.raises(RuleViolation, match="does not belong"):
        book(cur, world, user="mb")
    with pytest.raises(RuleViolation, match="approved, active"):
        book(cur, world, user="pending_a")
    cur.execute("UPDATE users SET is_active = FALSE WHERE user_id = %s", (world["m2"],))
    with pytest.raises(RuleViolation, match="approved, active"):
        book(cur, world)


def test_session_length_and_opening_hours(cur, world):
    relax_limits(cur)
    with pytest.raises(RuleViolation, match="at most 4 hour"):
        book(cur, world, start=9, hours=5)
    assert book(cur, world, days=3, start=9, hours=4)  # exactly the maximum is fine
    with pytest.raises(RuleViolation, match="opening hours"):
        book(cur, world, days=4, start=8, hours=2)     # starts before 09:00
    with pytest.raises(RuleViolation, match="opening hours"):
        book(cur, world, days=4, start=17, hours=2)    # ends after 18:00
    with pytest.raises(RuleViolation, match="opening hours"):  # over midnight
        q.create_reservation(cur, world["org_a"], world["m2"], world["camera1"], at(world, 4, 23), at(world, 5, 1))
    assert book(cur, world, days=4, start=16, hours=2)  # ends exactly at closing


def test_overlap_rejected_back_to_back_allowed(cur, world):
    relax_limits(cur)
    book(cur, world, start=10, hours=2)
    for start, hours in [(10, 2), (11, 2), (9, 2), (9, 4)]:
        with pytest.raises(RuleViolation, match="already booked"):
            book(cur, world, user="m1", start=start, hours=hours)
    assert book(cur, world, user="m1", start=12, hours=1)   # starts when the other ends
    assert book(cur, world, user="m1", start=9, hours=1)    # ends when the other starts


def test_cancelled_and_no_show_do_not_block_the_slot(cur, world):
    row = book(cur, world)
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (row["reservation_id"],))
    assert book(cur, world, user="m1")


def test_maintenance_blocks_booking(cur, world):
    relax_limits(cur)
    cur.execute("""INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end, status)
                   VALUES (%s, 'repair', %s, %s, 'planned')""", (world["camera1"], at(world, 2, 11), at(world, 2, 13)))
    with pytest.raises(RuleViolation, match="maintenance"):
        book(cur, world, start=10, hours=2)
    assert book(cur, world, start=13, hours=1)
    cur.execute("UPDATE maintenance_records SET status = 'cancelled'")
    assert book(cur, world, start=10, hours=1)  # cancelled maintenance no longer blocks


def test_tier_advance_days(cur, world):
    assert book(cur, world, days=14, hours=1)   # Student tier: 14 days ahead
    with pytest.raises(RuleViolation, match="14 day"):
        book(cur, world, days=15, hours=1)


def test_tier_active_reservations_limit(cur, world):
    # m2 already has 2 active bookings in world (r_m2_future, r_m2_camera); the limit is 3
    book(cur, world, days=1, hours=1)
    with pytest.raises(RuleViolation, match="at most 3 active"):
        book(cur, world, days=2, hours=1)
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (world["r_m2_future"],))
    assert book(cur, world, days=2, hours=1)  # cancelling frees a place


def test_tier_weekly_hours_limit(cur, world):
    cur.execute("DELETE FROM reservations WHERE user_id = %s", (world["m2"],))
    cur.execute("UPDATE membership_tiers SET max_active_reservations = 10")
    monday = world["today"] + timedelta(days=7 - world["today"].weekday())  # next Monday
    d = (monday - world["today"]).days
    for i in range(2):                    # 2 x 4 h = 8 h
        book(cur, world, days=d + i, start=9, hours=4)
    assert book(cur, world, days=d + 2, start=9, hours=2)  # 10 h = exactly the limit
    with pytest.raises(RuleViolation, match="10 h per week"):
        book(cur, world, days=d + 3, start=9, hours=1)
    assert book(cur, world, days=d + 7, start=9, hours=4)  # the following week starts from zero


def test_certification_required_for_training_equipment(cur, world):
    s = at(world, 3, 13)
    with pytest.raises(RuleViolation, match="training certificate"):
        q.create_reservation(cur, world["org_a"], world["m1"], world["laser1"], s, s + timedelta(hours=1))
    grant(cur, world, expires_days=2)     # expires before the booking day
    with pytest.raises(RuleViolation, match="training certificate"):
        q.create_reservation(cur, world["org_a"], world["m1"], world["laser1"], s, s + timedelta(hours=1))
    cur.execute("UPDATE user_certifications SET expires_at = %s", (world["today"] + timedelta(days=3),))
    assert q.create_reservation(cur, world["org_a"], world["m1"], world["laser1"], s, s + timedelta(hours=1))
    cur.execute("UPDATE user_certifications SET status = 'revoked'")
    with pytest.raises(RuleViolation, match="training certificate"):
        q.create_reservation(cur, world["org_a"], world["m1"], world["laser1"], s + timedelta(hours=2), s + timedelta(hours=3))


def test_failed_booking_leaves_no_row(conn, cur, world):
    before = len(list_my_reservations(cur, world["m2"]))
    with pytest.raises(RuleViolation):
        book(cur, world, start=8)
    assert len(list_my_reservations(cur, world["m2"])) == before


def test_concurrent_bookings_of_one_slot_only_one_succeeds(world, db_url):
    """NFR-05: two members book the same slot at the same moment through the real booking code."""
    s = at(world, 4, 14)
    results, barrier = [], threading.Barrier(2)

    def attempt(user):
        c = connect(db_url)
        try:
            with c.cursor() as cur:
                barrier.wait()
                q.create_reservation(cur, world["org_a"], world[user], world["camera1"], s, s + timedelta(hours=1))
            c.commit()
            results.append("ok")
        except RuleViolation as e:
            c.rollback()
            results.append(str(e))
        finally:
            c.close()

    threads = [threading.Thread(target=attempt, args=(u,)) for u in ("m1", "m2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert results.count("ok") == 1 and "already booked" in [r for r in results if r != "ok"][0]


def test_row_lock_makes_a_second_booking_wait(world, db_url):
    """The first transaction holds the equipment row (FOR UPDATE); the second cannot take it."""
    s = at(world, 4, 14)
    c1, c2 = connect(db_url), connect(db_url)
    try:
        with c1.cursor() as cur1, c2.cursor() as cur2:
            q.create_reservation(cur1, world["org_a"], world["m1"], world["camera1"], s, s + timedelta(hours=1))
            cur2.execute("SET lock_timeout = '300ms'")
            with pytest.raises(pg_errors.LockNotAvailable):
                q.create_reservation(cur2, world["org_a"], world["m2"], world["camera1"], s, s + timedelta(hours=1))
    finally:
        c1.rollback(), c2.rollback(), c1.close(), c2.close()


# =============================================================================================
# FR-11 reschedule / cancel
# =============================================================================================

def test_reschedule_rules(cur, world):
    relax_limits(cur)
    rid = world["r_m2_camera"]
    moved = q.reschedule_reservation(cur, world["org_a"], world["m2"], rid, at(world, 7, 11), at(world, 7, 13))
    assert moved["start_time"] == at(world, 7, 11)   # overlaps its own old slot: allowed
    with pytest.raises(RuleViolation, match="your own"):
        q.reschedule_reservation(cur, world["org_a"], world["m1"], rid, at(world, 8, 10), at(world, 8, 11))
    book(cur, world, user="m1", days=8, start=10, hours=2)
    with pytest.raises(RuleViolation, match="already booked"):
        q.reschedule_reservation(cur, world["org_a"], world["m2"], rid, at(world, 8, 11), at(world, 8, 12))
    with pytest.raises(RuleViolation, match="at most 4"):
        q.reschedule_reservation(cur, world["org_a"], world["m2"], rid, at(world, 9, 9), at(world, 9, 15))
    with pytest.raises(RuleViolation, match="not started"):
        q.reschedule_reservation(cur, world["org_a"], world["m1"], world["r_m1_past"], at(world, 9, 9), at(world, 9, 10))
    assert q.reschedule_reservation(cur, world["org_b"], world["m2"], rid, at(world, 9, 9), at(world, 9, 10)) is None


def test_cancel_by_location_manager_admin_and_not_by_others(cur, world):
    assert q.cancel_reservation(cur, world["org_a"], world["r_m2_future"], world["manager_a"])["status"] == "cancelled"
    assert q.cancel_reservation(cur, world["org_a"], world["r_m2_camera"], world["admin_a"])["status"] == "cancelled"
    with pytest.raises(RuleViolation, match="only upcoming"):
        q.cancel_reservation(cur, world["org_a"], world["r_m2_camera"], world["m2"])       # already cancelled
    with pytest.raises(RuleViolation, match="only upcoming"):
        q.cancel_reservation(cur, world["org_a"], world["r_m1_past"], world["m1"])         # in the past
    assert q.cancel_reservation(cur, world["org_b"], world["r_m1_future"], world["admin_b"]) is None  # other org


# =============================================================================================
# FR-12 check-in / check-out / no-show / usage history
# =============================================================================================

def running(cur, w, user="m2", item="camera1", started_min_ago=30, hours=2):
    """A booked reservation that started a while ago (inserted directly, times relative to now)."""
    s = w["now"] - timedelta(minutes=started_min_ago)
    cur.execute("""INSERT INTO reservations (user_id, equipment_id, start_time, end_time)
                   VALUES (%s, %s, %s, %s) RETURNING *""", (w[user], w[item], s, s + timedelta(hours=hours)))
    return cur.fetchone()


def test_check_in_and_out_full_flow(cur, world):
    res = running(cur, world)
    rid = res["reservation_id"]
    session = q.check_in(cur, world["org_a"], rid, world["manager_a"], checked_in_at=res["start_time"])
    assert session["checked_in_by"] == world["manager_a"]
    assert q.get_reservation(cur, world["org_a"], rid)["status"] == "checked_in"
    with pytest.raises(RuleViolation, match="Only booked"):
        q.check_in(cur, world["org_a"], rid, world["manager_a"])
    out = q.check_out(cur, world["org_a"], rid, "minor_issue", notes="scratch", staff_id=world["manager_a"])
    assert out["return_condition"] == "minor_issue" and out["late"] is False
    assert q.get_reservation(cur, world["org_a"], rid)["status"] == "completed"
    with pytest.raises(RuleViolation, match="Only checked-in"):
        q.check_out(cur, world["org_a"], rid, "good", staff_id=world["manager_a"])
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # the consistency trigger agrees


def test_check_in_time_window(cur, world):
    res = running(cur, world, started_min_ago=-60)  # starts in one hour
    with pytest.raises(RuleViolation, match="15 minutes before"):
        q.check_in(cur, world["org_a"], res["reservation_id"], world["manager_a"])
    assert q.check_in(cur, world["org_a"], res["reservation_id"], world["manager_a"],
                      checked_in_at=res["start_time"] - timedelta(minutes=10))
    ended = running(cur, world, item="laser1", started_min_ago=300, hours=1)
    with pytest.raises(RuleViolation, match="already ended"):
        q.check_in(cur, world["org_a"], ended["reservation_id"], world["manager_a"])


def test_only_location_manager_or_admin_can_check_in(cur, world):
    res = running(cur, world)
    cur.execute("""INSERT INTO users (organization_id, tier_id, full_name, email, password_hash, role, status)
                   SELECT organization_id, tier_id, 'Other Mgr', 'other@a.test', 'x', 'lab_manager', 'approved'
                   FROM users WHERE user_id = %s RETURNING user_id""", (world["manager_a"],))
    other = cur.fetchone()["user_id"]
    for who in (other, world["m1"]):
        with pytest.raises(RuleViolation, match="lab manager of this location"):
            q.check_in(cur, world["org_a"], res["reservation_id"], who)
    assert q.check_in(cur, world["org_a"], res["reservation_id"], world["admin_a"])
    assert q.check_in(cur, world["org_b"], res["reservation_id"], world["manager_b"]) is None


def test_check_out_validation_and_late_flag(cur, world):
    res = running(cur, world, started_min_ago=180, hours=2)  # ended an hour ago
    rid = res["reservation_id"]
    q.check_in(cur, world["org_a"], rid, world["manager_a"], checked_in_at=res["start_time"])
    with pytest.raises(RuleViolation, match="condition"):
        q.check_out(cur, world["org_a"], rid, "lost", staff_id=world["manager_a"])
    with pytest.raises(RuleViolation, match="after the check-in"):
        q.check_out(cur, world["org_a"], rid, "good", checked_out_at=res["start_time"], staff_id=world["manager_a"])
    with pytest.raises(RuleViolation, match="future"):
        q.check_out(cur, world["org_a"], rid, "good", checked_out_at=world["now"] + timedelta(hours=1),
                    staff_id=world["manager_a"])
    out = q.check_out(cur, world["org_a"], rid, "damaged", staff_id=world["manager_a"])
    assert out["late"] is True and out["user_id"] == world["m2"]


def test_no_show(cur, world):
    res = running(cur, world, started_min_ago=5)
    with pytest.raises(RuleViolation, match="15 minutes after"):
        q.mark_no_show(cur, world["org_a"], res["reservation_id"], world["manager_a"])
    late = running(cur, world, item="laser1", started_min_ago=20)
    assert q.mark_no_show(cur, world["org_a"], late["reservation_id"], world["manager_a"])["status"] == "no_show"
    with pytest.raises(RuleViolation, match="Only booked"):
        q.mark_no_show(cur, world["org_a"], late["reservation_id"], world["manager_a"])


def test_usage_history_filters_and_isolation(cur, world):
    rows = q.usage_history(cur, world["org_a"])
    assert [r["reservation_id"] for r in rows] == [world["r_m1_past"]] and float(rows[0]["hours_used"]) == 2.0
    assert q.usage_history(cur, world["org_a"], user_id=world["m2"]) == []
    assert len(q.usage_history(cur, world["org_a"], equipment_id=world["laser1"])) == 1
    assert q.usage_history(cur, world["org_b"]) == []


def test_location_reservations_for_manager_and_admin(cur, world):
    mine = q.list_location_reservations(cur, world["org_a"], world["manager_a"])
    assert {r["reservation_id"] for r in mine} >= {world["r_m1_future"], world["r_m2_camera"]}
    assert all(r["organization_id"] == world["org_a"] for r in mine)
    assert q.list_location_reservations(cur, world["org_a"], world["admin_a"]) == []   # admin manages no location
    assert len(q.list_location_reservations(cur, world["org_a"], world["admin_a"], all_locations=True)) == len(mine)
    assert [r["status"] for r in q.list_location_reservations(cur, world["org_a"], world["manager_a"], status="completed")] == ["completed"]


def test_q05_utilization_counts_hours_and_no_shows(cur, world):
    s = world["day"](-3)
    cur.execute("INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status) VALUES (%s, %s, %s, %s, 'no_show')",
                (world["m2"], world["laser1"], s, s + timedelta(hours=1)))
    rows = {r["equipment_name"]: r for r in q.utilization_report(cur, world["org_a"])}
    assert rows["LAS-1"]["total_reservations"] == 2 and rows["LAS-1"]["no_shows"] == 1
    assert float(rows["LAS-1"]["no_show_rate"]) == 50.0 and float(rows["LAS-1"]["usage_hours"]) == 2.0
    assert rows["CAM-1"]["total_reservations"] == 0 and float(rows["CAM-1"]["no_show_rate"]) == 0



def test_overdue_open_session_prevents_next_check_in(cur, world):
    previous = running(cur, world, started_min_ago=180, hours=1)
    following = running(cur, world, started_min_ago=30, hours=2)
    q.check_in(cur, world["org_a"], previous["reservation_id"], world["manager_a"],
               checked_in_at=previous["start_time"])
    with pytest.raises(RuleViolation, match="has not been returned"):
        q.check_in(cur, world["org_a"], following["reservation_id"], world["manager_a"])
    q.check_out(cur, world["org_a"], previous["reservation_id"], "good",
                staff_id=world["manager_a"])
    assert q.check_in(cur, world["org_a"], following["reservation_id"], world["manager_a"])
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_q05_rank_ties_and_category_reset(cur, world):
    # The fixture's laser has two actual usage hours. Add a tied laser and an unused laser.
    ids = []
    for serial in ("LAS-TIE", "LAS-ZERO"):
        cur.execute("""INSERT INTO equipment (category_id, location_id, name, serial_no)
                       SELECT category_id, location_id, %s, %s FROM equipment WHERE equipment_id = %s
                       RETURNING equipment_id""", (serial, serial, world["laser1"]))
        ids.append(cur.fetchone()["equipment_id"])
    s = world["day"](-4)
    cur.execute("""INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status)
                   VALUES (%s, %s, %s, %s, 'completed') RETURNING reservation_id""",
                (world["m1"], ids[0], s, s + timedelta(hours=2)))
    rid = cur.fetchone()["reservation_id"]
    cur.execute("""INSERT INTO usage_sessions (reservation_id, checked_in_at, checked_out_at, return_condition)
                   VALUES (%s, %s, %s, 'good')""", (rid, s, s + timedelta(hours=2)))
    rows = {r["equipment_id"]: r for r in q.utilization_report(cur, world["org_a"])}
    assert rows[world["laser1"]]["category_rank"] == rows[ids[0]]["category_rank"] == 1
    assert rows[ids[1]]["category_rank"] == 3
    assert rows[world["camera1"]]["category_rank"] == 1
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
