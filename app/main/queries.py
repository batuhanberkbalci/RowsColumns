"""SQL for the core pages (home page, DB health check)."""

# Every table of the schema; used by the health check and by tests.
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
    cur.execute(
        """
        SELECT o.organization_id, o.name, o.type, o.contact_email,
               COUNT(u.user_id) FILTER (WHERE u.status = 'approved') AS approved_users
        FROM organizations o
        LEFT JOIN users u ON u.organization_id = o.organization_id
        GROUP BY o.organization_id
        ORDER BY o.name
        """
    )
    return cur.fetchall()
