"""Business rules of app/auth/queries.py (owner: Beytullah) — FR-01, FR-02, FR-03, Q-03."""
import pytest

from app.auth import queries as q
from app.errors import RuleViolation


# =============================== FR-01: Registration & Login ==============================

def test_register_and_login_lookup(cur, world):
    orgs = q.list_organizations_for_registration(cur)
    assert len(orgs) == 2

    uid = q.register_user(cur, world["org_a"], "Ali Veli", "Ali@A.Test ", "hashed_pw", "150220999")
    user = q.get_user_by_email(cur, "ali@a.test")
    assert user["user_id"] == uid
    assert user["status"] == "pending"
    assert user["role"] == "member"
    assert user["tier_id"] is None


def test_register_duplicate_email_or_student_no(cur, world):
    with pytest.raises(RuleViolation, match="already registered"):
        q.register_user(cur, world["org_a"], "Dup Email", "m1@a.test", "pw")

    q.register_user(cur, world["org_a"], "First Student", "s1@a.test", "pw", "150220111")
    with pytest.raises(RuleViolation, match="already registered"):
        q.register_user(cur, world["org_a"], "Second Student", "s2@a.test", "pw", "150220111")


# =============================== FR-02: User Approval & Management ========================

def test_approve_assigns_default_tier(cur, world):
    approved = q.approve_user(cur, world["org_a"], world["pending_a"])
    assert approved["status"] == "approved"
    assert approved["tier_id"] is not None
    assert approved["approved_at"] is not None

    # Org B admin cannot approve Org A user
    assert q.approve_user(cur, world["org_b"], world["pending_a"]) is None


def test_update_role_and_tier_enforces_same_org(cur, world):
    tb = q.list_tiers(cur, world["org_b"])[0]["tier_id"]
    with pytest.raises(RuleViolation, match="does not belong to your organization"):
        q.update_user_role_tier(cur, world["org_a"], world["m1"], "lab_manager", tb)

    ta = q.list_tiers(cur, world["org_a"])[0]["tier_id"]
    updated = q.update_user_role_tier(cur, world["org_a"], world["m1"], "lab_manager", ta)
    assert updated["role"] == "lab_manager"


def test_deactivate_and_delete_user_restrict(cur, world):
    # m1 has reservations in world -> DELETE must raise RuleViolation
    with pytest.raises(RuleViolation, match="Deactivate instead"):
        q.delete_user(cur, world["org_a"], world["m1"])

    deactivated = q.deactivate_user(cur, world["org_a"], world["m1"])
    assert deactivated["is_active"] is False

    # pending_a has no history -> DELETE succeeds
    deleted = q.delete_user(cur, world["org_a"], world["pending_a"])
    assert deleted["user_id"] == world["pending_a"]


# =============================== FR-03: Membership Tiers CRUD =============================

def test_tier_crud_and_single_default(cur, world):
    created = q.create_tier(
        cur, world["org_a"], "Researcher",
        max_active_reservations=5, max_hours_per_week=20, max_advance_days=14,
        description="Extended quota", is_default=True,
    )
    assert created["is_default"] is True

    tiers = q.list_tiers(cur, world["org_a"])
    defaults = [t for t in tiers if t["is_default"]]
    assert len(defaults) == 1
    assert defaults[0]["name"] == "Researcher"

    # Tier with assigned users cannot be deleted (FK RESTRICT)
    old_tier = [t for t in tiers if t["name"] == "Student"][0]
    with pytest.raises(RuleViolation, match="still assigned"):
        q.delete_tier(cur, world["org_a"], old_tier["tier_id"])

    # Unused tier can be updated and deleted
    q.update_tier(cur, world["org_a"], created["tier_id"], max_hours_per_week=25)
    assert q.get_tier(cur, world["org_a"], created["tier_id"])["max_hours_per_week"] == 25
    # the default tier cannot be deleted; moving the default back to Student frees it
    with pytest.raises(RuleViolation, match="default tier cannot be deleted"):
        q.delete_tier(cur, world["org_a"], created["tier_id"])
    q.update_tier(cur, world["org_a"], old_tier["tier_id"], is_default=True)
    assert q.delete_tier(cur, world["org_a"], created["tier_id"])["name"] == "Researcher"


# =============================== Q-03: Weekly Quota Report (>80%) =========================

def test_q03_quota_report(cur, world):
    # A fresh member (no other bookings, so the result does not depend on the weekday the suite runs);
    # the Student tier allows 10 hours/week -> > 8 hours triggers the report.
    cur.execute("""INSERT INTO users (organization_id, tier_id, full_name, email, password_hash, status)
                   SELECT organization_id, tier_id, 'Quota Member', 'quota@a.test', 'x', 'approved'
                   FROM users WHERE user_id = %s RETURNING user_id""", (world["m1"],))
    member = cur.fetchone()["user_id"]
    cur.execute(
        """
        INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status)
        VALUES (
            %s, %s,
            date_trunc('week', CURRENT_TIMESTAMP) + INTERVAL '1 day 09:00',
            date_trunc('week', CURRENT_TIMESTAMP) + INTERVAL '1 day 18:00',
            'completed'   -- a past 9-hour session (inserted directly: no booking rules apply to history)
        )
        """,
        (member, world["camera1"]),
    )
    rows = q.quota_report(cur, world["org_a"])
    assert [r["user_id"] for r in rows] == [member]
    assert float(rows[0]["used_hours"]) == 9.0
    assert float(rows[0]["usage_percent"]) == 90.0

def _book_this_week(cur, user_id, equipment_id, day_offset, start_h, end_h, status="completed"):
    cur.execute(
        """INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status)
           VALUES (%s, %s, date_trunc('week', CURRENT_TIMESTAMP) + make_interval(days => %s, hours => %s),
                           date_trunc('week', CURRENT_TIMESTAMP) + make_interval(days => %s, hours => %s), %s)""",
        (user_id, equipment_id, day_offset, start_h, day_offset, end_h, status),
    )


def test_q03_boundaries(cur, world):
    # world's r_m*_future bookings may fall into this week, so start from a clean slate
    cur.execute("DELETE FROM reservations WHERE status = 'booked'")
    # exactly 80 % (8 of 10 h) is NOT above 80 %
    _book_this_week(cur, world["m2"], world["camera1"], 2, 9, 17)
    assert q.quota_report(cur, world["org_a"]) == []
    # cancelled and no-show hours do not count
    _book_this_week(cur, world["m2"], world["camera1"], 3, 9, 12, status="cancelled")
    _book_this_week(cur, world["m2"], world["camera1"], 4, 9, 12, status="no_show")
    assert q.quota_report(cur, world["org_a"]) == []
    # bookings of last week do not count
    _book_this_week(cur, world["m2"], world["camera1"], -3, 9, 15)
    assert q.quota_report(cur, world["org_a"]) == []
    # one more hour this week -> 9 h = 90 %
    _book_this_week(cur, world["m2"], world["camera1"], 5, 9, 10)
    assert [r["user_id"] for r in q.quota_report(cur, world["org_a"])] == [world["m2"]]
    # organization isolation: org B sees nobody
    assert q.quota_report(cur, world["org_b"]) == []


def test_admin_guards_in_queries(cur, world):
    with pytest.raises(RuleViolation, match="your own account"):
        q.deactivate_user(cur, world["org_a"], world["admin_a"], acting_user_id=world["admin_a"])
    # another admin may not remove the last active admin either
    with pytest.raises(RuleViolation, match="last active administrator"):
        q.delete_user(cur, world["org_a"], world["admin_a"], acting_user_id=world["manager_a"])
    ta = q.list_tiers(cur, world["org_a"])[0]["tier_id"]
    with pytest.raises(RuleViolation, match="Approve the registration"):
        q.update_user_role_tier(cur, world["org_a"], world["pending_a"], "member", ta)
    with pytest.raises(RuleViolation, match="must have a membership tier"):
        q.update_user_role_tier(cur, world["org_a"], world["m1"], "member", None)
    # other organization -> None (route turns it into 404)
    assert q.update_user_role_tier(cur, world["org_b"], world["m1"], "member", ta) is None
    assert q.approve_user(cur, world["org_b"], world["pending_a"]) is None
    assert q.delete_user(cur, world["org_b"], world["m1"]) is None


def test_tier_validation_rejects_bad_limits(cur, world):
    for kwargs in [dict(max_active_reservations=0), dict(max_hours_per_week=-1), dict(max_advance_days=10**6),
                   dict(max_active_reservations=True)]:
        args = dict(max_active_reservations=1, max_hours_per_week=1, max_advance_days=1)
        args.update(kwargs)
        with pytest.raises(RuleViolation):
            q.create_tier(cur, world["org_a"], "Bad", **args)
    with pytest.raises(RuleViolation, match="between 2 and 50"):
        q.create_tier(cur, world["org_a"], "x" * 51, 1, 1, 1)
