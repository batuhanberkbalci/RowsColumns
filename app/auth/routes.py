"""Routes of the auth module — owner: Beytullah Kaan Baba (FR-01, FR-02, FR-03, NFR-01, Q-03).

    GET/POST /auth/register                 register for an organization -> status 'pending'   FR-01
    GET/POST /auth/login                    e-mail + password login (approved & active only)    FR-01
    POST     /auth/logout                                                                      FR-01
    GET/POST /auth/profile                  edit own name / e-mail                             FR-02
    GET/POST /auth/password                 change own password                                FR-02
    GET      /auth/users                    admin: users of own organization                   FR-02
    POST     /auth/users/<id>/approve       admin: approve -> default tier, approved_at        FR-01/02
    POST     /auth/users/<id>/reject        admin: pending -> rejected                         FR-02
    GET/POST /auth/users/<id>/edit          admin: role / tier                                 FR-02
    POST     /auth/users/<id>/deactivate    admin (cancels the user's upcoming bookings)       FR-02
    POST     /auth/users/<id>/activate      admin                                              FR-02
    POST     /auth/users/<id>/delete        admin (only without history, FK RESTRICT)          FR-02
    GET      /auth/tiers                    admin: membership tiers                            FR-03
    GET/POST /auth/tiers/new, /auth/tiers/<id>/edit, POST /auth/tiers/<id>/delete             FR-03
    GET      /auth/quota                    Q-03 members above 80 % of their weekly hours      FR-03

Role rules: guests -> register/login; any logged-in user -> profile/password;
org_admin only -> users, tiers, quota report (others get 403, other organizations' ids 404).
"""
from urllib.parse import urlparse

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth import bp
from app.auth import queries as q
from app.auth_utils import current_org_id, fetch_session_user, or_404, role_required
from app.db import cursor, transaction
from app.errors import RuleViolation
from app.members.queries import total_penalty_points

ADMIN = "org_admin"


# --------------------------------------------------------------------------------------------
# form helpers
# --------------------------------------------------------------------------------------------

def _int_or_none(value, label="Value"):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise RuleViolation(f"{label} must be a whole number.")


def _required_int(value, label):
    number = _int_or_none(value, label)
    if number is None:
        raise RuleViolation(f"{label} is required.")
    return number


def _safe_next(target):
    """Only redirect to a path on this site after login (no open redirect)."""
    if not target:
        return None
    parts = urlparse(target)
    if parts.scheme or parts.netloc or not target.startswith("/"):
        return None
    return target


# --------------------------------------------------------------------------------------------
# FR-01 registration, login, logout
# --------------------------------------------------------------------------------------------

@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    form = request.form
    if request.method == "POST":
        try:
            password = form.get("password") or ""
            q.validate_password(password, form.get("confirm_password") or "")
            with transaction() as cur:
                q.register_user(
                    cur,
                    _int_or_none(form.get("organization_id"), "Organization"),
                    form.get("full_name"),
                    form.get("email"),
                    generate_password_hash(password),
                    form.get("student_no"),
                )
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Registration received. You can log in after an administrator approves your account.",
                  "success")
            return redirect(url_for("auth.login"))
    with cursor() as cur:
        organizations = q.list_organizations_for_registration(cur)
    return render_template("auth/register.html", organizations=organizations, form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    form = request.form
    if request.method == "POST":
        with cursor() as cur:
            row = q.get_user_by_email(cur, form.get("email"))
        password = form.get("password") or ""
        if row is None or not check_password_hash(row["password_hash"], password):
            flash("Wrong e-mail or password.", "danger")  # same message: do not reveal which one
        elif row["status"] == "pending":
            flash("Your registration is waiting for approval by an administrator.", "warning")
        elif row["status"] == "rejected":
            flash("Your registration was rejected. Contact the organization.", "danger")
        elif not row["is_active"]:
            flash("Your account has been deactivated. Contact the organization.", "danger")
        else:
            with cursor() as cur:
                user = fetch_session_user(cur, row["user_id"])
            login_user(user)
            flash(f"Welcome, {user.full_name}.", "success")
            return redirect(_safe_next(request.args.get("next")) or url_for("main.index"))
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Logged out.", "info")
    return redirect(url_for("main.index"))


# --------------------------------------------------------------------------------------------
# FR-02 own profile and password
# --------------------------------------------------------------------------------------------

@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    with cursor() as cur:
        me = q.get_user_in_org(cur, current_org_id(), current_user.user_id)
    form = request.form if request.method == "POST" else me
    if request.method == "POST":
        try:
            with transaction() as cur:
                q.update_profile(cur, current_user.user_id, form.get("full_name"), form.get("email"))
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Profile updated.", "success")
            return redirect(url_for("auth.profile"))
    return render_template("auth/profile.html", me=me, form=form)


@bp.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        form = request.form
        try:
            with cursor() as cur:
                row = q.get_user_by_email(cur, current_user.email)
            if not check_password_hash(row["password_hash"], form.get("current_password") or ""):
                raise RuleViolation("Your current password is not correct.")
            new = form.get("new_password") or ""
            q.validate_password(new, form.get("confirm_password") or "")
            if check_password_hash(row["password_hash"], new):
                raise RuleViolation("The new password must differ from the current one.")
            with transaction() as cur:
                q.update_password(cur, current_user.user_id, generate_password_hash(new))
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Password changed.", "success")
            return redirect(url_for("auth.profile"))
    return render_template("auth/password.html")


# --------------------------------------------------------------------------------------------
# FR-01/02 admin: users of the organization
# --------------------------------------------------------------------------------------------

@bp.route("/")
@login_required
@role_required(ADMIN)
def index():
    return redirect(url_for("auth.list_users"))


@bp.route("/users")
@login_required
@role_required(ADMIN)
def list_users():
    status = request.args.get("status") or None
    if status not in (None, *q.VALID_STATUSES):
        status = None
    org_id = current_org_id()
    with cursor() as cur:
        users = q.list_users(cur, org_id, status)
        points = {u["user_id"]: total_penalty_points(cur, u["user_id"]) for u in users}
        pending = sum(1 for u in q.list_users(cur, org_id, "pending"))
    return render_template("auth/users.html", users=users, points=points, status=status,
                           statuses=q.VALID_STATUSES, pending=pending)


def _user_action(action, success_message, category="success"):
    org_id = current_org_id()
    try:
        with transaction() as cur:
            row = action(cur, org_id)
        if row is None:
            abort(404)
    except RuleViolation as e:
        flash(str(e), "danger")
    else:
        flash(success_message, category)
    return redirect(_safe_next(request.form.get("next")) or url_for("auth.list_users"))


@bp.route("/users/<int:user_id>/approve", methods=["POST"])
@login_required
@role_required(ADMIN)
def approve_user(user_id):
    return _user_action(lambda cur, org: q.approve_user(cur, org, user_id),
                        "Registration approved; the default tier was assigned.")


@bp.route("/users/<int:user_id>/reject", methods=["POST"])
@login_required
@role_required(ADMIN)
def reject_user(user_id):
    return _user_action(lambda cur, org: q.reject_user(cur, org, user_id), "Registration rejected.", "warning")


@bp.route("/users/<int:user_id>/deactivate", methods=["POST"])
@login_required
@role_required(ADMIN)
def deactivate_user(user_id):
    return _user_action(lambda cur, org: q.deactivate_user(cur, org, user_id, current_user.user_id),
                        "Account deactivated; its upcoming reservations were cancelled.", "warning")


@bp.route("/users/<int:user_id>/activate", methods=["POST"])
@login_required
@role_required(ADMIN)
def activate_user(user_id):
    return _user_action(lambda cur, org: q.activate_user(cur, org, user_id), "Account activated.")


@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
@role_required(ADMIN)
def delete_user(user_id):
    return _user_action(lambda cur, org: q.delete_user(cur, org, user_id, current_user.user_id),
                        "User deleted.", "info")


@bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
@role_required(ADMIN)
def edit_user(user_id):
    org_id = current_org_id()
    with cursor() as cur:
        user = or_404(q.get_user_in_org(cur, org_id, user_id))
        tiers = q.list_tiers(cur, org_id)
    form = request.form if request.method == "POST" else user
    if request.method == "POST":
        try:
            with transaction() as cur:
                q.update_user_role_tier(cur, org_id, user_id, form.get("role"),
                                        _int_or_none(form.get("tier_id"), "Tier"), current_user.user_id)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Role and tier updated.", "success")
            return redirect(url_for("auth.list_users"))
    return render_template("auth/user_edit.html", user=user, tiers=tiers, roles=q.VALID_ROLES, form=form)


# --------------------------------------------------------------------------------------------
# FR-03 membership tiers
# --------------------------------------------------------------------------------------------

def _tier_fields(form):
    return dict(
        name=(form.get("name") or "").strip(),
        max_active_reservations=_required_int(form.get("max_active_reservations"), "Max active reservations"),
        max_hours_per_week=_required_int(form.get("max_hours_per_week"), "Max hours per week"),
        max_advance_days=_required_int(form.get("max_advance_days"), "Max advance days"),
        description=form.get("description"),
        is_default="is_default" in form,
    )


@bp.route("/tiers")
@login_required
@role_required(ADMIN)
def list_tiers():
    with cursor() as cur:
        tiers = q.list_tiers(cur, current_org_id())
    return render_template("auth/tiers.html", tiers=tiers)


@bp.route("/tiers/new", methods=["GET", "POST"])
@login_required
@role_required(ADMIN)
def create_tier():
    form = request.form
    if request.method == "POST":
        try:
            fields = _tier_fields(form)
            with transaction() as cur:
                q.create_tier(cur, current_org_id(), **fields)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Tier created.", "success")
            return redirect(url_for("auth.list_tiers"))
    return render_template("auth/tier_form.html", tier=None, form=form)


@bp.route("/tiers/<int:tier_id>/edit", methods=["GET", "POST"])
@login_required
@role_required(ADMIN)
def edit_tier(tier_id):
    org_id = current_org_id()
    with cursor() as cur:
        tier = or_404(q.get_tier(cur, org_id, tier_id))
    form = request.form if request.method == "POST" else tier
    if request.method == "POST":
        try:
            fields = _tier_fields(form)
            with transaction() as cur:
                q.update_tier(cur, org_id, tier_id, **fields)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Tier updated.", "success")
            return redirect(url_for("auth.list_tiers"))
    return render_template("auth/tier_form.html", tier=tier, form=form)


@bp.route("/tiers/<int:tier_id>/delete", methods=["POST"])
@login_required
@role_required(ADMIN)
def delete_tier(tier_id):
    try:
        with transaction() as cur:
            row = q.delete_tier(cur, current_org_id(), tier_id)
        if row is None:
            abort(404)
    except RuleViolation as e:
        flash(str(e), "danger")
    else:
        flash("Tier deleted.", "info")
    return redirect(url_for("auth.list_tiers"))


# --------------------------------------------------------------------------------------------
# Q-03 weekly quota report
# --------------------------------------------------------------------------------------------

@bp.route("/quota")
@login_required
@role_required(ADMIN, "lab_manager")
def quota():
    with cursor() as cur:
        rows = q.quota_report(cur, current_org_id())
    return render_template("auth/quota.html", rows=rows, sql=q.SQL_Q03_QUOTA_REPORT)
