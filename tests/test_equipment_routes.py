"""Flask routes of the equipment module (owner: Abdullah): roles, organization isolation, CRUD."""
from datetime import timedelta

from app.equipment import queries as q


def row(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchone()


def location_of(cur, org_id):
    return row(cur, "SELECT location_id FROM locations WHERE organization_id = %s", (org_id,))["location_id"]


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def item_form(cur, w, **kw):
    data = {"name": "Tripod", "model": "Manfrotto", "serial_no": "TRI-1", "status": "available",
            "category_id": w["camera"], "location_id": location_of(cur, w["org_a"]), "purchase_date": ""}
    data.update(kw)
    return data


def make_record(cur, conn, w, eq="camera1", days=-3, status="planned"):
    start = w["day"](days)
    r = row(cur, """INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end, status)
                    VALUES (%s, 'repair', %s, %s, %s) RETURNING maintenance_id""",
            (w[eq], start, start + timedelta(hours=2), status))
    conn.commit()
    return r["maintenance_id"]


# ---------------------------------------- access ------------------------------------------

def test_anonymous_is_redirected_to_login(client, world):
    for url in ["/equipment/", "/equipment/new", "/equipment/due", f"/equipment/{world['camera1']}/maintenance"]:
        resp = client.get(url)
        assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"], url


def test_member_gets_403_everywhere(client, login, world, cur, conn):
    mid = make_record(cur, conn, world)
    login(client, world["m1"])
    eq = world["camera1"]
    for url in ["/equipment/", "/equipment/new", "/equipment/due", f"/equipment/{eq}/edit",
                f"/equipment/{eq}/maintenance", f"/equipment/{eq}/maintenance/new",
                f"/equipment/maintenance/{mid}/conflicts", f"/equipment/maintenance/{mid}/complete"]:
        assert client.get(url).status_code == 403, url
    for url in [f"/equipment/{eq}/retire", f"/equipment/{eq}/delete",
                f"/equipment/maintenance/{mid}/start", f"/equipment/maintenance/{mid}/cancel"]:
        assert client.post(url).status_code == 403, url


def test_staff_pages_load(client, login, world, cur, conn):
    mid = make_record(cur, conn, world)
    eq = world["camera1"]
    for staff in ("manager_a", "admin_a"):
        login(client, world[staff])
        for url in ["/equipment/", "/equipment/new", "/equipment/due", f"/equipment/{eq}/edit",
                    f"/equipment/{eq}/maintenance", f"/equipment/maintenance/{mid}/conflicts",
                    f"/equipment/maintenance/{mid}/complete"]:
            assert client.get(url).status_code == 200, (staff, url)


def test_only_lab_manager_schedules_maintenance(client, login, world):
    url = f"/equipment/{world['camera1']}/maintenance/new"
    login(client, world["admin_a"])
    assert client.get(url).status_code == 403
    login(client, world["manager_a"])
    assert client.get(url).status_code == 200


def test_other_organization_is_404(client, login, world, cur, conn):
    mid = make_record(cur, conn, world)
    login(client, world["manager_b"])
    eq = world["camera1"]
    for url in [f"/equipment/{eq}/edit", f"/equipment/{eq}/maintenance", f"/equipment/{eq}/maintenance/new",
                f"/equipment/maintenance/{mid}/conflicts", f"/equipment/maintenance/{mid}/complete"]:
        assert client.get(url).status_code == 404, url
    for url in [f"/equipment/{eq}/retire", f"/equipment/{eq}/delete",
                f"/equipment/maintenance/{mid}/start", f"/equipment/maintenance/{mid}/cancel"]:
        assert client.post(url).status_code == 404, url
    assert "CAM-1" not in client.get("/equipment/").get_data(as_text=True)


# ------------------------------------- equipment CRUD --------------------------------------

def test_list_shows_only_own_items_and_filters(client, login, world):
    login(client, world["manager_a"])
    html = client.get("/equipment/").get_data(as_text=True)
    assert "LAS-1" in html and "CAM-1" in html and "PRN-1" not in html
    html = client.get(f"/equipment/?category_id={world['laser']}").get_data(as_text=True)
    assert "LAS-1" in html and "CAM-1" not in html


def test_create_edit_retire_delete_through_flask(client, login, world, conn, cur):
    login(client, world["manager_a"])
    resp = client.post("/equipment/new", data=item_form(cur, world))
    assert resp.status_code == 302
    conn.rollback()
    item = row(cur, "SELECT * FROM equipment WHERE serial_no = 'TRI-1'")
    assert item["name"] == "Tripod" and item["status"] == "available"
    eid = item["equipment_id"]

    resp = client.post(f"/equipment/{eid}/edit", data=item_form(cur, world, name="Tripod XL", status="out_of_service"))
    assert resp.status_code == 302
    conn.rollback()
    assert row(cur, "SELECT name, status FROM equipment WHERE equipment_id = %s", (eid,)) == \
           {"name": "Tripod XL", "status": "out_of_service"}

    assert client.post(f"/equipment/{eid}/retire").status_code == 302
    conn.rollback()
    assert row(cur, "SELECT status FROM equipment WHERE equipment_id = %s", (eid,))["status"] == "retired"

    assert client.post(f"/equipment/{eid}/delete").status_code == 302
    conn.rollback()
    assert row(cur, "SELECT COUNT(*) AS n FROM equipment WHERE equipment_id = %s", (eid,))["n"] == 0


def test_create_validation_errors_are_flashed(client, login, world, cur, conn):
    login(client, world["manager_a"])
    resp = client.post("/equipment/new", data=item_form(cur, world, serial_no="CAM-1"))
    assert resp.status_code == 200 and "already used by another item" in resp.get_data(as_text=True)
    resp = client.post("/equipment/new", data=item_form(cur, world, category_id=world["printer_b"]))
    assert "category does not belong to your organization" in resp.get_data(as_text=True)
    resp = client.post("/equipment/new", data=item_form(cur, world, purchase_date="31-02-2026"))
    assert "not a valid date" in resp.get_data(as_text=True)
    conn.rollback()
    assert row(cur, "SELECT COUNT(*) AS n FROM equipment")["n"] == 3  # nothing was inserted


def test_delete_item_with_history_is_refused(client, login, world, conn, cur):
    login(client, world["manager_a"])
    resp = client.post(f"/equipment/{world['laser1']}/delete", follow_redirects=True)
    assert "Retire it instead" in resp.get_data(as_text=True)
    conn.rollback()
    assert row(cur, "SELECT COUNT(*) AS n FROM equipment WHERE equipment_id = %s", (world["laser1"],))["n"] == 1


def test_retire_warns_about_open_reservations(client, login, world):
    login(client, world["manager_a"])
    resp = client.post(f"/equipment/{world['laser1']}/retire", follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert "retired" in html and "2 active reservation(s)" in html


# --------------------------------------- maintenance ---------------------------------------

def test_schedule_through_flask_lists_conflicts(client, login, world, conn, cur):
    login(client, world["manager_a"])
    day5 = world["day"](5)
    resp = client.post(f"/equipment/{world['laser1']}/maintenance/new", follow_redirects=True, data={
        "type": "calibration", "planned_start": fmt(day5 - timedelta(hours=1)),
        "planned_end": fmt(day5 + timedelta(hours=1)), "technician_id": world["manager_a"], "notes": "Mirror alignment"})
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200 and "1 existing reservation(s) overlap" in html
    assert "m1@a.test" in html and f"#{world['r_m1_future']}" in html and "SELECT" not in html
    conn.rollback()
    rec = row(cur, "SELECT * FROM maintenance_records WHERE notes = 'Mirror alignment'")
    assert rec["status"] == "planned" and rec["technician_id"] == world["manager_a"]


def test_schedule_without_conflicts_and_with_errors(client, login, world, conn, cur):
    login(client, world["manager_a"])
    url = f"/equipment/{world['camera1']}/maintenance/new"
    day = world["day"](20)
    ok = client.post(url, follow_redirects=True, data={"type": "preventive", "planned_start": fmt(day),
                                                        "planned_end": fmt(day + timedelta(hours=2))})
    assert "No reservation conflicts" in ok.get_data(as_text=True)
    overlap = client.post(url, data={"type": "repair", "planned_start": fmt(day + timedelta(hours=1)),
                                     "planned_end": fmt(day + timedelta(hours=3))})
    assert overlap.status_code == 200 and "Another maintenance period" in overlap.get_data(as_text=True)
    bad = client.post(url, data={"type": "repair", "planned_start": "yesterday", "planned_end": ""})
    assert "not a valid date and time" in bad.get_data(as_text=True)
    conn.rollback()
    assert row(cur, "SELECT COUNT(*) AS n FROM maintenance_records")["n"] == 1


def test_start_complete_cancel_through_flask(client, login, world, conn, cur):
    login(client, world["manager_a"])
    a = make_record(cur, conn, world, days=-3)
    b = make_record(cur, conn, world, eq="laser1", days=-2)

    assert client.post(f"/equipment/maintenance/{a}/start").status_code == 302
    conn.rollback()
    assert row(cur, "SELECT status FROM maintenance_records WHERE maintenance_id = %s", (a,))["status"] == "in_progress"

    end = world["day"](-3) + timedelta(hours=2)
    resp = client.post(f"/equipment/maintenance/{a}/complete",
                       data={"actual_end": fmt(end), "cost": "249,90", "notes": "Done"})
    assert resp.status_code == 302
    conn.rollback()
    done = row(cur, "SELECT status, cost, notes, actual_end FROM maintenance_records WHERE maintenance_id = %s", (a,))
    assert done["status"] == "completed" and float(done["cost"]) == 249.90 and done["actual_end"] == end

    assert client.post(f"/equipment/maintenance/{b}/cancel", data={"notes": "No longer needed"}).status_code == 302
    conn.rollback()
    assert row(cur, "SELECT status FROM maintenance_records WHERE maintenance_id = %s", (b,))["status"] == "cancelled"


def test_complete_errors_and_closed_records(client, login, world, conn, cur):
    login(client, world["manager_a"])
    a = make_record(cur, conn, world, days=-3)
    url = f"/equipment/maintenance/{a}/complete"
    early = fmt(world["day"](-3) - timedelta(hours=1))
    assert "cannot be before the planned start" in client.post(url, data={"actual_end": early}).get_data(as_text=True)
    ok_end = fmt(world["day"](-3) + timedelta(hours=1))
    assert "not a valid cost" in client.post(url, data={"actual_end": ok_end, "cost": "abc"}).get_data(as_text=True)
    assert "cost cannot be negative" in client.post(url, data={"actual_end": ok_end, "cost": "-4"}).get_data(as_text=True)
    assert client.post(url, data={"actual_end": ok_end}).status_code == 302
    again = client.post(f"/equipment/maintenance/{a}/cancel", follow_redirects=True)
    assert "already completed" in again.get_data(as_text=True)


def test_history_page_and_due_page(client, login, world, conn, cur):
    login(client, world["admin_a"])                                   # admin may view, complete, cancel
    make_record(cur, conn, world, days=-3)
    html = client.get(f"/equipment/{world['camera1']}/maintenance").get_data(as_text=True)
    assert "Maintenance history" in html and "Complete" in html and "Schedule maintenance" not in html
    cur.execute("UPDATE equipment_categories SET maintenance_interval_hours = 1 WHERE category_id = %s", (world["laser"],))
    cur.execute("""INSERT INTO usage_sessions (reservation_id, checked_in_at, checked_out_at, return_condition)
                   VALUES (%s, %s, %s, 'good')
                   ON CONFLICT (reservation_id) DO UPDATE
                   SET checked_in_at = EXCLUDED.checked_in_at, checked_out_at = EXCLUDED.checked_out_at""", (world["r_m1_past"], world["day"](-5), world["day"](-5) + timedelta(hours=2)))
    conn.commit()
    html = client.get("/equipment/due").get_data(as_text=True)
    assert "LAS-1" in html and "SQL used" not in html
    assert "1 item(s) are due for maintenance" in client.get("/equipment/").get_data(as_text=True)


def test_equipment_module_exposes_the_interface_for_malek(cur, world):
    s = world["day"](3)
    assert q.is_under_maintenance(cur, world["camera1"], s, s + timedelta(hours=1)) is False
