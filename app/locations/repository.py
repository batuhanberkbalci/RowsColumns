from app.db import get_db


def list_by_org(org_id):
    with get_db().cursor() as cur:
        cur.execute(
            """
            SELECT l.location_id, l.name, l.address,
                   l.opening_time, l.closing_time,
                   l.manager_id, u.full_name AS manager_name
            FROM locations l
            LEFT JOIN users u ON u.user_id = l.manager_id
            WHERE l.organization_id = %s
            ORDER BY l.name
            """,
            (org_id,),
        )
        return cur.fetchall()


def get(location_id, org_id):
    with get_db().cursor() as cur:
        cur.execute(
            """
            SELECT location_id, organization_id, manager_id, name,
                   address, opening_time, closing_time
            FROM locations
            WHERE location_id = %s AND organization_id = %s
            """,
            (location_id, org_id),
        )
        return cur.fetchone()


def list_managers(org_id):
    """Candidates for the manager dropdown."""
    with get_db().cursor() as cur:
        cur.execute(
            """
            SELECT user_id, full_name
            FROM users
            WHERE organization_id = %s AND role = 'lab_manager'
              AND status = 'approved' AND is_active
            ORDER BY full_name
            """,
            (org_id,),
        )
        return cur.fetchall()


def is_lab_manager_of_org(user_id, org_id):
    with get_db().cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM users
            WHERE user_id = %s AND organization_id = %s
              AND role = 'lab_manager' AND status = 'approved' AND is_active
            """,
            (user_id, org_id),
        )
        return cur.fetchone() is not None


def create(org_id, manager_id, name, address, opening, closing):
    with get_db().cursor() as cur:
        cur.execute(
            """
            INSERT INTO locations
                (organization_id, manager_id, name, address,
                 opening_time, closing_time)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING location_id
            """,
            (org_id, manager_id, name, address, opening, closing),
        )
        return cur.fetchone()["location_id"]


def update(location_id, org_id, manager_id, name, address, opening, closing):
    with get_db().cursor() as cur:
        cur.execute(
            """
            UPDATE locations
            SET manager_id = %s, name = %s, address = %s,
                opening_time = %s, closing_time = %s
            WHERE location_id = %s AND organization_id = %s
            """,
            (manager_id, name, address, opening, closing,
             location_id, org_id),
        )
        return cur.rowcount


def delete(location_id, org_id):
    with get_db().cursor() as cur:
        cur.execute(
            "DELETE FROM locations WHERE location_id = %s AND organization_id = %s",
            (location_id, org_id),
        )
        return cur.rowcount