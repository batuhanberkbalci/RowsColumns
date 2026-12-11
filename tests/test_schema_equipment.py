"""Schema-level integrity constraints of equipment and maintenance_records (owner: Abdullah).

Each test performs the SQL operation directly and checks that PostgreSQL itself accepts or
rejects it. These are the "Integrity Constraint Verification" cases of the M3 report (3.3).
"""
from datetime import timedelta

import pytest
from psycopg2 import errors


def expect_error(conn, cur, exc, sql, params=()):
    with pytest.raises(exc):
        cur.execute(sql, params)
    conn.rollback()


def location_of(cur, org_id):
    cur.execute("SELECT location_id FROM locations WHERE organization_id = %s", (org_id,))
    return cur.fetchone()["location_id"]


INSERT_ITEM = """INSERT INTO equipment (category_id, location_id, name, model, serial_no, status, purchase_date)
                 VALUES (%s, %s, %s, %s, %s, %s, %s)"""
INSERT_MAINT = """INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end, status, cost)
                  VALUES (%s, %s, %s, %s, %s, %s)"""


# ---------------------------------------- equipment ------------------------------------------

def test_equipment_defaults(conn, cur, world):
    cur.execute("INSERT INTO equipment (category_id, location_id, name, serial_no) VALUES (%s, %s, 'X', 'S-1') RETURNING *",
                (world["camera"], location_of(cur, world["org_a"])))
    row = cur.fetchone()
    assert row["status"] == "available" and row["model"] is None and row["purchase_date"] is None
    assert row["equipment_id"] is not None  # SERIAL primary key


def test_equipment_serial_no_is_unique(conn, cur, world):
    loc = location_of(cur, world["org_a"])
    expect_error(conn, cur, errors.UniqueViolation, INSERT_ITEM,
                 (world["camera"], loc, "Duplicate", None, "CAM-1", "available", None))


def test_equipment_status_check(conn, cur, world):
    loc = location_of(cur, world["org_a"])
    expect_error(conn, cur, errors.CheckViolation, INSERT_ITEM,
                 (world["camera"], loc, "Bad", None, "S-2", "broken", None))


def test_equipment_not_null_columns(conn, cur, world):
    loc = location_of(cur, world["org_a"])
    expect_error(conn, cur, errors.NotNullViolation, INSERT_ITEM,
                 (world["camera"], loc, None, None, "S-3", "available", None))
    expect_error(conn, cur, errors.NotNullViolation, INSERT_ITEM,
                 (world["camera"], loc, "N", None, None, "available", None))


def test_equipment_fk_rejects_unknown_category_and_location(conn, cur, world):
    loc = location_of(cur, world["org_a"])
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_ITEM,
                 (99999, loc, "N", None, "S-4", "available", None))
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_ITEM,
                 (world["camera"], 99999, "N", None, "S-5", "available", None))


def test_category_and_location_with_items_cannot_be_deleted(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation,
                 "DELETE FROM equipment_categories WHERE category_id = %s", (world["camera"],))
    expect_error(conn, cur, errors.ForeignKeyViolation,
                 "DELETE FROM locations WHERE location_id = %s", (location_of(cur, world["org_a"]),))


def test_item_with_reservation_cannot_be_deleted(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation,
                 "DELETE FROM equipment WHERE equipment_id = %s", (world["laser1"],))


# ------------------------------------ maintenance_records ------------------------------------

def test_maintenance_defaults(conn, cur, world):
    s = world["day"](3)
    cur.execute("""INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end)
                   VALUES (%s, 'repair', %s, %s) RETURNING *""", (world["camera1"], s, s + timedelta(hours=2)))
    row = cur.fetchone()
    assert row["status"] == "planned" and row["actual_end"] is None and row["cost"] is None
    assert row["technician_id"] is None


def test_maintenance_end_must_be_after_start(conn, cur, world):
    s = world["day"](3)
    expect_error(conn, cur, errors.CheckViolation, INSERT_MAINT, (world["camera1"], "repair", s, s, "planned", None))
    expect_error(conn, cur, errors.CheckViolation, INSERT_MAINT,
                 (world["camera1"], "repair", s, s - timedelta(hours=1), "planned", None))


def test_maintenance_type_and_status_checks(conn, cur, world):
    s = world["day"](3)
    e = s + timedelta(hours=1)
    expect_error(conn, cur, errors.CheckViolation, INSERT_MAINT, (world["camera1"], "cleaning", s, e, "planned", None))
    expect_error(conn, cur, errors.CheckViolation, INSERT_MAINT, (world["camera1"], "repair", s, e, "paused", None))


def test_maintenance_cost_cannot_be_negative(conn, cur, world):
    # 'planned' (no actual_end needed), so only the cost CHECK can reject the row
    s = world["day"](3)
    with pytest.raises(errors.CheckViolation) as exc:
        cur.execute(INSERT_MAINT, (world["camera1"], "repair", s, s + timedelta(hours=1), "planned", -1))
    conn.rollback()
    assert exc.value.diag.constraint_name == "maintenance_records_cost_check"


INSERT_MAINT_END = """INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end, status, actual_end)
                      VALUES (%s, 'repair', %s, %s, %s, %s)"""


@pytest.mark.parametrize("status, with_actual_end", [
    ("completed", False),     # completed but no actual end
    ("planned", True),        # not completed but has an actual end
    ("in_progress", True),
    ("cancelled", True),
])
def test_maintenance_status_and_actual_end_must_agree(conn, cur, world, status, with_actual_end):
    """M2 feedback (−0.25): a 'completed' record must have actual_end, any other status must not."""
    s = world["day"](-3)
    end = s + timedelta(hours=1) if with_actual_end else None
    with pytest.raises(errors.CheckViolation) as exc:
        cur.execute(INSERT_MAINT_END, (world["camera1"], s, s + timedelta(hours=2), status, end))
    conn.rollback()
    assert exc.value.diag.constraint_name == "chk_maintenance_actual_end"


def test_maintenance_status_and_actual_end_valid_combinations(conn, cur, world):
    s = world["day"](-3)
    cur.execute(INSERT_MAINT_END, (world["camera1"], s, s + timedelta(hours=2), "completed", s + timedelta(hours=1)))
    cur.execute(INSERT_MAINT_END, (world["camera1"], s, s + timedelta(hours=2), "cancelled", None))
    conn.rollback()


def test_completing_without_actual_end_is_rejected_by_update(conn, cur, world):
    s = world["day"](-3)
    cur.execute(INSERT_MAINT_END + " RETURNING maintenance_id", (world["camera1"], s, s + timedelta(hours=2), "planned", None))
    mid = cur.fetchone()["maintenance_id"]
    with pytest.raises(errors.CheckViolation) as exc:
        cur.execute("UPDATE maintenance_records SET status = 'completed' WHERE maintenance_id = %s", (mid,))
    conn.rollback()
    assert exc.value.diag.constraint_name == "chk_maintenance_actual_end"


def test_actual_end_cannot_be_before_planned_start(conn, cur, world):
    s = world["day"](-3)
    with pytest.raises(errors.CheckViolation) as exc:
        cur.execute(INSERT_MAINT_END, (world["camera1"], s, s + timedelta(hours=2), "completed", s - timedelta(hours=1)))
    conn.rollback()
    assert exc.value.diag.constraint_name == "chk_maintenance_actual_after_start"


def test_maintenance_requires_existing_equipment(conn, cur, world):
    s = world["day"](3)
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_MAINT,
                 (99999, "repair", s, s + timedelta(hours=1), "planned", None))


def test_item_with_maintenance_history_cannot_be_deleted(conn, cur, world):
    s = world["day"](3)
    cur.execute(INSERT_MAINT, (world["camera1"], "repair", s, s + timedelta(hours=1), "planned", None))
    conn.commit()
    expect_error(conn, cur, errors.ForeignKeyViolation,
                 "DELETE FROM equipment WHERE equipment_id = %s", (world["camera1"],))
    cur.execute("SELECT COUNT(*) AS n FROM equipment WHERE equipment_id = %s", (world["camera1"],))
    assert cur.fetchone()["n"] == 1


def test_deleting_technician_keeps_history_set_null(conn, cur, world):
    s = world["day"](3)
    cur.execute("""INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end)
                   VALUES (%s, %s, 'repair', %s, %s) RETURNING maintenance_id""",
                (world["camera1"], world["manager_a"], s, s + timedelta(hours=1)))
    mid = cur.fetchone()["maintenance_id"]
    cur.execute("DELETE FROM users WHERE user_id = %s", (world["manager_a"],))
    cur.execute("SELECT technician_id FROM maintenance_records WHERE maintenance_id = %s", (mid,))
    assert cur.fetchone()["technician_id"] is None
    conn.rollback()


def test_nfr04_indexes_exist(cur, db_url):
    cur.execute("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
    names = {r["indexname"] for r in cur.fetchall()}
    assert {"idx_equipment_category", "idx_equipment_location", "idx_maintenance_equipment_start"} <= names
