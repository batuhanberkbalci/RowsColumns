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
    assert q.delete_tier(cur, world["org_a"], created["tier_id"])["name"] == "Researcher"


# =============================== Q-03: Weekly Quota Report (>80%) =========================

def test_q03_quota_report(cur, world):
    # m1's tier in world allows 10 hours/week -> > 8 hours triggers report
    cur.execute(
        """
        INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status)
        VALUES (
            %s, %s,
            date_trunc('week', CURRENT_TIMESTAMP) + INTERVAL '1 day 09:00',
            date_trunc('week', CURRENT_TIMESTAMP) + INTERVAL '1 day 18:00',
            'booked'
        )
        """,
        (world["m1"], world["laser1"]),
    )
    rows = q.quota_report(cur, world["org_a"])
    assert [r["user_id"] for r in rows] == [world["m1"]]
    assert float(rows[0]["used_hours"]) == 9.0
    assert float(rows[0]["usage_percent"]) == 90.0