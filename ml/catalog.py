"""Read-only movie catalogue: search, filters, sorting, pagination and home-page sections.

Works on the cleaned movies table produced by `ml.preprocessing`. No Flask code in here.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

POSTER_BASE = "https://image.tmdb.org/t/p/w342"
SORTS = ("popularity", "rating", "year", "title")


def _none(value):
    """NaN / pandas-NA -> None so values are JSON friendly."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


class Catalog:
    def __init__(self, movies: pd.DataFrame, min_votes_top: float = 5.0):
        self.movies = movies.reset_index(drop=True)
        n = len(self.movies)
        self.min_votes_top = max(1, int(round(min_votes_top)))
        self.ids = self.movies["movieId"].to_numpy(dtype=np.int64)
        self.id_to_pos = {int(i): p for p, i in enumerate(self.ids)}
        self.titles_lc = self.movies["title"].str.lower().to_numpy()
        self.votes = self.movies["rating_count"].to_numpy(dtype=float)
        self.avg = self.movies["avg_rating"].to_numpy(dtype=float)
        self.weighted = self.movies["weighted_rating"].to_numpy(dtype=float)
        self.recent = self.movies["recent_count"].to_numpy(dtype=float)
        self.years = self.movies["year"].astype("Float64").to_numpy(dtype=float, na_value=np.nan)
        self.title_rank = np.argsort(np.argsort(self.titles_lc, kind="stable"), kind="stable")

        self.genres = sorted({g for gl in self.movies["genres"] for g in gl})
        self._genre_masks = {
            g: np.fromiter((g in gl for gl in self.movies["genres"]), dtype=bool, count=n) for g in self.genres
        }
        self._records = [self._build_record(row) for row in self.movies.itertuples(index=False)]
        valid_years = self.years[~np.isnan(self.years)]
        self.year_bounds = (int(valid_years.min()), int(valid_years.max())) if len(valid_years) else (1900, date.today().year)
        self.has_tmdb_data = bool((self.movies["overview"] != "").any() or (self.movies["poster_path"] != "").any())

    # ------------------------------------------------------------------ records
    @staticmethod
    def _build_record(row) -> dict:
        avg = _none(row.avg_rating)
        year = _none(row.year)
        return {
            "id": int(row.movieId),
            "title": row.title,
            "year": int(year) if year is not None else None,
            "genres": list(row.genres),
            "tags": list(row.tags)[:8],
            "overview": row.overview or None,
            "poster": f"{POSTER_BASE}{row.poster_path}" if row.poster_path else None,
            "avg_rating": round(float(avg), 2) if avg is not None else None,
            "rating_count": int(row.rating_count),
        }

    def get(self, movie_id: int) -> dict | None:
        pos = self.id_to_pos.get(int(movie_id))
        return dict(self._records[pos]) if pos is not None else None

    def exists(self, movie_id: int) -> bool:
        return int(movie_id) in self.id_to_pos

    def all_records(self) -> list[dict]:
        return self._records

    def _records_at(self, positions) -> list[dict]:
        return [dict(self._records[int(p)]) for p in positions]

    # ------------------------------------------------------------------ search / browse
    def search(self, q: str, limit: int = 10) -> list[dict]:
        """Title search for autocomplete: prefix matches first, then other matches, popular first."""
        q = q.strip().lower()
        if not q:
            return []
        contains = np.fromiter((q in t for t in self.titles_lc), dtype=bool, count=len(self.titles_lc))
        idx = np.flatnonzero(contains)
        starts = np.fromiter((self.titles_lc[i].startswith(q) for i in idx), dtype=bool, count=len(idx))
        order = np.lexsort((-self.votes[idx], ~starts))
        return self._records_at(idx[order][:limit])

    def query(
        self,
        q: str | None = None,
        genres: list[str] | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        min_rating: float | None = None,
        sort: str = "popularity",
        order: str | None = None,
        page: int = 1,
        per_page: int = 24,
    ) -> dict:
        """Filter + sort + paginate. All filters combine with AND; several genres must ALL match."""
        mask = np.ones(len(self.ids), dtype=bool)
        for term in (q or "").lower().split():
            mask &= np.fromiter((term in t for t in self.titles_lc), dtype=bool, count=len(mask))
        for genre in genres or []:
            mask &= self._genre_masks.get(genre, np.zeros(len(mask), dtype=bool))
        if year_from is not None:
            mask &= self.years >= year_from       # NaN years compare False, so they drop out
        if year_to is not None:
            mask &= self.years <= year_to
        if min_rating is not None:
            mask &= self.avg >= min_rating        # unrated movies (NaN) drop out

        idx = np.flatnonzero(mask)
        sort = sort if sort in SORTS else "popularity"
        descending = (order or ("asc" if sort == "title" else "desc")) != "asc"
        if sort == "popularity":
            keys = (self.title_rank[idx], -self.votes[idx])
        elif sort == "rating":
            keys = (-self.votes[idx], -self.weighted[idx])
        elif sort == "year":
            keys = (-self.votes[idx], -np.nan_to_num(self.years[idx], nan=0))
        else:
            keys = (self.title_rank[idx],)
        ordered = idx[np.lexsort(keys)]
        # keys above are written for the default direction; flip for the other one
        default_desc = sort != "title"
        if descending != default_desc:
            ordered = ordered[::-1]

        total = int(len(ordered))
        per_page = max(1, min(int(per_page), 60))
        pages = max(1, math.ceil(total / per_page))
        page = max(1, min(int(page), pages))
        window = ordered[(page - 1) * per_page : page * per_page]
        return {"items": self._records_at(window), "page": page, "per_page": per_page, "total": total, "pages": pages}

    # ------------------------------------------------------------------ home page sections
    def popular(self, n: int = 12) -> list[dict]:
        idx = np.lexsort((self.title_rank, -self.votes))[:n]
        return self._records_at(idx)

    def top_rated(self, n: int = 12) -> list[dict]:
        """Best weighted rating among movies with enough votes to be trustworthy."""
        idx = np.flatnonzero(self.votes >= self.min_votes_top)
        idx = idx[np.lexsort((self.title_rank[idx], -self.votes[idx], -self.weighted[idx]))][:n]
        return self._records_at(idx)

    def trending(self, n: int = 12) -> list[dict]:
        """Most ratings in the last 12 months of the dataset's own timeline."""
        idx = np.flatnonzero(self.recent > 0)
        idx = idx[np.lexsort((self.title_rank[idx], -self.votes[idx], -self.recent[idx]))][:n]
        return self._records_at(idx)

    def featured(self, today: date | None = None) -> dict | None:
        """Hero movie: rotates daily through the best-rated of the most-rated films."""
        if not len(self.ids):
            return None
        top_by_votes = np.lexsort((self.title_rank, -self.votes))[:100]
        pool = top_by_votes[np.lexsort((self.title_rank[top_by_votes], -self.weighted[top_by_votes]))][:12]
        pick = pool[(today or date.today()).toordinal() % len(pool)]
        return dict(self._records[int(pick)])
