"""Business rules of app/equipment/queries.py (owner: Abdullah) — FR-07, FR-08, FR-09, Q-02, Q-04."""
from datetime import date, timedelta

import pytest

from app.equipment import queries as q
from app.errors import RuleViolation


def location_of(cur, org_id):
    cur.execute("SELECT location_id FROM locations WHERE organization_id = %s", (org_id,))
    return cur.fetchone()["location_id"]


def new_item(cur, w, serial="NEW-1", **kw):
    args = dict(category_id=w["camera"], location_id=location_of(cur, w["org_a"]), name="Camera #2", serial_no=serial)
    args.update(kw)
    return q.create_equipment(cur, w["org_a"], **args)


def insert_maintenance(cur, eq, start, end, status="planned", type_="preventive", tech=None):
    cur.execute(
        """INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end, status,
                                            actual_end)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *""",
        # chk_maintenance_actual_end: a completed record always has its actual end
        (eq, tech, type_, start, end, status, end if status == "completed" else None),
    )
    return cur.fetchone()


def schedule(cur, w, eq="camera1", start=None, end=None, **kw):
    start = start or w["day"](3)
    end = end or start + timedelta(hours=3)
    args = dict(type_="preventive", planned_start=start, planned_end=end)
    args.update(kw)
    return q.schedule_maintenance(cur, w["org_a"], w[eq], **args)


# =============================== equipment — FR-07 ========================================

def test_create_and_get_item(cur, world):
    row = new_item(cur, world, model="  EOS R6 ", purchase_date=world["today"] - timedelta(days=30))
    assert row["status"] == "available" and row["model"] == "EOS R6"
    got = q.get_equipment(cur, world["org_a"], row["equipment_id"])
    assert got["category_name"] == "Camera" and got["location_name"] == "Lab" and got["has_history"] is False


@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(category_id="printer_b"), "category does not belong to your organization"),
        (dict(location_id="loc_b"), "location does not belong to your organization"),
        (dict(name="  "), "name is required"),
        (dict(serial_no=""), "serial number is required"),
        (dict(serial_no="CAM-1"), "already used"),
        (dict(status="broken"), "Invalid status"),
        (dict(category_id=None), "Choose a category and a location"),
        (dict(purchase_date="future"), "cannot be in the future"),
    ],
)
def test_create_rule_violations(cur, world, kwargs, message):
    if kwargs.get("category_id") == "printer_b":
        kwargs["category_id"] = world["printer_b"]
    if kwargs.get("location_id") == "loc_b":
        kwargs["location_id"] = location_of(cur, world["org_b"])
    if kwargs.get("purchase_date") == "future":
        kwargs["purchase_date"] = world["today"] + timedelta(days=2)
    with pytest.raises(RuleViolation, match=message):
        new_item(cur, world, **kwargs)


def test_list_is_scoped_to_the_organization_and_filters(cur, world):
    names_a = {r["name"] for r in q.list_equipment(cur, world["org_a"])}
    assert names_a == {"LAS-1", "CAM-1"}
    assert {r["name"] for r in q.list_equipment(cur, world["org_b"])} == {"PRN-1"}
    assert [r["name"] for r in q.list_equipment(cur, world["org_a"], category_id=world["laser"])] == ["LAS-1"]
    assert [r["name"] for r in q.list_equipment(cur, world["org_a"], search="cam")] == ["CAM-1"]
    assert q.list_equipment(cur, world["org_a"], status="retired") == []
    assert q.list_equipment(cur, world["org_a"], location_id=location_of(cur, world["org_b"])) == []


def test_other_organization_cannot_see_or_change_item(cur, world):
    eq = world["camera1"]
    assert q.get_equipment(cur, world["org_b"], eq) is None
    assert q.update_equipment(cur, world["org_b"], eq, name="Hacked") is None
    assert q.retire_equipment(cur, world["org_b"], eq) is None
    assert q.delete_equipment(cur, world["org_b"], eq) == 0
    assert q.get_equipment(cur, world["org_a"], eq)["name"] == "CAM-1"


def test_update_item(cur, world):
    row = q.update_equipment(cur, world["org_a"], world["camera1"], name="Camera A", model="Sony A7",
                             status="out_of_service", serial_no="CAM-1")
    assert (row["name"], row["model"], row["status"]) == ("Camera A", "Sony A7", "out_of_service")


def test_update_rule_violations(cur, world):
    with pytest.raises(RuleViolation, match="already used"):
        q.update_equipment(cur, world["org_a"], world["camera1"], serial_no="LAS-1")
    with pytest.raises(RuleViolation, match="category does not belong"):
        q.update_equipment(cur, world["org_a"], world["camera1"], category_id=world["printer_b"])
    with pytest.raises(TypeError):
        q.update_equipment(cur, world["org_a"], world["camera1"], organization_id=1)


def test_retire_sets_status_and_cancels_planned_maintenance(cur, world):
    planned = schedule(cur, world)
    done = insert_maintenance(cur, world["camera1"], world["day"](-9), world["day"](-9) + timedelta(hours=2), "completed")
    row = q.retire_equipment(cur, world["org_a"], world["camera1"])
    assert row["status"] == "retired"
    assert q.get_maintenance(cur, world["org_a"], planned["maintenance_id"])["status"] == "cancelled"
    assert q.get_maintenance(cur, world["org_a"], done["maintenance_id"])["status"] == "completed"
    with pytest.raises(RuleViolation, match="already retired"):
        q.retire_equipment(cur, world["org_a"], world["camera1"])


def test_count_upcoming_reservations(cur, world):
    assert q.count_upcoming_reservations(cur, world["laser1"]) == 2   # r_m1_future, r_m2_future
    assert q.count_upcoming_reservations(cur, world["camera1"]) == 1


def test_delete_item_without_history(cur, world):
    row = new_item(cur, world)
    assert q.delete_equipment(cur, world["org_a"], row["equipment_id"]) == 1
    assert q.get_equipment(cur, world["org_a"], row["equipment_id"]) is None


def test_delete_item_with_history_is_refused(cur, world):
    with pytest.raises(RuleViolation, match="Retire it instead"):      # reservations
        q.delete_equipment(cur, world["org_a"], world["laser1"])
    row = new_item(cur, world)
    insert_maintenance(cur, row["equipment_id"], world["day"](-3), world["day"](-3) + timedelta(hours=1), "completed")
    with pytest.raises(RuleViolation, match="Retire it instead"):      # maintenance only
        q.delete_equipment(cur, world["org_a"], row["equipment_id"])


# =============================== maintenance — FR-08 =====================================

def test_schedule_creates_planned_record_and_blocks_booking(cur, world):
    rec = schedule(cur, world, technician_id=world["manager_a"], notes=" Lens check ")
    assert rec["status"] == "planned" and rec["notes"] == "Lens check" and rec["technician_id"] == world["manager_a"]
    start, end = rec["planned_start"], rec["planned_end"]
    assert q.is_under_maintenance(cur, world["camera1"], start, end) is True
    assert q.is_under_maintenance(cur, world["camera1"], start + timedelta(hours=1), start + timedelta(hours=2)) is True
    assert q.is_under_maintenance(cur, world["laser1"], start, end) is False


def test_is_under_maintenance_boundaries_and_status(cur, world):
    rec = schedule(cur, world)
    s, e = rec["planned_start"], rec["planned_end"]
    # touching periods do not overlap
    assert q.is_under_maintenance(cur, world["camera1"], s - timedelta(hours=2), s) is False
    assert q.is_under_maintenance(cur, world["camera1"], e, e + timedelta(hours=2)) is False
    assert q.is_under_maintenance(cur, world["camera1"], s - timedelta(hours=1), s + timedelta(minutes=1)) is True
    q.cancel_maintenance(cur, world["org_a"], rec["maintenance_id"])
    assert q.is_under_maintenance(cur, world["camera1"], s, e) is False


@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(type_="cleaning"), "Choose a maintenance type"),
        (dict(planned_start=None), "start and end are required"),
        (dict(technician_id="member"), "technician must be an active staff member"),
        (dict(technician_id="other_org"), "technician must be an active staff member"),
    ],
)
def test_schedule_rule_violations(cur, world, kwargs, message):
    if kwargs.get("technician_id") == "member":
        kwargs["technician_id"] = world["m1"]
    if kwargs.get("technician_id") == "other_org":
        kwargs["technician_id"] = world["manager_b"]
    with pytest.raises(RuleViolation, match=message):
        schedule(cur, world, **kwargs)


def test_schedule_time_rules(cur, world):
    s = world["day"](3)
    with pytest.raises(RuleViolation, match="end must be after"):
        schedule(cur, world, start=s, end=s)
    with pytest.raises(RuleViolation, match="must end in the future"):
        schedule(cur, world, start=world["day"](-3), end=world["day"](-3) + timedelta(hours=2))


def test_schedule_rejects_retired_item_and_other_organization(cur, world):
    q.retire_equipment(cur, world["org_a"], world["camera1"])
    with pytest.raises(RuleViolation, match="retired item"):
        schedule(cur, world)
    assert q.schedule_maintenance(cur, world["org_b"], world["laser1"], "repair",
                                  world["day"](3), world["day"](3) + timedelta(hours=1)) is None


def test_schedule_rejects_overlap_but_allows_adjacent_periods(cur, world):
    first = schedule(cur, world)
    with pytest.raises(RuleViolation, match="Another maintenance period"):
        schedule(cur, world, start=first["planned_start"] + timedelta(hours=1))
    adjacent = schedule(cur, world, start=first["planned_end"])
    assert adjacent["status"] == "planned"
    # a cancelled period no longer blocks
    q.cancel_maintenance(cur, world["org_a"], first["maintenance_id"])
    assert schedule(cur, world, start=first["planned_start"])["status"] == "planned"


# ============================ Q-02 conflicting reservations ===============================

def test_q02_lists_overlapping_active_reservations_with_member(cur, world):
    day5 = world["day"](5)                               # r_m1_future: laser1 10:00-12:00 (m1)
    rec = schedule(cur, world, eq="laser1", start=day5 - timedelta(hours=1), end=day5 + timedelta(hours=1))
    rows = q.conflicting_reservations(cur, world["org_a"], rec["maintenance_id"])
    assert [r["reservation_id"] for r in rows] == [world["r_m1_future"]]
    assert rows[0]["full_name"] == "M1" and rows[0]["email"] == "m1@a.test"


def test_q02_edges_and_status_filter(cur, world):
    day5 = world["day"](5)
    # starts exactly when the reservation ends -> no conflict
    rec = schedule(cur, world, eq="laser1", start=day5 + timedelta(hours=2), end=day5 + timedelta(hours=4))
    assert q.conflicting_reservations(cur, world["org_a"], rec["maintenance_id"]) == []
    # a cancelled reservation is not a conflict
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (world["r_m1_future"],))
    rec2 = schedule(cur, world, eq="laser1", start=day5 - timedelta(hours=3), end=day5 + timedelta(hours=1))
    assert q.conflicting_reservations(cur, world["org_a"], rec2["maintenance_id"]) == []


def test_q02_spanning_period_finds_several_and_other_org_sees_none(cur, world):
    rec = schedule(cur, world, eq="laser1", start=world["day"](4), end=world["day"](7))
    rows = q.conflicting_reservations(cur, world["org_a"], rec["maintenance_id"])
    assert [r["reservation_id"] for r in rows] == [world["r_m1_future"], world["r_m2_future"]]
    assert q.conflicting_reservations(cur, world["org_b"], rec["maintenance_id"]) == []


# =============================== maintenance — FR-09 =====================================

def past_record(cur, w, eq="camera1", days=-3, status="planned", hours=2):
    start = w["day"](days)
    return insert_maintenance(cur, w[eq], start, start + timedelta(hours=hours), status)


def test_start_then_complete(cur, world):
    rec = past_record(cur, world)
    started = q.start_maintenance(cur, world["org_a"], rec["maintenance_id"])
    assert started["status"] == "in_progress"
    with pytest.raises(RuleViolation, match="already started"):
        q.start_maintenance(cur, world["org_a"], rec["maintenance_id"])
    done = q.complete_maintenance(cur, world["org_a"], rec["maintenance_id"],
                                  rec["planned_end"], cost=125.5, notes="Replaced lens cap")
    assert done["status"] == "completed" and float(done["cost"]) == 125.5
    assert done["actual_end"] == rec["planned_end"] and done["notes"] == "Replaced lens cap"


def test_complete_keeps_old_notes_when_none_given(cur, world):
    rec = past_record(cur, world)
    cur.execute("UPDATE maintenance_records SET notes = 'old' WHERE maintenance_id = %s", (rec["maintenance_id"],))
    done = q.complete_maintenance(cur, world["org_a"], rec["maintenance_id"], rec["planned_end"])
    assert done["notes"] == "old" and done["cost"] is None


@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(actual_end=None), "actual end is required"),
        (dict(actual_end="before"), "cannot be before the planned start"),
        (dict(actual_end="future"), "cannot be in the future"),
        (dict(cost=-5), "cost cannot be negative"),
    ],
)
def test_complete_rule_violations(cur, world, kwargs, message):
    rec = past_record(cur, world)
    if kwargs.get("actual_end") == "before":
        kwargs["actual_end"] = rec["planned_start"] - timedelta(minutes=1)
    if kwargs.get("actual_end") == "future":
        kwargs["actual_end"] = world["now"] + timedelta(days=1)
    kwargs.setdefault("actual_end", rec["planned_end"])
    with pytest.raises(RuleViolation, match=message):
        q.complete_maintenance(cur, world["org_a"], rec["maintenance_id"], **kwargs)


def test_closed_records_cannot_change_again(cur, world):
    rec = past_record(cur, world)
    q.complete_maintenance(cur, world["org_a"], rec["maintenance_id"], rec["planned_end"])
    with pytest.raises(RuleViolation, match="already completed"):
        q.complete_maintenance(cur, world["org_a"], rec["maintenance_id"], rec["planned_end"])
    with pytest.raises(RuleViolation, match="already completed"):
        q.cancel_maintenance(cur, world["org_a"], rec["maintenance_id"])
    cancelled = schedule(cur, world)
    q.cancel_maintenance(cur, world["org_a"], cancelled["maintenance_id"], notes="not needed")
    assert q.get_maintenance(cur, world["org_a"], cancelled["maintenance_id"])["notes"] == "not needed"
    with pytest.raises(RuleViolation, match="already cancelled"):
        q.start_maintenance(cur, world["org_a"], cancelled["maintenance_id"])


def test_other_organization_cannot_touch_maintenance(cur, world):
    rec = past_record(cur, world)
    mid = rec["maintenance_id"]
    assert q.get_maintenance(cur, world["org_b"], mid) is None
    assert q.complete_maintenance(cur, world["org_b"], mid, rec["planned_end"]) is None
    assert q.cancel_maintenance(cur, world["org_b"], mid) is None
    assert q.start_maintenance(cur, world["org_b"], mid) is None
    assert q.maintenance_history(cur, world["org_b"], world["camera1"]) == []


def test_history_newest_first_with_conflict_count(cur, world):
    old = past_record(cur, world, days=-30, status="completed")
    soon = schedule(cur, world, eq="laser1", start=world["day"](5) - timedelta(hours=1),
                    end=world["day"](5) + timedelta(hours=1))
    insert_maintenance(cur, world["laser1"], world["day"](-30), world["day"](-30) + timedelta(hours=2), "completed")
    rows = q.maintenance_history(cur, world["org_a"], world["laser1"])
    assert [r["maintenance_id"] for r in rows][0] == soon["maintenance_id"]
    assert rows[0]["conflict_count"] == 1 and rows[-1]["conflict_count"] == 0
    assert [r["maintenance_id"] for r in q.maintenance_history(cur, world["org_a"], world["camera1"])] == [old["maintenance_id"]]


# ============================== Q-04 maintenance due ======================================

def add_session(cur, w, reservation_id, start, hours):
    cur.execute("""INSERT INTO usage_sessions (reservation_id, checked_in_at, checked_out_at, return_condition)
                   VALUES (%s, %s, %s, 'good')
                   ON CONFLICT (reservation_id) DO UPDATE
                   SET checked_in_at = EXCLUDED.checked_in_at, checked_out_at = EXCLUDED.checked_out_at""", (reservation_id, start, start + timedelta(hours=hours)))


def test_q04_item_over_interval_is_due(cur, world):
    cur.execute("UPDATE equipment_categories SET maintenance_interval_hours = 3 WHERE category_id = %s", (world["laser"],))
    add_session(cur, world, world["r_m1_past"], world["day"](-5), 4)
    rows = q.maintenance_due(cur, world["org_a"])
    assert [(r["name"], float(r["hours_since_last"]), r["interval_hours"], r["last_maintenance"]) for r in rows] == \
           [("LAS-1", 4.0, 3, None)]


def test_q04_completed_maintenance_resets_the_counter(cur, world):
    cur.execute("UPDATE equipment_categories SET maintenance_interval_hours = 3 WHERE category_id = %s", (world["laser"],))
    add_session(cur, world, world["r_m1_past"], world["day"](-5), 4)
    maint = insert_maintenance(cur, world["laser1"], world["day"](-4), world["day"](-4) + timedelta(hours=2), "completed")
    cur.execute("UPDATE maintenance_records SET actual_end = planned_end WHERE maintenance_id = %s", (maint["maintenance_id"],))
    assert q.maintenance_due(cur, world["org_a"]) == []
    # usage after the maintenance counts again
    add_session(cur, world, world["r_m1_future"], world["day"](-3), 5)
    rows = q.maintenance_due(cur, world["org_a"])
    assert len(rows) == 1 and float(rows[0]["hours_since_last"]) == 5.0 and rows[0]["last_maintenance"] is not None


def test_q04_skips_null_interval_exactly_at_interval_retired_and_open_sessions(cur, world):
    add_session(cur, world, world["r_m1_past"], world["day"](-5), 4)
    assert q.maintenance_due(cur, world["org_a"]) == []                                    # interval is NULL
    cur.execute("UPDATE equipment_categories SET maintenance_interval_hours = 4 WHERE category_id = %s", (world["laser"],))
    assert q.maintenance_due(cur, world["org_a"]) == []                                    # 4 h is not > 4 h
    cur.execute("UPDATE equipment_categories SET maintenance_interval_hours = 3 WHERE category_id = %s", (world["laser"],))
    cur.execute("UPDATE usage_sessions SET checked_out_at = NULL, return_condition = NULL")  # still checked in
    assert q.maintenance_due(cur, world["org_a"]) == []
    cur.execute("UPDATE usage_sessions SET checked_out_at = checked_in_at + INTERVAL '4 hours', return_condition = 'good'")
    assert len(q.maintenance_due(cur, world["org_a"])) == 1
    q.retire_equipment(cur, world["org_a"], world["laser1"])
    assert q.maintenance_due(cur, world["org_a"]) == []                                    # retired


def test_q04_is_scoped_to_the_organization(cur, world):
    cur.execute("UPDATE equipment_categories SET maintenance_interval_hours = 1")
    add_session(cur, world, world["r_m1_past"], world["day"](-5), 4)
    assert len(q.maintenance_due(cur, world["org_a"])) == 1
    assert q.maintenance_due(cur, world["org_b"]) == []
