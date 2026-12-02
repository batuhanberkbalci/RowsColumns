"""All SQL of the equipment module — owner: Abdullah Khanji.

Tables owned: equipment (FR-07), maintenance_records (FR-08, FR-09).
Complex queries: Q-02 (conflicting reservations), Q-04 (maintenance due).

Every function takes a psycopg2 cursor (RealDictCursor) as its first argument and uses
parameterized SQL only (NFR-02). Functions that write raise RuleViolation on a business-rule
failure; callers run them inside app.db.transaction() so the transaction is rolled back.

Organization scoping (BR-0): `equipment` has no organization_id. An item belongs to the
organization of its location (its category must be in the same organization — checked on
insert / update). Every read and write therefore joins `locations` and filters by org_id.
A function returns None (or 0) when the record does not exist OR belongs to another organization;
the route turns that into a 404.

PUBLIC INTERFACE FOR OTHER MODULES (keep these signatures stable):
    is_under_maintenance(cur, equipment_id, start_time, end_time) -> bool   Malek FR-10, İsmail Q-01
"""
from app.errors import RuleViolation

EQUIPMENT_STATUSES = ("available", "out_of_service", "retired")
MAINTENANCE_TYPES = ("preventive", "repair", "calibration")
MAINTENANCE_STATUSES = ("planned", "in_progress", "completed", "cancelled")
OPEN_STATUSES = ("planned", "in_progress")  # these make the item unbookable (BR-4)
ITEM_FIELDS = ("category_id", "location_id", "name", "model", "serial_no", "status", "purchase_date")


def _text(value):
    value = (value or "").strip()
    return value or None


def _db_now(cur):
    """Current database time as a naive local TIMESTAMP (same clock the seed and tests use)."""
    cur.execute("SELECT NOW()::timestamp AS now")
    return cur.fetchone()["now"]


# =============================================================================================
# Lookups for the forms (read-only, scoped to the organization)
# =============================================================================================

def list_org_categories(cur, org_id):
    cur.execute(
        "SELECT category_id, name FROM equipment_categories WHERE organization_id = %s ORDER BY name",
        (org_id,),
    )
    return cur.fetchall()


def list_org_locations(cur, org_id):
    cur.execute(
        "SELECT location_id, name FROM locations WHERE organization_id = %s ORDER BY name",
        (org_id,),
    )
    return cur.fetchall()


def list_technicians(cur, org_id):
    """Staff who may be assigned to a maintenance record."""
    cur.execute(
        """
        SELECT user_id, full_name, role
        FROM users
        WHERE organization_id = %s AND role IN ('lab_manager', 'org_admin')
          AND status = 'approved' AND is_active
        ORDER BY full_name
        """,
        (org_id,),
    )
    return cur.fetchall()


# =============================================================================================
# equipment — FR-07
# =============================================================================================

def list_equipment(cur, org_id, status=None, category_id=None, location_id=None, search=None):
    """Items of the organization with category, location and maintenance information."""
    cur.execute(
        """
        SELECT e.equipment_id, e.name, e.model, e.serial_no, e.status, e.purchase_date,
               c.category_id, c.name AS category_name,
               l.location_id, l.name AS location_name,
               (SELECT MIN(m.planned_start) FROM maintenance_records m
                 WHERE m.equipment_id = e.equipment_id
                   AND m.status IN ('planned', 'in_progress') AND m.planned_end > NOW()
               ) AS next_maintenance,
               EXISTS (SELECT 1 FROM maintenance_records m
                        WHERE m.equipment_id = e.equipment_id
                          AND m.status IN ('planned', 'in_progress')
                          AND m.planned_start <= NOW() AND m.planned_end > NOW()
               ) AS under_maintenance_now
        FROM equipment e
        JOIN equipment_categories c ON c.category_id = e.category_id
        JOIN locations l            ON l.location_id = e.location_id
        WHERE l.organization_id = %(org)s
          AND (%(status)s::text IS NULL OR e.status = %(status)s)
          AND (%(category)s::int IS NULL OR e.category_id = %(category)s)
          AND (%(location)s::int IS NULL OR e.location_id = %(location)s)
          AND (%(search)s::text IS NULL
               OR e.name ILIKE '%%' || %(search)s || '%%'
               OR e.serial_no ILIKE '%%' || %(search)s || '%%')
        ORDER BY l.name, c.name, e.name
        """,
        {"org": org_id, "status": status, "category": category_id,
         "location": location_id, "search": _text(search)},
    )
    return cur.fetchall()


def get_equipment(cur, org_id, equipment_id):
    """One item of the organization (with `has_history`) or None."""
    cur.execute(
        """
        SELECT e.*, c.name AS category_name, l.name AS location_name,
               (EXISTS (SELECT 1 FROM reservations r WHERE r.equipment_id = e.equipment_id)
             OR EXISTS (SELECT 1 FROM maintenance_records m WHERE m.equipment_id = e.equipment_id)
               ) AS has_history
        FROM equipment e
        JOIN equipment_categories c ON c.category_id = e.category_id
        JOIN locations l            ON l.location_id = e.location_id
        WHERE e.equipment_id = %s AND l.organization_id = %s
        """,
        (equipment_id, org_id),
    )
    return cur.fetchone()


def _check_item_values(cur, org_id, values, exclude_id=None):
    """Validation shared by create and update. `values` holds every column of ITEM_FIELDS."""
    if not _text(values["name"]):
        raise RuleViolation("The name is required.")
    if not _text(values["serial_no"]):
        raise RuleViolation("The serial number is required.")
    if values["status"] not in EQUIPMENT_STATUSES:
        raise RuleViolation("Invalid status.")
    if values["category_id"] is None or values["location_id"] is None:
        raise RuleViolation("Choose a category and a location.")

    cur.execute(
        """
        SELECT (SELECT COUNT(*) FROM equipment_categories WHERE category_id = %s AND organization_id = %s) AS cat_ok,
               (SELECT COUNT(*) FROM locations            WHERE location_id = %s AND organization_id = %s) AS loc_ok
        """,
        (values["category_id"], org_id, values["location_id"], org_id),
    )
    ok = cur.fetchone()
    if not ok["cat_ok"]:
        raise RuleViolation("The category does not belong to your organization.")
    if not ok["loc_ok"]:
        raise RuleViolation("The location does not belong to your organization.")

    if values["purchase_date"] is not None and values["purchase_date"] > _db_now(cur).date():
        raise RuleViolation("The purchase date cannot be in the future.")

    cur.execute(
        "SELECT 1 FROM equipment WHERE serial_no = %s AND (%s::int IS NULL OR equipment_id <> %s)",
        (values["serial_no"], exclude_id, exclude_id),
    )
    if cur.fetchone():
        raise RuleViolation("This serial number is already used by another item.")


def create_equipment(cur, org_id, category_id, location_id, name, serial_no,
                     model=None, purchase_date=None, status="available"):
    """Insert an item. Category and location must both belong to org_id (checked in SQL first)."""
    values = {
        "category_id": category_id, "location_id": location_id,
        "name": _text(name), "model": _text(model), "serial_no": _text(serial_no),
        "status": status, "purchase_date": purchase_date,
    }
    _check_item_values(cur, org_id, values)
    cur.execute(
        """
        INSERT INTO equipment (category_id, location_id, name, model, serial_no, status, purchase_date)
        VALUES (%(category_id)s, %(location_id)s, %(name)s, %(model)s, %(serial_no)s, %(status)s, %(purchase_date)s)
        RETURNING *
        """,
        values,
    )
    return cur.fetchone()


def update_equipment(cur, org_id, equipment_id, **fields):
    """Change any of ITEM_FIELDS of an item of the organization. Returns the row, or None."""
    unknown = set(fields) - set(ITEM_FIELDS)
    if unknown:
        raise TypeError(f"unknown equipment fields: {sorted(unknown)}")
    cur.execute(
        """
        SELECT e.* FROM equipment e JOIN locations l ON l.location_id = e.location_id
        WHERE e.equipment_id = %s AND l.organization_id = %s
        FOR UPDATE OF e
        """,
        (equipment_id, org_id),
    )
    current = cur.fetchone()
    if current is None:
        return None
    values = {k: current[k] for k in ITEM_FIELDS}
    values.update(fields)
    values["name"], values["model"], values["serial_no"] = (
        _text(values["name"]), _text(values["model"]), _text(values["serial_no"]))
    _check_item_values(cur, org_id, values, exclude_id=equipment_id)
    values["equipment_id"] = equipment_id
    cur.execute(
        """
        UPDATE equipment
        SET category_id = %(category_id)s, location_id = %(location_id)s, name = %(name)s,
            model = %(model)s, serial_no = %(serial_no)s, status = %(status)s,
            purchase_date = %(purchase_date)s
        WHERE equipment_id = %(equipment_id)s
        RETURNING *
        """,
        values,
    )
    return cur.fetchone()


def count_upcoming_reservations(cur, equipment_id):
    """Active reservations of the item that have not ended yet (used for warnings)."""
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM reservations
        WHERE equipment_id = %s AND status IN ('booked', 'checked_in') AND end_time > NOW()
        """,
        (equipment_id,),
    )
    return cur.fetchone()["n"]


def retire_equipment(cur, org_id, equipment_id):
    """Set status = 'retired' (items with history are retired, never deleted — BR-9).

    Planned maintenance of a retired item is cancelled. Returns the item row, or None.
    """
    item = get_equipment(cur, org_id, equipment_id)
    if item is None:
        return None
    if item["status"] == "retired":
        raise RuleViolation("This item is already retired.")
    cur.execute(
        """
        UPDATE equipment e SET status = 'retired'
        FROM locations l
        WHERE e.location_id = l.location_id AND l.organization_id = %s AND e.equipment_id = %s
        RETURNING e.*
        """,
        (org_id, equipment_id),
    )
    row = cur.fetchone()
    cur.execute(
        """
        UPDATE maintenance_records
        SET status = 'cancelled',
            notes = CONCAT_WS(' ', notes, 'Cancelled automatically: the item was retired.')
        WHERE equipment_id = %s AND status = 'planned'
        """,
        (equipment_id,),
    )
    return row


def delete_equipment(cur, org_id, equipment_id):
    """Delete an item that has no history. Returns 1, or 0 when it is not in the organization.

    Reservations and maintenance records reference the item with ON DELETE RESTRICT, so an item
    with history raises RuleViolation here (the user is told to retire it instead).
    """
    item = get_equipment(cur, org_id, equipment_id)
    if item is None:
        return 0
    if item["has_history"]:
        raise RuleViolation("This item has reservation or maintenance history, so it cannot be deleted. Retire it instead.")
    cur.execute(
        """
        DELETE FROM equipment e USING locations l
        WHERE e.location_id = l.location_id AND l.organization_id = %s AND e.equipment_id = %s
          AND NOT EXISTS (SELECT 1 FROM reservations r WHERE r.equipment_id = e.equipment_id)
          AND NOT EXISTS (SELECT 1 FROM maintenance_records m WHERE m.equipment_id = e.equipment_id)
        """,
        (org_id, equipment_id),
    )
    return cur.rowcount


# =============================================================================================
# maintenance_records — FR-08, FR-09
# =============================================================================================

def schedule_maintenance(cur, org_id, equipment_id, type_, planned_start, planned_end,
                         technician_id=None, notes=None):
    """Insert a 'planned' period. Returns the new row, or None if the item is not in the organization.

    Rules: valid type; planned_end > planned_start and in the future; item not retired;
    technician = active staff of the same organization; no other planned/in_progress period of
    the same item overlaps. Existing reservations that overlap are NOT cancelled — they are listed
    by conflicting_reservations() (Q-02) so the lab manager can contact the members.
    """
    if type_ not in MAINTENANCE_TYPES:
        raise RuleViolation("Choose a maintenance type.")
    if planned_start is None or planned_end is None:
        raise RuleViolation("Planned start and end are required.")
    if planned_end <= planned_start:
        raise RuleViolation("The planned end must be after the planned start.")
    if planned_end <= _db_now(cur):
        raise RuleViolation("The maintenance period must end in the future.")

    # Lock the item row so two managers cannot schedule overlapping periods at the same time.
    cur.execute(
        """
        SELECT e.equipment_id, e.status FROM equipment e
        JOIN locations l ON l.location_id = e.location_id
        WHERE e.equipment_id = %s AND l.organization_id = %s
        FOR UPDATE OF e
        """,
        (equipment_id, org_id),
    )
    item = cur.fetchone()
    if item is None:
        return None
    if item["status"] == "retired":
        raise RuleViolation("A retired item cannot be scheduled for maintenance.")

    if technician_id is not None:
        cur.execute(
            """
            SELECT 1 FROM users
            WHERE user_id = %s AND organization_id = %s AND role IN ('lab_manager', 'org_admin')
              AND status = 'approved' AND is_active
            """,
            (technician_id, org_id),
        )
        if cur.fetchone() is None:
            raise RuleViolation("The technician must be an active staff member of your organization.")

    cur.execute(
        """
        SELECT planned_start, planned_end FROM maintenance_records
        WHERE equipment_id = %s AND status IN ('planned', 'in_progress')
          AND planned_start < %s AND planned_end > %s
        """,
        (equipment_id, planned_end, planned_start),
    )
    clash = cur.fetchone()
    if clash:
        raise RuleViolation(
            f"Another maintenance period of this item overlaps: "
            f"{clash['planned_start']:%d.%m.%Y %H:%M} – {clash['planned_end']:%d.%m.%Y %H:%M}."
        )

    cur.execute(
        """
        INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end, notes)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING *
        """,
        (equipment_id, technician_id, type_, planned_start, planned_end, _text(notes)),
    )
    return cur.fetchone()


def get_maintenance(cur, org_id, maintenance_id):
    cur.execute(
        """
        SELECT m.*, e.name AS equipment_name, e.serial_no, t.full_name AS technician_name
        FROM maintenance_records m
        JOIN equipment e ON e.equipment_id = m.equipment_id
        JOIN locations l ON l.location_id = e.location_id
        LEFT JOIN users t ON t.user_id = m.technician_id
        WHERE m.maintenance_id = %s AND l.organization_id = %s
        """,
        (maintenance_id, org_id),
    )
    return cur.fetchone()


SQL_Q02_CONFLICTS = """
SELECT r.reservation_id, r.start_time, r.end_time, r.status, r.purpose,
       u.user_id, u.full_name, u.email,
       e.equipment_id, e.name AS equipment_name, m.maintenance_id
FROM maintenance_records m
JOIN equipment e    ON e.equipment_id = m.equipment_id
JOIN locations l    ON l.location_id  = e.location_id
JOIN reservations r ON r.equipment_id = m.equipment_id
JOIN users u        ON u.user_id      = r.user_id
WHERE m.maintenance_id = %s
  AND l.organization_id = %s
  AND r.status IN ('booked', 'checked_in')
  AND r.start_time < m.planned_end      -- interval overlap: existing starts before the new period ends
  AND r.end_time   > m.planned_start    -- ... and ends after the new period starts
ORDER BY r.start_time
"""


def conflicting_reservations(cur, org_id, maintenance_id):
    """Q-02: active reservations of the item overlapping the maintenance period, with member names."""
    cur.execute(SQL_Q02_CONFLICTS, (maintenance_id, org_id))
    return cur.fetchall()


def _lock_open_maintenance(cur, org_id, maintenance_id):
    """Return the record (locked) when it exists in the organization; raise if it is already closed."""
    cur.execute(
        """
        SELECT m.* FROM maintenance_records m
        JOIN equipment e ON e.equipment_id = m.equipment_id
        JOIN locations l ON l.location_id = e.location_id
        WHERE m.maintenance_id = %s AND l.organization_id = %s
        FOR UPDATE OF m
        """,
        (maintenance_id, org_id),
    )
    rec = cur.fetchone()
    if rec is None:
        return None
    if rec["status"] not in OPEN_STATUSES:
        raise RuleViolation(f"This maintenance record is already {rec['status']}.")
    return rec


def start_maintenance(cur, org_id, maintenance_id):
    """planned -> in_progress."""
    rec = _lock_open_maintenance(cur, org_id, maintenance_id)
    if rec is None:
        return None
    if rec["status"] != "planned":
        raise RuleViolation("This maintenance has already started.")
    cur.execute(
        "UPDATE maintenance_records SET status = 'in_progress' WHERE maintenance_id = %s RETURNING *",
        (maintenance_id,),
    )
    return cur.fetchone()


def complete_maintenance(cur, org_id, maintenance_id, actual_end, cost=None, notes=None):
    """planned / in_progress -> completed, with actual end, cost and notes (FR-09)."""
    rec = _lock_open_maintenance(cur, org_id, maintenance_id)
    if rec is None:
        return None
    if actual_end is None:
        raise RuleViolation("The actual end is required.")
    if actual_end < rec["planned_start"]:
        raise RuleViolation("The actual end cannot be before the planned start.")
    if actual_end > _db_now(cur):
        raise RuleViolation("The actual end cannot be in the future.")
    if cost is not None and cost < 0:
        raise RuleViolation("The cost cannot be negative.")
    cur.execute(
        """
        UPDATE maintenance_records
        SET status = 'completed', actual_end = %s, cost = %s,
            notes = COALESCE(%s, notes)
        WHERE maintenance_id = %s
        RETURNING *
        """,
        (actual_end, cost, _text(notes), maintenance_id),
    )
    return cur.fetchone()


def cancel_maintenance(cur, org_id, maintenance_id, notes=None):
    """planned / in_progress -> cancelled (FR-09)."""
    rec = _lock_open_maintenance(cur, org_id, maintenance_id)
    if rec is None:
        return None
    cur.execute(
        """
        UPDATE maintenance_records
        SET status = 'cancelled', notes = COALESCE(%s, notes)
        WHERE maintenance_id = %s
        RETURNING *
        """,
        (_text(notes), maintenance_id),
    )
    return cur.fetchone()


def maintenance_history(cur, org_id, equipment_id):
    """All maintenance records of an item of the organization, newest first (FR-09)."""
    cur.execute(
        """
        SELECT m.*, t.full_name AS technician_name,
               (SELECT COUNT(*) FROM reservations r
                 WHERE r.equipment_id = m.equipment_id AND r.status IN ('booked', 'checked_in')
                   AND r.start_time < m.planned_end AND r.end_time > m.planned_start
                   AND m.status IN ('planned', 'in_progress')) AS conflict_count
        FROM maintenance_records m
        JOIN equipment e ON e.equipment_id = m.equipment_id
        JOIN locations l ON l.location_id = e.location_id
        LEFT JOIN users t ON t.user_id = m.technician_id
        WHERE m.equipment_id = %s AND l.organization_id = %s
        ORDER BY m.planned_start DESC
        """,
        (equipment_id, org_id),
    )
    return cur.fetchall()


def is_under_maintenance(cur, equipment_id, start_time, end_time):
    """INTERFACE for Malek (FR-10, BR-4) and İsmail (Q-01).

    True if a planned / in_progress maintenance period of the item overlaps [start_time, end_time).
    """
    cur.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM maintenance_records
            WHERE equipment_id = %s AND status IN ('planned', 'in_progress')
              AND planned_start < %s AND planned_end > %s
        ) AS busy
        """,
        (equipment_id, end_time, start_time),
    )
    return cur.fetchone()["busy"]


SQL_Q04_MAINTENANCE_DUE = """
SELECT t.*
FROM (
    SELECT e.equipment_id, e.name, e.serial_no, e.status,
           c.name AS category_name, l.name AS location_name,
           c.maintenance_interval_hours AS interval_hours,
           -- date of the last completed maintenance (correlated subquery)
           (SELECT MAX(m.actual_end) FROM maintenance_records m
             WHERE m.equipment_id = e.equipment_id AND m.status = 'completed') AS last_maintenance,
           -- usage hours since then (correlated subquery, nested correlated MAX)
           ROUND((SELECT COALESCE(SUM(EXTRACT(EPOCH FROM (s.checked_out_at - s.checked_in_at)) / 3600), 0)
                    FROM usage_sessions s
                    JOIN reservations r ON r.reservation_id = s.reservation_id
                   WHERE r.equipment_id = e.equipment_id
                     AND s.checked_out_at IS NOT NULL
                     AND s.checked_in_at > COALESCE(
                           (SELECT MAX(m.actual_end) FROM maintenance_records m
                             WHERE m.equipment_id = e.equipment_id AND m.status = 'completed'),
                           '-infinity')
           )::numeric, 1) AS hours_since_last
    FROM equipment e
    JOIN equipment_categories c ON c.category_id = e.category_id
    JOIN locations l            ON l.location_id = e.location_id
    WHERE l.organization_id = %s
      AND e.status <> 'retired'
      AND c.maintenance_interval_hours IS NOT NULL      -- NULL interval = no periodic maintenance
) t
WHERE t.hours_since_last > t.interval_hours
ORDER BY t.hours_since_last - t.interval_hours DESC, t.name
"""


def maintenance_due(cur, org_id):
    """Q-04: items whose usage hours since the last completed maintenance (correlated subquery
    MAX(actual_end)) exceed the category's maintenance_interval_hours."""
    cur.execute(SQL_Q04_MAINTENANCE_DUE, (org_id,))
    return cur.fetchall()
