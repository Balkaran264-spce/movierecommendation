"""Dashboard, watchlist, likes, ratings, preferences and profile."""
from __future__ import annotations

from collections import Counter

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from database.database import db
from models.database_models import (
    LikedMovie, MovieRating, RecentlyViewed, UserPreferences, WatchlistItem, utcnow,
)
from routes import ApiError, annotate_user_state, get_engine, json_body, require_movie

pages = Blueprint("user", __name__)
api = Blueprint("user_api", __name__, url_prefix="/api")

MAX_FAVOURITE_GENRES = 10


@pages.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", genres=get_engine().catalog.genres)


@pages.get("/watchlist")
@login_required
def watchlist_page():
    get_engine()
    return render_template("watchlist.html")


def _movies(catalog, ids) -> list[dict]:
    return [m for m in (catalog.get(i) for i in ids) if m]


# ------------------------------------------------------------------------------- profile
@api.get("/profile")
@login_required
def profile():
    catalog = get_engine().catalog
    uid = current_user.id
    liked_rows = LikedMovie.query.filter_by(user_id=uid).order_by(LikedMovie.created_at.desc(), LikedMovie.id.desc()).all()
    saved_rows = WatchlistItem.query.filter_by(user_id=uid).all()
    rating_rows = MovieRating.query.filter_by(user_id=uid).all()
    recent_rows = RecentlyViewed.query.filter_by(user_id=uid).order_by(RecentlyViewed.viewed_at.desc(), RecentlyViewed.id.desc()).limit(12).all()
    prefs = UserPreferences.query.filter_by(user_id=uid).first()

    # Genre breakdown uses movies the user clearly enjoys: liked, or rated 4+ stars.
    enjoyed = {r.movie_id for r in liked_rows} | {r.movie_id for r in rating_rows if r.rating >= 4}
    counts = Counter(g for i in enjoyed if catalog.exists(i) for g in catalog.get(i)["genres"])

    return jsonify(
        {
            "user": {"id": uid, "username": current_user.username, "email": current_user.email,
                     "joined": current_user.created_at.date().isoformat()},
            "preferences": {"favorite_genres": list(prefs.favorite_genres) if prefs else []},
            "summary": {
                "liked": len(liked_rows),
                "watchlist": sum(1 for r in saved_rows if not r.watched),
                "watched": sum(1 for r in saved_rows if r.watched),
                "rated": len(rating_rows),
                "recently_viewed": len(recent_rows),
            },
            "genre_breakdown": [{"genre": g, "count": c} for g, c in counts.most_common(8)],
            "liked": annotate_user_state(_movies(catalog, [r.movie_id for r in liked_rows[:12]])),
            "recent": annotate_user_state(_movies(catalog, [r.movie_id for r in recent_rows])),
            "watchlist_preview": annotate_user_state(
                _movies(catalog, [r.movie_id for r in sorted(saved_rows, key=lambda r: r.added_at, reverse=True) if not r.watched][:12])
            ),
        }
    )


@api.post("/preferences")
@login_required
def save_preferences():
    catalog = get_engine().catalog
    raw = json_body().get("genres")
    if not isinstance(raw, list) or not all(isinstance(g, str) for g in raw):
        raise ApiError("'genres' must be a list of genre names.", 400)
    canonical = {g.lower(): g for g in catalog.genres}
    unknown = [g for g in raw if g.lower() not in canonical]
    if unknown:
        raise ApiError(f"Unknown genre: {unknown[0]}", 400)
    genres = list(dict.fromkeys(canonical[g.lower()] for g in raw))
    if len(genres) > MAX_FAVOURITE_GENRES:
        raise ApiError(f"Pick at most {MAX_FAVOURITE_GENRES} genres.", 400)
    prefs = UserPreferences.query.filter_by(user_id=current_user.id).first()
    if prefs is None:
        prefs = UserPreferences(user_id=current_user.id)
        db.session.add(prefs)
    prefs.favorite_genres = genres
    prefs.updated_at = utcnow()
    db.session.commit()
    return jsonify({"favorite_genres": genres})


# ------------------------------------------------------------------------------- likes
@api.post("/like/<int:movie_id>")
@login_required
def like(movie_id: int):
    require_movie(get_engine(), movie_id)
    if not LikedMovie.query.filter_by(user_id=current_user.id, movie_id=movie_id).first():
        db.session.add(LikedMovie(user_id=current_user.id, movie_id=movie_id))
        try:
            db.session.commit()
        except IntegrityError:  # double click / two tabs: already liked, which is what was asked
            db.session.rollback()
    return jsonify({"liked": True, "movie_id": movie_id})


@api.delete("/like/<int:movie_id>")
@login_required
def unlike(movie_id: int):
    LikedMovie.query.filter_by(user_id=current_user.id, movie_id=movie_id).delete()
    db.session.commit()
    return jsonify({"liked": False, "movie_id": movie_id})


# ------------------------------------------------------------------------------- ratings
@api.post("/ratings/<int:movie_id>")
@login_required
def rate(movie_id: int):
    require_movie(get_engine(), movie_id)
    value = json_body().get("rating")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.5 <= value <= 5 or (value * 2) % 1:
        raise ApiError("'rating' must be between 0.5 and 5 in steps of 0.5.", 400)
    row = MovieRating.query.filter_by(user_id=current_user.id, movie_id=movie_id).first()
    if row:
        row.rating = float(value)
    else:
        db.session.add(MovieRating(user_id=current_user.id, movie_id=movie_id, rating=float(value)))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError("Could not save the rating, please try again.", 409)
    return jsonify({"movie_id": movie_id, "rating": float(value)})


@api.delete("/ratings/<int:movie_id>")
@login_required
def clear_rating(movie_id: int):
    MovieRating.query.filter_by(user_id=current_user.id, movie_id=movie_id).delete()
    db.session.commit()
    return jsonify({"movie_id": movie_id, "rating": None})


# ------------------------------------------------------------------------------- watchlist
@api.get("/watchlist")
@login_required
def get_watchlist():
    catalog = get_engine().catalog
    status = request.args.get("status", "all")
    if status not in ("all", "to_watch", "watched"):
        raise ApiError("'status' must be all, to_watch or watched.", 400)
    rows = WatchlistItem.query.filter_by(user_id=current_user.id).order_by(WatchlistItem.added_at.desc(), WatchlistItem.id.desc()).all()
    items = []
    for row in rows:
        if (status == "to_watch" and row.watched) or (status == "watched" and not row.watched):
            continue
        movie = catalog.get(row.movie_id)
        if movie:
            movie["watched_at"] = row.watched_at.isoformat() if row.watched_at else None
            movie["added_at"] = row.added_at.isoformat()
            items.append(movie)
    annotate_user_state(items)
    return jsonify({"items": items, "total": len(items)})


@api.post("/watchlist")
@login_required
def add_to_watchlist():
    movie_id = json_body().get("movie_id")
    if not isinstance(movie_id, int) or isinstance(movie_id, bool):
        raise ApiError("'movie_id' must be a whole number.", 400)
    require_movie(get_engine(), movie_id)
    if not WatchlistItem.query.filter_by(user_id=current_user.id, movie_id=movie_id).first():
        db.session.add(WatchlistItem(user_id=current_user.id, movie_id=movie_id))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
    return jsonify({"in_watchlist": True, "movie_id": movie_id}), 201


@api.delete("/watchlist/<int:movie_id>")
@login_required
def remove_from_watchlist(movie_id: int):
    WatchlistItem.query.filter_by(user_id=current_user.id, movie_id=movie_id).delete()
    db.session.commit()
    return jsonify({"in_watchlist": False, "movie_id": movie_id})


@api.patch("/watchlist/<int:movie_id>")
@login_required
def mark_watched(movie_id: int):
    watched = json_body().get("watched")
    if not isinstance(watched, bool):
        raise ApiError("'watched' must be true or false.", 400)
    row = WatchlistItem.query.filter_by(user_id=current_user.id, movie_id=movie_id).first()
    if row is None:
        raise ApiError("That movie is not in your watchlist.", 404)
    row.watched = watched
    row.watched_at = utcnow() if watched else None
    db.session.commit()
    return jsonify({"movie_id": movie_id, "watched": watched})
