"""Recommendation page and endpoints (this is where the ML engine meets the web app)."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, render_template
from flask_login import current_user

from database.database import db
from ml.recommendation import build_interactions
from models.database_models import LikedMovie, MovieRating, UserPreferences, WatchlistItem
from routes import ApiError, get_engine, hydrate_recommendations, int_arg, json_body, require_movie

pages = Blueprint("rec_pages", __name__)
api = Blueprint("rec_api", __name__, url_prefix="/api")

MAX_SEEDS = 50


@pages.get("/recommendations")
def recommendations_page():
    return render_template("recommendations.html", genres=get_engine().catalog.genres)


@api.get("/recommendations/<int:movie_id>")
def similar_movies(movie_id: int):
    """Content-based 'movies like this one': TF-IDF vectors + cosine similarity."""
    engine = get_engine()
    movie = require_movie(engine, movie_id)
    n = int_arg("n", 10, 1, 50)
    recs = engine.recommender.similar_to(movie_id, n=n)
    return jsonify({"movie": movie, "items": hydrate_recommendations(engine.catalog, recs), "n": n, "method": "tfidf_cosine_similarity"})


def user_signals(user_id: int) -> dict:
    """Everything the signed-in user has told us about their taste."""
    liked = [r[0] for r in db.session.query(LikedMovie.movie_id).filter_by(user_id=user_id)]
    ratings = {r[0]: r[1] for r in db.session.query(MovieRating.movie_id, MovieRating.rating).filter_by(user_id=user_id)}
    saved = [(r[0], r[1]) for r in db.session.query(WatchlistItem.movie_id, WatchlistItem.watched).filter_by(user_id=user_id)]
    prefs = UserPreferences.query.filter_by(user_id=user_id).first()
    return {
        "liked": liked,
        "ratings": ratings,
        "watchlist": [m for m, watched in saved if not watched],
        "seen": {m for m, watched in saved if watched} | set(ratings),
        "genres": list(prefs.favorite_genres) if prefs and prefs.favorite_genres else [],
    }


def _validated_genres(catalog, raw) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(g, str) for g in raw):
        raise ApiError("'genres' must be a list of genre names.", 400)
    canonical = {g.lower(): g for g in catalog.genres}
    unknown = [g for g in raw if g.lower() not in canonical]
    if unknown:
        raise ApiError(f"Unknown genre: {unknown[0]}", 400)
    return list(dict.fromkeys(canonical[g.lower()] for g in raw))


def _validated_movie_ids(catalog, raw) -> list[int]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_SEEDS or not all(isinstance(i, int) and not isinstance(i, bool) for i in raw):
        raise ApiError(f"'movie_ids' must be a list of at most {MAX_SEEDS} movie ids.", 400)
    missing = [i for i in raw if not catalog.exists(i)]
    if missing:
        raise ApiError(f"Unknown movie id: {missing[0]}", 404)
    return list(dict.fromkeys(raw))


@api.post("/recommendations/personalized")
def personalized():
    """Taste-profile recommendations.

    Body: {"genres": [...], "movie_ids": [...], "n": 10, "use_profile": true}
    Anonymous visitors can use genres + movie_ids. Signed-in users can also include their saved
    likes, ratings, watchlist and favourite genres (use_profile, default true).
    """
    engine = get_engine()
    catalog, recommender = engine.catalog, engine.recommender
    body = json_body()
    n = body.get("n", 10)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 50:
        raise ApiError("'n' must be a whole number between 1 and 50.", 400)
    genres = _validated_genres(catalog, body.get("genres"))
    picked = _validated_movie_ids(catalog, body.get("movie_ids"))

    liked, ratings, watchlist, exclude = list(picked), {}, [], set(picked)
    used_profile = False
    if current_user.is_authenticated and body.get("use_profile", True):
        s = user_signals(current_user.id)
        liked += s["liked"]
        ratings, watchlist = s["ratings"], s["watchlist"]
        genres = list(dict.fromkeys(genres + s["genres"]))
        exclude |= set(s["liked"]) | s["seen"] | set(watchlist)
        used_profile = bool(s["liked"] or s["ratings"] or s["watchlist"] or s["genres"])

    weights, kinds = build_interactions(liked, ratings, watchlist)
    result = recommender.recommend(
        weights, kinds, genres, n=n,
        min_votes=current_app.config["MIN_VOTES_PERSONALIZED"],
        quality_weight=current_app.config["QUALITY_WEIGHT"],
        exclude_ids=exclude,
    )
    seed_titles = [{"id": i, "title": catalog.get(i)["title"]} for i in list(weights)[:5] if catalog.exists(i)]
    return jsonify(
        {
            "strategy": result["strategy"],
            "items": hydrate_recommendations(catalog, result["items"]),
            "basis": {"genres": genres, "seed_movies": seed_titles, "n_seed_movies": len(weights), "used_saved_profile": used_profile},
        }
    )
