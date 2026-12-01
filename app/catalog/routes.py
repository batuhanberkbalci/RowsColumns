"""Routes of the catalog module — owner: İsmail Al Hamdosh (FR-04, FR-05, FR-06, NFR-02, NFR-03).

STATUS: stub. Full task list: docs/tasks/ismail.md

Planned routes:
    GET      /catalog/                         browse items by category/location (guests: read-only)  FR-06
    GET      /catalog/search                   members: free time-window search (Q-01)                FR-06
    GET      /catalog/items/<id>               item detail + availability calendar                    FR-06
    GET      /catalog/locations  + new/<id>/edit/<id>/delete     admin: locations CRUD                FR-04
    GET      /catalog/categories + new/<id>/edit/<id>/delete     admin/lab manager: categories CRUD   FR-05
"""
from flask import render_template

from app.catalog import bp

OWNER = dict(owner="İsmail Al Hamdosh", frs="FR-04, FR-05, FR-06", task_file="docs/tasks/ismail.md")


@bp.route("/")
def index():
    # TODO(İsmail): catalog browse page (FR-06).
    return render_template("_todo.html", title="Equipment catalog", **OWNER)
