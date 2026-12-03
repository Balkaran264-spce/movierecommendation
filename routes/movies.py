"""Movie pages and the movie JSON API."""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, render_template, request
from flask_login import current_user

from database.database import db
from models.database_models import RecentlyViewed, utcnow
from routes import annotate_user_state, float_arg, get_engine, int_arg, require_movie

pages = Blueprint("movies_pages", __name__)
api = Blueprint("movies_api", __name__, url_prefix="/api")

KEEP_RECENT = 30


@pages.get("/")
def index():
    get_engine()
    return render_template("index.html")


@pages.get("/explore")
def explore():
    catalog = get_engine().catalog
    return render_template("explore.html", genres=catalog.genres, year_min=catalog.year_bounds[0], year_max=catalog.year_bounds[1])


@pages.get("/movie/<int:movie_id>")
def movie_details(movie_id: int):
    movie = get_engine().catalog.get(movie_id)
    if movie is None:
        abort(404)
    if current_user.is_authenticated:
        _record_view(current_user.id, movie_id)
    return render_template("movie_details.html", movie=movie)


def _record_view(user_id: int, movie_id: int) -> None:
    """Remember the visit (one row per movie, newest first, capped)."""
    row = RecentlyViewed.query.filter_by(user_id=user_id, movie_id=movie_id).first()
    if row:
        row.viewed_at = utcnow()
    else:
        db.session.add(RecentlyViewed(user_id=user_id, movie_id=movie_id))
    db.session.flush()
    stale = (
        RecentlyViewed.query.filter_by(user_id=user_id)
        .order_by(RecentlyViewed.viewed_at.desc(), RecentlyViewed.id.desc())
        .offset(KEEP_RECENT)
        .all()
    )
    for old in stale:
        db.session.delete(old)
    db.session.commit()


# ------------------------------------------------------------------------------- API
@api.get("/home")
def home():
    catalog = get_engine().catalog
    featured = catalog.featured()
    payload = {
        "featured": annotate_user_state([featured])[0] if featured else None,
        "trending": annotate_user_state(catalog.trending(12)),
        "popular": annotate_user_state(catalog.popular(12)),
        "top_rated": annotate_user_state(catalog.top_rated(12)),
        "genres": catalog.genres,
    }
    return jsonify(payload)


@api.get("/genres")
def genres():
    return jsonify({"genres": get_engine().catalog.genres})


@api.get("/movies")
def list_movies():
    engine = get_engine()
    result = engine.catalog.query(
        q=request.args.get("q", "").strip()[:100] or None,
        genres=[g for g in request.args.getlist("genre") if g],
        year_from=int_arg("year_from", None, 1800, 2200),
        year_to=int_arg("year_to", None, 1800, 2200),
        min_rating=float_arg("min_rating", 0.5, 5.0),
        sort=request.args.get("sort", "popularity"),
        order=request.args.get("order") if request.args.get("order") in ("asc", "desc") else None,
        page=int_arg("page", 1, 1, 100000),
        per_page=int_arg("per_page", 24, 1, 60),
    )
    annotate_user_state(result["items"])
    return jsonify(result)


@api.get("/movies/search")
def search_movies():
    query = request.args.get("q", "").strip()[:100]
    limit = int_arg("limit", 10, 1, 25)
    items = get_engine().catalog.search(query, limit) if query else []
    return jsonify({"items": annotate_user_state(items), "query": query})


@api.get("/movies/<int:movie_id>")
def movie_detail(movie_id: int):
    movie = require_movie(get_engine(), movie_id)
    annotate_user_state([movie])
    return jsonify(movie)
