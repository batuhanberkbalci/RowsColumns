from flask import jsonify, render_template

from app.db import cursor
from app.main import bp
from app.main import queries as q


@bp.route("/")
def index():
    """Home page. Lists organizations with a raw SQL SELECT (evidence of Flask -> DB connectivity)."""
    with cursor() as cur:
        organizations = q.list_organizations(cur)
    return render_template("main/index.html", organizations=organizations)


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
