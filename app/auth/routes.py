"""Routes of the auth module — owner: Beytullah Kaan Baba (FR-01, FR-02, FR-03, NFR-01).

STATUS: stub. Only placeholders exist so the rest of the app (navbar, @login_required) works.
Full task list: docs/tasks/beytullah.md

Planned routes (replace the placeholders below):
    GET/POST /auth/register                 register for an organization -> status 'pending'   FR-01
    GET/POST /auth/login                    e-mail + password login (approved & active only)    FR-01
    POST     /auth/logout                   (already working, keep it)                         FR-01
    GET/POST /auth/profile                  edit own name / e-mail                             FR-02
    GET/POST /auth/password                 change own password                                FR-02
    GET      /auth/users                    admin: users of own organization (+ Q-03 quota)    FR-02
    POST     /auth/users/<id>/approve       admin: approve -> default tier, approved_at        FR-01/02
    POST     /auth/users/<id>/reject        admin                                              FR-02
    GET/POST /auth/users/<id>/edit          admin: role / tier                                 FR-02
    POST     /auth/users/<id>/deactivate    admin                                              FR-02
    POST     /auth/users/<id>/delete        admin (only without history, FK RESTRICT)          FR-02
    GET      /auth/tiers  + new/edit/delete admin: membership tiers CRUD                       FR-03
"""
from flask import current_app, flash, redirect, render_template, url_for
from flask_login import login_required, logout_user

from app.auth import bp
from app.auth_utils import role_required

OWNER = dict(owner="Beytullah Kaan Baba", frs="FR-01, FR-02, FR-03", task_file="docs/tasks/beytullah.md")


@bp.route("/")
@login_required
@role_required("org_admin")
def index():
    # TODO(Beytullah): admin landing page -> users list, pending registrations, tiers.
    return render_template("_todo.html", title="Users & membership tiers", **OWNER)


@bp.route("/login", methods=["GET", "POST"])
def login():
    # TODO(Beytullah): real login form (FR-01). Until then, use the temporary dev login.
    if current_app.config.get("DEV_LOGIN"):
        return redirect(url_for("dev.login"))
    return render_template("_todo.html", title="Login", **OWNER)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # Working already; keep it when implementing FR-01.
    logout_user()
    flash("Logged out.", "info")
    return redirect(url_for("main.index"))
