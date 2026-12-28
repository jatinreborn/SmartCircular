from __future__ import annotations

import os

from flask import Flask, render_template, request
from sqlalchemy import inspect

from config import Config
from .extensions import csrf, db, login_manager, migrate


def create_app(config_object: type[Config] = Config) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object)
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "warning"

    from . import models  # noqa: F401 - registers SQLAlchemy models
    from .routes.admin import admin_bp
    from .routes.auth import auth_bp
    from .routes.student import student_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(student_bp, url_prefix="/student")

    # Inspect lazily so an outdated database never blocks Flask-Migrate commands.
    schema_ready = False

    @app.before_request
    def check_schema():
        nonlocal schema_ready
        if schema_ready or request.endpoint == "static":
            return None
        missing_tables = set(db.metadata.tables) - set(inspect(db.session.connection()).get_table_names())
        if not missing_tables:
            schema_ready = True
            return None
        message = (
            "SmartCircular requires a database upgrade. Missing tables: "
            + ", ".join(sorted(missing_tables))
            + ".\nStop the server and verify the configured database and a backup first. "
            "Follow migrations/README.md to rehearse on a restored copy. "
            "Then run these commands from the project root with the virtual environment active:\n"
            "python -m flask --app run db upgrade -d migrations/phase3c\n"
            "python -m flask --app run db current -d migrations/phase3c\n"
            "Confirm phase3c_01 (head) and restart the server."
        )
        return app.response_class(message, status=503, mimetype="text/plain",
                                  headers={"Cache-Control": "no-store"})

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def missing(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(_error):
        return render_template("errors/413.html"), 413

    return app
