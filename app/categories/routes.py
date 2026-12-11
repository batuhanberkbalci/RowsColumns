from flask import (Blueprint, abort, flash, redirect, render_template, request, url_for)
from psycopg2 import errors as pg_errors

from app.auth_stub import current_user, login_required, roles_required
from app.db import get_db
from . import repository as repo

bp = Blueprint("categories", __name__, url_prefix="/categories")

MANAGE_ROLES = ("org_admin", "lab_manager")


def _positive_int(raw, label, errs, required, maximum):
    raw = (raw or "").strip()
    if not raw:
        if required:
            errs.append(f"{label} is required.")
        return None
    try:
        value = int(raw)
    except ValueError:
        errs.append(f"{label} must be a whole number.")
        return None
    if value <= 0:
        errs.append(f"{label} must be greater than 0.")
        return None
    if value > maximum:
        errs.append(f"{label} must be at most {maximum}.")
        return None
    return value


def _parse_form():
    f = request.form
    errs = []

    name = f.get("name", "").strip()
    if not name:
        errs.append("Name is required.")
    elif len(name) > 80:
        errs.append("Name must be at most 80 characters.")

    description = f.get("description", "").strip() or None
    max_session = _positive_int(f.get("max_session_hours"),
                                "Maximum session length", errs, True, 24)
    interval = _positive_int(f.get("maintenance_interval_hours"),
                             "Maintenance interval", errs, False, 100000)
    requires_training = "requires_training" in f

    data = dict(name=name, description=description,
                max_session_hours=max_session,
                requires_training=requires_training,
                maintenance_interval_hours=interval)
    return data, errs


def _render_form(category, errs, editing=False):
    for e in errs:
        flash(e, "error")
    return render_template("categories/form.html", category=category, editing=editing)


@bp.route("/")
@login_required
def index():
    org_id = current_user()["organization_id"]
    return render_template("categories/list.html",
                           categories=repo.list_by_org(org_id))


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def create():
    org_id = current_user()["organization_id"]

    if request.method == "POST":
        data, errs = _parse_form()
        if errs:
            return _render_form(request.form, errs)

        db = get_db()
        try:
            repo.create(org_id, **data)
            db.commit()
        except pg_errors.UniqueViolation:
            db.rollback()
            return _render_form(request.form,
                                ["A category with this name already exists."])
        flash("Category created.", "success")
        return redirect(url_for("categories.index"))

    return _render_form(None, [])


@bp.route("/<int:category_id>/edit", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def edit(category_id):
    org_id = current_user()["organization_id"]
    category = repo.get(category_id, org_id)
    if category is None:
        abort(404)

    if request.method == "POST":
        data, errs = _parse_form()
        if errs:
            return _render_form(request.form, errs)

        db = get_db()
        try:
            repo.update(category_id, org_id, **data)
            db.commit()
        except pg_errors.UniqueViolation:
            db.rollback()
            return _render_form(request.form,
                                ["A category with this name already exists."])
        flash("Category updated.", "success")
        return redirect(url_for("categories.index"))

    return _render_form(category, [])


@bp.route("/<int:category_id>/delete", methods=["POST"])
@roles_required(*MANAGE_ROLES)
def delete(category_id):
    org_id = current_user()["organization_id"]
    db = get_db()
    try:
        if repo.delete(category_id, org_id) == 0:
            db.rollback()
            abort(404)
        db.commit()
        flash("Category deleted.", "success")
    except pg_errors.ForeignKeyViolation:
        db.rollback()
        flash("Cannot delete: equipment still uses this category.", "error")
    return redirect(url_for("categories.index"))