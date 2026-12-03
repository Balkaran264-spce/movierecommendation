"""Database model behaviour: constraints, relationships, hashing, auto-creation."""
import pytest
from sqlalchemy.exc import IntegrityError

from database.database import db
from models.database_models import (
    LikedMovie, Movie, MovieRating, User, UserPreferences, WatchlistItem,
)


def _user(name="sam", email="sam@example.com"):
    u = User(username=name, email=email)
    u.set_password("Passw0rdX")
    return u


def test_database_created_automatically(app):
    with app.app_context():
        tables = set(db.metadata.tables)
        assert {"users", "movies", "user_preferences", "liked_movies", "watchlist", "movie_ratings", "recently_viewed"} <= tables
        assert db.session.query(Movie).count() > 0        # catalogue mirrored for foreign keys


def test_password_is_hashed(app):
    with app.app_context():
        u = _user()
        assert "Passw0rdX" not in u.password_hash
        assert u.check_password("Passw0rdX") and not u.check_password("wrong")


def test_usernames_unique_ignoring_case(app):
    with app.app_context():
        db.session.add(_user("Sam", "a@example.com")); db.session.commit()
        db.session.add(_user("sam", "b@example.com"))
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_unique_like_and_watchlist_constraints(app):
    with app.app_context():
        u = _user(); db.session.add(u); db.session.commit()
        db.session.add(LikedMovie(user_id=u.id, movie_id=1)); db.session.commit()
        db.session.add(LikedMovie(user_id=u.id, movie_id=1))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        db.session.add(WatchlistItem(user_id=u.id, movie_id=1)); db.session.commit()
        db.session.add(WatchlistItem(user_id=u.id, movie_id=1))
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_foreign_keys_enforced(app):
    with app.app_context():
        u = _user(); db.session.add(u); db.session.commit()
        db.session.add(LikedMovie(user_id=u.id, movie_id=999999))   # not in movies table
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_rating_range_check(app):
    with app.app_context():
        u = _user(); db.session.add(u); db.session.commit()
        db.session.add(MovieRating(user_id=u.id, movie_id=1, rating=7.0))
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_deleting_user_cascades(app):
    with app.app_context():
        u = _user(); u.preferences = UserPreferences(favorite_genres=["Drama"])
        db.session.add(u); db.session.commit()
        db.session.add_all([LikedMovie(user_id=u.id, movie_id=1), WatchlistItem(user_id=u.id, movie_id=2)])
        db.session.commit()
        db.session.delete(u); db.session.commit()
        assert LikedMovie.query.count() == 0 and WatchlistItem.query.count() == 0 and UserPreferences.query.count() == 0
