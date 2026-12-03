"""CineMatch - Flask application factory.

Run with:   python app.py        (then open http://127.0.0.1:5000)
"""
from __future__ import annotations

import logging
import os
import secrets

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from flask_login import LoginManager
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from config import Config
from database.database import db, init_db
from ml.service import CatalogUnavailable
from models.database_models import User
from routes import ApiError, init_engine, register_blueprints

log = logging.getLogger("cinematch")
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__, instance_path=str(Config.INSTANCE_DIR))
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    app.config["INSTANCE_DIR"].mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    db.init_app(app)
    init_db(app)  # creates instance/cinematch.db and the tables on first start

    login_manager = LoginManager(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return jsonify({"error": "Please sign in to do that."}), 401
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))

    register_blueprints(app)

    # ---- CSRF protection (session token; sent as a form field or X-CSRF-Token header)
    def csrf_token() -> str:
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return session["csrf_token"]

    @app.before_request
    def check_csrf():
        if app.config["CSRF_ENABLED"] and request.method in UNSAFE_METHODS:
            sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
            expected = session.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                raise ApiError("Your session expired. Reload the page and try again.", 400)

    @app.get("/api/csrf")
    def csrf_endpoint():
        return jsonify({"csrf_token": csrf_token()})

    @app.context_processor
    def template_globals():
        engine = app.extensions.get("cinematch_engine")
        return {"csrf_token": csrf_token, "tmdb_attribution": bool(engine and engine.catalog.has_tmdb_data)}

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: https://image.tmdb.org; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'",
        )
        return response

    # ---- error handling: JSON for /api/*, friendly pages elsewhere
    def wants_json() -> bool:
        return request.path.startswith("/api/") or request.is_json

    @app.errorhandler(ApiError)
    def handle_api_error(err: ApiError):
        if wants_json():
            return jsonify({"error": err.message, **err.extra}), err.status
        return render_template("error.html", code=err.status, message=err.message), err.status

    @app.errorhandler(CatalogUnavailable)
    def handle_unavailable(err: CatalogUnavailable):
        if wants_json():
            return jsonify({"error": str(err), "setup_required": True}), 503
        return render_template("setup_required.html", message=str(err)), 503

    @app.errorhandler(SQLAlchemyError)
    def handle_db_error(err: SQLAlchemyError):
        db.session.rollback()
        log.exception("Database error")
        if wants_json():
            return jsonify({"error": "A database error occurred. Please try again."}), 500
        return render_template("error.html", code=500, message="A database error occurred. Please try again."), 500

    @app.errorhandler(HTTPException)
    def handle_http_error(err: HTTPException):
        if wants_json():
            return jsonify({"error": err.description or err.name}), err.code
        messages = {404: "We could not find that page.", 405: "That action is not allowed here."}
        return render_template("error.html", code=err.code, message=messages.get(err.code, err.description)), err.code

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        db.session.rollback()
        log.exception("Unhandled error")
        if wants_json():
            return jsonify({"error": "Something went wrong on our side."}), 500
        return render_template("error.html", code=500, message="Something went wrong on our side."), 500

    # ---- load the recommendation model now so the first page view is fast
    try:
        engine = init_engine(app)
        log.info("Catalogue ready: %s movies", f"{engine.meta['n_movies']:,}")
    except CatalogUnavailable as exc:
        log.warning("%s", exc)
    except (ValueError, OSError) as exc:
        log.error("Could not load the dataset: %s", exc)

    return app


if __name__ == "__main__":
    application = create_app()
    print("\n  CineMatch is running ->  http://127.0.0.1:5000   (press Ctrl+C to stop)\n")
    application.run(host="127.0.0.1", port=5000, debug=os.environ.get("CINEMATCH_DEBUG") == "1", threaded=True)
