from flask import Flask, redirect, render_template, url_for

from config import Config

from . import db
from .extensions import csrf, login_manager


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    return app
