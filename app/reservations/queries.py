"""All SQL of the reservations module — owner: Malek Al Soufi.

Tables: reservations (FR-10, FR-11), usage_sessions (FR-12). Complex query: Q-05.

The booking transaction (FR-10, NFR-05) checks, with SELECTs, before the INSERT/UPDATE:
  0. the times are valid: end > start, start in the future, purpose not too long
  1. the user is an approved, active user of the organization with a tier      (users row locked)
     and the item belongs to the organization and has status 'available'      (equipment row locked)
  2. duration <= category max_session_hours, and the slot lies inside the location's opening hours
  3. no overlapping active reservation of the item (status IN ('booked','checked_in'))
       existing.start_time < new.end_time AND existing.end_time > new.start_time
  4. no planned/in_progress maintenance overlapping   -> app.equipment.queries.is_under_maintenance
  5. tier limits: days in advance, active reservations, hours in the ISO week of the booking
  6. certification -> app.members.queries.check_certification_for_booking(cur, user_id, equipment_id, end_time)
Any failure raises RuleViolation; db.transaction() rolls everything back.

Concurrency (M2 feedback): SELECT ... FOR UPDATE on the equipment row serializes two bookings of
the same item, and on the users row serializes two bookings of the same member (tier limits).
The exclusion constraint excl_reservation_overlap (sql/schema/08_reservations.sql) is the final
guarantee in the database itself; if it fires, the user gets the same "already booked" message.

Status and usage_sessions always change together in one transaction (check-in, check-out), and
the deferred constraint trigger trg_reservation_session_consistency verifies it at COMMIT.
"""
from datetime import timedelta

from psycopg2 import errors as pg_errors

from app.db import savepoint
from app.equipment.queries import is_under_maintenance
from app.errors import RuleViolation
from app.members.queries import check_certification_for_booking

ACTIVE_STATUSES = ("booked", "checked_in")
STATUSES = ("booked", "checked_in", "completed", "cancelled", "no_show")
RETURN_CONDITIONS = ("good", "minor_issue", "damaged")
CHECK_IN_EARLY = timedelta(minutes=15)   # check-in allowed from 15 min before the start
NO_SHOW_GRACE = timedelta(minutes=15)    # a booking becomes a no-show 15 min after its start
MAX_PURPOSE = 255


def db_now(cur):
    """Current time of the database (Europe/Istanbul, TIMESTAMP without time zone)."""
    cur.execute("SELECT date_trunc('second', NOW())::timestamp AS now")
    return cur.fetchone()["now"]


# =============================================================================================
# Reads
# =============================================================================================

_RESERVATION_SELECT = """
    SELECT r.reservation_id, r.user_id, r.equipment_id, r.start_time, r.end_time, r.status,
           r.purpose, r.created_at,
           ROUND((EXTRACT(EPOCH FROM (r.end_time - r.start_time)) / 3600)::numeric, 2) AS hours,
           u.full_name, u.email,
           e.name AS equipment_name, e.serial_no,
           c.category_id, c.name AS category_name,
           l.location_id, l.name AS location_name, l.manager_id, l.organization_id,
           s.session_id, s.checked_in_at, s.checked_out_at, s.return_condition, s.notes AS session_notes
    FROM reservations r
    JOIN users u                ON u.user_id = r.user_id
    JOIN equipment e            ON e.equipment_id = r.equipment_id
    JOIN equipment_categories c ON c.category_id = e.category_id
    JOIN locations l            ON l.location_id = e.location_id
    LEFT JOIN usage_sessions s  ON s.reservation_id = r.reservation_id
"""


def get_reservation(cur, org_id, reservation_id):
    """One reservation of the organization (the item's location decides the organization) or None."""
    cur.execute(_RESERVATION_SELECT + " WHERE r.reservation_id = %s AND l.organization_id = %s",
                (reservation_id, org_id))
    return cur.fetchone()


def _lock_reservation_equipment(cur, org_id, reservation_id):
    """Serialize physical usage and status changes on the same equipment.

    Use the same equipment lock as booking and maintenance. Read reservation
    state again AFTER acquiring it, not from a potentially stale snapshot.
    """
    cur.execute("""
        SELECT e.equipment_id
        FROM reservations r
        JOIN equipment e ON e.equipment_id = r.equipment_id
        JOIN locations l ON l.location_id = e.location_id
        WHERE r.reservation_id = %s AND l.organization_id = %s
        FOR UPDATE OF e
    """, (reservation_id, org_id))
    if cur.fetchone() is None:
        return None
    return get_reservation(cur, org_id, reservation_id)


def list_my_reservations(cur, user_id, upcoming_only=False):
    """FR-11: the member's own reservations, newest first. upcoming_only -> booked and not started."""
    cur.execute(
        _RESERVATION_SELECT + """
        WHERE r.user_id = %s
          AND u.organization_id = l.organization_id
          AND (NOT %s OR (r.start_time > NOW() AND r.status = 'booked'))
        ORDER BY r.start_time DESC
        """,
        (user_id, upcoming_only),
    )
    return cur.fetchall()


def list_location_reservations(cur, org_id, manager_id, all_locations=False, status=None, day=None,
                               from_day=None):
    """FR-11: reservations at the locations a lab manager manages (an admin: all locations).

    Optional filters: status, day (one date), from_day (that date and later). Ordered by start time.
    """
    cur.execute(
        _RESERVATION_SELECT + """
        WHERE l.organization_id = %(org)s
          AND (%(all)s OR l.manager_id = %(manager)s)
          AND (%(status)s::text IS NULL OR r.status = %(status)s)
          AND (%(day)s::date IS NULL OR r.start_time::date = %(day)s)
          AND (%(from)s::date IS NULL OR r.end_time::date >= %(from)s)
        ORDER BY r.start_time, l.name, e.name
        """,
        {"org": org_id, "all": all_locations, "manager": manager_id, "status": status, "day": day,
         "from": from_day},
    )
    return cur.fetchall()


def list_bookable_equipment(cur, org_id):
    """Items a member can choose on the booking form: available items of the organization."""
    cur.execute(
        """
        SELECT e.equipment_id, e.name, e.serial_no, c.name AS category_name, c.max_session_hours,
               c.requires_training, l.name AS location_name, l.opening_time, l.closing_time
        FROM equipment e
        JOIN equipment_categories c ON c.category_id = e.category_id
        JOIN locations l            ON l.location_id = e.location_id
        WHERE l.organization_id = %s AND e.status = 'available'
        ORDER BY c.name, e.name
        """,
        (org_id,),
    )
    return cur.fetchall()


def usage_history(cur, org_id, user_id=None, equipment_id=None):
    """FR-12: usage sessions of the organization, optionally per user and/or per item."""
    cur.execute(
        """
        SELECT s.session_id, s.reservation_id, s.checked_in_at, s.checked_out_at, s.return_condition, s.notes,
               ROUND((EXTRACT(EPOCH FROM (s.checked_out_at - s.checked_in_at)) / 3600)::numeric, 2) AS hours_used,
               (s.checked_out_at > r.end_time) AS late,
               r.user_id, r.start_time, r.end_time, r.status,
               u.full_name, e.equipment_id, e.name AS equipment_name, e.serial_no,
               c.name AS category_name, l.name AS location_name,
               staff.full_name AS checked_in_by_name
        FROM usage_sessions s
        JOIN reservations r         ON r.reservation_id = s.reservation_id
        JOIN users u                ON u.user_id = r.user_id
        JOIN equipment e            ON e.equipment_id = r.equipment_id
        JOIN equipment_categories c ON c.category_id = e.category_id
        JOIN locations l            ON l.location_id = e.location_id
        LEFT JOIN users staff       ON staff.user_id = s.checked_in_by
        WHERE l.organization_id = %(org)s
          AND (%(user)s::int IS NULL OR r.user_id = %(user)s)
          AND (%(item)s::int IS NULL OR r.equipment_id = %(item)s)
        ORDER BY s.checked_in_at DESC
        """,
        {"org": org_id, "user": user_id, "item": equipment_id},
    )
    return cur.fetchall()


def list_org_users(cur, org_id):
    """Approved users of the organization (filter list on the usage page)."""
    cur.execute(
        """SELECT user_id, full_name FROM users
           WHERE organization_id = %s AND status = 'approved' ORDER BY full_name""",
        (org_id,),
    )
    return cur.fetchall()


def list_org_equipment(cur, org_id):
    cur.execute(
        """SELECT e.equipment_id, e.name, e.serial_no FROM equipment e
           JOIN locations l ON l.location_id = e.location_id
           WHERE l.organization_id = %s ORDER BY e.name""",
        (org_id,),
    )
    return cur.fetchall()


# =============================================================================================
# FR-10 booking checks (shared by create and reschedule)
# =============================================================================================

def _check_booking(cur, org_id, user_id, equipment_id, start_time, end_time, purpose, exclude_id=None):
    # 0. times and text
    if start_time is None or end_time is None:
        raise RuleViolation("Choose a start and an end time.")
    if end_time <= start_time:
        raise RuleViolation("The end time must be after the start time.")
    now = db_now(cur)
    if start_time <= now:
        raise RuleViolation("Reservations must start in the future.")
    if purpose is not None and len(purpose) > MAX_PURPOSE:
        raise RuleViolation(f"The purpose can be at most {MAX_PURPOSE} characters.")

    # 1a. the member (locked: two bookings of one member run one after another -> tier limits hold)
    cur.execute(
        """
        SELECT u.user_id, u.status, u.is_active, u.tier_id,
               t.name AS tier_name, t.max_active_reservations, t.max_hours_per_week, t.max_advance_days
        FROM users u
        LEFT JOIN membership_tiers t ON t.tier_id = u.tier_id
        WHERE u.user_id = %s AND u.organization_id = %s
        FOR UPDATE OF u
        """,
        (user_id, org_id),
    )
    user = cur.fetchone()
    if user is None:
        raise RuleViolation("That user does not belong to your organization.")
    if user["status"] != "approved" or not user["is_active"]:
        raise RuleViolation("Only approved, active members can make reservations.")
    if user["tier_id"] is None:
        raise RuleViolation("Your account has no membership tier yet. Ask an administrator.")

    # 1b. the item (locked: concurrent bookings of one item are serialized, NFR-05)
    cur.execute(
        """
        SELECT e.equipment_id, e.name, e.status, c.name AS category_name, c.max_session_hours,
               l.opening_time, l.closing_time
        FROM equipment e
        JOIN equipment_categories c ON c.category_id = e.category_id
        JOIN locations l            ON l.location_id = e.location_id
        WHERE e.equipment_id = %s AND l.organization_id = %s
        FOR UPDATE OF e
        """,
        (equipment_id, org_id),
    )
    item = cur.fetchone()
    if item is None:
        raise RuleViolation("That item does not exist in your organization.")
    if item["status"] != "available":
        raise RuleViolation(f"“{item['name']}” is {item['status'].replace('_', ' ')} and cannot be booked.")

    # 2. session length and opening hours
    hours = (end_time - start_time).total_seconds() / 3600
    if hours > item["max_session_hours"]:
        raise RuleViolation(
            f"“{item['category_name']}” items can be booked for at most {item['max_session_hours']} hour(s) at a time.")
    if (start_time.date() != end_time.date() or start_time.time() < item["opening_time"]
            or end_time.time() > item["closing_time"]):
        raise RuleViolation(
            f"The location is open {item['opening_time']:%H:%M}–{item['closing_time']:%H:%M}; "
            "the reservation must lie inside the opening hours of one day.")

    # 3. overlap with another active reservation of the item (BR-3)
    cur.execute(
        """
        SELECT reservation_id, start_time, end_time
        FROM reservations
        WHERE equipment_id = %s
          AND status IN ('booked', 'checked_in')
          AND start_time < %s AND end_time > %s
          AND reservation_id <> COALESCE(%s, -1)
        LIMIT 1
        """,
        (equipment_id, end_time, start_time, exclude_id),
    )
    clash = cur.fetchone()
    if clash:
        raise RuleViolation(
            f"“{item['name']}” is already booked {clash['start_time']:%d.%m.%Y %H:%M}–{clash['end_time']:%H:%M}.")

    # 4. maintenance (BR-4) — Abdullah's interface
    if is_under_maintenance(cur, equipment_id, start_time, end_time):
        raise RuleViolation(f"“{item['name']}” is scheduled for maintenance during that time.")

    # 5. tier limits (BR-5)
    days_ahead = (start_time.date() - now.date()).days
    if days_ahead > user["max_advance_days"]:
        raise RuleViolation(
            f"Your tier ({user['tier_name']}) allows booking at most {user['max_advance_days']} day(s) in advance.")
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM reservations
        WHERE user_id = %s AND status IN ('booked', 'checked_in') AND end_time > %s
          AND reservation_id <> COALESCE(%s, -1)
        """,
        (user_id, now, exclude_id),
    )
    if cur.fetchone()["n"] >= user["max_active_reservations"]:
        raise RuleViolation(
            f"Your tier ({user['tier_name']}) allows at most {user['max_active_reservations']} active reservation(s).")
    cur.execute(
        """
        SELECT COALESCE(SUM(EXTRACT(EPOCH FROM (end_time - start_time)) / 3600), 0) AS used
        FROM reservations
        WHERE user_id = %s
          AND status IN ('booked', 'checked_in', 'completed')
          AND start_time >= date_trunc('week', %s::timestamp)
          AND start_time <  date_trunc('week', %s::timestamp) + INTERVAL '7 days'
          AND reservation_id <> COALESCE(%s, -1)
        """,
        (user_id, start_time, start_time, exclude_id),
    )
    used = float(cur.fetchone()["used"])
    if used + hours > user["max_hours_per_week"]:
        raise RuleViolation(
            f"Your tier ({user['tier_name']}) allows {user['max_hours_per_week']} h per week; "
            f"you already have {used:g} h booked that week.")

    # 6. training certificate (BR-6) — Batuhan's interface
    check_certification_for_booking(cur, user_id, equipment_id, end_time)
    return item


def _exclusion_guard():
    """The database exclusion constraint is the last line of defense against a race."""
    return RuleViolation("That time slot was just booked by someone else. Choose another time.")


def create_reservation(cur, org_id, user_id, equipment_id, start_time, end_time, purpose=None):
    """FR-10: book a slot. All checks and the INSERT run in the caller's single transaction."""
    purpose = (purpose or "").strip() or None
    _check_booking(cur, org_id, user_id, equipment_id, start_time, end_time, purpose)
    try:
        with savepoint(cur):
            cur.execute(
                """
                INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status, purpose)
                VALUES (%s, %s, %s, %s, 'booked', %s)
                RETURNING *
                """,
                (user_id, equipment_id, start_time, end_time, purpose),
            )
    except pg_errors.ExclusionViolation:
        raise _exclusion_guard()
    return cur.fetchone()


# =============================================================================================
# FR-11 reschedule / cancel
# =============================================================================================

def reschedule_reservation(cur, org_id, user_id, reservation_id, start_time, end_time):
    """FR-11: the member moves an own booking that has not started; same checks, excluding itself."""
    res = get_reservation(cur, org_id, reservation_id)
    if res is None:
        return None
    if res["user_id"] != user_id:
        raise RuleViolation("You can only reschedule your own reservations.")
    if res["status"] != "booked" or res["start_time"] <= db_now(cur):
        raise RuleViolation("Only upcoming reservations that have not started can be rescheduled.")
    _check_booking(cur, org_id, user_id, res["equipment_id"], start_time, end_time, res["purpose"],
                   exclude_id=reservation_id)
    try:
        with savepoint(cur):
            cur.execute(
                """
                UPDATE reservations SET start_time = %s, end_time = %s
                WHERE reservation_id = %s AND status = 'booked'
                  AND start_time > LOCALTIMESTAMP
                RETURNING *
                """,
                (start_time, end_time, reservation_id),
            )
    except pg_errors.ExclusionViolation:
        raise _exclusion_guard()
    row = cur.fetchone()
    if row is None:
        raise RuleViolation("Reservation changed; only upcoming booked reservations can be rescheduled.")
    return row


def _staff_role(cur, org_id, staff_id, location_manager_id):
    """'admin' / 'manager' when the user may manage reservations of that location, else None."""
    cur.execute(
        """SELECT role FROM users
           WHERE user_id = %s AND organization_id = %s AND status = 'approved' AND is_active""",
        (staff_id, org_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    if row["role"] == "org_admin":
        return "admin"
    if row["role"] == "lab_manager" and location_manager_id == staff_id:
        return "manager"
    return None


def cancel_reservation(cur, org_id, reservation_id, by_user):
    """FR-11: cancel an upcoming booking — by its member, the location's lab manager or an admin.

    Returns None when the reservation is not in the organization (-> 404).
    """
    res = _lock_reservation_equipment(cur, org_id, reservation_id)
    if res is None:
        return None
    if res["user_id"] != by_user and _staff_role(cur, org_id, by_user, res["manager_id"]) is None:
        raise RuleViolation("Reservation cannot be cancelled: it is not yours and not at a location you manage.")
    if res["status"] != "booked" or res["start_time"] <= db_now(cur):
        raise RuleViolation("Reservation cannot be cancelled: only upcoming booked reservations can be cancelled.")
    cur.execute(
        "UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s AND status = 'booked' RETURNING *",
        (reservation_id,),
    )
    return cur.fetchone()


def delete_reservation(cur, org_id, reservation_id):
    """Admin: remove a reservation made by mistake. Only booked / cancelled ones — the database
    trigger trg_reservation_keep_history refuses to delete used or missed reservations (history)."""
    res = get_reservation(cur, org_id, reservation_id)
    if res is None:
        return None
    try:
        with savepoint(cur):
            cur.execute("DELETE FROM reservations WHERE reservation_id = %s RETURNING reservation_id",
                        (reservation_id,))
    except pg_errors.CheckViolation:
        raise RuleViolation(
            f"Reservation #{reservation_id} is {res['status'].replace('_', ' ')} and part of the usage history, "
            "so the database refuses to delete it. Only booked or cancelled reservations can be deleted.")
    return cur.fetchone()


# =============================================================================================
# FR-12 check-in / check-out / no-show
# =============================================================================================

def _staff_reservation(cur, org_id, reservation_id, staff_id):
    res = _lock_reservation_equipment(cur, org_id, reservation_id)
    if res is None:
        return None
    if _staff_role(cur, org_id, staff_id, res["manager_id"]) is None:
        raise RuleViolation("Only the lab manager of this location or an administrator can do this.")
    return res


def check_in(cur, org_id, reservation_id, staff_id, checked_in_at=None):
    """INSERT usage_sessions (UNIQUE reservation_id) + UPDATE reservations.status='checked_in'."""
    res = _staff_reservation(cur, org_id, reservation_id, staff_id)
    if res is None:
        return None
    if res["status"] != "booked":
        raise RuleViolation(f"Only booked reservations can be checked in (this one is {res['status']}).")
    checked_in_at = checked_in_at or db_now(cur)
    if checked_in_at < res["start_time"] - CHECK_IN_EARLY:
        raise RuleViolation("Check-in opens 15 minutes before the reservation starts.")
    if checked_in_at >= res["end_time"]:
        raise RuleViolation("The reservation has already ended; mark it as a no-show instead.")
    # A previous booking may have ended on paper without its item being returned.
    cur.execute("""
        SELECT 1 FROM usage_sessions s
        JOIN reservations r ON r.reservation_id = s.reservation_id
        WHERE r.equipment_id = %s AND s.checked_out_at IS NULL
        LIMIT 1
    """, (res["equipment_id"],))
    if cur.fetchone():
        raise RuleViolation("Equipment has not been returned from its previous usage session.")
    try:
        with savepoint(cur):
            cur.execute(
                """
                INSERT INTO usage_sessions (reservation_id, checked_in_by, checked_in_at)
                VALUES (%s, %s, %s)
                RETURNING *
                """,
                (reservation_id, staff_id, checked_in_at),
            )
    except pg_errors.UniqueViolation:
        raise RuleViolation("This reservation has already been checked in.")
    session = cur.fetchone()
    cur.execute("UPDATE reservations SET status = 'checked_in' WHERE reservation_id = %s", (reservation_id,))
    return session


def check_out(cur, org_id, reservation_id, return_condition, notes=None, checked_out_at=None, staff_id=None):
    """Close the session (checked_out_at, return_condition) + status 'completed'.

    Returns the session row plus 'late' (returned after the booked end) and 'user_id', so the route
    can offer the penalty form for a late or damaged return.
    """
    if staff_id is not None:
        res = _staff_reservation(cur, org_id, reservation_id, staff_id)
    else:
        res = _lock_reservation_equipment(cur, org_id, reservation_id)
    if res is None:
        return None
    if res["status"] != "checked_in":
        raise RuleViolation(f"Only checked-in reservations can be checked out (this one is {res['status']}).")
    if return_condition not in RETURN_CONDITIONS:
        raise RuleViolation("Choose the condition of the returned item.")
    now = db_now(cur)
    checked_out_at = checked_out_at or now
    if checked_out_at <= res["checked_in_at"]:
        raise RuleViolation("The check-out time must be after the check-in time.")
    if checked_out_at > now:
        raise RuleViolation("The check-out time cannot be in the future.")
    cur.execute(
        """
        UPDATE usage_sessions
        SET checked_out_at = %s, return_condition = %s, notes = %s
        WHERE reservation_id = %s AND checked_out_at IS NULL
        RETURNING *
        """,
        (checked_out_at, return_condition, (notes or "").strip() or None, reservation_id),
    )
    session = cur.fetchone()
    cur.execute("UPDATE reservations SET status = 'completed' WHERE reservation_id = %s", (reservation_id,))
    session["late"] = checked_out_at > res["end_time"]
    session["user_id"] = res["user_id"]
    return session


def mark_no_show(cur, org_id, reservation_id, staff_id):
    """A booked reservation whose start passed by more than 15 minutes without check-in."""
    res = _staff_reservation(cur, org_id, reservation_id, staff_id)
    if res is None:
        return None
    if res["status"] != "booked":
        raise RuleViolation(f"Only booked reservations can be marked as no-show (this one is {res['status']}).")
    if res["start_time"] + NO_SHOW_GRACE > db_now(cur):
        raise RuleViolation("A reservation can be marked as no-show 15 minutes after its start.")
    cur.execute("UPDATE reservations SET status = 'no_show' WHERE reservation_id = %s RETURNING *",
                (reservation_id,))
    return cur.fetchone()


# =============================================================================================
# Q-05 utilization report
# =============================================================================================

SQL_Q05_UTILIZATION = """
WITH equipment_stats AS (
    SELECT
        e.equipment_id,
        e.name AS equipment_name,
        c.category_id,
        c.name AS category_name,
        COUNT(r.reservation_id) AS total_reservations,
        SUM(CASE WHEN r.status = 'no_show' THEN 1 ELSE 0 END) AS no_shows,
        COALESCE(SUM(EXTRACT(EPOCH FROM (s.checked_out_at - s.checked_in_at)) / 3600.0), 0) AS usage_hours
    FROM equipment e
    JOIN equipment_categories c ON e.category_id = c.category_id
    JOIN locations l            ON e.location_id = l.location_id
    LEFT JOIN reservations r
           ON e.equipment_id = r.equipment_id
          AND r.start_time >= NOW() - INTERVAL '30 days'
          AND r.end_time <= NOW()
          AND r.status IN ('completed', 'no_show')
    LEFT JOIN usage_sessions s ON r.reservation_id = s.reservation_id
    WHERE l.organization_id = %s
    GROUP BY e.equipment_id, e.name, c.category_id, c.name
)
SELECT
    equipment_id,
    equipment_name,
    category_name,
    total_reservations,
    no_shows,
    ROUND(usage_hours, 2) AS usage_hours,
    COALESCE(ROUND(100.0 * no_shows / NULLIF(total_reservations, 0), 2), 0) AS no_show_rate,
    RANK() OVER (PARTITION BY category_id ORDER BY usage_hours DESC) AS category_rank
FROM equipment_stats
ORDER BY category_name, category_rank, equipment_id
"""


def utilization_report(cur, org_id):
    """Q-05: usage hours and no-show rate per item in the last 30 days, ranked within its category."""
    cur.execute(SQL_Q05_UTILIZATION, (org_id,))
    return cur.fetchall()
