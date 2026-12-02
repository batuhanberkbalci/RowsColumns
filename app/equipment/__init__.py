"""Equipment & maintenance — owner: Abdullah Khanji.

Tables: equipment, maintenance_records. Requirements: FR-07, FR-08, FR-09, NFR-04.
STATUS: implemented. See docs/tasks/abdullah.md for the task list.
"""
from flask import Blueprint

bp = Blueprint("equipment", __name__)

from app.equipment import routes  # noqa: E402,F401
