"""All SQL of the catalog module — owner: İsmail Al Hamdosh.

Tables: locations, equipment_categories (+ read-only catalog queries over equipment).
STATUS: stub. Pattern to follow: app/members/queries.py. Full task list: docs/tasks/ismail.md
"""
from app.errors import RuleViolation  # noqa: F401


# Locations (FR-04) and categories (FR-05) CRUD live in app/locations/repository.py and
# app/categories/repository.py. This file is for the catalog (FR-06).


# catalog — FR-06
def browse_items(cur, org_id, category_id=None, location_id=None):
    raise NotImplementedError("TODO(İsmail)")


def availability_search(cur, org_id, start_time, end_time, category_id=None, location_id=None):
    """Q-01: items with status 'available' and NOT EXISTS an overlapping active reservation
    (status IN ('booked','checked_in')) and NOT EXISTS a planned/in_progress maintenance period.
    Overlap: a.start < b.end AND a.end > b.start."""
    raise NotImplementedError("TODO(İsmail)")
