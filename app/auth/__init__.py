"""Users, registration approval & membership tiers — owner: Beytullah Kaan Baba.

Tables: organizations, users, membership_tiers. Requirements: FR-01, FR-02, FR-03, NFR-01.
STATUS: stub. See docs/tasks/beytullah.md for the task list.
"""
from flask import Blueprint

bp = Blueprint("auth", __name__)

from app.auth import routes  # noqa: E402,F401
