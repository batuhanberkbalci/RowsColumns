"""All SQL of the auth module — owner: Beytullah Kaan Baba.

Tables: organizations (read; rows come from the seed), users, membership_tiers.
Complex query: Q-03 (weekly quota report).
Every function takes a psycopg2 cursor (RealDictCursor) as its first argument and uses
parameterized SQL only (NFR-02). Functions that write raise RuleViolation on a business-rule
failure; callers run them inside app.db.transaction() so the transaction is rolled back.
"""
from psycopg2 import errors as pg_errors

from app.db import savepoint
from app.errors import RuleViolation

VALID_ROLES = ("org_admin", "lab_manager", "member")
VALID_STATUSES = ("pending", "approved", "rejected")
MIN_PASSWORD_LENGTH = 8
MAX_NAME, MAX_EMAIL, MAX_STUDENT_NO = 100, 120, 20  # column lengths of users


def _clean_identity(full_name, email):
    name_clean = " ".join((full_name or "").split())
    email_clean = (email or "").strip().lower()
    if not (2 <= len(name_clean) <= MAX_NAME):
        raise RuleViolation(f"Full name must be between 2 and {MAX_NAME} characters.")
    local, _, domain = email_clean.partition("@")
    if not local or "." not in domain or " " in email_clean or len(email_clean) > MAX_EMAIL:
        raise RuleViolation("Please enter a valid email address.")
    return name_clean, email_clean


def validate_password(password, confirm=None):
    """NFR-01: shared by registration and password change (the hash is made by the route)."""
    if password is None or len(password) < MIN_PASSWORD_LENGTH:
        raise RuleViolation(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if confirm is not None and password != confirm:
        raise RuleViolation("The two passwords do not match.")


# =============================================================================================
# FR-01: Registration & Login
# =============================================================================================

def list_organizations_for_registration(cur):
    """FR-01: organizations a guest can choose when registering."""
    cur.execute(
        """
        SELECT organization_id, name, type
        FROM organizations
        ORDER BY name
        """
    )
    return cur.fetchall()


def register_user(cur, organization_id, full_name, email, password_hash, student_no=None):
    """FR-01: INSERT users row with status='pending', role='member', tier_id NULL. Return user_id."""
    name_clean, email_clean = _clean_identity(full_name, email)
    sno_clean = (student_no or "").strip() or None
    if sno_clean is not None and len(sno_clean) > MAX_STUDENT_NO:
        raise RuleViolation(f"Student number must be at most {MAX_STUDENT_NO} characters.")
    if organization_id is None:
        raise RuleViolation("Choose an organization.")

    try:
        with savepoint(cur):
            cur.execute(
                """
                INSERT INTO users
                    (organization_id, tier_id, full_name, email, password_hash, role, student_no, status)
                VALUES (%s, NULL, %s, %s, %s, 'member', %s, 'pending')
                RETURNING user_id
                """,
                (organization_id, name_clean, email_clean, password_hash, sno_clean),
            )
    except pg_errors.UniqueViolation:
        raise RuleViolation("This email or student number is already registered.")
    except pg_errors.ForeignKeyViolation:
        raise RuleViolation("Selected organization does not exist.")

    return cur.fetchone()["user_id"]


def get_user_by_email(cur, email):
    """FR-01: for login. Return row incl. password_hash, status, is_active."""
    cur.execute(
        """
        SELECT u.user_id, u.organization_id, o.name AS organization_name, u.tier_id,
               u.full_name, u.email, u.password_hash, u.role, u.student_no,
               u.status, u.is_active
        FROM users u
        JOIN organizations o ON o.organization_id = u.organization_id
        WHERE lower(u.email) = %s
        """,
        ((email or "").strip().lower(),),
    )
    return cur.fetchone()


# =============================================================================================
# FR-02: User Management & Profile
# =============================================================================================

def get_user_in_org(cur, org_id, user_id):
    cur.execute(
        """
        SELECT u.user_id, u.organization_id, u.tier_id, u.full_name, u.email,
               u.role, u.student_no, u.status, u.is_active, u.created_at, u.approved_at,
               t.name AS tier_name
        FROM users u
        LEFT JOIN membership_tiers t ON t.tier_id = u.tier_id
        WHERE u.organization_id = %s AND u.user_id = %s
        """,
        (org_id, user_id),
    )
    return cur.fetchone()


def list_users(cur, org_id, status=None):
    """FR-02: users of the admin's organization, optional status filter."""
    if status is not None and status not in VALID_STATUSES:
        raise RuleViolation("Invalid status filter.")

    cur.execute(
        """
        SELECT u.user_id, u.organization_id, u.tier_id, u.full_name, u.email,
               u.role, u.student_no, u.status, u.is_active, u.created_at, u.approved_at,
               t.name AS tier_name
        FROM users u
        LEFT JOIN membership_tiers t ON t.tier_id = u.tier_id
        WHERE u.organization_id = %(org_id)s
          AND (%(status)s::text IS NULL OR u.status = %(status)s)
        ORDER BY
            CASE u.status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,
            u.full_name
        """,
        {"org_id": org_id, "status": status},
    )
    return cur.fetchall()


def approve_user(cur, org_id, user_id):
    """FR-01/02: UPDATE status='approved', approved_at=NOW(), tier_id = org's default tier."""
    cur.execute(
        """
        SELECT tier_id
        FROM membership_tiers
        WHERE organization_id = %s AND is_default = TRUE
        """,
        (org_id,),
    )
    default_tier = cur.fetchone()
    if default_tier is None:
        raise RuleViolation("No default membership tier is configured for this organization.")

    user = get_user_in_org(cur, org_id, user_id)
    if user is None:
        return None  # not in this organization -> 404
    if user["status"] == "approved":
        raise RuleViolation("This account is already approved.")

    cur.execute(
        """
        UPDATE users
        SET status = 'approved',
            approved_at = NOW(),
            tier_id = COALESCE(tier_id, %s)
        WHERE organization_id = %s AND user_id = %s AND status <> 'approved'
        RETURNING user_id, status, tier_id, approved_at
        """,
        (default_tier["tier_id"], org_id, user_id),
    )
    return cur.fetchone()


def reject_user(cur, org_id, user_id):
    """FR-02: only a pending registration can be rejected (approved accounts are deactivated)."""
    user = get_user_in_org(cur, org_id, user_id)
    if user is None:
        return None
    if user["status"] != "pending":
        raise RuleViolation("Only pending registrations can be rejected. Deactivate approved accounts instead.")
    cur.execute(
        """
        UPDATE users
        SET status = 'rejected', tier_id = NULL
        WHERE organization_id = %s AND user_id = %s AND status = 'pending'
        RETURNING user_id, status
        """,
        (org_id, user_id),
    )
    return cur.fetchone()


def _count_active_admins(cur, org_id, excluding_user_id):
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM users
        WHERE organization_id = %s AND role = 'org_admin' AND status = 'approved' AND is_active
          AND user_id <> %s
        """,
        (org_id, excluding_user_id),
    )
    return cur.fetchone()["n"]


def _guard_admin_change(cur, org_id, user, acting_user_id, action):
    """An admin cannot lock themselves out, and an organization always keeps one active admin."""
    if acting_user_id is not None and user["user_id"] == acting_user_id:
        raise RuleViolation(f"You cannot {action} your own account.")
    if user["role"] == "org_admin" and _count_active_admins(cur, org_id, user["user_id"]) == 0:
        raise RuleViolation(f"Cannot {action} the last active administrator of the organization.")


def update_user_role_tier(cur, org_id, user_id, role, tier_id, acting_user_id=None):
    """FR-02: tier must belong to the same organization (check in SQL)."""
    if role not in VALID_ROLES:
        raise RuleViolation("Invalid role selected.")
    user = get_user_in_org(cur, org_id, user_id)
    if user is None:
        return None
    if user["status"] != "approved":
        raise RuleViolation("Approve the registration before changing the role or tier.")
    if tier_id is None:
        raise RuleViolation("An approved user must have a membership tier.")
    if user["role"] == "org_admin" and role != "org_admin":
        _guard_admin_change(cur, org_id, user, acting_user_id, "demote")

    if tier_id is not None:
        cur.execute(
            "SELECT 1 FROM membership_tiers WHERE organization_id = %s AND tier_id = %s",
            (org_id, tier_id),
        )
        if cur.fetchone() is None:
            raise RuleViolation("Selected membership tier does not belong to your organization.")

    cur.execute(
        """
        UPDATE users
        SET role = %s, tier_id = %s
        WHERE organization_id = %s AND user_id = %s
        RETURNING user_id, role, tier_id
        """,
        (role, tier_id, org_id, user_id),
    )
    return cur.fetchone()


def deactivate_user(cur, org_id, user_id, acting_user_id=None):
    """FR-02 / BR-9: deactivated users keep their history but cannot log in or reserve.
    Their upcoming bookings are cancelled in the same transaction so the slots become free."""
    user = get_user_in_org(cur, org_id, user_id)
    if user is None:
        return None
    _guard_admin_change(cur, org_id, user, acting_user_id, "deactivate")
    cur.execute(
        """
        UPDATE reservations SET status = 'cancelled'
        WHERE user_id = %s AND status = 'booked' AND start_time > NOW()
        """,
        (user_id,),
    )
    cur.execute(
        """
        UPDATE users
        SET is_active = FALSE
        WHERE organization_id = %s AND user_id = %s
        RETURNING user_id, is_active
        """,
        (org_id, user_id),
    )
    return cur.fetchone()


def activate_user(cur, org_id, user_id):
    cur.execute(
        """
        UPDATE users
        SET is_active = TRUE
        WHERE organization_id = %s AND user_id = %s
        RETURNING user_id, is_active
        """,
        (org_id, user_id),
    )
    return cur.fetchone()


def delete_user(cur, org_id, user_id, acting_user_id=None):
    """FR-02: fails with ForeignKeyViolation if the user has history (RESTRICT)."""
    user = get_user_in_org(cur, org_id, user_id)
    if user is None:
        return None
    _guard_admin_change(cur, org_id, user, acting_user_id, "delete")
    try:
        with savepoint(cur):
            cur.execute(
                """
                DELETE FROM users
                WHERE organization_id = %s AND user_id = %s
                RETURNING user_id, full_name
                """,
                (org_id, user_id),
            )
    except pg_errors.ForeignKeyViolation:
        raise RuleViolation(
            "This user has reservation or penalty history and cannot be deleted. Deactivate instead."
        )
    return cur.fetchone()


def update_profile(cur, user_id, full_name, email):
    name_clean, email_clean = _clean_identity(full_name, email)
    try:
        with savepoint(cur):
            cur.execute(
                """
                UPDATE users
                SET full_name = %s, email = %s
                WHERE user_id = %s
                RETURNING user_id, full_name, email
                """,
                (name_clean, email_clean, user_id),
            )
    except pg_errors.UniqueViolation:
        raise RuleViolation("That email address is already in use.")
    return cur.fetchone()


def update_password(cur, user_id, password_hash):
    cur.execute(
        """
        UPDATE users
        SET password_hash = %s
        WHERE user_id = %s
        RETURNING user_id
        """,
        (password_hash, user_id),
    )
    return cur.fetchone()


# =============================================================================================
# FR-03: Membership Tiers CRUD
# =============================================================================================

TIER_LIMIT_MAX = 10000  # keeps form input far below the INT range


def _validate_tier_limits(name, max_active, max_hours, max_advance):
    if not name or not (2 <= len(name.strip()) <= 50):
        raise RuleViolation("Tier name must be between 2 and 50 characters.")
    for val, label in (
        (max_active, "Max active reservations"),
        (max_hours, "Max hours per week"),
        (max_advance, "Max advance days"),
    ):
        if not isinstance(val, int) or isinstance(val, bool) or val <= 0:
            raise RuleViolation(f"{label} must be a positive integer.")
        if val > TIER_LIMIT_MAX:
            raise RuleViolation(f"{label} must be at most {TIER_LIMIT_MAX}.")


def list_tiers(cur, org_id):
    cur.execute(
        """
        SELECT t.tier_id, t.organization_id, t.name, t.max_active_reservations,
               t.max_hours_per_week, t.max_advance_days, t.description, t.is_default,
               COUNT(u.user_id) AS member_count
        FROM membership_tiers t
        LEFT JOIN users u ON u.tier_id = t.tier_id
        WHERE t.organization_id = %s
        GROUP BY t.tier_id
        ORDER BY t.is_default DESC, t.name
        """,
        (org_id,),
    )
    return cur.fetchall()


def get_tier(cur, org_id, tier_id):
    cur.execute(
        """
        SELECT tier_id, organization_id, name, max_active_reservations,
               max_hours_per_week, max_advance_days, description, is_default
        FROM membership_tiers
        WHERE organization_id = %s AND tier_id = %s
        """,
        (org_id, tier_id),
    )
    return cur.fetchone()


def create_tier(cur, org_id, name, max_active_reservations, max_hours_per_week, max_advance_days,
                description=None, is_default=False):
    _validate_tier_limits(name, max_active_reservations, max_hours_per_week, max_advance_days)

    if is_default:
        cur.execute(
            "UPDATE membership_tiers SET is_default = FALSE WHERE organization_id = %s AND is_default",
            (org_id,),
        )

    try:
        with savepoint(cur):
            cur.execute(
                """
                INSERT INTO membership_tiers
                    (organization_id, name, max_active_reservations, max_hours_per_week,
                     max_advance_days, description, is_default)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING tier_id, organization_id, name, max_active_reservations,
                          max_hours_per_week, max_advance_days, description, is_default
                """,
                (
                    org_id,
                    name.strip(),
                    max_active_reservations,
                    max_hours_per_week,
                    max_advance_days,
                    (description or "").strip() or None,
                    bool(is_default),
                ),
            )
    except pg_errors.UniqueViolation:
        raise RuleViolation("A membership tier with this name already exists in your organization.")

    return cur.fetchone()


def update_tier(cur, org_id, tier_id, **fields):
    current = get_tier(cur, org_id, tier_id)
    if current is None:
        return None

    merged = {
        "name": fields.get("name", current["name"]),
        "max_active_reservations": fields.get(
            "max_active_reservations", current["max_active_reservations"]
        ),
        "max_hours_per_week": fields.get("max_hours_per_week", current["max_hours_per_week"]),
        "max_advance_days": fields.get("max_advance_days", current["max_advance_days"]),
        "description": fields.get("description", current["description"]),
        "is_default": bool(fields.get("is_default", current["is_default"])),
    }
    _validate_tier_limits(
        merged["name"],
        merged["max_active_reservations"],
        merged["max_hours_per_week"],
        merged["max_advance_days"],
    )

    if current["is_default"] and not merged["is_default"]:
        raise RuleViolation("An organization needs a default tier: make another tier the default instead.")
    if merged["is_default"] and not current["is_default"]:
        cur.execute(
            "UPDATE membership_tiers SET is_default = FALSE WHERE organization_id = %s AND is_default",
            (org_id,),
        )

    try:
        with savepoint(cur):
            cur.execute(
                """
                UPDATE membership_tiers
                SET name = %s,
                    max_active_reservations = %s,
                    max_hours_per_week = %s,
                    max_advance_days = %s,
                    description = %s,
                    is_default = %s
                WHERE organization_id = %s AND tier_id = %s
                RETURNING tier_id, organization_id, name, max_active_reservations,
                          max_hours_per_week, max_advance_days, description, is_default
                """,
                (
                    merged["name"].strip(),
                    merged["max_active_reservations"],
                    merged["max_hours_per_week"],
                    merged["max_advance_days"],
                    (merged["description"] or "").strip() or None,
                    merged["is_default"],
                    org_id,
                    tier_id,
                ),
            )
    except pg_errors.UniqueViolation:
        raise RuleViolation("A membership tier with this name already exists in your organization.")

    return cur.fetchone()


def delete_tier(cur, org_id, tier_id):
    """Blocked by FK RESTRICT while users still have this tier."""
    tier = get_tier(cur, org_id, tier_id)
    if tier is None:
        return None
    if tier["is_default"]:
        raise RuleViolation("The default tier cannot be deleted: newly approved members receive it.")
    try:
        with savepoint(cur):
            cur.execute(
                """
                DELETE FROM membership_tiers
                WHERE organization_id = %s AND tier_id = %s
                RETURNING tier_id, name
                """,
                (org_id, tier_id),
            )
    except pg_errors.ForeignKeyViolation:
        raise RuleViolation("Cannot delete this tier because users are still assigned to it.")
    return cur.fetchone()


# =============================================================================================
# Q-03: Weekly Quota Report (> 80% of max_hours_per_week this week)
# =============================================================================================

SQL_Q03_QUOTA_REPORT = """
    SELECT u.user_id, u.full_name, u.email,
           t.name AS tier_name, t.max_hours_per_week,
           ROUND(
               SUM(EXTRACT(EPOCH FROM (r.end_time - r.start_time)) / 3600.0)::numeric,
               2
           ) AS used_hours,
           ROUND(
               (SUM(EXTRACT(EPOCH FROM (r.end_time - r.start_time)) / 3600.0)
                / t.max_hours_per_week * 100)::numeric,
               1
           ) AS usage_percent
    FROM users u
    JOIN membership_tiers t ON t.tier_id = u.tier_id
    JOIN reservations r     ON r.user_id = u.user_id
    WHERE u.organization_id = %s
      AND u.status = 'approved'
      AND r.status NOT IN ('cancelled', 'no_show')
      AND r.start_time >= date_trunc('week', CURRENT_TIMESTAMP)
      AND r.start_time <  date_trunc('week', CURRENT_TIMESTAMP) + INTERVAL '7 days'
    GROUP BY u.user_id, u.full_name, u.email, t.name, t.max_hours_per_week
    HAVING SUM(EXTRACT(EPOCH FROM (r.end_time - r.start_time)) / 3600.0)
           > 0.8 * t.max_hours_per_week
    ORDER BY usage_percent DESC, u.full_name
"""


def quota_report(cur, org_id):
    """Q-03: members who used > 80% of max_hours_per_week this week."""
    cur.execute(SQL_Q03_QUOTA_REPORT, (org_id,))
    return cur.fetchall()