"""TEMPORARY "log in as" page. See app/dev/__init__.py."""
from flask import flash, redirect, render_template, request, url_for
from flask_login import login_user, logout_user

from app.auth_utils import fetch_session_user, safe_next
from app.db import cursor
from app.dev import bp


@bp.route("/login")
def login():
    with cursor() as cur:
        cur.execute(
            """
            SELECT u.user_id, u.full_name, u.email, u.role, u.status, u.is_active,
                   o.name AS organization_name
            FROM users u
            JOIN organizations o ON o.organization_id = u.organization_id
            ORDER BY o.name,
                     CASE u.role WHEN 'org_admin' THEN 1 WHEN 'lab_manager' THEN 2 ELSE 3 END,
                     u.full_name
            """
        )
        users = cur.fetchall()
    return render_template("dev/login.html", users=users)


@bp.route("/login/<int:user_id>", methods=["POST"])
def login_as(user_id):
    with cursor() as cur:
        user = fetch_session_user(cur, user_id)
    if user is None:
        flash("No such user.", "danger")
        return redirect(url_for("dev.login"))
    if not login_user(user):
        flash("That account is pending, rejected or deactivated, so it cannot log in (BR-7).", "warning")
        return redirect(url_for("dev.login"))
    flash(f"Logged in as {user.full_name} ({user.role}, {user.organization_name}).", "success")
    return redirect(safe_next(request.args.get("next")) or url_for("main.index"))


@bp.route("/logout", methods=["POST"])
def logout():
    logout_user()
    flash("Logged out.", "info")
    return redirect(url_for("main.index"))
