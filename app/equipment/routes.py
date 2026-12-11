"""Routes of the equipment module — owner: Abdullah Khanji (FR-07, FR-08, FR-09, NFR-04).

Thin views: parse the form, call a function in queries.py inside a transaction, flash, redirect.

    GET      /equipment/                        staff: items of own organization, filters, Q-04 summary   FR-07
    GET/POST /equipment/new, /<id>/edit         add / edit item                                           FR-07
    POST     /equipment/<id>/retire, /<id>/delete                                                         FR-07
    GET      /equipment/<id>/maintenance        maintenance history of an item                            FR-09
    GET/POST /equipment/<id>/maintenance/new    schedule a period (lab manager), then Q-02 conflicts      FR-08
    GET      /equipment/maintenance/<mid>/conflicts   reservations overlapping a period (Q-02)           FR-08
    POST     /equipment/maintenance/<mid>/start       planned -> in_progress                              FR-09
    GET/POST /equipment/maintenance/<mid>/complete    actual end, cost, notes                             FR-09
    POST     /equipment/maintenance/<mid>/cancel                                                          FR-09
    GET      /equipment/due                     Q-04: maintenance due                                     FR-09

Role rules (docs/requirements.md): lab_manager and org_admin manage items and complete / cancel
maintenance; only lab_manager schedules a maintenance period (FR-08).
"""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.auth_utils import STAFF_ROLES, current_org_id, or_404, role_required
from app.db import cursor, transaction
from app.equipment import bp
from app.equipment import queries as q
from app.errors import RuleViolation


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


def _datetime_or_none(value):
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise RuleViolation(f"“{value}” is not a valid date and time.")


def _decimal_or_none(value):
    value = (value or "").strip().replace(",", ".")
    if not value:
        return None
    try:
        cost = Decimal(value)
    except InvalidOperation:
        raise RuleViolation(f"“{value}” is not a valid cost.")
    # Decimal accepts "NaN" and "Infinity": NaN crashed the page (HTTP 500) and Infinity was
    # saved as the cost. The column is NUMERIC(10,2), so at most 99 999 999.99.
    if not cost.is_finite() or abs(cost) >= Decimal("100000000"):
        raise RuleViolation(f"“{value}” is not a valid cost.")
    return cost


def _choice_or_none(value, allowed):
    value = (value or "").strip()
    return value if value in allowed else None


# --------------------------------------------------------------------------------------------
# Equipment (FR-07)
# --------------------------------------------------------------------------------------------

@bp.route("/")
@login_required
@role_required(*STAFF_ROLES)
def index():
    org_id = current_org_id()
    status = _choice_or_none(request.args.get("status"), q.EQUIPMENT_STATUSES)
    category_id = request.args.get("category_id", type=int)
    location_id = request.args.get("location_id", type=int)
    search = request.args.get("search", "")
    with cursor() as cur:
        items = q.list_equipment(cur, org_id, status, category_id, location_id, search)
        categories = q.list_org_categories(cur, org_id)
        locations = q.list_org_locations(cur, org_id)
        due = q.maintenance_due(cur, org_id)
    return render_template(
        "equipment/list.html",
        items=items, categories=categories, locations=locations, due=due,
        statuses=q.EQUIPMENT_STATUSES,
        selected_status=status, selected_category=category_id,
        selected_location=location_id, search=search,
    )


def _form_lists(cur, org_id):
    return {
        "categories": q.list_org_categories(cur, org_id),
        "locations": q.list_org_locations(cur, org_id),
        "statuses": q.EQUIPMENT_STATUSES,
    }


@bp.route("/new", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def new():
    org_id = current_org_id()
    form = request.form
    if request.method == "POST":
        try:
            with transaction() as cur:
                item = q.create_equipment(
                    cur, org_id,
                    category_id=_int_or_none(form.get("category_id")),
                    location_id=_int_or_none(form.get("location_id")),
                    name=form.get("name"), serial_no=form.get("serial_no"),
                    model=form.get("model"),
                    purchase_date=_date_or_none(form.get("purchase_date")),
                    status=form.get("status") or "available",
                )
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash(f"Equipment “{item['name']}” added.", "success")
            return redirect(url_for("equipment.history", equipment_id=item["equipment_id"]))
    with cursor() as cur:
        lists = _form_lists(cur, org_id)
    return render_template("equipment/form.html", item=None, form=form, **lists)


@bp.route("/<int:equipment_id>/edit", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def edit(equipment_id):
    org_id = current_org_id()
    with cursor() as cur:
        item = or_404(q.get_equipment(cur, org_id, equipment_id))
    form = request.form if request.method == "POST" else item
    if request.method == "POST":
        try:
            with transaction() as cur:
                updated = q.update_equipment(
                    cur, org_id, equipment_id,
                    category_id=_int_or_none(form.get("category_id")),
                    location_id=_int_or_none(form.get("location_id")),
                    name=form.get("name"), serial_no=form.get("serial_no"),
                    model=form.get("model"),
                    purchase_date=_date_or_none(form.get("purchase_date")),
                    status=form.get("status") or item["status"],
                )
            if updated is None:
                abort(404)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Equipment updated.", "success")
            return redirect(url_for("equipment.index"))
    with cursor() as cur:
        lists = _form_lists(cur, org_id)
    return render_template("equipment/form.html", item=item, form=form, **lists)


@bp.route("/<int:equipment_id>/retire", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def retire(equipment_id):
    org_id = current_org_id()
    try:
        with transaction() as cur:
            row = q.retire_equipment(cur, org_id, equipment_id)
            upcoming = q.count_upcoming_reservations(cur, equipment_id) if row else 0
    except RuleViolation as e:
        flash(str(e), "warning")
        return redirect(url_for("equipment.index"))
    or_404(row)
    flash(f"“{row['name']}” retired.", "info")
    if upcoming:
        flash(f"{upcoming} active reservation(s) of this item are still open; contact the members.", "warning")
    return redirect(url_for("equipment.index"))


@bp.route("/<int:equipment_id>/delete", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def delete(equipment_id):
    try:
        with transaction() as cur:
            deleted = q.delete_equipment(cur, current_org_id(), equipment_id)
    except RuleViolation as e:
        flash(str(e), "warning")
        return redirect(url_for("equipment.history", equipment_id=equipment_id))
    if not deleted:
        abort(404)
    flash("Equipment deleted.", "info")
    return redirect(url_for("equipment.index"))


# --------------------------------------------------------------------------------------------
# Maintenance (FR-08, FR-09)
# --------------------------------------------------------------------------------------------

@bp.route("/<int:equipment_id>/maintenance")
@login_required
@role_required(*STAFF_ROLES)
def history(equipment_id):
    org_id = current_org_id()
    with cursor() as cur:
        item = or_404(q.get_equipment(cur, org_id, equipment_id))
        records = q.maintenance_history(cur, org_id, equipment_id)
    return render_template("equipment/history.html", item=item, records=records)


@bp.route("/<int:equipment_id>/maintenance/new", methods=["GET", "POST"])
@login_required
@role_required("lab_manager")
def schedule(equipment_id):
    org_id = current_org_id()
    with cursor() as cur:
        item = or_404(q.get_equipment(cur, org_id, equipment_id))
    form = request.form
    if request.method == "POST":
        try:
            with transaction() as cur:
                rec = q.schedule_maintenance(
                    cur, org_id, equipment_id,
                    type_=form.get("type"),
                    planned_start=_datetime_or_none(form.get("planned_start")),
                    planned_end=_datetime_or_none(form.get("planned_end")),
                    technician_id=_int_or_none(form.get("technician_id")),
                    notes=form.get("notes"),
                )
                if rec is None:
                    abort(404)
                conflicts = len(q.conflicting_reservations(cur, org_id, rec["maintenance_id"]))
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            if conflicts:
                flash(f"Maintenance scheduled. {conflicts} existing reservation(s) overlap it — see the list below.", "warning")
            else:
                flash("Maintenance scheduled. No reservation conflicts.", "success")
            return redirect(url_for("equipment.maintenance_conflicts", maintenance_id=rec["maintenance_id"]))
    with cursor() as cur:
        technicians = q.list_technicians(cur, org_id)
    return render_template("equipment/maintenance_form.html", item=item, form=form,
                           types=q.MAINTENANCE_TYPES, technicians=technicians)


@bp.route("/maintenance/<int:maintenance_id>/conflicts")
@login_required
@role_required(*STAFF_ROLES)
def maintenance_conflicts(maintenance_id):
    org_id = current_org_id()
    with cursor() as cur:
        rec = or_404(q.get_maintenance(cur, org_id, maintenance_id))
        conflicts = q.conflicting_reservations(cur, org_id, maintenance_id)
    return render_template("equipment/conflicts.html", rec=rec, conflicts=conflicts, sql=q.SQL_Q02_CONFLICTS)


def _maintenance_action(action, maintenance_id, success_message, level="success", **kwargs):
    """Run one state change; returns the record's item id for the redirect."""
    org_id = current_org_id()
    try:
        with transaction() as cur:
            rec = action(cur, org_id, maintenance_id, **kwargs)
    except RuleViolation as e:
        flash(str(e), "warning")
        with cursor() as cur:
            existing = or_404(q.get_maintenance(cur, org_id, maintenance_id))
        return existing["equipment_id"], False
    or_404(rec)
    flash(success_message, level)
    return rec["equipment_id"], True


@bp.route("/maintenance/<int:maintenance_id>/start", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def start(maintenance_id):
    equipment_id, _ = _maintenance_action(q.start_maintenance, maintenance_id, "Maintenance started.", "info")
    return redirect(url_for("equipment.history", equipment_id=equipment_id))


@bp.route("/maintenance/<int:maintenance_id>/cancel", methods=["POST"])
@login_required
@role_required(*STAFF_ROLES)
def cancel(maintenance_id):
    equipment_id, _ = _maintenance_action(
        q.cancel_maintenance, maintenance_id, "Maintenance cancelled.", "info", notes=request.form.get("notes"))
    return redirect(url_for("equipment.history", equipment_id=equipment_id))


@bp.route("/maintenance/<int:maintenance_id>/complete", methods=["GET", "POST"])
@login_required
@role_required(*STAFF_ROLES)
def complete(maintenance_id):
    org_id = current_org_id()
    with cursor() as cur:
        rec = or_404(q.get_maintenance(cur, org_id, maintenance_id))
    form = request.form
    if request.method == "POST":
        try:
            actual_end = _datetime_or_none(form.get("actual_end"))
            cost = _decimal_or_none(form.get("cost"))
            with transaction() as cur:
                done = q.complete_maintenance(cur, org_id, maintenance_id, actual_end, cost, form.get("notes"))
            if done is None:
                abort(404)
        except RuleViolation as e:
            flash(str(e), "danger")
        else:
            flash("Maintenance completed.", "success")
            return redirect(url_for("equipment.history", equipment_id=rec["equipment_id"]))
    return render_template("equipment/maintenance_complete.html", rec=rec, form=form)


@bp.route("/due")
@login_required
@role_required(*STAFF_ROLES)
def due():
    with cursor() as cur:
        rows = q.maintenance_due(cur, current_org_id())
    return render_template("equipment/due.html", rows=rows, sql=q.SQL_Q04_MAINTENANCE_DUE)
