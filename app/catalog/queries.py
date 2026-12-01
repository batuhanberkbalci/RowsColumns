"""All SQL of the catalog module — owner: İsmail Al Hamdosh.

Tables: locations, equipment_categories (+ read-only catalog queries over equipment).
STATUS: stub. Pattern to follow: app/members/queries.py. Full task list: docs/tasks/ismail.md
"""
from app.errors import RuleViolation  # noqa: F401


# locations — FR-04
def list_locations(cur, org_id):
    raise NotImplementedError("TODO(İsmail)")


def create_location(cur, org_id, name, address, opening_time, closing_time, manager_id=None):
    """manager_id must be a lab_manager of the same organization (check in SQL first)."""
    raise NotImplementedError("TODO(İsmail)")


def update_location(cur, org_id, location_id, **fields):
    raise NotImplementedError("TODO(İsmail)")


def delete_location(cur, org_id, location_id):
    """Blocked by FK RESTRICT while equipment is housed there."""
    raise NotImplementedError("TODO(İsmail)")


# equipment_categories — FR-05
def list_categories(cur, org_id):
    raise NotImplementedError("TODO(İsmail)")


def create_category(cur, org_id, name, max_session_hours, requires_training=False,
                    maintenance_interval_hours=None, description=None):
    raise NotImplementedError("TODO(İsmail)")


def update_category(cur, org_id, category_id, **fields):
    raise NotImplementedError("TODO(İsmail)")


def delete_category(cur, org_id, category_id):
    raise NotImplementedError("TODO(İsmail)")


# catalog — FR-06
def browse_items(cur, org_id, category_id=None, location_id=None):
    raise NotImplementedError("TODO(İsmail)")


def availability_search(cur, org_id, start_time, end_time, category_id=None, location_id=None):
    """Q-01: items with status 'available' and NOT EXISTS an overlapping active reservation
    (status IN ('booked','checked_in')) and NOT EXISTS a planned/in_progress maintenance period.
    Overlap: a.start < b.end AND a.end > b.start."""
    raise NotImplementedError("TODO(İsmail)")
