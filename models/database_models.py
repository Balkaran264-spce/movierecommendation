"""Database tables (SQLAlchemy models).

ER summary:  users 1--1 user_preferences
             users 1--* liked_movies / watchlist / movie_ratings / recently_viewed
             movies 1--* each of the four user-activity tables
"""
from __future__ import annotations

from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, func
from werkzeug.security import check_password_hash, generate_password_hash

from database.database import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    preferences = db.relationship(
        "UserPreferences", uselist=False, back_populates="user", cascade="all, delete-orphan"
    )
    liked = db.relationship("LikedMovie", back_populates="user", cascade="all, delete-orphan")
    watchlist = db.relationship("WatchlistItem", back_populates="user", cascade="all, delete-orphan")
    ratings = db.relationship("MovieRating", back_populates="user", cascade="all, delete-orphan")
    recent = db.relationship("RecentlyViewed", back_populates="user", cascade="all, delete-orphan")

    # Usernames are unique ignoring case ("Sam" and "sam" are the same person).
    __table_args__ = (Index("uq_users_username_lower", func.lower(username), unique=True),)

    def set_password(self, password: str) -> None:
        # pbkdf2 is available in every Python build (scrypt is not always compiled in on Windows).
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Movie(db.Model):
    """Local copy of the catalogue keys, so user tables can use real foreign keys."""

    __tablename__ = "movies"

    movie_id = db.Column(db.Integer, primary_key=True, autoincrement=False)  # MovieLens movieId
    title = db.Column(db.String(300), nullable=False)
    year = db.Column(db.Integer)
    genres = db.Column(db.String(200), default="")
    avg_rating = db.Column(db.Float)
    rating_count = db.Column(db.Integer, default=0)


class UserPreferences(db.Model):
    __tablename__ = "user_preferences"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    favorite_genres = db.Column(db.JSON, default=list, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="preferences")


class _UserMovieMixin:
    """Columns shared by every user-to-movie activity table."""

    id = db.Column(db.Integer, primary_key=True)

    @staticmethod
    def user_fk():
        return db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    @staticmethod
    def movie_fk():
        return db.Column(db.Integer, db.ForeignKey("movies.movie_id", ondelete="CASCADE"), nullable=False)


class LikedMovie(_UserMovieMixin, db.Model):
    __tablename__ = "liked_movies"
    user_id = _UserMovieMixin.user_fk()
    movie_id = _UserMovieMixin.movie_fk()
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship("User", back_populates="liked")
    __table_args__ = (UniqueConstraint("user_id", "movie_id", name="uq_liked_user_movie"),)


class WatchlistItem(_UserMovieMixin, db.Model):
    __tablename__ = "watchlist"
    user_id = _UserMovieMixin.user_fk()
    movie_id = _UserMovieMixin.movie_fk()
    added_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    watched = db.Column(db.Boolean, default=False, nullable=False)
    watched_at = db.Column(db.DateTime)
    user = db.relationship("User", back_populates="watchlist")
    __table_args__ = (UniqueConstraint("user_id", "movie_id", name="uq_watchlist_user_movie"),)


class MovieRating(_UserMovieMixin, db.Model):
    __tablename__ = "movie_ratings"
    user_id = _UserMovieMixin.user_fk()
    movie_id = _UserMovieMixin.movie_fk()
    rating = db.Column(db.Float, nullable=False)
    rated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    user = db.relationship("User", back_populates="ratings")
    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="uq_rating_user_movie"),
        CheckConstraint("rating >= 0.5 AND rating <= 5", name="ck_rating_range"),
    )


class RecentlyViewed(_UserMovieMixin, db.Model):
    __tablename__ = "recently_viewed"
    user_id = _UserMovieMixin.user_fk()
    movie_id = _UserMovieMixin.movie_fk()
    viewed_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship("User", back_populates="recent")
    __table_args__ = (UniqueConstraint("user_id", "movie_id", name="uq_recent_user_movie"),)
