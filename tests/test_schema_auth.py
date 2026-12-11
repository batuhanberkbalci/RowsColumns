"""Schema-level integrity constraints of organizations, membership_tiers, users (owner: Beytullah).

Each test runs SQL directly and checks that PostgreSQL itself accepts or rejects it — the
"Integrity Constraint Verification" rows of the M3 report (section 3.3).
"""
import pytest
from psycopg2 import errors


def expect_error(conn, cur, exc, sql, params=()):
    with pytest.raises(exc):
        cur.execute(sql, params)
    conn.rollback()


INSERT_USER = """INSERT INTO users (organization_id, tier_id, full_name, email, password_hash, role, student_no, status)
                 VALUES (%s, %s, %s, %s, 'x', %s, %s, %s)"""
INSERT_TIER = """INSERT INTO membership_tiers (organization_id, name, max_active_reservations, max_hours_per_week,
                 max_advance_days, is_default) VALUES (%s, %s, %s, %s, %s, %s)"""


# ------------------------------------ organizations ---------------------------------------

def test_organization_name_unique_and_type_check(conn, cur, world):
    expect_error(conn, cur, errors.UniqueViolation, "INSERT INTO organizations (name, type) VALUES ('Org A', 'studio')")
    expect_error(conn, cur, errors.CheckViolation, "INSERT INTO organizations (name, type) VALUES ('New', 'company')")
    expect_error(conn, cur, errors.NotNullViolation, "INSERT INTO organizations (name, type) VALUES (NULL, 'studio')")


def test_organization_with_users_cannot_be_deleted(conn, cur, world):
    # users.organization_id is ON DELETE RESTRICT: an organization with accounts is never wiped out.
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM organizations WHERE organization_id = %s",
                 (world["org_a"],))


def test_empty_organization_delete_cascades_to_its_tiers(conn, cur, world):
    cur.execute("INSERT INTO organizations (name, type) VALUES ('Empty', 'other') RETURNING organization_id")
    oid = cur.fetchone()["organization_id"]
    cur.execute(INSERT_TIER, (oid, "Basic", 1, 1, 1, True))
    cur.execute("DELETE FROM organizations WHERE organization_id = %s", (oid,))
    cur.execute("SELECT COUNT(*) AS n FROM membership_tiers WHERE organization_id = %s", (oid,))
    assert cur.fetchone()["n"] == 0


# ----------------------------------- membership_tiers -------------------------------------

def test_tier_limits_must_be_positive(conn, cur, world):
    for active, hours, days in [(0, 10, 7), (1, 0, 7), (1, 10, 0), (-1, 10, 7)]:
        expect_error(conn, cur, errors.CheckViolation, INSERT_TIER, (world["org_a"], "Bad", active, hours, days, False))


def test_tier_name_unique_per_org_but_reusable_in_other_org(conn, cur, world):
    expect_error(conn, cur, errors.UniqueViolation, INSERT_TIER, (world["org_a"], "Student", 1, 1, 1, False))
    cur.execute(INSERT_TIER, (world["org_a"], "Gold", 1, 1, 1, False))
    cur.execute(INSERT_TIER, (world["org_b"], "Gold", 1, 1, 1, False))  # other organization: allowed


def test_only_one_default_tier_per_org(conn, cur, world):
    expect_error(conn, cur, errors.UniqueViolation, INSERT_TIER, (world["org_a"], "Second default", 1, 1, 1, True))
    cur.execute(INSERT_TIER, (world["org_a"], "Not default", 1, 1, 1, False))  # FALSE is not limited


def test_tier_in_use_cannot_be_deleted(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation,
                 "DELETE FROM membership_tiers WHERE organization_id = %s", (world["org_a"],))


# ------------------------------------------ users -----------------------------------------

def test_email_unique_case_insensitive(conn, cur, world):
    expect_error(conn, cur, errors.UniqueViolation, INSERT_USER,
                 (world["org_b"], None, "Copy", "m1@a.test", "member", None, "pending"))
    expect_error(conn, cur, errors.UniqueViolation, INSERT_USER,
                 (world["org_b"], None, "Copy", "M1@A.TEST", "member", None, "pending"))


def test_student_no_unique_per_org_only(conn, cur, world):
    cur.execute(INSERT_USER, (world["org_a"], None, "S1", "s1@a.test", "member", "150", "pending"))
    expect_error(conn, cur, errors.UniqueViolation, INSERT_USER,
                 (world["org_a"], None, "S2", "s2@a.test", "member", "150", "pending"))
    cur.execute(INSERT_USER, (world["org_a"], None, "S1", "s1@a.test", "member", "150", "pending"))
    cur.execute(INSERT_USER, (world["org_b"], None, "S3", "s3@b.test", "member", "150", "pending"))  # other org
    # several users without a student number are fine (NULLs are not equal)
    cur.execute(INSERT_USER, (world["org_a"], None, "N1", "n1@a.test", "member", None, "pending"))
    cur.execute(INSERT_USER, (world["org_a"], None, "N2", "n2@a.test", "member", None, "pending"))


def test_role_and_status_checks(conn, cur, world):
    expect_error(conn, cur, errors.CheckViolation, INSERT_USER,
                 (world["org_a"], None, "X", "x@a.test", "superuser", None, "pending"))
    expect_error(conn, cur, errors.CheckViolation, INSERT_USER,
                 (world["org_a"], None, "X", "x@a.test", "member", None, "banned"))


def test_user_defaults(conn, cur, world):
    cur.execute("""INSERT INTO users (organization_id, full_name, email, password_hash)
                   VALUES (%s, 'D', 'd@a.test', 'x') RETURNING *""", (world["org_a"],))
    row = cur.fetchone()
    assert (row["role"], row["status"], row["is_active"], row["tier_id"]) == ("member", "pending", True, None)
    assert row["created_at"] is not None and row["approved_at"] is None


def test_user_required_columns(conn, cur, world):
    for col in ("organization_id", "full_name", "email", "password_hash"):
        values = {"organization_id": world["org_a"], "full_name": "N", "email": "n@a.test", "password_hash": "x"}
        values[col] = None
        expect_error(conn, cur, errors.NotNullViolation,
                     "INSERT INTO users (organization_id, full_name, email, password_hash) VALUES (%s, %s, %s, %s)",
                     tuple(values.values()))


def test_user_fk_to_unknown_org_or_tier(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_USER, (9999, None, "X", "x@a.test", "member", None, "pending"))
    expect_error(conn, cur, errors.ForeignKeyViolation, INSERT_USER,
                 (world["org_a"], 9999, "X", "x@a.test", "member", None, "approved"))


def test_column_lengths_enforced(conn, cur, world):
    expect_error(conn, cur, errors.StringDataRightTruncation, INSERT_USER,
                 (world["org_a"], None, "N" * 101, "long@a.test", "member", None, "pending"))
    expect_error(conn, cur, errors.StringDataRightTruncation, INSERT_USER,
                 (world["org_a"], None, "N", "a" * 115 + "@a.test", "member", None, "pending"))


def test_user_with_reservations_cannot_be_deleted(conn, cur, world):
    expect_error(conn, cur, errors.ForeignKeyViolation, "DELETE FROM users WHERE user_id = %s", (world["m1"],))


def test_deleting_a_lab_manager_keeps_location_and_sessions(conn, cur, world):
    # locations.manager_id and usage_sessions.checked_in_by are ON DELETE SET NULL; penalties.issued_by too
    cur.execute("INSERT INTO users (organization_id, full_name, email, password_hash, role, status) "
                "VALUES (%s, 'Tmp Mgr', 'tmp@a.test', 'x', 'lab_manager', 'approved') RETURNING user_id",
                (world["org_a"],))
    tmp = cur.fetchone()["user_id"]
    cur.execute("UPDATE locations SET manager_id = %s WHERE organization_id = %s", (tmp, world["org_a"]))
    cur.execute("UPDATE usage_sessions SET checked_in_by = %s", (tmp,))
    cur.execute("INSERT INTO penalties (user_id, issued_by, reason, points) VALUES (%s, %s, 'misuse', 1)",
                (world["m1"], tmp))
    cur.execute("DELETE FROM users WHERE user_id = %s", (tmp,))
    cur.execute("SELECT manager_id FROM locations WHERE organization_id = %s", (world["org_a"],))
    assert cur.fetchone()["manager_id"] is None
    cur.execute("SELECT checked_in_by FROM usage_sessions")
    assert cur.fetchone()["checked_in_by"] is None
    cur.execute("SELECT issued_by FROM penalties")
    assert cur.fetchone()["issued_by"] is None
