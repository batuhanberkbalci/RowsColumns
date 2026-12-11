from datetime import time

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, url_for)
from psycopg2 import errors as pg_errors

from app.auth_stub import current_user, login_required, roles_required
from app.db import get_db
from . import repository as repo

bp = Blueprint("locations", __name__, url_prefix="/locations")


def _parse_form():
    f = request.form
    errs = []

    name = f.get("name", "").strip()
    address = f.get("address", "").strip()
    if not name:
        errs.append("Name is required.")
    elif len(name) > 100:
        errs.append("Name must be at most 100 characters.")
    if not address:
        errs.append("Address is required.")
    elif len(address) > 255:
        errs.append("Address must be at most 255 characters.")

    opening = closing = None
    try:
        opening = time.fromisoformat(f.get("opening_time", ""))
        closing = time.fromisoformat(f.get("closing_time", ""))
        if closing <= opening:
            errs.append("Closing time must be after opening time.")
    except ValueError:
        errs.append("Opening and closing times are required (HH:MM).")

    manager_id = None
    if f.get("manager_id"):
        try:
            manager_id = int(f["manager_id"])
        except ValueError:
            errs.append("Invalid manager.")

    data = dict(name=name, address=address, opening=opening,
                closing=closing, manager_id=manager_id)
    return data, errs


def _check_manager(data, org_id, errs):
    mid = data["manager_id"]
    if mid is not None and not repo.is_lab_manager_of_org(mid, org_id):
        errs.append("Manager must be a lab manager of your organization.")


def _render_form(location, managers, errs, editing=False):
    for e in errs:
        flash(e, "error")
    return render_template("locations/form.html", location=location,
                           managers=managers, editing=editing)


@bp.route("/")
@login_required
def index():
    org_id = current_user()["organization_id"]
    return render_template("locations/list.html",
                           locations=repo.list_by_org(org_id))


@bp.route("/new", methods=["GET", "POST"])
@roles_required("org_admin")
def create():
    org_id = current_user()["organization_id"]
    managers = repo.list_managers(org_id)

    if request.method == "POST":
        data, errs = _parse_form()
        if not errs:
            _check_manager(data, org_id, errs)
        if errs:
            return _render_form(request.form, managers, errs)

        db = get_db()
        try:
            repo.create(org_id, data["manager_id"], data["name"],
                        data["address"], data["opening"], data["closing"])
            db.commit()
        except pg_errors.UniqueViolation:
            db.rollback()
            return _render_form(request.form, managers,
                                ["A location with this name already exists."])
        flash("Location created.", "success")
        return redirect(url_for("locations.index"))

    return _render_form(None, managers, [])


@bp.route("/<int:location_id>/edit", methods=["GET", "POST"])
@roles_required("org_admin")
def edit(location_id):
    org_id = current_user()["organization_id"]
    location = repo.get(location_id, org_id)
    if location is None:
        abort(404)
    managers = repo.list_managers(org_id)

    if request.method == "POST":
        data, errs = _parse_form()
        if not errs:
            _check_manager(data, org_id, errs)
        if errs:
            return _render_form(request.form, managers, errs, editing=True)

        db = get_db()
        try:
            repo.update(location_id, org_id, data["manager_id"],
                        data["name"], data["address"],
                        data["opening"], data["closing"])
            db.commit()
        except pg_errors.UniqueViolation:
            db.rollback()
            return _render_form(request.form, managers,
                                ["A location with this name already exists."],
                                editing=True)
        flash("Location updated.", "success")
        return redirect(url_for("locations.index"))

    return _render_form(location, managers, [], editing=True)


@bp.route("/<int:location_id>/delete", methods=["POST"])
@roles_required("org_admin")
def delete(location_id):
    org_id = current_user()["organization_id"]
    db = get_db()
    try:
        if repo.delete(location_id, org_id) == 0:
            db.rollback()
            abort(404)
        db.commit()
        flash("Location deleted.", "success")
    except pg_errors.ForeignKeyViolation:
        db.rollback()
        flash("Cannot delete: equipment is still housed at this location.",
              "error")
    return redirect(url_for("locations.index"))