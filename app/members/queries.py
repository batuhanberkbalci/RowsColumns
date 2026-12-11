"""All SQL of the members module — owner: Batuhan Berk Balcı.

Tables owned: user_certifications (FR-13, FR-15), penalties (FR-14, FR-15).
Complex query: Q-06 certification risk.

Every function takes a psycopg2 cursor (RealDictCursor) as its first argument and uses
parameterized SQL only (NFR-02). Functions that write raise RuleViolation on a business-rule
failure; callers run them inside app.db.transaction() so the transaction is rolled back.

Organization scoping (BR-0): a certification belongs to the organization of its category
(and its user — both are checked to be the same on insert); a penalty belongs to the
organization of the penalized user. Every read and write filters by org_id.

PUBLIC INTERFACE FOR OTHER MODULES (keep these signatures stable):
    check_certification_for_booking(cur, user_id, equipment_id, end_time)   -> Malek, FR-10
    has_valid_certification(cur, user_id, category_id, on_date)              -> anyone
    total_penalty_points(cur, user_id)                                       -> anyone
"""
from app.errors import RuleViolation

CERT_STATUSES = ("active", "revoked")
CERT_VALIDITY = ("valid", "expired", "revoked")  # derived, not stored
PENALTY_REASONS = ("no_show", "late_return", "damage", "misuse")
MIN_POINTS, MAX_POINTS = 1, 10


# =============================================================================================
# Lookups on other modules' tables, used to fill this module's forms (read-only)
# =============================================================================================

def list_org_members(cur, org_id):
    """Approved, active members of the organization (targets of certifications and penalties)."""
    cur.execute(
        """
        SELECT user_id, full_name, email, student_no
        FROM users
        WHERE organization_id = %s AND role = 'member' AND status = 'approved' AND is_active
        ORDER BY full_name
        """,
        (org_id,),
    )
    return cur.fetchall()


def get_org_member(cur, org_id, user_id):
    """One user of the organization (any role/status) or None."""
    cur.execute(
        """
        SELECT user_id, full_name, email, student_no, role, status, is_active
        FROM users
        WHERE organization_id = %s AND user_id = %s
        """,
        (org_id, user_id),
    )
    return cur.fetchone()


def list_training_categories(cur, org_id):
    """Categories of the organization that require a certification."""
    cur.execute(
        """
        SELECT category_id, name, max_session_hours
        FROM equipment_categories
        WHERE organization_id = %s AND requires_training
        ORDER BY name
        """,
        (org_id,),
    )
    return cur.fetchall()


def get_category(cur, org_id, category_id):
    cur.execute(
        """
        SELECT category_id, name, requires_training
        FROM equipment_categories
        WHERE organization_id = %s AND category_id = %s
        """,
        (org_id, category_id),
    )
    return cur.fetchone()


def list_recent_reservations(cur, org_id, days=90, limit=300):
    """Past/current reservations of the organization, for linking a penalty to its cause."""
    cur.execute(
        """
        SELECT r.reservation_id, r.user_id, r.start_time, r.end_time, r.status,
               u.full_name, e.name AS equipment_name
        FROM reservations r
        JOIN users u ON u.user_id = r.user_id
        JOIN equipment e ON e.equipment_id = r.equipment_id
        WHERE u.organization_id = %s
          AND r.start_time >= NOW() - make_interval(days => %s)
          AND r.start_time <= NOW()
        ORDER BY r.start_time DESC
        LIMIT %s
        """,
        (org_id, days, limit),
    )
    return cur.fetchall()


# =============================================================================================
# user_certifications — FR-13 (grant / renew / revoke), FR-15 (view)
# =============================================================================================

# validity is derived from status + expires_at (never stored, see M2 normalization note).
_CERT_SELECT = """
    SELECT uc.user_id, uc.category_id, uc.granted_at, uc.expires_at, uc.status,
           CASE
               WHEN uc.status = 'revoked' THEN 'revoked'
               WHEN uc.expires_at IS NOT NULL AND uc.expires_at < CURRENT_DATE THEN 'expired'
               ELSE 'valid'
           END AS validity,
           u.full_name, u.email, u.student_no,
           c.name AS category_name
    FROM user_certifications uc
    JOIN users u                ON u.user_id = uc.user_id
    JOIN equipment_categories c ON c.category_id = uc.category_id
"""


def list_certifications(cur, org_id, category_id=None, validity=None, user_id=None):
    """All certificates of the organization, optionally filtered (None = no filter)."""
    cur.execute(
        f"""
        SELECT * FROM ({_CERT_SELECT}
                       WHERE c.organization_id = %(org_id)s
                         AND u.organization_id = %(org_id)s) t
        WHERE (%(category_id)s::int IS NULL OR t.category_id = %(category_id)s)
          AND (%(user_id)s::int     IS NULL OR t.user_id = %(user_id)s)
          AND (%(validity)s::text   IS NULL OR t.validity = %(validity)s)
        ORDER BY t.category_name, t.full_name
        """,
        {"org_id": org_id, "category_id": category_id, "user_id": user_id, "validity": validity},
    )
    return cur.fetchall()


def get_certification(cur, org_id, user_id, category_id):
    cur.execute(
        f"""{_CERT_SELECT}
        WHERE c.organization_id = %s AND u.organization_id = %s
          AND uc.user_id = %s AND uc.category_id = %s
        """,
        (org_id, org_id, user_id, category_id),
    )
    return cur.fetchone()


def _db_today(cur):
    """Today's date from the database clock (Europe/Istanbul), not the web server's time zone."""
    cur.execute("SELECT CURRENT_DATE AS today")
    return cur.fetchone()["today"]


def grant_certification(cur, org_id, user_id, category_id, expires_at=None, granted_at=None):
    """INSERT a new certificate after checking the cross-table rules. Returns the new row."""
    granted_at = granted_at or _db_today(cur)
    if expires_at is not None and expires_at <= granted_at:
        raise RuleViolation("The expiry date must be after the grant date.")

    member = get_org_member(cur, org_id, user_id)
    if member is None:
        raise RuleViolation("That user does not belong to your organization.")
    if member["role"] != "member" or member["status"] != "approved" or not member["is_active"]:
        raise RuleViolation("Certificates can only be granted to approved, active members.")

    category = get_category(cur, org_id, category_id)
    if category is None:
        raise RuleViolation("That category does not belong to your organization.")
    if not category["requires_training"]:
        raise RuleViolation(f"“{category['name']}” does not require training, so no certificate is needed.")

    cur.execute(
        "SELECT status FROM user_certifications WHERE user_id = %s AND category_id = %s",
        (user_id, category_id),
    )
    existing = cur.fetchone()
    if existing is not None:
        raise RuleViolation(
            f"{member['full_name']} already has a certificate for “{category['name']}” "
            f"(status: {existing['status']}). Renew it instead."
        )

    cur.execute(
        """
        INSERT INTO user_certifications (user_id, category_id, granted_at, expires_at, status)
        VALUES (%s, %s, %s, %s, 'active')
        RETURNING user_id, category_id, granted_at, expires_at, status
        """,
        (user_id, category_id, granted_at, expires_at),
    )
    return cur.fetchone()


def renew_certification(cur, org_id, user_id, category_id, new_expires_at):
    """Set a new expiry date (or NULL = no expiry) and re-activate the certificate."""
    cert = get_certification(cur, org_id, user_id, category_id)
    if cert is None:
        return None
    if new_expires_at is not None:
        if new_expires_at <= cert["granted_at"]:
            raise RuleViolation("The new expiry date must be after the grant date.")
        if new_expires_at < _db_today(cur):
            raise RuleViolation("The new expiry date is in the past; the certificate would not be valid.")
    cur.execute(
        """
        UPDATE user_certifications uc
        SET expires_at = %s, status = 'active'
        FROM equipment_categories c
        WHERE c.category_id = uc.category_id AND c.organization_id = %s
          AND uc.user_id = %s AND uc.category_id = %s
        RETURNING uc.user_id, uc.category_id, uc.granted_at, uc.expires_at, uc.status
        """,
        (new_expires_at, org_id, user_id, category_id),
    )
    return cur.fetchone()


def revoke_certification(cur, org_id, user_id, category_id):
    """Mark a certificate revoked. Returns the updated row or None if not in this organization.
    The previous state is kept in certification_history (trigger)."""
    cert = get_certification(cur, org_id, user_id, category_id)
    if cert is None:
        return None
    if cert["status"] == "revoked":
        raise RuleViolation("This certificate is already revoked. Renew it to make it valid again.")
    cur.execute(
        """
        UPDATE user_certifications uc
        SET status = 'revoked'
        FROM equipment_categories c
        WHERE c.category_id = uc.category_id AND c.organization_id = %s
          AND uc.user_id = %s AND uc.category_id = %s
        RETURNING uc.user_id, uc.category_id, uc.status
        """,
        (org_id, user_id, category_id),
    )
    return cur.fetchone()


def delete_certification(cur, org_id, user_id, category_id):
    """Remove a certificate entered by mistake (org_admin). Returns number of deleted rows."""
    cur.execute(
        """
        DELETE FROM user_certifications uc
        USING equipment_categories c
        WHERE c.category_id = uc.category_id AND c.organization_id = %s
          AND uc.user_id = %s AND uc.category_id = %s
        """,
        (org_id, user_id, category_id),
    )
    return cur.rowcount


def certified_members(cur, org_id, category_id):
    """FR-15: members holding a currently valid certificate for a category."""
    cur.execute(
        f"""{_CERT_SELECT}
        WHERE c.organization_id = %s AND uc.category_id = %s
          AND uc.status = 'active'
          AND (uc.expires_at IS NULL OR uc.expires_at >= CURRENT_DATE)
        ORDER BY u.full_name
        """,
        (org_id, category_id),
    )
    return cur.fetchall()


def my_certifications(cur, user_id):
    """FR-15: the logged-in member's certificates with expiry dates."""
    cur.execute(
        f"""{_CERT_SELECT}
        WHERE uc.user_id = %s
        ORDER BY c.name
        """,
        (user_id,),
    )
    return cur.fetchall()


def has_valid_certification(cur, user_id, category_id, on_date):
    """True if the user has an active certificate for the category that is valid on on_date.

    Rule (BR-6): status = 'active' AND (expires_at IS NULL OR expires_at >= on_date).
    """
    cur.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM user_certifications
            WHERE user_id = %s AND category_id = %s AND status = 'active'
              AND (expires_at IS NULL OR expires_at >= %s)
        ) AS ok
        """,
        (user_id, category_id, on_date),
    )
    return cur.fetchone()["ok"]


def check_certification_for_booking(cur, user_id, equipment_id, end_time):
    """Booking check for FR-10 (called by app/reservations inside its INSERT/UPDATE transaction).

    Raises RuleViolation if the item's category requires training and the user has no
    certificate that is valid until the reservation's end date. Does nothing otherwise.
    """
    cur.execute(
        """
        SELECT c.category_id, c.name, c.requires_training
        FROM equipment e
        JOIN equipment_categories c ON c.category_id = e.category_id
        WHERE e.equipment_id = %s
        """,
        (equipment_id,),
    )
    row = cur.fetchone()
    if row is None or not row["requires_training"]:
        return
    end_date = end_time.date() if hasattr(end_time, "date") else end_time
    if not has_valid_certification(cur, user_id, row["category_id"], end_date):
        raise RuleViolation(
            f"“{row['name']}” requires a training certificate that is valid until the end of the "
            f"reservation. Ask a lab manager to grant or renew it."
        )


# =============================================================================================
# penalties — FR-14 (record / edit / remove), FR-15 (view)
# =============================================================================================

_PENALTY_SELECT = """
    SELECT p.penalty_id, p.user_id, p.reservation_id, p.issued_by, p.reason, p.points,
           p.issued_at, p.notes,
           u.full_name, u.email,
           i.full_name AS issued_by_name,
           r.start_time AS reservation_start, e.name AS equipment_name
    FROM penalties p
    JOIN users u             ON u.user_id = p.user_id
    LEFT JOIN users i        ON i.user_id = p.issued_by
    LEFT JOIN reservations r ON r.reservation_id = p.reservation_id
    LEFT JOIN equipment e    ON e.equipment_id = r.equipment_id
"""


def _validate_penalty(reason, points):
    if reason not in PENALTY_REASONS:
        raise RuleViolation("Choose a valid penalty reason.")
    if not isinstance(points, int) or not (MIN_POINTS <= points <= MAX_POINTS):
        raise RuleViolation(f"Points must be a whole number between {MIN_POINTS} and {MAX_POINTS}.")


def _check_reservation_of_member(cur, org_id, user_id, reservation_id):
    if reservation_id is None:
        return
    cur.execute(
        """
        SELECT r.user_id
        FROM reservations r
        JOIN users u ON u.user_id = r.user_id
        WHERE r.reservation_id = %s AND u.organization_id = %s
        """,
        (reservation_id, org_id),
    )
    row = cur.fetchone()
    if row is None:
        raise RuleViolation("That reservation does not belong to your organization.")
    if row["user_id"] != user_id:
        raise RuleViolation("The selected reservation was made by a different member.")


def list_penalties(cur, org_id, user_id=None, reason=None):
    cur.execute(
        f"""{_PENALTY_SELECT}
        WHERE u.organization_id = %(org_id)s
          AND (%(user_id)s::int IS NULL OR p.user_id = %(user_id)s)
          AND (%(reason)s::text IS NULL OR p.reason = %(reason)s)
        ORDER BY p.issued_at DESC, p.penalty_id DESC
        """,
        {"org_id": org_id, "user_id": user_id, "reason": reason},
    )
    return cur.fetchall()


def get_penalty(cur, org_id, penalty_id):
    cur.execute(
        f"""{_PENALTY_SELECT}
        WHERE u.organization_id = %s AND p.penalty_id = %s
        """,
        (org_id, penalty_id),
    )
    return cur.fetchone()


def create_penalty(cur, org_id, issued_by, user_id, reason, points, reservation_id=None, notes=None):
    """INSERT a penalty after checking same-organization rules. Returns the new penalty_id."""
    _validate_penalty(reason, points)
    member = get_org_member(cur, org_id, user_id)
    if member is None:
        raise RuleViolation("That user does not belong to your organization.")
    if member["role"] != "member":
        raise RuleViolation("Penalties can only be given to members.")
    _check_reservation_of_member(cur, org_id, user_id, reservation_id)
    cur.execute(
        """
        INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points, notes)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING penalty_id
        """,
        (user_id, reservation_id, issued_by, reason, points, notes or None),
    )
    return cur.fetchone()["penalty_id"]


def update_penalty(cur, org_id, penalty_id, reason, points, reservation_id=None, notes=None):
    """org_admin edits reason / points / linked reservation / notes. Returns rows updated (0 or 1)."""
    _validate_penalty(reason, points)
    current = get_penalty(cur, org_id, penalty_id)
    if current is None:
        return 0
    _check_reservation_of_member(cur, org_id, current["user_id"], reservation_id)
    cur.execute(
        """
        UPDATE penalties
        SET reason = %s, points = %s, reservation_id = %s, notes = %s
        WHERE penalty_id = %s
        """,
        (reason, points, reservation_id, notes or None, penalty_id),
    )
    return cur.rowcount


def delete_penalty(cur, org_id, penalty_id):
    """org_admin removes a penalty. Returns rows deleted (0 if not in this organization)."""
    cur.execute(
        """
        DELETE FROM penalties p
        USING users u
        WHERE u.user_id = p.user_id AND u.organization_id = %s AND p.penalty_id = %s
        """,
        (org_id, penalty_id),
    )
    return cur.rowcount


def penalty_totals(cur, org_id):
    """Penalty count and point total per member of the organization (members without penalties: 0)."""
    cur.execute(
        """
        SELECT u.user_id, u.full_name, u.email,
               COUNT(p.penalty_id)         AS penalty_count,
               COALESCE(SUM(p.points), 0)  AS total_points,
               MAX(p.issued_at)            AS last_issued_at
        FROM users u
        LEFT JOIN penalties p ON p.user_id = u.user_id
        WHERE u.organization_id = %s AND u.role = 'member'
        GROUP BY u.user_id, u.full_name, u.email
        HAVING COUNT(p.penalty_id) > 0
        ORDER BY total_points DESC, u.full_name
        """,
        (org_id,),
    )
    return cur.fetchall()


def my_penalties(cur, user_id):
    """FR-15: the logged-in member's penalty history."""
    cur.execute(
        f"""{_PENALTY_SELECT}
        WHERE p.user_id = %s
        ORDER BY p.issued_at DESC
        """,
        (user_id,),
    )
    return cur.fetchall()


def total_penalty_points(cur, user_id):
    cur.execute(
        "SELECT COALESCE(SUM(points), 0) AS total FROM penalties WHERE user_id = %s",
        (user_id,),
    )
    return int(cur.fetchone()["total"])


# =============================================================================================
# Q-06 Certification risk (complex query, FR-13 / FR-15)
# =============================================================================================

SQL_Q06_CERTIFICATION_RISK = """
    SELECT r.reservation_id, r.start_time, r.end_time,
           u.user_id, u.full_name, u.email,
           e.equipment_id, e.name AS equipment_name,
           c.category_id, c.name AS category_name,
           uc.status AS certificate_status, uc.expires_at,
           CASE
               WHEN uc.user_id IS NULL     THEN 'missing'
               WHEN uc.status = 'revoked'  THEN 'revoked'
               ELSE 'expires_before_end'
           END AS risk,
           COALESCE(pp.total_points, 0) AS penalty_points,
           h.action AS last_action, h.changed_at AS last_changed_at, h.changed_by_name AS last_changed_by
    FROM reservations r
    JOIN users u                ON u.user_id = r.user_id
    JOIN equipment e            ON e.equipment_id = r.equipment_id
    JOIN equipment_categories c ON c.category_id = e.category_id
    LEFT JOIN user_certifications uc
           ON uc.user_id = r.user_id AND uc.category_id = c.category_id
    LEFT JOIN (                          -- nested aggregate: penalty points per member
           SELECT p.user_id, SUM(p.points) AS total_points
           FROM penalties p
           GROUP BY p.user_id
         ) pp ON pp.user_id = r.user_id
    LEFT JOIN LATERAL (                  -- latest change of that certificate (certification_history)
           SELECT ch.action, ch.changed_at, s.full_name AS changed_by_name
           FROM certification_history ch
           LEFT JOIN users s ON s.user_id = ch.changed_by
           WHERE ch.user_id = r.user_id AND ch.category_id = c.category_id
           ORDER BY ch.changed_at DESC, ch.history_id DESC
           LIMIT 1
         ) h ON TRUE
    WHERE c.organization_id = %s
      AND c.requires_training
      AND r.status = 'booked'
      AND r.start_time >= NOW()
      AND (   uc.user_id IS NULL                       -- no certificate at all
           OR uc.status = 'revoked'                    -- certificate revoked
           OR uc.expires_at < r.end_time::date)        -- expires before the reservation ends
    ORDER BY r.start_time, u.full_name
"""


def certification_risk(cur, org_id):
    """Q-06: upcoming reservations on training-required equipment whose member has no valid
    certificate for the whole reservation, with the member's total penalty points and the last
    recorded change of that certificate (revoked / shortened / deleted, when and by whom)."""
    cur.execute(SQL_Q06_CERTIFICATION_RISK, (org_id,))
    return cur.fetchall()


# =============================================================================================
# certification_history — every grant / renewal / revocation / deletion (written by a DB trigger)
# =============================================================================================

def certification_history(cur, org_id, user_id=None, category_id=None, limit=500):
    """Change log of the organization's certificates, newest first (FR-13, FR-15)."""
    cur.execute(
        """
        SELECT ch.history_id, ch.user_id, ch.category_id, ch.action, ch.granted_at, ch.expires_at,
               ch.status, ch.changed_at, u.full_name, c.name AS category_name, s.full_name AS changed_by_name
        FROM certification_history ch
        JOIN users u                ON u.user_id = ch.user_id
        JOIN equipment_categories c ON c.category_id = ch.category_id
        LEFT JOIN users s           ON s.user_id = ch.changed_by
        WHERE c.organization_id = %(org)s
          AND (%(user)s::int IS NULL OR ch.user_id = %(user)s)
          AND (%(cat)s::int  IS NULL OR ch.category_id = %(cat)s)
        ORDER BY ch.changed_at DESC, ch.history_id DESC
        LIMIT %(limit)s
        """,
        {"org": org_id, "user": user_id, "cat": category_id, "limit": limit},
    )
    return cur.fetchall()
