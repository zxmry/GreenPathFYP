"""GreenPath Flask application factory."""

import logging
import os

from flask import Flask

import config

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def create_app():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    app = Flask(
        __name__,
        static_folder=os.path.join(ROOT, "static"),
        template_folder=os.path.join(ROOT, "templates"),
    )
    app.secret_key = config.SECRET_KEY
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
    )

    from app.database import init_db
    init_db()

    from app.auth import auth_bp
    from app.api import api_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)

    return app
