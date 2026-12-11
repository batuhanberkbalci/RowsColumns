"""Routes of the reservations module — owner: Malek Al Soufi (FR-10, FR-11, FR-12, NFR-05, Q-05).

    GET      /reservations/                     own reservations (every logged-in user)           FR-11
    GET      /reservations/manage               lab manager: own locations; admin: all            FR-11
    GET/POST /reservations/new?equipment_id=    book a slot (all checks in ONE transaction)        FR-10
    GET/POST /reservations/<id>/reschedule      member, own upcoming booking                       FR-11
    POST     /reservations/<id>/cancel          member (own) / location manager / admin            FR-11
    POST     /reservations/<id>/check-in        location manager / admin -> INSERT usage_sessions  FR-12
    GET/POST /reservations/<id>/check-out       location manager / admin -> return condition       FR-12
    POST     /reservations/<id>/no-show         location manager / admin                           FR-12
    POST     /reservations/<id>/delete          admin; history (used / missed) is kept by the DB    FR-11
    GET      /reservations/usage                usage history per user / per item (member: own)    FR-12
    GET      /reservations/utilization          Q-05 utilization report (staff)                    FR-12
"""
from datetime import date, datetime

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.auth_utils import STAFF_ROLES, current_org_id, or_404, role_required, safe_next
from app.db import cursor, transaction
from app.errors import RuleViolation
from app.reservations import bp
from app.reservations import queries as q


def _datetime_or_none(value, label):
    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise RuleViolation(f"{label} is not a valid date and time.")
    # All times are Istanbul local time without a zone (NFR-03). A value with a UTC offset
    # ("...+03:00") could not be compared with the database clock and crashed the page (HTTP 500).
    if parsed.tzinfo is not None:
        raise RuleViolation(f"{label} must be a local date and time without a time zone.")
    return parsed.replace(second=0, microsecond=0)


def _int_or_none(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise RuleViolation(f"“{value}” is not a whole number.")


def _back(default_endpoint="reservations.index"):
    return redirect(safe_next(request.form.get("next")) or url_for(default_endpoint))


# --------------------------------------------------------------------------------------------
# FR-11 lists
# --------------------------------------------------------------------------------------------

@bp.route("/")
@login_required
def index():
    with cursor() as cur:
        rows = q.list_my_reservations(cur, current_user.user_id)
        now = q.db_now(cur)
    upcoming = [r for r in rows if r["status"] in q.ACTIVE_STATUSES and r["end_time"] > now]
    past = [r for r in rows if r not in upcoming]
    return render_template("reservations/my.html", upcoming=upcoming[::-1], past=past, now=now)


@bp.route("/manage")
@login_required
@role_required(*STAFF_ROLES)
def manage():
    status = request.args.get("status") or None
    if status not in (None, *q.STATUSES):
        status = None
    day_raw = request.args.get("day")
    try:
        day = date.fromisoformat(day_raw) if day_raw else None
    except ValueError:
        day = None
    show_all = request.args.get("all") == "1"
    with cursor() as cur:
        now = q.db_now(cur)
        # default view: today and upcoming; a day / status filter or ?all=1 shows the history too
        from_day = None if (day or status or show_all) else now.date()
        rows = q.list_location_reservations(cur, current_org_id(), current_user.user_id,
                                            all_locations=current_user.role == "org_admin",
                                            status=status, day=day, from_day=from_day)
    suggestion = None
    if request.args.get("penalty_reason") in ("damage", "late_return"):
        suggestion = {"user_id": request.args.get("penalty_user", type=int),
                      "reservation_id": request.args.get("penalty_reservation", type=int),
                      "reason": request.args["penalty_reason"]}
    return render_template("reservations/manage.html", rows=rows, status=status, day=day, show_all=show_all,
                           from_day=from_day,
                           statuses=q.STATUSES, now=now, early=q.CHECK_IN_EARLY, grace=q.NO_SHOW_GRACE,
                           suggestion=suggestion)


# --------------------------------------------------------------------------------------------
# FR-10 booking, FR-11 reschedule / cancel
# --------------------------------------------------------------------------------------------

@bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    org_id = current_org_id()
    form = request.form if request.method == "POST" else request.args
    if request.method == "POST":
        try:
            equipment_id = _int_or_none(form.get("equipment_id"))
            if equipment_id is None:
                raise RuleViolation("Choose an item.")
            with transaction() as cur:
                row = q.create_reservation(
                    cur, org_id, current_user.user_id, equipment_id,
                    _datetime_or_none(form.get("start_time"), "Start"),
                    _datetime_or_none(form.get("end_time"), "End"),
                    form.get("purpose"),
                )
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash(f"Reservation #{row['reservation_id']} booked.", "success")
            return redirect(url_for("reservations.index"))
    with cursor() as cur:
        items = q.list_bookable_equipment(cur, org_id)
    return render_template("reservations/form.html", items=items, form=form, reservation=None)


@bp.route("/<int:reservation_id>/reschedule", methods=["GET", "POST"])
@login_required
def reschedule(reservation_id):
    org_id = current_org_id()
    with cursor() as cur:
        res = or_404(q.get_reservation(cur, org_id, reservation_id))
    if res["user_id"] != current_user.user_id:
        abort(403)
    form = request.form if request.method == "POST" else {
        "equipment_id": res["equipment_id"],
        "start_time": res["start_time"].strftime("%Y-%m-%dT%H:%M"),
        "end_time": res["end_time"].strftime("%Y-%m-%dT%H:%M"),
        "purpose": res["purpose"] or "",
    }
    if request.method == "POST":
        try:
            with transaction() as cur:
                q.reschedule_reservation(cur, org_id, current_user.user_id, reservation_id,
                                         _datetime_or_none(form.get("start_time"), "Start"),
                                         _datetime_or_none(form.get("end_time"), "End"))
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Reservation rescheduled.", "success")
            return redirect(url_for("reservations.index"))
    return render_template("reservations/form.html", items=None, form=form, reservation=res)


@bp.route("/<int:reservation_id>/cancel", methods=["POST"])
@login_required
def cancel(reservation_id):
    try:
        with transaction() as cur:
            row = q.cancel_reservation(cur, current_org_id(), reservation_id, current_user.user_id)
        if row is None:
            abort(404)
    except RuleViolation as e:
        flash(str(e), "danger")
    else:
        flash("Reservation cancelled.", "warning")
    return _back()


@bp.route("/<int:reservation_id>/delete", methods=["POST"])
@login_required
@role_required("org_admin")
def delete(reservation_id):
    try:
        with transaction() as cur:
            row = q.delete_reservation(cur, current_org_id(), reservation_id)
        if row is None:
            abort(404)
    except RuleViolation as e:
        flash(str(e), "danger")
    else:
        flash(f"Reservation #{reservation_id} deleted.", "info")
    return _back("reservations.manage")


# --------------------------------------------------------------------------------------------
# FR-12 check-in / check-out / no-show
# --------------------------------------------------------------------------------------------

@bp.route("/<int:reservation_id>/check-in", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def check_in(reservation_id):
    try:
        with transaction() as cur:
            row = q.check_in(cur, current_org_id(), reservation_id, current_user.user_id)
        if row is None:
            abort(404)
    except RuleViolation as e:
        flash(str(e), "danger")
    else:
        flash("Checked in.", "success")
    return _back("reservations.manage")


@bp.route("/<int:reservation_id>/check-out", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def check_out(reservation_id):
    org_id = current_org_id()
    with cursor() as cur:
        res = or_404(q.get_reservation(cur, org_id, reservation_id))
    if request.method == "POST":
        form = request.form
        try:
            with transaction() as cur:
                session = q.check_out(cur, org_id, reservation_id, form.get("return_condition"),
                                      notes=form.get("notes"), staff_id=current_user.user_id)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Checked out.", "success")
            if session["late"] or session["return_condition"] == "damaged":
                # offer Batuhan's penalty form, pre-filled from the query string (FR-14)
                reason = "damage" if session["return_condition"] == "damaged" else "late_return"
                return redirect(url_for("reservations.manage", penalty_user=session["user_id"],
                                        penalty_reservation=reservation_id, penalty_reason=reason))
            return redirect(url_for("reservations.manage"))
    return render_template("reservations/check_out.html", res=res, conditions=q.RETURN_CONDITIONS)


@bp.route("/<int:reservation_id>/no-show", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def no_show(reservation_id):
    try:
        with transaction() as cur:
            row = q.mark_no_show(cur, current_org_id(), reservation_id, current_user.user_id)
        if row is None:
            abort(404)
    except RuleViolation as e:
        flash(str(e), "danger")
    else:
        flash("Marked as no-show.", "warning")
    return _back("reservations.manage")


# --------------------------------------------------------------------------------------------
# FR-12 usage history, Q-05
# --------------------------------------------------------------------------------------------

@bp.route("/usage")
@login_required
def usage():
    org_id = current_org_id()
    staff = current_user.is_staff
    user_id = request.args.get("user_id", type=int) if staff else current_user.user_id
    equipment_id = request.args.get("equipment_id", type=int)
    with cursor() as cur:
        rows = q.usage_history(cur, org_id, user_id=user_id, equipment_id=equipment_id)
        users = q.list_org_users(cur, org_id) if staff else []
        items = q.list_org_equipment(cur, org_id)
    return render_template("reservations/usage.html", rows=rows, users=users, items=items,
                           selected_user=user_id, selected_item=equipment_id, staff=staff)


@bp.route("/utilization")
@login_required
@role_required(*STAFF_ROLES)
def utilization():
    with cursor() as cur:
        rows = q.utilization_report(cur, current_org_id())
    return render_template("reservations/utilization.html", rows=rows, sql=q.SQL_Q05_UTILIZATION)
