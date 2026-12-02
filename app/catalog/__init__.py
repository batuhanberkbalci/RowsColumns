"""Catalog, locations & categories — owner: İsmail Al Hamdosh.

Tables: locations, equipment_categories. Requirements: FR-04, FR-05, FR-06, NFR-02, NFR-03.
STATUS: stub. See docs/tasks/ismail.md for the task list.
"""
from flask import Blueprint

bp = Blueprint("catalog", __name__)

from app.catalog import routes  # noqa: E402,F401
