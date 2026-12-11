"""Locations (FR-04) and categories (FR-05) — owner: İsmail. Schema constraints and Flask CRUD."""
import pytest
from psycopg2 import errors


def expect_error(conn, cur, exc, sql, params=()):
    with pytest.raises(exc):
        cur.execute(sql, params)
    conn.rollback()


def html(resp):
    return resp.get_data(as_text=True)


def scalar(conn, cur, sql, params=()):
    conn.rollback()
    cur.execute(sql, params)
    return list(cur.fetchone().values())[0]


INSERT_LOC = """INSERT INTO locations (organization_id, manager_id, name, address, opening_time, closing_time)
                VALUES (%s, %s, %s, %s, %s, %s)"""
INSERT_CAT = """INSERT INTO equipment_categories (organization_id, name, max_session_hours, requires_training,
                maintenance_interval_hours) VALUES (%s, %s, %s, %s, %s)"""


# ------------------------------------------ schema ----------------------------------------

def test_location_constraints(conn, cur, world):
    expect_error(conn, cur, errors.UniqueViolation, INSERT_LOC, (world["org_a"], None, "Lab", "x", "09:00", "17:00"))
    cur.execute(INSERT_LOC, (world["org_a"], None, "Lab 2", "x", "09:00", "17:00"))
    expect_error(conn, cur, errors.CheckViolation, INSERT_LOC, (world["org_a"], None, "Night", "x", "18:00", "09:00"))
    expect_error(conn, cur, errors.CheckViolation, INSERT_LOC, (world["org_a"], None, "Zero", "x", "09:00", "09:00"))
    expect_error(conn, cur, errors.NotNullViolation, INSERT_LOC, (world["org_a"], None, "NoAddr", None, "09:00", "17:00"))
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_LOC, (world["org_a"], 9999, "Bad mgr", "x", "09:00", "17:00"))
    cur.execute(INSERT_LOC, (world["org_a"], None, "Lab 2", "x", "09:00", "17:00"))
    cur.execute(INSERT_LOC, (world["org_b"], None, "Lab 2", "x", "09:00", "17:00"))  # same name, other org


def test_category_constraints(conn, cur, world):
    expect_error(conn, cur, errors.UniqueViolation, INSERT_CAT, (world["org_a"], "Camera", 2, False, None))
    expect_error(conn, cur, errors.CheckViolation, INSERT_CAT, (world["org_a"], "Zero", 0, False, None))
    expect_error(conn, cur, errors.CheckViolation, INSERT_CAT, (world["org_a"], "Neg", 2, False, -5))
    expect_error(conn, cur, errors.CheckViolation, INSERT_CAT, (world["org_a"], "Zero int", 2, False, 0))
    cur.execute(INSERT_CAT, (world["org_b"], "Camera", 2, False, None))  # same name, other org
    cur.execute(INSERT_CAT, (world["org_a"], "No interval", 2, False, None))


def test_location_and_category_with_equipment_cannot_be_deleted(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM locations WHERE organization_id = %s", (world["org_a"],))
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM equipment_categories WHERE category_id = %s",
                 (world["camera"],))


def test_deleting_empty_category_cascades_its_certificates(conn, cur, world):
    cur.execute(INSERT_CAT + " RETURNING category_id", (world["org_a"], "Welder", 2, True, None))
    cid = cur.fetchone()["category_id"]
    cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s)", (world["m1"], cid))
    cur.execute("DELETE FROM equipment_categories WHERE category_id = %s", (cid,))
    cur.execute("SELECT COUNT(*) AS n FROM user_certifications WHERE category_id = %s", (cid,))
    assert cur.fetchone()["n"] == 0


# ------------------------------------- locations routes -----------------------------------

LOC = {"name": "New Lab", "address": "Room 9", "opening_time": "09:00", "closing_time": "17:00"}


def test_location_access(client, login, world):
    login(client, world["m1"])
    assert client.get("/locations/").status_code == 200
    assert client.get("/locations/new").status_code == 403
    login(client, world["manager_a"])
    assert client.post("/locations/new", data=LOC).status_code == 403
    login(client, world["admin_b"])
    cur_loc = 1  # org A's location
    assert client.get(f"/locations/{cur_loc}/edit").status_code == 404
    assert client.post(f"/locations/{cur_loc}/delete").status_code == 404


def test_location_crud_and_validation(client, login, world, conn, cur):
    login(client, world["admin_a"])
    assert client.post("/locations/new", data={**LOC, "manager_id": world["manager_a"]}).status_code == 302
    assert "already exists" in html(client.post("/locations/new", data=LOC))
    for override, message in [({"name": ""}, "Name is required"), ({"name": "x" * 101}, "at most 100"),
                              ({"address": "y" * 256}, "at most 255"),
                              ({"closing_time": "08:00"}, "Closing time must be after"),
                              ({"opening_time": "nine"}, "HH:MM"),
                              ({"manager_id": str(world["m1"])}, "must be a lab manager"),        # a member
                              ({"manager_id": str(world["manager_b"])}, "must be a lab manager"),  # other org
                              ({"manager_id": "abc"}, "Invalid manager")]:
        resp = client.post("/locations/new", data={**LOC, "name": "Other", **override})
        assert message in html(resp), override
    lid = scalar(conn, cur, "SELECT location_id FROM locations WHERE name = 'New Lab'")
    assert client.post(f"/locations/{lid}/edit", data={**LOC, "name": "Renamed"}).status_code == 302
    assert scalar(conn, cur, "SELECT name FROM locations WHERE location_id = %s", (lid,)) == "Renamed"
    assert client.post(f"/locations/{lid}/delete").status_code == 302
    assert scalar(conn, cur, "SELECT COUNT(*) FROM locations WHERE location_id = %s", (lid,)) == 0
    # the world location still houses equipment
    resp = client.post("/locations/1/delete", follow_redirects=True)
    assert "equipment is still housed" in html(resp)
    assert scalar(conn, cur, "SELECT COUNT(*) FROM locations WHERE location_id = 1") == 1


# ------------------------------------ categories routes -----------------------------------

CAT = {"name": "Drone", "max_session_hours": "3", "maintenance_interval_hours": "50", "requires_training": "on"}


def test_category_crud_validation_and_roles(client, login, world, conn, cur):
    login(client, world["m1"])
    assert client.post("/categories/new", data=CAT).status_code == 403
    login(client, world["manager_a"])                       # lab managers manage categories too (FR-05)
    assert client.post("/categories/new", data=CAT).status_code == 302
    assert "already exists" in html(client.post("/categories/new", data=CAT))
    for override, message in [({"max_session_hours": "0"}, "greater than 0"), ({"max_session_hours": "-1"}, "greater than 0"),
                              ({"max_session_hours": "x"}, "whole number"), ({"max_session_hours": ""}, "is required"),
                              ({"max_session_hours": "99999999999"}, "at most 24"),
                              ({"maintenance_interval_hours": "0"}, "greater than 0"),
                              ({"name": ""}, "Name is required"), ({"name": "n" * 81}, "at most 80")]:
        assert message in html(client.post("/categories/new", data={**CAT, "name": "Other", **override}
                                           if "name" not in override else {**CAT, **override})), override
    cid = scalar(conn, cur, "SELECT category_id FROM equipment_categories WHERE name = 'Drone'")
    assert scalar(conn, cur, "SELECT requires_training FROM equipment_categories WHERE category_id = %s", (cid,)) is True
    assert client.post(f"/categories/{cid}/edit", data={**CAT, "name": "Drone XL", "maintenance_interval_hours": ""}).status_code == 302
    assert scalar(conn, cur, "SELECT maintenance_interval_hours FROM equipment_categories WHERE category_id = %s", (cid,)) is None
    assert client.post(f"/categories/{cid}/delete").status_code == 302
    resp = client.post(f"/categories/{world['camera']}/delete", follow_redirects=True)
    assert "equipment still uses this category" in html(resp)
    login(client, world["manager_b"])
    assert client.post(f"/categories/{world['camera']}/delete").status_code == 404
