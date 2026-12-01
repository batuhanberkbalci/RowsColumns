"""TEMPORARY development login ("log in as" any seeded user).

Registered only when DEV_LOGIN=1. It exists so every module can be tested before the real
login/registration (FR-01, Beytullah) is merged. Delete this package (or set DEV_LOGIN=0)
before the final demo.
"""
from flask import Blueprint

bp = Blueprint("dev", __name__)

from app.dev import routes  # noqa: E402,F401
