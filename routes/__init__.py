"""Shared helpers for all route modules."""
from __future__ import annotations

import threading

from flask import Flask, current_app, jsonify, request
from flask_login import current_user

from database.database import db, sync_movies_table
from ml.service import CatalogUnavailable, load_engine
from models.database_models import LikedMovie, MovieRating, WatchlistItem

_engine_lock = threading.Lock()


class ApiError(Exception):
    """Raise inside a route to return a clean JSON error: {"error": message}."""

    def __init__(self, message: str, status: int = 400, **extra):
        super().__init__(message)
        self.message, self.status, self.extra = message, status, extra


# ------------------------------------------------------------------ recommendation engine access
def init_engine(app: Flask):
    """Load (or train) the model and mirror the catalogue into the movies table."""
    engine = load_engine(app.config["DATA_DIR"], app.config["ARTIFACT_DIR"])
    with app.app_context():
        sync_movies_table(engine.catalog)
    app.extensions["cinematch_engine"] = engine
    return engine


def get_engine():
    """Return the ready engine; try loading it if the dataset appeared after startup."""
    app = current_app._get_current_object()
    engine = app.extensions.get("cinematch_engine")
    if engine is not None:
        return engine
    with _engine_lock:
        engine = app.extensions.get("cinematch_engine")
        if engine is not None:
            return engine
        try:
            return init_engine(app)
        except CatalogUnavailable:
            raise
        except (ValueError, OSError) as exc:
            raise CatalogUnavailable(f"The dataset could not be loaded: {exc}") from exc


# ------------------------------------------------------------------ request parsing
def json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object in the request body.", 400)
    return data


def int_arg(name: str, default: int | None = None, lo: int | None = None, hi: int | None = None) -> int | None:
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(f"'{name}' must be a whole number.", 400)
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ApiError(f"'{name}' must be between {lo} and {hi}.", 400)
    return value


def float_arg(name: str, lo: float, hi: float) -> float | None:
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except ValueError:
        raise ApiError(f"'{name}' must be a number.", 400)
    if not lo <= value <= hi:
        raise ApiError(f"'{name}' must be between {lo} and {hi}.", 400)
    return value


def require_movie(engine, movie_id: int) -> dict:
    movie = engine.catalog.get(movie_id)
    if movie is None:
        raise ApiError("Movie not found.", 404)
    return movie


# ------------------------------------------------------------------ per-user flags on movie lists
def annotate_user_state(items: list[dict]) -> list[dict]:
    """Add liked / in_watchlist / watched / user_rating to every movie dict for the signed-in user."""
    if not current_user.is_authenticated or not items:
        return items
    ids = {m["id"] for m in items}
    liked = {r[0] for r in db.session.query(LikedMovie.movie_id).filter(
        LikedMovie.user_id == current_user.id, LikedMovie.movie_id.in_(ids))}
    saved = {r[0]: r[1] for r in db.session.query(WatchlistItem.movie_id, WatchlistItem.watched).filter(
        WatchlistItem.user_id == current_user.id, WatchlistItem.movie_id.in_(ids))}
    rated = {r[0]: r[1] for r in db.session.query(MovieRating.movie_id, MovieRating.rating).filter(
        MovieRating.user_id == current_user.id, MovieRating.movie_id.in_(ids))}
    for m in items:
        m["liked"] = m["id"] in liked
        m["in_watchlist"] = m["id"] in saved
        m["watched"] = bool(saved.get(m["id"], False))
        m["user_rating"] = rated.get(m["id"])
    return items


def hydrate_recommendations(catalog, recs: list[dict]) -> list[dict]:
    """Turn [{movie_id, score, reason, shared}] into full movie dicts with match % and reason."""
    items = []
    for rec in recs:
        movie = catalog.get(rec["movie_id"])
        if movie is None:
            continue
        movie["score"] = round(rec["score"], 4) if rec["score"] is not None else None
        movie["match"] = round(rec["score"] * 100) if rec["score"] is not None else None
        movie["reason"] = rec["reason"]
        movie["shared"] = rec["shared"]
        items.append(movie)
    return annotate_user_state(items)


def register_blueprints(app: Flask) -> None:
    from routes.auth import bp as auth_bp
    from routes.movies import api as movies_api, pages as movies_pages
    from routes.recommendations import api as rec_api, pages as rec_pages
    from routes.user import api as user_api, pages as user_pages

    for blueprint in (auth_bp, movies_pages, movies_api, rec_pages, rec_api, user_pages, user_api):
        app.register_blueprint(blueprint)


def json_ok(**payload):
    return jsonify(payload)
