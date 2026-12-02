from flask import Flask, redirect, render_template, url_for

from config import Config

from . import db
from .extensions import csrf, login_manager


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)

    from .auth_stub import dev_auth
    from .locations.routes import bp as locations_bp
    app.register_blueprint(dev_auth)
    app.register_blueprint(locations_bp)
    return app
