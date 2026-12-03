"""SQLAlchemy setup: shared `db` object, SQLite foreign-key enforcement, first-run creation."""
from __future__ import annotations

import sqlite3

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _record):
    """SQLite ignores FOREIGN KEY constraints unless this pragma is switched on per connection."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def init_db(app: Flask) -> None:
    """Create the SQLite file and all tables automatically on first start."""
    from models import database_models  # noqa: F401  (registers the tables)

    with app.app_context():
        db.create_all()


def sync_movies_table(catalog) -> int:
    """Copy catalogue rows into the `movies` table so user tables can reference them with real
    foreign keys. Only missing ids are inserted; returns the number inserted."""
    from models.database_models import Movie

    existing = {row[0] for row in db.session.query(Movie.movie_id).all()}
    new_rows = [
        {
            "movie_id": m["id"],
            "title": m["title"],
            "year": m["year"],
            "genres": "|".join(m["genres"]),
            "avg_rating": m["avg_rating"],
            "rating_count": m["rating_count"],
        }
        for m in catalog.all_records()
        if m["id"] not in existing
    ]
    if new_rows:
        db.session.bulk_insert_mappings(Movie, new_rows)
        db.session.commit()
    return len(new_rows)
