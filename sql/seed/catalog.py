"""Seed: locations, equipment_categories — owner: İsmail Al Hamdosh.

Uses İsmail's own sample data (LOCATIONS, CATEGORIES in app/seed.py, one list per organization,
in organization_id order: university lab, maker space, creative studio) and inserts it inside the
shared seed transaction. Each location's manager is a lab_manager of the same organization.
TODO(İsmail): grow to the Milestone 2 targets (~8 locations, ~15 categories) if needed.
"""
from app.seed import CATEGORIES, LOCATIONS


def seed(cur, ctx):
    counts = {"locations": 0, "equipment_categories": 0}
    cur.execute("SELECT organization_id FROM organizations ORDER BY organization_id")
    org_ids = [r["organization_id"] for r in cur.fetchall()]
    for org_id, locs, cats in zip(org_ids, LOCATIONS, CATEGORIES):
        cur.execute(
            """
            SELECT user_id FROM users
            WHERE organization_id = %s AND role = 'lab_manager' AND status = 'approved'
            ORDER BY user_id
            """,
            (org_id,),
        )
        managers = [r["user_id"] for r in cur.fetchall()]
        for i, (name, address, opening, closing) in enumerate(locs):
            cur.execute(
                """
                INSERT INTO locations (organization_id, manager_id, name, address, opening_time, closing_time)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (org_id, managers[i % len(managers)] if managers else None, name, address, opening, closing),
            )
            counts["locations"] += 1
        for name, desc, hours, training, interval in cats:
            cur.execute(
                """
                INSERT INTO equipment_categories (organization_id, name, description, max_session_hours,
                                                  requires_training, maintenance_interval_hours)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (org_id, name, desc, hours, training, interval),
            )
            counts["equipment_categories"] += 1
    return counts
