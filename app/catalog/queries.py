"""All SQL of the catalog module — owner: İsmail Al Hamdosh (FR-06, Q-01).

Read-only queries over equipment, equipment_categories, locations, reservations and
maintenance_records. Locations (FR-04) and categories (FR-05) CRUD live in
app/locations/repository.py and app/categories/repository.py.

Every query filters by the organization (BR-0): a guest chooses the organization (?org=),
a logged-in user always sees their own one.
"""
from datetime import timedelta

from app.errors import RuleViolation

CALENDAR_DAYS = 14


def list_organizations(cur):
    cur.execute("SELECT organization_id, name, type FROM organizations ORDER BY name")
    return cur.fetchall()


def get_organization(cur, org_id):
    cur.execute("SELECT organization_id, name, type FROM organizations WHERE organization_id = %s", (org_id,))
    return cur.fetchone()


def list_categories(cur, org_id):
    cur.execute(
        """SELECT category_id, name, max_session_hours, requires_training
           FROM equipment_categories WHERE organization_id = %s ORDER BY name""",
        (org_id,),
    )
    return cur.fetchall()


def list_locations(cur, org_id):
    cur.execute(
        """SELECT location_id, name, opening_time, closing_time
           FROM locations WHERE organization_id = %s ORDER BY name""",
        (org_id,),
    )
    return cur.fetchall()


_ITEM_SELECT = """
    SELECT e.equipment_id, e.name, e.model, e.serial_no, e.status, e.purchase_date,
           c.category_id, c.name AS category_name, c.description AS category_description,
           c.max_session_hours, c.requires_training,
           l.location_id, l.name AS location_name, l.address, l.opening_time, l.closing_time,
           l.organization_id
    FROM equipment e
    JOIN equipment_categories c ON c.category_id = e.category_id
    JOIN locations l            ON l.location_id = e.location_id
"""


def browse_items(cur, org_id, category_id=None, location_id=None):
    """FR-06: the organization's catalog (retired items hidden), optional category / location filter."""
    cur.execute(
        _ITEM_SELECT + """
        WHERE l.organization_id = %(org)s
          AND e.status <> 'retired'
          AND (%(cat)s::int IS NULL OR e.category_id = %(cat)s)
          AND (%(loc)s::int IS NULL OR e.location_id = %(loc)s)
        ORDER BY c.name, e.name
        """,
        {"org": org_id, "cat": category_id, "loc": location_id},
    )
    return cur.fetchall()


def get_item(cur, org_id, equipment_id):
    """One catalog item of the organization (retired items too, for old links) or None."""
    cur.execute(_ITEM_SELECT + " WHERE e.equipment_id = %s AND l.organization_id = %s", (equipment_id, org_id))
    return cur.fetchone()


# Q-01 — owner İsmail. Free items in a time window: the item is available, no active reservation
# overlaps the window, no planned / in-progress maintenance overlaps it. The window must also fit
# the category's session length and the location's opening hours, so every result is bookable.
SQL_Q01_AVAILABILITY = """
SELECT e.equipment_id, e.name, e.model, e.serial_no,
       c.category_id, c.name AS category_name, c.max_session_hours, c.requires_training,
       l.location_id, l.name AS location_name, l.opening_time, l.closing_time
FROM equipment e
JOIN equipment_categories c ON c.category_id = e.category_id
JOIN locations l            ON l.location_id = e.location_id
WHERE l.organization_id = %(org)s
  AND e.status = 'available'
  AND (%(cat)s::int IS NULL OR e.category_id = %(cat)s)
  AND (%(loc)s::int IS NULL OR e.location_id = %(loc)s)
  AND EXTRACT(EPOCH FROM (%(end)s::timestamp - %(start)s::timestamp)) / 3600 <= c.max_session_hours
  AND %(start)s::timestamp::date = %(end)s::timestamp::date
  AND %(start)s::timestamp::time >= l.opening_time
  AND %(end)s::timestamp::time   <= l.closing_time
  AND NOT EXISTS (
        SELECT 1 FROM reservations r
        WHERE r.equipment_id = e.equipment_id
          AND r.status IN ('booked', 'checked_in')
          AND r.start_time < %(end)s AND r.end_time > %(start)s)
  AND NOT EXISTS (
        SELECT 1 FROM maintenance_records m
        WHERE m.equipment_id = e.equipment_id
          AND m.status IN ('planned', 'in_progress')
          AND m.planned_start < %(end)s AND m.planned_end > %(start)s)
ORDER BY c.name, l.name, e.name
"""


def availability_search(cur, org_id, start_time, end_time, category_id=None, location_id=None):
    """Q-01 (FR-06, FR-10): items that can be booked for [start_time, end_time)."""
    if start_time is None or end_time is None:
        raise RuleViolation("Choose a start and an end time.")
    if end_time <= start_time:
        raise RuleViolation("The end time must be after the start time.")
    cur.execute(SQL_Q01_AVAILABILITY,
                {"org": org_id, "start": start_time, "end": end_time, "cat": category_id, "loc": location_id})
    return cur.fetchall()


def item_calendar(cur, equipment_id, start_day, days=CALENDAR_DAYS, show_names=False):
    """FR-06: busy periods of one item from start_day for `days` days — active reservations and
    planned / in-progress maintenance (UNION ALL), ordered by time. Names only for logged-in users."""
    cur.execute(
        """
        SELECT 'reservation' AS kind, r.start_time AS busy_from, r.end_time AS busy_to,
               r.status AS detail, CASE WHEN %(names)s THEN u.full_name END AS who
        FROM reservations r
        JOIN users u ON u.user_id = r.user_id
        WHERE r.equipment_id = %(item)s AND r.status IN ('booked', 'checked_in')
          AND r.end_time > %(from)s AND r.start_time < %(to)s
        UNION ALL
        SELECT 'maintenance', m.planned_start, m.planned_end, m.type || ' (' || m.status || ')', NULL
        FROM maintenance_records m
        WHERE m.equipment_id = %(item)s AND m.status IN ('planned', 'in_progress')
          AND m.planned_end > %(from)s AND m.planned_start < %(to)s
        ORDER BY busy_from
        """,
        {"item": equipment_id, "from": start_day, "to": start_day + timedelta(days=days), "names": show_names},
    )
    return cur.fetchall()
