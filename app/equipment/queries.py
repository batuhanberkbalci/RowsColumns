"""All SQL of the equipment module — owner: Abdullah Khanji.

Tables: equipment, maintenance_records.
STATUS: stub. Pattern to follow: app/members/queries.py. Full task list: docs/tasks/abdullah.md
Organization of an item = its location's (and category's) organization_id — join to check.
"""
from app.errors import RuleViolation  # noqa: F401


# equipment — FR-07
def list_equipment(cur, org_id, status=None):
    raise NotImplementedError("TODO(Abdullah)")


def get_equipment(cur, org_id, equipment_id):
    raise NotImplementedError("TODO(Abdullah)")


def create_equipment(cur, org_id, category_id, location_id, name, serial_no, model=None, purchase_date=None):
    """Category and location must both belong to org_id (check in SQL first)."""
    raise NotImplementedError("TODO(Abdullah)")


def update_equipment(cur, org_id, equipment_id, **fields):
    raise NotImplementedError("TODO(Abdullah)")


def retire_equipment(cur, org_id, equipment_id):
    raise NotImplementedError("TODO(Abdullah)")


def delete_equipment(cur, org_id, equipment_id):
    """Only items without history (FK RESTRICT from reservations / maintenance_records)."""
    raise NotImplementedError("TODO(Abdullah)")


# maintenance_records — FR-08, FR-09
def schedule_maintenance(cur, org_id, equipment_id, type_, planned_start, planned_end, technician_id=None, notes=None):
    raise NotImplementedError("TODO(Abdullah)")


def conflicting_reservations(cur, org_id, maintenance_id):
    """Q-02: active reservations of the item overlapping the maintenance period, with member names."""
    raise NotImplementedError("TODO(Abdullah)")


def complete_maintenance(cur, org_id, maintenance_id, actual_end, cost=None, notes=None):
    raise NotImplementedError("TODO(Abdullah)")


def cancel_maintenance(cur, org_id, maintenance_id):
    raise NotImplementedError("TODO(Abdullah)")


def maintenance_history(cur, org_id, equipment_id):
    raise NotImplementedError("TODO(Abdullah)")


def is_under_maintenance(cur, equipment_id, start_time, end_time):
    """INTERFACE for Malek (FR-10): True if a planned/in_progress maintenance period overlaps."""
    raise NotImplementedError("TODO(Abdullah)")


def maintenance_due(cur, org_id):
    """Q-04: items whose usage hours since the last completed maintenance (correlated subquery
    MAX(actual_end)) exceed the category's maintenance_interval_hours."""
    raise NotImplementedError("TODO(Abdullah)")
