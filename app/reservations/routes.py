"""Routes of the reservations module — owner: Malek Al Soufi (FR-10, FR-11, FR-12, NFR-05).

STATUS: stub. Full task list: docs/tasks/malek.md

Planned routes:
    GET      /reservations/                     member: own reservations; lab manager: location's  FR-11
    GET/POST /reservations/new?equipment_id=    book a slot (all checks in ONE transaction)        FR-10
    GET/POST /reservations/<id>/reschedule                                                       FR-11
    POST     /reservations/<id>/cancel                                                           FR-11
    POST     /reservations/<id>/check-in        lab manager -> INSERT usage_sessions               FR-12
    GET/POST /reservations/<id>/check-out       lab manager -> checked_out_at, return_condition    FR-12
    GET      /reservations/usage                usage history per user / per item (+ Q-05)         FR-12
"""
from flask import render_template
from flask_login import login_required

from app.reservations import bp

OWNER = dict(owner="Malek Al Soufi", frs="FR-10, FR-11, FR-12", task_file="docs/tasks/malek.md")


@bp.route("/")
@login_required
def index():
    # TODO(Malek): reservations list (FR-11).
    return render_template("_todo.html", title="Reservations", **OWNER)
