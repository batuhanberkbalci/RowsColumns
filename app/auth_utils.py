"""Session user, role checks and organization-scoping helpers shared by every module.

This is NOT an ORM: SessionUser is a plain object built from one row of a raw SQL SELECT.
Flask-Login keeps only user_id in the session and calls load_user() on every request.

Login / logout / registration themselves are FR-01 (Beytullah, app/auth/). Until they exist,
app/dev/ offers a temporary "log in as" page (DEV_LOGIN=1) so every module can be tested.
"""
from functools import wraps

from flask import abort
from flask_login import LoginManager, current_user

from app.db import cursor

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message_category = "warning"

ROLES = ("org_admin", "lab_manager", "member")
STAFF_ROLES = ("org_admin", "lab_manager")


class SessionUser:
    """The logged-in user. Attributes mirror columns of the users table."""

    def __init__(self, row):
        self.user_id = row["user_id"]
        self.organization_id = row["organization_id"]
        self.organization_name = row.get("organization_name")
        self.tier_id = row["tier_id"]
        self.full_name = row["full_name"]
        self.email = row["email"]
        self.role = row["role"]
        self.status = row["status"]
        self.account_active = row["is_active"]

    # --- Flask-Login interface -------------------------------------------------
    @property
    def is_authenticated(self):
        return True

    @property
    def is_active(self):
        # BR-7: only approved and active accounts may use member features.
        return self.status == "approved" and self.account_active

    @property
    def is_anonymous(self):
        return False

    def get_id(self):
        return str(self.user_id)

    # --- convenience -----------------------------------------------------------
    @property
    def is_staff(self):
        return self.role in STAFF_ROLES

    def has_role(self, *roles):
        return self.role in roles


SQL_LOAD_USER = """
    SELECT u.user_id, u.organization_id, o.name AS organization_name, u.tier_id,
           u.full_name, u.email, u.role, u.status, u.is_active
    FROM users u
    JOIN organizations o ON o.organization_id = u.organization_id
    WHERE u.user_id = %s
"""


def fetch_session_user(cur, user_id):
    cur.execute(SQL_LOAD_USER, (user_id,))
    row = cur.fetchone()
    return SessionUser(row) if row else None


@login_manager.user_loader
def load_user(user_id):
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return None
    with cursor() as cur:
        user = fetch_session_user(cur, uid)
    # Deactivated / unapproved accounts are logged out automatically.
    if user is None or not user.is_active:
        return None
    return user


def role_required(*roles):
    """Use below @login_required. Wrong role -> HTTP 403 (NFR-01)."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def safe_next(target):
    """Return target only if it is a path on this site, else None (prevents open redirects).

    Rejects absolute URLs ("https://evil.com"), protocol-relative ones ("//evil.com") and
    backslash tricks ("/\\evil.com"), which browsers treat like "//evil.com".
    """
    from urllib.parse import urlparse

    if not target or not target.startswith("/") or "\\" in target or target.startswith("//"):
        return None
    parts = urlparse(target)
    if parts.scheme or parts.netloc:
        return None
    return target


def current_org_id():
    """Organization of the logged-in user. Every organization-data query must filter by this."""
    return current_user.organization_id


def or_404(row):
    """Return row, or abort with 404 when a query scoped to the user's organization found nothing.

    Pattern: fetch the record WITH an organization filter in SQL; if it is None the record either
    does not exist or belongs to another organization — both are a 404 for the user (BR-0).
    """
    if row is None:
        abort(404)
    return row
