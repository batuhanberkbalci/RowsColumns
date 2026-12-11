from flask import jsonify, render_template
from flask_login import current_user

from app.db import cursor
from app.main import bp
from app.main import queries as q


@bp.route("/")
def index():
    """Home page. Guests see the organization names (to register / browse a catalog); a logged-in user
    sees only their own organization (BR-0: organizations never see each other's data)."""
    with cursor() as cur:
        if current_user.is_authenticated:
            return render_template("main/index.html", overview=q.organization_overview(cur, current_user.organization_id),
                                   organizations=None)
        organizations = q.list_organizations(cur)
    return render_template("main/index.html", organizations=organizations, overview=None)


@bp.route("/health/db")
def db_health():
    """JSON connectivity check: DB version + row count per table. Used for M3 report section 6.3."""
    with cursor() as cur:
        info = q.server_info(cur)
        counts = q.table_row_counts(cur)
    return jsonify(
        status="ok",
        database=info["database"],
        server_time=info["now"].isoformat(sep=" ", timespec="seconds"),
        postgres_version=info["version"],
        row_counts=counts,
    )
