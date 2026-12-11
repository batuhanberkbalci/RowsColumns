"""Flask routes of the reservations module (owner: Malek): booking, cancel, check-in/out, roles."""
from datetime import datetime, time, timedelta


def at(w, days, hour):
    return datetime.combine(w["today"] + timedelta(days=days), time(hour))


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def html(resp):
    return resp.get_data(as_text=True)


def status_of(conn, cur, rid):
    conn.rollback()
    cur.execute("SELECT status FROM reservations WHERE reservation_id = %s", (rid,))
    return cur.fetchone()["status"]


def test_anonymous_redirected(client, world):
    for url in ["/reservations/", "/reservations/new", "/reservations/usage", "/reservations/manage"]:
        assert client.get(url).status_code == 302, url


def test_member_pages_and_staff_only_pages(client, login, world):
    login(client, world["m1"])
    for url in ["/reservations/", "/reservations/new", "/reservations/usage"]:
        assert client.get(url).status_code == 200, url
    for url in ["/reservations/manage", "/reservations/utilization", f"/reservations/{world['r_m1_future']}/check-out"]:
        assert client.get(url).status_code == 403, url
    assert client.post(f"/reservations/{world['r_m1_future']}/check-in").status_code == 403
    assert client.post(f"/reservations/{world['r_m1_future']}/no-show").status_code == 403


def test_book_through_flask(client, login, world, conn, cur):
    login(client, world["m2"])
    start = at(world, 3, 14)
    resp = client.post("/reservations/new", data={"equipment_id": world["camera1"], "start_time": fmt(start),
                                                   "end_time": fmt(start + timedelta(hours=1)), "purpose": "Shoot"})
    assert resp.status_code == 302
    conn.rollback()
    cur.execute("SELECT status, purpose FROM reservations WHERE start_time = %s", (start,))
    assert cur.fetchone() == {"status": "booked", "purpose": "Shoot"}
    page = html(client.get("/reservations/"))
    assert "CAM-1" in page and "Reschedule" in page


def test_booking_errors_are_shown_and_nothing_is_inserted(client, login, world, conn, cur):
    login(client, world["m1"])
    start = at(world, 5, 10)  # laser1 is booked by m1 at this time and m1 has no certificate
    cases = [
        ({"equipment_id": world["camera1"], "start_time": "garbage", "end_time": fmt(start)}, "not a valid date"),
        ({"equipment_id": "", "start_time": fmt(start), "end_time": fmt(start)}, "Choose an item"),
        ({"equipment_id": "abc", "start_time": fmt(start), "end_time": fmt(start)}, "whole number"),
        ({"equipment_id": world["camera1"], "start_time": fmt(start), "end_time": fmt(start)}, "after the start"),
        ({"equipment_id": world["printer1"], "start_time": fmt(start), "end_time": fmt(start + timedelta(hours=1))},
         "does not exist in your organization"),
        ({"equipment_id": world["laser1"], "start_time": fmt(start), "end_time": fmt(start + timedelta(hours=1))},
         "already booked"),
        ({"equipment_id": world["laser1"], "start_time": fmt(at(world, 3, 10)), "end_time": fmt(at(world, 3, 11))},
         "training certificate"),
    ]
    conn.rollback()
    cur.execute("SELECT COUNT(*) AS n FROM reservations")
    before = cur.fetchone()["n"]
    for data, message in cases:
        resp = client.post("/reservations/new", data=data)
        assert resp.status_code == 200 and message in html(resp), message
    conn.rollback()
    cur.execute("SELECT COUNT(*) AS n FROM reservations")
    assert cur.fetchone()["n"] == before


def test_reschedule_and_cancel_through_flask(client, login, world, conn, cur):
    login(client, world["m2"])
    rid = world["r_m2_camera"]
    assert client.get(f"/reservations/{rid}/reschedule").status_code == 200
    resp = client.post(f"/reservations/{rid}/reschedule",
                       data={"start_time": fmt(at(world, 8, 13)), "end_time": fmt(at(world, 8, 15))})
    assert resp.status_code == 302
    conn.rollback()
    cur.execute("SELECT start_time FROM reservations WHERE reservation_id = %s", (rid,))
    assert cur.fetchone()["start_time"] == at(world, 8, 13)
    client.post(f"/reservations/{rid}/cancel")
    assert status_of(conn, cur, rid) == "cancelled"
    # someone else's reservation
    assert client.get(f"/reservations/{world['r_m1_future']}/reschedule").status_code == 403
    resp = client.post(f"/reservations/{world['r_m1_future']}/cancel", follow_redirects=True)
    assert "not yours" in html(resp)
    assert status_of(conn, cur, world["r_m1_future"]) == "booked"


def test_other_organization_reservation_is_404(client, login, world):
    login(client, world["mb"])
    assert client.get(f"/reservations/{world['r_m1_future']}/reschedule").status_code == 404
    assert client.post(f"/reservations/{world['r_m1_future']}/cancel").status_code == 404
    login(client, world["manager_b"])
    for action in ("check-in", "no-show"):
        assert client.post(f"/reservations/{world['r_m1_future']}/{action}").status_code == 404
    assert client.get(f"/reservations/{world['r_m1_future']}/check-out").status_code == 404


def test_check_in_check_out_and_penalty_suggestion(client, login, world, conn, cur):
    s = world["now"] - timedelta(hours=3)
    cur.execute("""INSERT INTO reservations (user_id, equipment_id, start_time, end_time)
                   VALUES (%s, %s, %s, %s) RETURNING reservation_id""",
                (world["m2"], world["camera1"], s, s + timedelta(hours=4)))
    rid = cur.fetchone()["reservation_id"]
    conn.commit()
    login(client, world["manager_a"])
    assert f"#{rid}" not in html(client.get("/reservations/manage?status=completed"))
    client.post(f"/reservations/{rid}/check-in")
    assert status_of(conn, cur, rid) == "checked_in"
    assert "Only booked" in html(client.post(f"/reservations/{rid}/check-in", follow_redirects=True))
    cur.execute("UPDATE usage_sessions SET checked_in_at = %s WHERE reservation_id = %s", (s, rid))  # pretend: 3 h ago
    conn.commit()
    assert client.get(f"/reservations/{rid}/check-out").status_code == 200
    assert "condition" in html(client.post(f"/reservations/{rid}/check-out", data={"return_condition": "melted"}))
    resp = client.post(f"/reservations/{rid}/check-out", data={"return_condition": "damaged", "notes": "cracked lens"})
    assert resp.status_code == 302 and "penalty_reason=damage" in resp.headers["Location"]
    assert status_of(conn, cur, rid) == "completed"
    page = html(client.get(resp.headers["Location"]))
    assert "Record a penalty" in page and f"reservation_id={rid}" in page
    usage = html(client.get(f"/reservations/usage?user_id={world['m2']}"))
    assert "damaged" in usage


def test_no_show_through_flask(client, login, world, conn, cur):
    s = world["now"] - timedelta(minutes=30)
    cur.execute("""INSERT INTO reservations (user_id, equipment_id, start_time, end_time)
                   VALUES (%s, %s, %s, %s) RETURNING reservation_id""",
                (world["m2"], world["camera1"], s, s + timedelta(hours=1)))
    rid = cur.fetchone()["reservation_id"]
    conn.commit()
    login(client, world["admin_a"])
    client.post(f"/reservations/{rid}/no-show")
    assert status_of(conn, cur, rid) == "no_show"


def test_member_usage_page_shows_only_own_sessions(client, login, world):
    login(client, world["m2"])
    page = html(client.get(f"/reservations/usage?user_id={world['m1']}"))  # the filter is ignored for members
    assert f"#{world['r_m1_past']}" not in page
    login(client, world["m1"])
    assert f"#{world['r_m1_past']}" in html(client.get("/reservations/usage"))


def test_utilization_page(client, login, world):
    login(client, world["manager_a"])
    page = html(client.get("/reservations/utilization"))
    assert "Q-05" in page and "RANK() OVER" in page and "LAS-1" in page


def test_admin_delete_reservation_history_is_refused_by_the_database(client, login, world, conn, cur):
    """A delete button exists for every reservation; the DB trigger refuses to delete used ones."""
    login(client, world["admin_a"])
    page = html(client.get("/reservations/manage?all=1"))
    assert f"/reservations/{world['r_m1_past']}/delete" in page
    resp = client.post(f"/reservations/{world['r_m1_past']}/delete", follow_redirects=True)
    assert "database refuses to delete it" in html(resp)
    conn.rollback()
    cur.execute("SELECT COUNT(*) AS n FROM reservations WHERE reservation_id = %s", (world["r_m1_past"],))
    assert cur.fetchone()["n"] == 1
    client.post(f"/reservations/{world['r_m2_camera']}/delete")           # booked: can be removed
    conn.rollback()
    cur.execute("SELECT COUNT(*) AS n FROM reservations WHERE reservation_id = %s", (world["r_m2_camera"],))
    assert cur.fetchone()["n"] == 0
    login(client, world["manager_a"])
    assert client.post(f"/reservations/{world['r_m2_future']}/delete").status_code == 403
    login(client, world["admin_b"])
    assert client.post(f"/reservations/{world['r_m2_future']}/delete").status_code == 404


def test_manage_page_defaults_to_upcoming(client, login, world):
    login(client, world["manager_a"])
    assert f"<td>{world['r_m1_past']}</td>" not in html(client.get("/reservations/manage"))
    assert f"<td>{world['r_m1_future']}</td>" in html(client.get("/reservations/manage"))
    assert f"<td>{world['r_m1_past']}</td>" in html(client.get("/reservations/manage?all=1"))
