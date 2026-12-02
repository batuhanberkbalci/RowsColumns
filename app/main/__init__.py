"""Core blueprint (shared): home page and database connectivity check."""
from flask import Blueprint

bp = Blueprint("main", __name__)

from app.main import routes  # noqa: E402,F401
