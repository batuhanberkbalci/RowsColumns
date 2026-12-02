"""Business rules of app/members/queries.py (owner: Batuhan) — FR-13, FR-14, FR-15, Q-06."""
from datetime import timedelta

import pytest

from app.errors import RuleViolation
from app.members import queries as q


def grant(cur, w, user="m1", category="laser", days=30, org="org_a"):
    expires = w["today"] + timedelta(days=days) if days is not None else None
    return q.grant_certification(cur, w[org], w[user], w[category], expires)


# =============================== certifications — FR-13 ===================================

def test_grant_creates_active_certificate(cur, world):
    row = grant(cur, world)
    assert row["status"] == "active"
    cert = q.get_certification(cur, world["org_a"], world["m1"], world["laser"])
    assert cert["validity"] == "valid" and cert["category_name"] == "Laser Cutter"


def test_grant_without_expiry(cur, world):
    assert grant(cur, world, days=None)["expires_at"] is None


@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(user="mb"), "does not belong to your organization"),          # member of org B
        (dict(category="printer_b"), "does not belong to your organization"),  # category of org B
        (dict(category="camera"), "does not require training"),
        (dict(user="pending_a"), "approved, active members"),
        (dict(user="manager_a"), "approved, active members"),
        (dict(days=0), "after the grant date"),
    ],
)
def test_grant_rule_violations(cur, world, kwargs, message):
    with pytest.raises(RuleViolation, match=message):
        grant(cur, world, **kwargs)


def test_grant_twice_is_rejected_with_renew_hint(cur, world):
    grant(cur, world)
    with pytest.raises(RuleViolation, match="Renew it instead"):
        grant(cur, world)


def test_revoke_then_renew_reactivates(cur, world):
    grant(cur, world)
    assert q.revoke_certification(cur, world["org_a"], world["m1"], world["laser"])["status"] == "revoked"
    assert q.get_certification(cur, world["org_a"], world["m1"], world["laser"])["validity"] == "revoked"
    renewed = q.renew_certification(cur, world["org_a"], world["m1"], world["laser"], world["today"] + timedelta(days=90))
    assert renewed["status"] == "active" and renewed["expires_at"] == world["today"] + timedelta(days=90)


def test_renew_rejects_past_expiry(cur, world):
    q.grant_certification(cur, world["org_a"], world["m1"], world["laser"], None,
                          granted_at=world["today"] - timedelta(days=100))
    with pytest.raises(RuleViolation, match="in the past"):
        q.renew_certification(cur, world["org_a"], world["m1"], world["laser"], world["today"] - timedelta(days=1))


def test_other_organization_cannot_touch_certificate(cur, world):
    grant(cur, world)
    assert q.get_certification(cur, world["org_b"], world["m1"], world["laser"]) is None
    assert q.revoke_certification(cur, world["org_b"], world["m1"], world["laser"]) is None
    assert q.renew_certification(cur, world["org_b"], world["m1"], world["laser"], None) is None
    assert q.delete_certification(cur, world["org_b"], world["m1"], world["laser"]) == 0
    assert q.list_certifications(cur, world["org_b"]) == []


def test_delete_certificate(cur, world):
    grant(cur, world)
    assert q.delete_certification(cur, world["org_a"], world["m1"], world["laser"]) == 1
    assert q.get_certification(cur, world["org_a"], world["m1"], world["laser"]) is None


# =============================== certifications — FR-15 ===================================

def _expired(cur, w, user="m2"):
    cur.execute(
        "INSERT INTO user_certifications VALUES (%s, %s, %s, %s, 'active')",
        (w[user], w["laser"], w["today"] - timedelta(days=400), w["today"] - timedelta(days=1)),
    )


def test_validity_and_filters(cur, world):
    grant(cur, world)          # m1 valid
    _expired(cur, world)       # m2 expired
    assert {r["validity"] for r in q.list_certifications(cur, world["org_a"])} == {"valid", "expired"}
    assert [r["user_id"] for r in q.list_certifications(cur, world["org_a"], validity="expired")] == [world["m2"]]
    assert [r["user_id"] for r in q.list_certifications(cur, world["org_a"], user_id=world["m1"])] == [world["m1"]]
    assert q.list_certifications(cur, world["org_a"], category_id=world["camera"]) == []


def test_certified_members_lists_only_valid(cur, world):
    grant(cur, world)
    _expired(cur, world)
    assert [r["user_id"] for r in q.certified_members(cur, world["org_a"], world["laser"])] == [world["m1"]]
    q.revoke_certification(cur, world["org_a"], world["m1"], world["laser"])
    assert q.certified_members(cur, world["org_a"], world["laser"]) == []


def test_my_certifications(cur, world):
    grant(cur, world)
    assert [r["category_name"] for r in q.my_certifications(cur, world["m1"])] == ["Laser Cutter"]
    assert q.my_certifications(cur, world["m2"]) == []


# =============================== booking interface (FR-10) ================================

def test_has_valid_certification_boundaries(cur, world):
    grant(cur, world, days=10)
    expiry = world["today"] + timedelta(days=10)
    assert q.has_valid_certification(cur, world["m1"], world["laser"], expiry) is True       # last valid day
    assert q.has_valid_certification(cur, world["m1"], world["laser"], expiry + timedelta(days=1)) is False
    q.revoke_certification(cur, world["org_a"], world["m1"], world["laser"])
    assert q.has_valid_certification(cur, world["m1"], world["laser"], world["today"]) is False


def test_check_certification_for_booking(cur, world):
    end = world["day"](5) + timedelta(hours=2)
    q.check_certification_for_booking(cur, world["m1"], world["camera1"], end)  # no training needed
    with pytest.raises(RuleViolation, match="requires a training certificate"):
        q.check_certification_for_booking(cur, world["m1"], world["laser1"], end)
    grant(cur, world, days=3)  # expires before the reservation ends
    with pytest.raises(RuleViolation):
        q.check_certification_for_booking(cur, world["m1"], world["laser1"], end)
    q.renew_certification(cur, world["org_a"], world["m1"], world["laser"], None)
    q.check_certification_for_booking(cur, world["m1"], world["laser1"], end)  # now fine


# ===================================== penalties ==========================================

def penalty(cur, w, user="m1", reason="no_show", points=3, reservation="r_m1_past", org="org_a", issuer="manager_a"):
    return q.create_penalty(cur, w[org], w[issuer], w[user], reason, points,
                            w[reservation] if reservation else None, "note")


def test_create_and_read_penalty(cur, world):
    pid = penalty(cur, world)
    p = q.get_penalty(cur, world["org_a"], pid)
    assert p["points"] == 3 and p["issued_by_name"] == "Manager" and p["equipment_name"] == "LAS-1"
    assert q.total_penalty_points(cur, world["m1"]) == 3


@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(points=0), "between 1 and 10"),
        (dict(points=11), "between 1 and 10"),
        (dict(points=None), "between 1 and 10"),
        (dict(reason="rudeness"), "valid penalty reason"),
        (dict(user="mb", reservation=None), "does not belong to your organization"),
        (dict(user="manager_a", reservation=None), "only be given to members"),
        (dict(user="m2"), "different member"),                        # r_m1_past belongs to m1
        (dict(reservation="r_mb_future"), "does not belong to your organization"),
    ],
)
def test_penalty_rule_violations(cur, world, kwargs, message):
    with pytest.raises(RuleViolation, match=message):
        penalty(cur, world, **kwargs)


def test_update_and_delete_penalty(cur, world):
    pid = penalty(cur, world)
    assert q.update_penalty(cur, world["org_a"], pid, "damage", 7, None, "edited") == 1
    p = q.get_penalty(cur, world["org_a"], pid)
    assert (p["reason"], p["points"], p["reservation_id"], p["notes"]) == ("damage", 7, None, "edited")
    assert q.update_penalty(cur, world["org_b"], pid, "damage", 7) == 0     # other org
    assert q.delete_penalty(cur, world["org_b"], pid) == 0                  # other org
    assert q.delete_penalty(cur, world["org_a"], pid) == 1
    assert q.get_penalty(cur, world["org_a"], pid) is None


def test_list_filters_and_totals(cur, world):
    penalty(cur, world, points=3)
    penalty(cur, world, reason="late_return", points=1)
    penalty(cur, world, user="m2", reason="misuse", points=4, reservation=None)
    assert len(q.list_penalties(cur, world["org_a"])) == 3
    assert len(q.list_penalties(cur, world["org_a"], user_id=world["m1"])) == 2
    assert len(q.list_penalties(cur, world["org_a"], reason="misuse")) == 1
    assert q.list_penalties(cur, world["org_b"]) == []
    totals = {r["user_id"]: r["total_points"] for r in q.penalty_totals(cur, world["org_a"])}
    assert totals == {world["m1"]: 4, world["m2"]: 4}
    assert [p["reason"] for p in q.my_penalties(cur, world["m1"])] and q.my_penalties(cur, world["mb"]) == []


# ================================== Q-06 certification risk ===============================

def test_q06_certification_risk(cur, world):
    # m1: certificate expires before the future reservation ends; m2: no certificate at all
    grant(cur, world, days=2)
    penalty(cur, world, points=3)
    penalty(cur, world, reason="late_return", points=2)
    rows = {r["reservation_id"]: r for r in q.certification_risk(cur, world["org_a"])}
    assert set(rows) == {world["r_m1_future"], world["r_m2_future"]}   # past + camera + org B excluded
    assert rows[world["r_m1_future"]]["risk"] == "expires_before_end"
    assert rows[world["r_m1_future"]]["penalty_points"] == 5           # nested aggregate
    assert rows[world["r_m2_future"]]["risk"] == "missing"
    assert rows[world["r_m2_future"]]["penalty_points"] == 0


def test_q06_revoked_and_resolved(cur, world):
    grant(cur, world, days=None)
    grant(cur, world, user="m2", days=None)
    assert q.certification_risk(cur, world["org_a"]) == []           # everyone valid
    q.revoke_certification(cur, world["org_a"], world["m2"], world["laser"])
    rows = q.certification_risk(cur, world["org_a"])
    assert [(r["user_id"], r["risk"]) for r in rows] == [(world["m2"], "revoked")]


def test_q06_is_scoped_to_organization(cur, world):
    rows = q.certification_risk(cur, world["org_b"])
    assert [r["reservation_id"] for r in rows] == [world["r_mb_future"]]
