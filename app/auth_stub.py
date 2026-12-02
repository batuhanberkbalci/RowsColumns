"""Compatibility layer so the locations and categories modules (İsmail) run on the shared auth.

İsmail's routes were written against a temporary session-based stub with this interface:
    current_user() -> dict with user_id, organization_id, role
    login_required, roles_required(*roles)
This file keeps that interface but delegates to the shared Flask-Login setup in
app/auth_utils.py, so every module uses the same logged-in user, the same 403 for a wrong role
and the same redirect to the login page. Login itself is FR-01 (Beytullah); until then use /dev/login.
"""
from flask_login import current_user as _session_user
from flask_login import login_required  # noqa: F401  (re-exported for app/locations, app/categories)

from app.auth_utils import role_required


def current_user():
    """Logged-in user as a dict (user_id, organization_id, role), or None when logged out."""
    if not _session_user.is_authenticated:
        return None
    return {
        "user_id": _session_user.user_id,
        "organization_id": _session_user.organization_id,
        "role": _session_user.role,
    }


def roles_required(*roles):
    """Same as app.auth_utils.role_required, and also requires login."""
    def decorator(view):
        return login_required(role_required(*roles)(view))
    return decorator
