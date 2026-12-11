"""Routes of the members module — owner: Batuhan Berk Balcı (FR-13, FR-14, FR-15, Q-06).

Thin views: parse the form, call a function in queries.py inside a transaction, flash, redirect.
Role rules:
    member                    -> /members/me (own certifications and penalties)
    lab_manager, org_admin    -> list/grant/renew/revoke certifications, record penalties, Q-06
    org_admin only            -> edit/delete penalties, delete certifications
"""
from datetime import date

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.auth_utils import STAFF_ROLES, current_org_id, or_404, role_required, safe_next
from app.db import cursor, transaction
from app.errors import RuleViolation
from app.members import bp
from app.members import queries as q


# --------------------------------------------------------------------------------------------
# small form helpers
# --------------------------------------------------------------------------------------------

def _int_or_none(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise RuleViolation(f"“{value}” is not a whole number.")


def _date_or_none(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise RuleViolation(f"“{value}” is not a valid date (YYYY-MM-DD).")


def _choice_or_none(value, allowed):
    value = (value or "").strip()
    return value if value in allowed else None


# --------------------------------------------------------------------------------------------
# Member view (FR-15)
# --------------------------------------------------------------------------------------------

@bp.route("/me")
@login_required
def my_record():
    with cursor() as cur:
        certifications = q.my_certifications(cur, current_user.user_id)
        history = q.certification_history(cur, current_user.organization_id, user_id=current_user.user_id)
        penalties = q.my_penalties(cur, current_user.user_id)
        total_points = q.total_penalty_points(cur, current_user.user_id)
    return render_template(
        "members/my_record.html",
        history=history,
        certifications=certifications,
        penalties=penalties,
        total_points=total_points,
    )


@bp.route("/users/<int:user_id>")
@login_required
@role_required(*STAFF_ROLES)
def member_detail(user_id):
    org_id = current_org_id()
    with cursor() as cur:
        member = or_404(q.get_org_member(cur, org_id, user_id))
        certifications = q.list_certifications(cur, org_id, user_id=user_id)
        history = q.certification_history(cur, org_id, user_id=user_id)
        penalties = q.list_penalties(cur, org_id, user_id=user_id)
        total_points = q.total_penalty_points(cur, user_id)
    return render_template(
        "members/member_detail.html",
        member=member,
        history=history,
        certifications=certifications,
        penalties=penalties,
        total_points=total_points,
    )


# --------------------------------------------------------------------------------------------
# Certifications (FR-13, FR-15)
# --------------------------------------------------------------------------------------------

@bp.route("/certifications")
@login_required
@role_required(*STAFF_ROLES)
def list_certifications():
    org_id = current_org_id()
    category_id = request.args.get("category_id", type=int)
    validity = _choice_or_none(request.args.get("validity"), q.CERT_VALIDITY)
    with cursor() as cur:
        rows = q.list_certifications(cur, org_id, category_id=category_id, validity=validity)
        categories = q.list_training_categories(cur, org_id)
    return render_template(
        "members/certifications_list.html",
        certifications=rows,
        categories=categories,
        selected_category=category_id,
        selected_validity=validity,
        validity_values=q.CERT_VALIDITY,
    )


@bp.route("/certifications/new", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def grant_certification():
    org_id = current_org_id()
    form = request.form
    if request.method == "POST":
        try:
            user_id = _int_or_none(form.get("user_id"))
            category_id = _int_or_none(form.get("category_id"))
            if user_id is None or category_id is None:
                raise RuleViolation("Choose a member and a category.")
            expires_at = _date_or_none(form.get("expires_at"))
            with transaction() as cur:
                q.grant_certification(cur, org_id, user_id, category_id, expires_at)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Certificate granted.", "success")
            return redirect(url_for("members.list_certifications"))
    with cursor() as cur:
        members = q.list_org_members(cur, org_id)
        categories = q.list_training_categories(cur, org_id)
    return render_template(
        "members/certification_form.html", members=members, categories=categories, form=form
    )


@bp.route("/certifications/<int:user_id>/<int:category_id>/renew", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def renew_certification(user_id, category_id):
    org_id = current_org_id()
    with cursor() as cur:
        cert = or_404(q.get_certification(cur, org_id, user_id, category_id))
    if request.method == "POST":
        try:
            new_expiry = _date_or_none(request.form.get("expires_at"))
            with transaction() as cur:
                updated = q.renew_certification(cur, org_id, user_id, category_id, new_expiry)
            if updated is None:
                abort(404)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Certificate renewed and active.", "success")
            return redirect(url_for("members.list_certifications"))
    return render_template("members/certification_renew.html", cert=cert)


@bp.route("/certifications/<int:user_id>/<int:category_id>/revoke", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def revoke_certification(user_id, category_id):
    try:
        with transaction() as cur:
            row = q.revoke_certification(cur, current_org_id(), user_id, category_id)
    except RuleViolation as e:
        flash(str(e), "danger")
        return redirect(url_for("members.list_certifications"))
    or_404(row)
    flash("Certificate revoked.", "warning")
    return redirect(safe_next(request.form.get("next")) or url_for("members.list_certifications"))


@bp.route("/certifications/<int:user_id>/<int:category_id>/delete", methods=["POST"])
@login_required
@role_required("org_admin")
def delete_certification(user_id, category_id):
    with transaction() as cur:
        deleted = q.delete_certification(cur, current_org_id(), user_id, category_id)
    if not deleted:
        abort(404)
    flash("Certificate deleted.", "info")
    return redirect(url_for("members.list_certifications"))


@bp.route("/categories/<int:category_id>/certified")
@login_required
@role_required(*STAFF_ROLES)
def certified_members(category_id):
    org_id = current_org_id()
    with cursor() as cur:
        category = or_404(q.get_category(cur, org_id, category_id))
        members = q.certified_members(cur, org_id, category_id)
    return render_template("members/certified_members.html", category=category, members=members)


@bp.route("/certifications/history")
@login_required
@role_required(*STAFF_ROLES)
def certification_history():
    org_id = current_org_id()
    user_id = request.args.get("user_id", type=int)
    category_id = request.args.get("category_id", type=int)
    with cursor() as cur:
        rows = q.certification_history(cur, org_id, user_id=user_id, category_id=category_id)
        members = q.list_org_members(cur, org_id)
        categories = q.list_training_categories(cur, org_id)
    return render_template("members/certification_history.html", rows=rows, members=members,
                           categories=categories, selected_user=user_id, selected_category=category_id)


@bp.route("/certifications/risk")
@login_required
@role_required(*STAFF_ROLES)
def certification_risk():
    with cursor() as cur:
        rows = q.certification_risk(cur, current_org_id())
    return render_template("members/certification_risk.html", rows=rows, sql=q.SQL_Q06_CERTIFICATION_RISK)


# --------------------------------------------------------------------------------------------
# Penalties (FR-14, FR-15)
# --------------------------------------------------------------------------------------------

@bp.route("/penalties")
@login_required
@role_required(*STAFF_ROLES)
def list_penalties():
    org_id = current_org_id()
    user_id = request.args.get("user_id", type=int)
    reason = _choice_or_none(request.args.get("reason"), q.PENALTY_REASONS)
    with cursor() as cur:
        penalties = q.list_penalties(cur, org_id, user_id=user_id, reason=reason)
        totals = q.penalty_totals(cur, org_id)
        members = q.list_org_members(cur, org_id)
    return render_template(
        "members/penalties_list.html",
        penalties=penalties,
        totals=totals,
        members=members,
        reasons=q.PENALTY_REASONS,
        selected_user=user_id,
        selected_reason=reason,
    )


def _penalty_form_lists(cur, org_id):
    return {
        "members": q.list_org_members(cur, org_id),
        "reservations": q.list_recent_reservations(cur, org_id),
        "reasons": q.PENALTY_REASONS,
        "min_points": q.MIN_POINTS,
        "max_points": q.MAX_POINTS,
    }


@bp.route("/penalties/new", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def create_penalty():
    org_id = current_org_id()
    form = request.form if request.method == "POST" else request.args
    if request.method == "POST":
        try:
            user_id = _int_or_none(form.get("user_id"))
            points = _int_or_none(form.get("points"))
            if user_id is None:
                raise RuleViolation("Choose a member.")
            with transaction() as cur:
                q.create_penalty(
                    cur,
                    org_id,
                    issued_by=current_user.user_id,
                    user_id=user_id,
                    reason=form.get("reason"),
                    points=points,
                    reservation_id=_int_or_none(form.get("reservation_id")),
                    notes=(form.get("notes") or "").strip(),
                )
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Penalty recorded.", "success")
            return redirect(url_for("members.list_penalties"))
    with cursor() as cur:
        lists = _penalty_form_lists(cur, org_id)
    return render_template("members/penalty_form.html", penalty=None, form=form, **lists)


@bp.route("/penalties/<int:penalty_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("org_admin")
def edit_penalty(penalty_id):
    org_id = current_org_id()
    with cursor() as cur:
        penalty = or_404(q.get_penalty(cur, org_id, penalty_id))
    form = request.form if request.method == "POST" else penalty
    if request.method == "POST":
        try:
            with transaction() as cur:
                q.update_penalty(
                    cur,
                    org_id,
                    penalty_id,
                    reason=form.get("reason"),
                    points=_int_or_none(form.get("points")),
                    reservation_id=_int_or_none(form.get("reservation_id")),
                    notes=(form.get("notes") or "").strip(),
                )
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Penalty updated.", "success")
            return redirect(url_for("members.list_penalties"))
    with cursor() as cur:
        lists = _penalty_form_lists(cur, org_id)
    return render_template("members/penalty_form.html", penalty=penalty, form=form, **lists)


@bp.route("/penalties/<int:penalty_id>/delete", methods=["POST"])
@login_required
@role_required("org_admin")
def delete_penalty(penalty_id):
    with transaction() as cur:
        deleted = q.delete_penalty(cur, current_org_id(), penalty_id)
    if not deleted:
        abort(404)
    flash("Penalty removed.", "info")
    return redirect(url_for("members.list_penalties"))
