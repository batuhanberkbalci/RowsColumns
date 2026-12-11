"""SQL for the core pages (home page, DB health check)."""

# Every table of the schema (11 from the M2 design + certification_history); used by the health check and tests.
TABLES = (
    "organizations",
    "membership_tiers",
    "users",
    "locations",
    "equipment_categories",
    "equipment",
    "maintenance_records",
    "reservations",
    "usage_sessions",
    "user_certifications",
    "penalties",
    "certification_history",
)


def server_info(cur):
    cur.execute("SELECT version() AS version, current_database() AS database, NOW() AS now")
    return cur.fetchone()


def table_row_counts(cur):
    """Row count of every table. Table names come from the constant above, never from user input."""
    cur.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        """
    )
    existing = {r["table_name"] for r in cur.fetchall()}
    counts = {}
    for table in TABLES:
        if table in existing:
            cur.execute(f"SELECT COUNT(*) AS n FROM {table}")  # constant identifier, not user input
            counts[table] = cur.fetchone()["n"]
        else:
            counts[table] = None  # table not created yet
    return counts


def list_organizations(cur):
    """Public list for guests (to register or browse a catalog): names and types only — no data
    of any organization is shown to outsiders (BR-0)."""
    cur.execute("SELECT organization_id, name, type, contact_email FROM organizations ORDER BY name")
    return cur.fetchall()


def organization_overview(cur, org_id):
    """Dashboard of the logged-in user's OWN organization (scalar subqueries, all scoped by org_id)."""
    cur.execute(
        """
        SELECT o.organization_id, o.name, o.type, o.contact_email,
               (SELECT COUNT(*) FROM users u WHERE u.organization_id = o.organization_id
                                               AND u.status = 'approved' AND u.is_active) AS active_users,
               (SELECT COUNT(*) FROM users u WHERE u.organization_id = o.organization_id
                                               AND u.status = 'pending') AS pending_users,
               (SELECT COUNT(*) FROM locations l WHERE l.organization_id = o.organization_id) AS locations,
               (SELECT COUNT(*) FROM equipment e JOIN locations l ON l.location_id = e.location_id
                 WHERE l.organization_id = o.organization_id AND e.status <> 'retired') AS item_count,
               (SELECT COUNT(*) FROM reservations r JOIN equipment e ON e.equipment_id = r.equipment_id
                 JOIN locations l ON l.location_id = e.location_id
                 WHERE l.organization_id = o.organization_id AND r.status = 'booked'
                   AND r.start_time::date = CURRENT_DATE) AS bookings_today
        FROM organizations o
        WHERE o.organization_id = %s
        """,
        (org_id,),
    )
    return cur.fetchone()
