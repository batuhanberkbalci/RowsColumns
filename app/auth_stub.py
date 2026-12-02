from functools import wraps

from flask import Blueprint, abort, current_app, session

dev_auth = Blueprint("dev_auth", __name__)


def current_user():
    """Expected keys: user_id, organization_id, role."""
    return session.get("user")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            abort(401)
        return view(*args, **kwargs)
    return wrapped


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                abort(401)
            if user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@dev_auth.route("/dev/login/<role>")
def dev_login(role):
    if not current_app.config["DEV_LOGIN"]:
        abort(404)
    session["user"] = {"user_id": 1, "organization_id": 1, "role": role}
    return f"Logged in as {role} (org 1)"