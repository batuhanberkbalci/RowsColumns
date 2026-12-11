"""Schema-level integrity constraints of user_certifications and penalties (owner: Batuhan).

Each test performs the SQL operation directly and checks that PostgreSQL itself accepts or
rejects it. These are the "Integrity Constraint Verification" cases of the M3 report (3.3).
"""
from datetime import timedelta

import psycopg2
import pytest
from psycopg2 import errors

from app.main.queries import TABLES


def expect_error(conn, cur, exc, sql, params):
    with pytest.raises(exc):
        cur.execute(sql, params)
    conn.rollback()


def test_all_twelve_tables_exist(cur, db_url):
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
    assert {r["table_name"] for r in cur.fetchall()} >= set(TABLES)
    assert len(TABLES) == 12  # 11 from the M2 design + certification_history


# ------------------------------- user_certifications -------------------------------------

INSERT_CERT = "INSERT INTO user_certifications (user_id, category_id, granted_at, expires_at, status) VALUES (%s, %s, %s, %s, %s)"


def test_cert_defaults(conn, cur, world):
    cur.execute("INSERT INTO user_certifications (user_id, category_id) VALUES (%s, %s) RETURNING *",
                (world["m1"], world["laser"]))
    row = cur.fetchone()
    assert row["status"] == "active" and row["expires_at"] is None and row["granted_at"] is not None


def test_cert_composite_pk_rejects_second_certificate_for_same_pair(conn, cur, world):
    t = world["today"]
    cur.execute(INSERT_CERT, (world["m1"], world["laser"], t, t + timedelta(days=30), "active"))
    expect_error(conn, cur, errors.UniqueViolation, INSERT_CERT,
                 (world["m1"], world["laser"], t, t + timedelta(days=60), "active"))


def test_cert_expiry_must_be_after_grant(conn, cur, world):
    t = world["today"]
    expect_error(conn, cur, errors.CheckViolation, INSERT_CERT, (world["m1"], world["laser"], t, t, "active"))


def test_cert_status_check(conn, cur, world):
    t = world["today"]
    expect_error(conn, cur, errors.CheckViolation, INSERT_CERT, (world["m1"], world["laser"], t, None, "expired"))


def test_cert_fk_rejects_unknown_user_and_category(conn, cur, world):
    t = world["today"]
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_CERT, (99999, world["laser"], t, None, "active"))
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_CERT, (world["m1"], 99999, t, None, "active"))


def test_cert_cascades_when_user_deleted(conn, cur, world):
    # m2's reservations block deleting m2 (RESTRICT), so use a fresh member without history.
    cur.execute("""INSERT INTO users (organization_id, full_name, email, password_hash, status)
                   VALUES (%s, 'Temp', 'temp@a.test', 'x', 'approved') RETURNING user_id""", (world["org_a"],))
    uid = cur.fetchone()["user_id"]
    cur.execute(INSERT_CERT, (uid, world["laser"], world["today"], None, "active"))
    cur.execute("DELETE FROM users WHERE user_id = %s", (uid,))
    cur.execute("SELECT COUNT(*) AS n FROM user_certifications WHERE user_id = %s", (uid,))
    assert cur.fetchone()["n"] == 0


# ------------------------------------ penalties -------------------------------------------

INSERT_PENALTY = "INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points) VALUES (%s, %s, %s, %s, %s)"


def test_penalty_defaults(conn, cur, world):
    cur.execute(INSERT_PENALTY + " RETURNING *", (world["m1"], None, world["manager_a"], "misuse", 2))
    row = cur.fetchone()
    assert row["issued_at"] is not None and row["reservation_id"] is None


@pytest.mark.parametrize("points", [0, 11, -3])
def test_penalty_points_between_1_and_10(conn, cur, world, points):
    expect_error(conn, cur, errors.CheckViolation, INSERT_PENALTY, (world["m1"], None, None, "no_show", points))


def test_penalty_reason_check(conn, cur, world):
    expect_error(conn, cur, errors.CheckViolation, INSERT_PENALTY, (world["m1"], None, None, "rudeness", 2))


def test_penalty_user_not_null(conn, cur, world):
    expect_error(conn, cur, errors.NotNullViolation, INSERT_PENALTY, (None, None, None, "no_show", 2))


def test_penalty_restricts_deleting_penalized_user(conn, cur, world):
    cur.execute("""INSERT INTO users (organization_id, full_name, email, password_hash, status)
                   VALUES (%s, 'Temp', 'temp2@a.test', 'x', 'approved') RETURNING user_id""", (world["org_a"],))
    uid = cur.fetchone()["user_id"]
    cur.execute(INSERT_PENALTY, (uid, None, None, "misuse", 1))
    conn.commit()
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM users WHERE user_id = %s", (uid,))


def test_penalty_reservation_set_null_on_delete(conn, cur, world):
    cur.execute(INSERT_PENALTY + " RETURNING penalty_id", (world["m2"], world["r_m2_camera"], world["manager_a"], "no_show", 3))
    pid = cur.fetchone()["penalty_id"]
    cur.execute("DELETE FROM reservations WHERE reservation_id = %s", (world["r_m2_camera"],))
    cur.execute("SELECT reservation_id FROM penalties WHERE penalty_id = %s", (pid,))
    assert cur.fetchone()["reservation_id"] is None


def test_penalty_issuer_set_null_on_delete(conn, cur, world):
    cur.execute("""INSERT INTO users (organization_id, full_name, email, password_hash, role, status)
                   VALUES (%s, 'Old Staff', 'old@a.test', 'x', 'lab_manager', 'approved') RETURNING user_id""",
                (world["org_a"],))
    staff = cur.fetchone()["user_id"]
    cur.execute(INSERT_PENALTY + " RETURNING penalty_id", (world["m1"], None, staff, "misuse", 1))
    pid = cur.fetchone()["penalty_id"]
    cur.execute("DELETE FROM users WHERE user_id = %s", (staff,))
    cur.execute("SELECT issued_by FROM penalties WHERE penalty_id = %s", (pid,))
    assert cur.fetchone()["issued_by"] is None


def test_errors_are_psycopg2_errors():
    # guard: the error classes used above come from the real driver (no SQLite / ORM)
    assert issubclass(errors.CheckViolation, psycopg2.IntegrityError)
