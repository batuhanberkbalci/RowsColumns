"""Reservations, check-in/out & usage history — owner: Malek Al Soufi.

Tables: reservations, usage_sessions. Requirements: FR-10, FR-11, FR-12, NFR-05.
STATUS: stub. See docs/tasks/malek.md for the task list.
"""
from flask import Blueprint

bp = Blueprint("reservations", __name__)

from app.reservations import routes  # noqa: E402,F401
