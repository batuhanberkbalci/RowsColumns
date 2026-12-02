from app.db import get_db


def list_by_org(org_id):
    with get_db().cursor() as cur:
        cur.execute(
            """
            SELECT category_id, name, description, max_session_hours,
                   requires_training, maintenance_interval_hours
            FROM equipment_categories
            WHERE organization_id = %s
            ORDER BY name
            """,
            (org_id,),
        )
        return cur.fetchall()


def get(category_id, org_id):
    with get_db().cursor() as cur:
        cur.execute(
            """
            SELECT category_id, organization_id, name, description,
                   max_session_hours, requires_training,
                   maintenance_interval_hours
            FROM equipment_categories
            WHERE category_id = %s AND organization_id = %s
            """,
            (category_id, org_id),
        )
        return cur.fetchone()


def create(org_id, name, description, max_session_hours,
           requires_training, maintenance_interval_hours):
    with get_db().cursor() as cur:
        cur.execute(
            """
            INSERT INTO equipment_categories
                (organization_id, name, description, max_session_hours,
                 requires_training, maintenance_interval_hours)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING category_id
            """,
            (org_id, name, description, max_session_hours,
             requires_training, maintenance_interval_hours),
        )
        return cur.fetchone()["category_id"]


def update(category_id, org_id, name, description, max_session_hours,
           requires_training, maintenance_interval_hours):
    with get_db().cursor() as cur:
        cur.execute(
            """
            UPDATE equipment_categories
            SET name = %s, description = %s, max_session_hours = %s,
                requires_training = %s, maintenance_interval_hours = %s
            WHERE category_id = %s AND organization_id = %s
            """,
            (name, description, max_session_hours, requires_training,
             maintenance_interval_hours, category_id, org_id),
        )
        return cur.rowcount


def delete(category_id, org_id):
    with get_db().cursor() as cur:
        cur.execute(
            """
            DELETE FROM equipment_categories
            WHERE category_id = %s AND organization_id = %s
            """,
            (category_id, org_id),
        )
        return cur.rowcount