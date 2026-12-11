"""Shared pytest fixtures (core — every module's tests use these).

The suite runs against a REAL PostgreSQL database given by TEST_DATABASE_URL (never SQLite).
It drops and re-creates every table in that database, so it refuses to run when the name does
not contain "test" or when it equals DATABASE_URL.

Fixtures
    db_url    the test database URL
    conn      psycopg2 connection (RealDictCursor rows); every test starts from empty tables
    world     small, hand-written dataset with two organizations (ids in a dict)
    app       Flask app with TestConfig (CSRF off, dev login on)
    client    Flask test client
    login     login(client, user_id) -> logs in through the dev login route
"""
import os
import sys
from urllib.parse import urlparse
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.db import connect  # noqa: E402
from app.main.queries import TABLES  # noqa: E402
from config import Config, TestConfig  # noqa: E402
from sql import init_db  # noqa: E402


@pytest.fixture(scope="session")
def db_url():
    url = TestConfig.DATABASE_URL
    if "test" not in urlparse(url).path.lstrip("/"):
        pytest.exit(f"Refusing to run: TEST_DATABASE_URL database name must contain 'test' ({url})")
    if url == os.environ.get("DATABASE_URL", Config.DATABASE_URL):
        pytest.exit("Refusing to run: TEST_DATABASE_URL must differ from DATABASE_URL")
    conn = connect(url)
    init_db.drop_all(conn)
    init_db.create_all(conn, verbose=False)
    conn.close()
    return url


@pytest.fixture
def conn(db_url):
    c = connect(db_url)
    with c.cursor() as cur:
        cur.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
    c.commit()
    yield c
    c.rollback()
    c.close()


@pytest.fixture
def cur(conn):
    with conn.cursor() as c:
        yield c


# ------------------------------------------------------------------------------------------
# Small fixed dataset: org A (2 categories: laser = training, camera = no training) and org B.
# ------------------------------------------------------------------------------------------

def _insert(cur, sql, params):
    cur.execute(sql + " RETURNING *", params)
    return cur.fetchone()


@pytest.fixture
def world(conn):
    cur = conn.cursor()
    cur.execute("SELECT date_trunc('minute', NOW())::timestamp AS now")
    now = cur.fetchone()["now"]
    w = {"now": now, "today": now.date()}

    def org(name, type_):
        return _insert(cur, "INSERT INTO organizations (name, type) VALUES (%s, %s)", (name, type_))["organization_id"]

    def tier(org_id):
        return _insert(cur, """INSERT INTO membership_tiers (organization_id, name, max_active_reservations,
                       max_hours_per_week, max_advance_days, is_default) VALUES (%s, 'Student', 3, 10, 14, TRUE)""",
                       (org_id,))["tier_id"]

    def user(org_id, tier_id, email, role="member", status="approved"):
        return _insert(cur, """INSERT INTO users (organization_id, tier_id, full_name, email, password_hash, role, status)
                       VALUES (%s, %s, %s, %s, 'x', %s, %s)""",
                       (org_id, tier_id if status == "approved" else None, email.split("@")[0].title(), email,
                        role, status))["user_id"]

    w["org_a"], w["org_b"] = org("Org A", "university"), org("Org B", "maker_space")
    ta, tb = tier(w["org_a"]), tier(w["org_b"])
    w["admin_a"] = user(w["org_a"], ta, "admin@a.test", "org_admin")
    w["manager_a"] = user(w["org_a"], ta, "manager@a.test", "lab_manager")
    w["m1"] = user(w["org_a"], ta, "m1@a.test")
    w["m2"] = user(w["org_a"], ta, "m2@a.test")
    w["pending_a"] = user(w["org_a"], ta, "pending@a.test", status="pending")
    w["admin_b"] = user(w["org_b"], tb, "admin@b.test", "org_admin")
    w["manager_b"] = user(w["org_b"], tb, "manager@b.test", "lab_manager")
    w["mb"] = user(w["org_b"], tb, "mb@b.test")

    def location(org_id, manager):
        return _insert(cur, """INSERT INTO locations (organization_id, manager_id, name, address, opening_time, closing_time)
                       VALUES (%s, %s, 'Lab', 'Room 1', '09:00', '18:00')""", (org_id, manager))["location_id"]

    def category(org_id, name, training):
        return _insert(cur, """INSERT INTO equipment_categories (organization_id, name, max_session_hours, requires_training)
                       VALUES (%s, %s, 4, %s)""", (org_id, name, training))["category_id"]

    def item(cat, loc, serial):
        return _insert(cur, """INSERT INTO equipment (category_id, location_id, name, serial_no)
                       VALUES (%s, %s, %s, %s)""", (cat, loc, serial, serial))["equipment_id"]

    la, lb = location(w["org_a"], w["manager_a"]), location(w["org_b"], w["manager_b"])
    w["laser"] = category(w["org_a"], "Laser Cutter", True)
    w["camera"] = category(w["org_a"], "Camera", False)
    w["printer_b"] = category(w["org_b"], "3D Printer", True)
    w["laser1"] = item(w["laser"], la, "LAS-1")
    w["camera1"] = item(w["camera"], la, "CAM-1")
    w["printer1"] = item(w["printer_b"], lb, "PRN-1")

    def reservation(user_id, eq, start, hours=2, status="booked"):
        return _insert(cur, """INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status)
                       VALUES (%s, %s, %s, %s, %s)""",
                       (user_id, eq, start, start + timedelta(hours=hours), status))["reservation_id"]

    # trg_reservation_rules requires a valid certificate to BOOK training equipment (laser); m1 and m2
    # get one for the bookings below, which is then removed again: the tests start with no certificates
    # (that state is what Q-06 reports as "missing").
    for uid in (w["m1"], w["m2"]):
        cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s)", (uid, w["laser"]))
    cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s)", (w["mb"], w["printer_b"]))

    day = lambda d: datetime.combine(w["today"] + timedelta(days=d), datetime.min.time()) + timedelta(hours=10)  # noqa: E731
    w["r_m1_past"] = reservation(w["m1"], w["laser1"], day(-5), status="completed")
    w["r_m1_future"] = reservation(w["m1"], w["laser1"], day(5))
    w["r_m2_future"] = reservation(w["m2"], w["laser1"], day(6))
    w["r_m2_camera"] = reservation(w["m2"], w["camera1"], day(7))
    w["r_mb_future"] = reservation(w["mb"], w["printer1"], day(5))
    # a completed reservation always has a closed usage session (trg_reservation_session_consistency)
    cur.execute("""INSERT INTO usage_sessions (reservation_id, checked_in_by, checked_in_at, checked_out_at,
                   return_condition) VALUES (%s, %s, %s, %s, 'good')""",
                (w["r_m1_past"], w["manager_a"], day(-5), day(-5) + timedelta(hours=2)))
    w["day"] = day
    cur.execute("DELETE FROM user_certifications")
    cur.execute("DELETE FROM certification_history")
    conn.commit()
    cur.close()
    return w


def book_around_now(cur, w, user, item, start, end):
    """Insert a 'booked' reservation at times relative to NOW (for check-in / check-out / no-show tests).

    trg_reservation_rules only accepts bookings inside the location's opening hours (09:00–18:00 in
    `world`), so a slot like "started 30 minutes ago" would fail when the suite runs in the evening.
    The location is opened all day for these tests; a slot that crosses midnight (only possible when
    the suite runs around 00:00) cannot be a single-day booking, so the test is skipped then.
    """
    if start.date() != end.date():
        pytest.skip("this time-relative test cannot run while its slot crosses midnight")
    cur.execute("UPDATE locations SET opening_time = '00:00', closing_time = '23:59:59' WHERE organization_id = %s",
                (w["org_a"],))
    cur.execute("""INSERT INTO reservations (user_id, equipment_id, start_time, end_time)
                   VALUES (%s, %s, %s, %s) RETURNING *""", (w[user], w[item], start, end))
    return cur.fetchone()


@pytest.fixture
def app(db_url):
    application = create_app(TestConfig)
    application.config.update(DATABASE_URL=db_url)
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login():
    def _login(client, user_id):
        resp = client.post(f"/dev/login/{user_id}")
        assert resp.status_code == 302
        return resp

    return _login
