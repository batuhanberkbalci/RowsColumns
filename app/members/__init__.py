"""Members module — owner: Batuhan Berk Balcı.

Tables: user_certifications, penalties. Requirements: FR-13, FR-14, FR-15. Complex query: Q-06.
"""
from flask import Blueprint

bp = Blueprint("members", __name__)

from app.members import routes  # noqa: E402,F401
