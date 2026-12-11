"""Application factory.

Each team member owns one blueprint package (see docs/contributing.md for the owner table):

    app/auth/          Beytullah  /auth           organizations, users, membership_tiers
    app/locations/     İsmail     /locations      locations                     (FR-04)
    app/categories/    İsmail     /categories     equipment_categories          (FR-05)
    app/catalog/       İsmail     /catalog        catalog browse/search         (FR-06)
    app/equipment/     Abdullah   /equipment      equipment, maintenance_records
    app/reservations/  Malek      /reservations   reservations, usage_sessions
    app/members/       Batuhan    /members        user_certifications, penalties

Shared (core) packages: app/main (home page, DB health check), app/dev (temporary login).
"""
from datetime import date, datetime

from flask import Flask, render_template
from flask_wtf import CSRFProtect

from config import Config

csrf = CSRFProtect()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    from app import db
    from app.auth_utils import login_manager

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # --- blueprints ---------------------------------------------------------------
    from app.main import bp as main_bp
    from app.auth import bp as auth_bp
    from app.catalog import bp as catalog_bp
    from app.locations.routes import bp as locations_bp      # prefix /locations set in the module
    from app.categories.routes import bp as categories_bp    # prefix /categories set in the module
    from app.equipment import bp as equipment_bp
    from app.reservations import bp as reservations_bp
    from app.members import bp as members_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(catalog_bp, url_prefix="/catalog")
    app.register_blueprint(locations_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(equipment_bp, url_prefix="/equipment")
    app.register_blueprint(reservations_bp, url_prefix="/reservations")
    app.register_blueprint(members_bp, url_prefix="/members")

    if app.config.get("DEV_LOGIN"):
        from app.dev import bp as dev_bp

        app.register_blueprint(dev_bp, url_prefix="/dev")

    # --- template helpers -----------------------------------------------------------
    @app.template_filter("dt")
    def format_datetime(value):
        """Display TIMESTAMP values in Istanbul local time format (NFR-03)."""
        if value is None:
            return "—"
        if isinstance(value, datetime):
            return value.strftime("%d.%m.%Y %H:%M")
        if isinstance(value, date):
            return value.strftime("%d.%m.%Y")
        return value

    @app.context_processor
    def inject_globals():
        return {"dev_login_enabled": app.config.get("DEV_LOGIN", False)}

    # --- error pages ------------------------------------------------------------------
    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/404.html"), 404

    # Safety net: a constraint the database enforces (CHECK, UNIQUE, FK, NOT NULL, exclusion,
    # value too long / out of range) that a module did not catch itself. The transaction is
    # rolled back and the user gets a 400 page naming the rule instead of a 500 error.
    import psycopg2
    from flask import g

    @app.errorhandler(psycopg2.IntegrityError)
    @app.errorhandler(psycopg2.DataError)
    def database_rule_violated(e):
        conn = g.get("db")
        if conn is not None:
            conn.rollback()
        diag = getattr(e, "diag", None)
        constraint = getattr(diag, "constraint_name", None)
        detail = getattr(diag, "message_primary", None) or str(e).splitlines()[0]
        return render_template("errors/400.html", constraint=constraint, detail=detail), 400

    return app
