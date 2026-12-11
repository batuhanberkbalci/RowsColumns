"""Catalog — owner: İsmail Al Hamdosh (FR-06, Q-01).

Locations (FR-04) and categories (FR-05) are separate blueprints: app/locations, app/categories.
"""
from flask import Blueprint

bp = Blueprint("catalog", __name__)

from app.catalog import routes  # noqa: E402,F401
