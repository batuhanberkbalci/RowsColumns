"""All SQL of the reservations module — owner: Malek Al Soufi.

Tables: reservations, usage_sessions.
STATUS: stub. Pattern to follow: app/members/queries.py. Full task list: docs/tasks/malek.md

The booking transaction (FR-10, NFR-05) must check, with SELECTs, before the INSERT/UPDATE:
  1. item belongs to the member's organization and status = 'available'
  2. duration <= category max_session_hours
  3. no overlapping active reservation of the item (status IN ('booked','checked_in'))
       existing.start_time < new.end_time AND existing.end_time > new.start_time
  4. no planned/in_progress maintenance overlapping   -> app.equipment.queries.is_under_maintenance
  5. tier limits: active reservations, hours this week, days in advance (membership_tiers)
  6. certification -> app.members.queries.check_certification_for_booking(cur, user_id, equipment_id, end_time)
Raise RuleViolation on the first failure; db.transaction() rolls back.
Tip: SELECT ... FROM equipment WHERE equipment_id = %s FOR UPDATE serializes concurrent bookings.
"""
from app.errors import RuleViolation  # noqa: F401


def create_reservation(cur, org_id, user_id, equipment_id, start_time, end_time, purpose=None):
    raise NotImplementedError("TODO(Malek)")


def list_my_reservations(cur, user_id, upcoming_only=False):
    raise NotImplementedError("TODO(Malek)")


def list_location_reservations(cur, org_id, manager_id):
    raise NotImplementedError("TODO(Malek)")


def reschedule_reservation(cur, org_id, user_id, reservation_id, start_time, end_time):
    raise NotImplementedError("TODO(Malek)")


def cancel_reservation(cur, org_id, reservation_id, by_user):
    raise NotImplementedError("TODO(Malek)")


def check_in(cur, org_id, reservation_id, staff_id, checked_in_at=None):
    """INSERT usage_sessions (UNIQUE reservation_id) + UPDATE reservations.status='checked_in'."""
    raise NotImplementedError("TODO(Malek)")


def check_out(cur, org_id, reservation_id, return_condition, notes=None, checked_out_at=None):
    raise NotImplementedError("TODO(Malek)")


def usage_history(cur, org_id, user_id=None, equipment_id=None):
    raise NotImplementedError("TODO(Malek)")


def utilization_report(cur, org_id):
    """Q-05: usage hours and no-show rate per item, last 30 days, RANK() OVER (PARTITION BY category)."""
    raise NotImplementedError("TODO(Malek)")
