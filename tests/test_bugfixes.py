"""Regression tests for bugs found in the full code review (December 2026).

Each test reproduces a request that used to crash (HTTP 500), store a wrong value, or redirect
to another site.
"""
from datetime import timedelta

import pytest

from app.auth_utils import safe_next


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


# ------------------------------------------------ open redirects -------------------------------

@pytest.mark.parametrize("target", ["https://evil.example.com/", "//evil.example.com", "/\\evil.example.com",
                                    "evil.example.com", "", None])
def test_safe_next_rejects_other_sites(target):
    assert safe_next(target) is None


def test_safe_next_keeps_local_paths():
    assert safe_next("/members/certifications?validity=valid") == "/members/certifications?validity=valid"


def test_revoke_certificate_does_not_redirect_to_other_site(client, login, world, conn):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s)",
                    (world["m1"], world["laser"]))
    conn.commit()
    login(client, world["manager_a"])
    resp = client.post(f"/members/certifications/{world['m1']}/{world['laser']}/revoke",
                       data={"next": "https://evil.example.com/"})
    assert resp.status_code == 302
    assert "evil.example.com" not in resp.headers["Location"]


def test_cancel_reservation_ignores_backslash_next(client, login, world):
    login(client, world["m1"])
    resp = client.post(f"/reservations/{world['r_m1_future']}/cancel", data={"next": "/\\evil.example.com"})
    assert resp.status_code == 302
    assert "evil.example.com" not in resp.headers["Location"]


# ------------------------------------------------ time zone offsets ----------------------------

def test_booking_with_utc_offset_is_a_message_not_a_crash(client, login, world):
    login(client, world["m2"])
    start = world["day"](3)
    resp = client.post("/reservations/new", data={
        "equipment_id": world["camera1"],
        "start_time": fmt(start) + "+03:00", "end_time": fmt(start + timedelta(hours=1)) + "+03:00"})
    assert resp.status_code == 200
    assert "without a time zone" in resp.get_data(as_text=True)


def test_catalog_search_with_utc_offset_is_a_message_not_a_crash(client, login, world):
    login(client, world["m2"])
    start = world["day"](3)
    resp = client.get("/catalog/search", query_string={
        "start_time": fmt(start) + "+03:00", "end_time": fmt(start + timedelta(hours=1))})
    assert resp.status_code == 200
    assert "without a time zone" in resp.get_data(as_text=True)


# ------------------------------------------------ maintenance cost -----------------------------

@pytest.mark.parametrize("cost", ["NaN", "Infinity", "-Infinity", "1e12"])
def test_maintenance_cost_must_be_a_real_amount(client, login, world, conn, cost):
    start = world["day"](-3)
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end)
                       VALUES (%s, 'repair', %s, %s) RETURNING maintenance_id""",
                    (world["camera1"], start, start + timedelta(hours=2)))
        mid = cur.fetchone()["maintenance_id"]
    conn.commit()
    login(client, world["manager_a"])
    resp = client.post(f"/equipment/maintenance/{mid}/complete",
                       data={"actual_end": fmt(start + timedelta(hours=1)), "cost": cost})
    assert resp.status_code == 200
    assert "not a valid cost" in resp.get_data(as_text=True)
    with conn.cursor() as cur:
        cur.execute("SELECT status, cost FROM maintenance_records WHERE maintenance_id = %s", (mid,))
        rec = cur.fetchone()
    assert rec["status"] == "planned" and rec["cost"] is None


# ------------------------------------------------ category form --------------------------------

def test_category_edit_keeps_edit_title_after_validation_error(client, login, world):
    login(client, world["manager_a"])
    resp = client.post(f"/categories/{world['camera']}/edit", data={"name": "", "max_session_hours": "4"})
    assert resp.status_code == 200
    assert "Edit category" in resp.get_data(as_text=True)
