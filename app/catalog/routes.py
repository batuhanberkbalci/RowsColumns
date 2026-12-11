"""Routes of the catalog module — owner: İsmail Al Hamdosh (FR-06, Q-01).

    GET /catalog/                 browse items by category / location (guests choose ?org=, read-only)  FR-06
    GET /catalog/search           logged-in members: free items in a time window (Q-01)                FR-06
    GET /catalog/items/<id>       item detail + availability calendar of the next 14 days              FR-06
(locations CRUD = /locations/…, FR-04; categories CRUD = /categories/…, FR-05)
"""
from datetime import datetime, timedelta

from flask import abort, flash, render_template, request
from flask_login import current_user, login_required

from app.auth_utils import or_404
from app.catalog import bp
from app.catalog import queries as q
from app.db import cursor
from app.errors import RuleViolation


def _catalog_org(cur):
    """Logged-in users always see their own organization; guests pick one with ?org=."""
    if current_user.is_authenticated:
        return q.get_organization(cur, current_user.organization_id)
    org_id = request.args.get("org", type=int)
    return q.get_organization(cur, org_id) if org_id else None


@bp.route("/")
def index():
    category_id = request.args.get("category_id", type=int)
    location_id = request.args.get("location_id", type=int)
    with cursor() as cur:
        org = _catalog_org(cur)
        if org is None:
            if request.args.get("org"):
                abort(404)
            return render_template("catalog/choose_org.html", organizations=q.list_organizations(cur))
        oid = org["organization_id"]
        items = q.browse_items(cur, oid, category_id, location_id)
        categories, locations = q.list_categories(cur, oid), q.list_locations(cur, oid)
    return render_template("catalog/index.html", org=org, items=items, categories=categories,
                           locations=locations, category_id=category_id, location_id=location_id)


def _parse_dt(value, label):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise RuleViolation(f"{label} is not a valid date and time.")
    # Times are Istanbul local time without a zone; mixing a "+03:00" value with a plain one
    # made Python compare aware and naive datetimes and crashed the page (HTTP 500).
    if parsed.tzinfo is not None:
        raise RuleViolation(f"{label} must be a local date and time without a time zone.")
    return parsed.replace(second=0, microsecond=0)


@bp.route("/search")
@login_required
def search():
    args = request.args
    org_id = current_user.organization_id
    category_id = args.get("category_id", type=int)
    location_id = args.get("location_id", type=int)
    results, searched = [], False
    with cursor() as cur:
        categories, locations = q.list_categories(cur, org_id), q.list_locations(cur, org_id)
        if args.get("start_time") or args.get("end_time"):
            searched = True
            try:
                start = _parse_dt(args.get("start_time"), "Start")
                end = _parse_dt(args.get("end_time"), "End")
                results = q.availability_search(cur, org_id, start, end, category_id, location_id)
            except RuleViolation as e:
                flash(str(e), "danger")
    return render_template("catalog/search.html", results=results, searched=searched, args=args,
                           categories=categories, locations=locations, category_id=category_id,
                           location_id=location_id, sql=q.SQL_Q01_AVAILABILITY)


@bp.route("/items/<int:equipment_id>")
def item(equipment_id):
    with cursor() as cur:
        org = _catalog_org(cur)
        if org is None:
            abort(404)
        it = or_404(q.get_item(cur, org["organization_id"], equipment_id))
        # "today" from the database clock (Europe/Istanbul), not the web server's time zone
        cur.execute("SELECT CURRENT_DATE AS today")
        start_day = datetime.combine(cur.fetchone()["today"], datetime.min.time())
        calendar = q.item_calendar(cur, equipment_id, start_day, show_names=current_user.is_authenticated)
    days = [(start_day + timedelta(days=i)).date() for i in range(q.CALENDAR_DAYS)]
    by_day = {d: [b for b in calendar if b["busy_from"].date() <= d <= b["busy_to"].date()] for d in days}
    return render_template("catalog/item.html", org=org, item=it, days=days, by_day=by_day)
