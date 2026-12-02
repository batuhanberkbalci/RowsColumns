"""All SQL of the auth module — owner: Beytullah Kaan Baba.

Tables: organizations (read; rows come from the seed), users, membership_tiers.
STATUS: stub. Implement each function with raw, parameterized SQL (see app/members/queries.py
for the finished pattern). Every function takes a cursor first; scope by organization_id.
Full task list: docs/tasks/beytullah.md

Note: loading the logged-in user (SELECT ... FROM users WHERE user_id = %s) already lives in
app/auth_utils.py (shared core). Do not duplicate it here.
"""
from app.errors import RuleViolation  # noqa: F401  (raise this for business-rule failures)


def list_organizations_for_registration(cur):
    """FR-01: organizations a guest can choose when registering."""
    raise NotImplementedError("TODO(Beytullah)")


def register_user(cur, organization_id, full_name, email, password_hash, student_no=None):
    """FR-01: INSERT users row with status='pending', role='member', tier_id NULL. Return user_id."""
    raise NotImplementedError("TODO(Beytullah)")


def get_user_by_email(cur, email):
    """FR-01: for login. Return row incl. password_hash, status, is_active."""
    raise NotImplementedError("TODO(Beytullah)")


def list_users(cur, org_id, status=None):
    """FR-02: users of the admin's organization, optional status filter."""
    raise NotImplementedError("TODO(Beytullah)")


def approve_user(cur, org_id, user_id):
    """FR-01/02: UPDATE status='approved', approved_at=NOW(), tier_id = org's default tier
    (SELECT tier_id FROM membership_tiers WHERE organization_id=%s AND is_default)."""
    raise NotImplementedError("TODO(Beytullah)")


def reject_user(cur, org_id, user_id):
    raise NotImplementedError("TODO(Beytullah)")


def update_user_role_tier(cur, org_id, user_id, role, tier_id):
    """FR-02: tier must belong to the same organization (check in SQL)."""
    raise NotImplementedError("TODO(Beytullah)")


def deactivate_user(cur, org_id, user_id):
    raise NotImplementedError("TODO(Beytullah)")


def delete_user(cur, org_id, user_id):
    """FR-02: fails with psycopg2.errors.ForeignKeyViolation if the user has history (RESTRICT)
    -> catch it and tell the admin to deactivate instead."""
    raise NotImplementedError("TODO(Beytullah)")


def update_profile(cur, user_id, full_name, email):
    raise NotImplementedError("TODO(Beytullah)")


def update_password(cur, user_id, password_hash):
    raise NotImplementedError("TODO(Beytullah)")


# membership_tiers — FR-03
def list_tiers(cur, org_id):
    raise NotImplementedError("TODO(Beytullah)")


def create_tier(cur, org_id, name, max_active_reservations, max_hours_per_week, max_advance_days,
                description=None, is_default=False):
    raise NotImplementedError("TODO(Beytullah)")


def update_tier(cur, org_id, tier_id, **fields):
    raise NotImplementedError("TODO(Beytullah)")


def delete_tier(cur, org_id, tier_id):
    """Blocked by FK RESTRICT while users still have this tier."""
    raise NotImplementedError("TODO(Beytullah)")


def quota_report(cur, org_id):
    """Q-03: members who used > 80% of max_hours_per_week this week
    (JOIN users-membership_tiers-reservations, SUM(EXTRACT(EPOCH FROM end_time-start_time))/3600,
    GROUP BY, HAVING)."""
    raise NotImplementedError("TODO(Beytullah)")
