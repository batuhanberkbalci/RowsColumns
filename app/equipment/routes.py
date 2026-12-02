"""Routes of the equipment module — owner: Abdullah Khanji (FR-07, FR-08, FR-09, NFR-04).

STATUS: stub. Full task list: docs/tasks/abdullah.md

Planned routes:
    GET      /equipment/                        staff: items of own organization (+ Q-04 maintenance due)  FR-07
    GET/POST /equipment/new, /<id>/edit         add / edit item                                           FR-07
    POST     /equipment/<id>/retire, /<id>/delete                                                         FR-07
    GET      /equipment/<id>/maintenance        maintenance history of an item                            FR-09
    GET/POST /equipment/<id>/maintenance/new    schedule period, then list conflicting reservations (Q-02) FR-08
    GET/POST /equipment/maintenance/<mid>/complete, POST /<mid>/cancel                                   FR-09
"""
from flask import render_template
from flask_login import login_required

from app.auth_utils import STAFF_ROLES, role_required
from app.equipment import bp

OWNER = dict(owner="Abdullah Khanji", frs="FR-07, FR-08, FR-09", task_file="docs/tasks/abdullah.md")


@bp.route("/")
@login_required
@role_required(*STAFF_ROLES)
def index():
    # TODO(Abdullah): equipment management list (FR-07).
    return render_template("_todo.html", title="Equipment & maintenance", **OWNER)
