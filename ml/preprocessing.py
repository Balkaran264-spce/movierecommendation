"""Step 1-3 of the pipeline: load MovieLens CSVs, clean them, and build one text "soup" per movie.

Nothing here knows about Flask. The output is a clean movies table plus a clean ratings table.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_FILES = ("movies.csv", "ratings.csv", "tags.csv", "links.csv")
TMDB_CACHE_NAME = "tmdb_cache.json"

GENRE_REPEAT = 2            # genre tokens are repeated so they weigh more than a single tag word
MAX_TAGS_PER_MOVIE = 20
TRENDING_WINDOW_DAYS = 365  # "trending" = ratings made in the last year of the dataset's timeline
FEATURE_VERSION = 1         # bump when the feature recipe changes so stale models are rebuilt


class DatasetMissingError(FileNotFoundError):
    """Raised when the MovieLens CSV files cannot be found."""


# --------------------------------------------------------------------------- locating / loading
def find_dataset_dir(data_dir: str | Path) -> Path:
    """Accept either data/ (CSV files directly inside) or data/ml-latest-small/."""
    data_dir = Path(data_dir)
    for candidate in (data_dir, data_dir / "ml-latest-small"):
        if all((candidate / name).is_file() for name in REQUIRED_FILES):
            return candidate
    raise DatasetMissingError(
        f"MovieLens files not found in '{data_dir}'. "
        "Run `python data/download_data.py` (or download ml-latest-small.zip from "
        "https://grouplens.org/datasets/movielens/latest/ and copy movies.csv, ratings.csv, "
        "tags.csv and links.csv into the data folder)."
    )


def load_raw(data_dir: str | Path) -> dict[str, pd.DataFrame]:
    """Step 1: read the four CSV files and check their columns."""
    folder = find_dataset_dir(data_dir)
    expected = {
        "movies.csv": {"movieId", "title", "genres"},
        "ratings.csv": {"userId", "movieId", "rating", "timestamp"},
        "tags.csv": {"userId", "movieId", "tag", "timestamp"},
        "links.csv": {"movieId", "imdbId", "tmdbId"},
    }
    frames = {}
    for filename, columns in expected.items():
        frame = pd.read_csv(folder / filename)
        missing = columns - set(frame.columns)
        if missing:
            raise ValueError(f"{filename} is missing columns: {sorted(missing)}")
        frames[filename.removesuffix(".csv")] = frame
    return frames


def source_fingerprint(data_dir: str | Path) -> str:
    """Hash of file names/sizes/mtimes. A saved model is rebuilt when this changes."""
    folder = find_dataset_dir(data_dir)
    parts = [str(FEATURE_VERSION)]
    paths = [folder / name for name in REQUIRED_FILES]
    cache = Path(data_dir) / TMDB_CACHE_NAME
    if cache.is_file():
        paths.append(cache)
    for path in paths:
        stat = path.stat()
        parts.append(f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- text cleaning
_YEAR_RE = re.compile(r"\s*\((\d{4})\)\s*$")
_ARTICLE_RE = re.compile(r"^(?P<main>.+), (?P<art>The|A|An)(?P<rest>\s\(.+\))?$")


def split_title(raw: str) -> tuple[str, int | None]:
    """'Matrix, The (1999)' -> ('The Matrix', 1999)."""
    raw = str(raw).strip()
    match = _YEAR_RE.search(raw)
    year = int(match.group(1)) if match else None
    title = raw[: match.start()] if match else raw
    article = _ARTICLE_RE.match(title)
    if article:
        title = f"{article['art']} {article['main']}{article['rest'] or ''}"
    return title.strip(), year


def normalize_genres(raw: str) -> list[str]:
    """'Action|Sci-Fi' -> ['Action', 'Sci-Fi']; '(no genres listed)' -> []."""
    if not isinstance(raw, str) or raw.strip() in ("", "(no genres listed)"):
        return []
    seen, genres = set(), []
    for genre in raw.split("|"):
        genre = genre.strip()
        if genre and genre.lower() not in seen:
            seen.add(genre.lower())
            genres.append(genre)
    return genres


def genre_token(genre: str) -> str:
    """'Sci-Fi' -> 'genre_scifi'. The prefix keeps genre words apart from tag words."""
    return "genre_" + re.sub(r"[^a-z0-9]", "", genre.lower())


def clean_tag(tag: object) -> str:
    """Lower-case, strip punctuation, collapse spaces; '' means 'discard'."""
    if not isinstance(tag, str):
        return ""
    tag = re.sub(r"[^a-z0-9\- ]", " ", tag.lower())
    tag = re.sub(r"\s+", " ", tag).strip()
    return tag if 2 <= len(tag) <= 40 else ""


# --------------------------------------------------------------------------- main preparation
@dataclass
class PreparedData:
    movies: pd.DataFrame     # one row per unique movie, with features and rating statistics
    ratings: pd.DataFrame    # cleaned ratings (ids remapped when duplicate movies were merged)
    stats: dict


def _clean_ratings(ratings: pd.DataFrame) -> pd.DataFrame:
    ratings = ratings.dropna(subset=["userId", "movieId", "rating"]).copy()
    ratings = ratings[(ratings["rating"] >= 0.5) & (ratings["rating"] <= 5.0)]
    ratings = ratings.astype({"userId": "int64", "movieId": "int64", "rating": "float64"})
    ratings["timestamp"] = pd.to_numeric(ratings["timestamp"], errors="coerce").fillna(0).astype("int64")
    # one rating per (user, movie): keep the most recent
    ratings = ratings.sort_values("timestamp").drop_duplicates(["userId", "movieId"], keep="last")
    return ratings.reset_index(drop=True)


def _load_tmdb_cache(data_dir: Path) -> dict[int, dict]:
    path = Path(data_dir) / TMDB_CACHE_NAME
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {int(k): v for k, v in raw.items() if isinstance(v, dict)}
    except (ValueError, OSError):
        return {}


def build_soup(genres: list[str], tags: list[str], keywords: list[str], overview: str) -> str:
    """Step 3 (feature engineering): combine every text signal into one string per movie."""
    genre_part = " ".join(genre_token(g) for g in genres) + " "
    return (genre_part * GENRE_REPEAT + " ".join(tags) + " " + " ".join(keywords) + " " + overview).strip()


def prepare(data_dir: str | Path) -> PreparedData:
    """Run the whole data-preparation stage (steps 1-3)."""
    data_dir = Path(data_dir)
    raw = load_raw(data_dir)
    ratings = _clean_ratings(raw["ratings"])
    counts = ratings.groupby("movieId").size()

    # ---- movies: drop broken rows, parse titles, merge duplicate titles
    movies = raw["movies"].dropna(subset=["movieId", "title"]).copy()
    movies["movieId"] = movies["movieId"].astype("int64")
    movies = movies.drop_duplicates("movieId")
    parsed = movies["title"].map(split_title)
    movies["title"] = [p[0] for p in parsed]
    movies["year"] = pd.array([p[1] for p in parsed], dtype="Int64")
    movies["genres"] = movies["genres"].map(normalize_genres)
    movies["_votes"] = movies["movieId"].map(counts).fillna(0).astype(int)
    movies["_key"] = movies["title"].str.lower() + "|" + movies["year"].fillna(0).astype(str)

    # Some titles appear under two ids. Keep the id with the most ratings and remap the other.
    movies = movies.sort_values(["_key", "_votes", "movieId"], ascending=[True, False, True])
    keeper = movies.groupby("_key")["movieId"].transform("first")
    id_map = {int(old): int(new) for old, new in zip(movies["movieId"], keeper) if old != new}
    removed_duplicates = len(id_map)
    movies = movies[movies["movieId"] == keeper].sort_values("movieId").reset_index(drop=True)

    ratings["movieId"] = ratings["movieId"].replace(id_map)
    ratings = ratings[ratings["movieId"].isin(movies["movieId"])]
    ratings = ratings.sort_values("timestamp").drop_duplicates(["userId", "movieId"], keep="last").reset_index(drop=True)

    # ---- tags: clean, group, keep the most frequent ones per movie
    tags = raw["tags"].dropna(subset=["movieId", "tag"]).copy()
    tags["movieId"] = tags["movieId"].astype("int64").replace(id_map)
    tags["tag"] = tags["tag"].map(clean_tag)
    tags = tags[(tags["tag"] != "") & tags["movieId"].isin(movies["movieId"])]
    top_tags = (
        tags.groupby("movieId")["tag"]
        .agg(lambda s: list(s.value_counts().head(MAX_TAGS_PER_MOVIE).index))
        .to_dict()
    )
    movies["tags"] = movies["movieId"].map(lambda i: top_tags.get(i, []))

    # ---- links (TMDB ids) and optional TMDB enrichment
    links = raw["links"].dropna(subset=["movieId"]).copy()
    links["movieId"] = links["movieId"].astype("int64").replace(id_map)
    links = links.drop_duplicates("movieId").set_index("movieId")
    tmdb_ids = links["tmdbId"].reindex(movies["movieId"])
    movies["tmdb_id"] = pd.array(tmdb_ids.to_numpy(), dtype="Int64")

    cache = _load_tmdb_cache(data_dir)
    movies["overview"] = movies["movieId"].map(lambda i: str(cache.get(i, {}).get("overview") or "").strip())
    movies["keywords"] = movies["movieId"].map(
        lambda i: [clean_tag(k) for k in cache.get(i, {}).get("keywords", []) if clean_tag(k)]
    )
    movies["poster_path"] = movies["movieId"].map(lambda i: cache.get(i, {}).get("poster_path") or "")

    # ---- rating statistics
    by_movie = ratings.groupby("movieId")["rating"].agg(["mean", "count"])
    movies["avg_rating"] = movies["movieId"].map(by_movie["mean"]).astype(float)
    movies["rating_count"] = movies["movieId"].map(by_movie["count"]).fillna(0).astype(int)

    global_mean = float(ratings["rating"].mean()) if len(ratings) else 3.0
    rated_counts = movies.loc[movies["rating_count"] > 0, "rating_count"]
    m = max(5.0, float(rated_counts.quantile(0.80))) if len(rated_counts) else 5.0
    v = movies["rating_count"].to_numpy(float)
    r = movies["avg_rating"].fillna(global_mean).to_numpy(float)
    # IMDb-style weighted rating: shrinks averages of rarely-rated movies toward the global mean
    movies["weighted_rating"] = (v / (v + m)) * r + (m / (v + m)) * global_mean

    if len(ratings):
        cutoff = int(ratings["timestamp"].max()) - TRENDING_WINDOW_DAYS * 86400
        recent = ratings[ratings["timestamp"] >= cutoff].groupby("movieId").size()
    else:
        recent = pd.Series(dtype=int)
    movies["recent_count"] = movies["movieId"].map(recent).fillna(0).astype(int)

    movies["soup"] = [
        build_soup(g, t, k, o)
        for g, t, k, o in zip(movies["genres"], movies["tags"], movies["keywords"], movies["overview"])
    ]
    movies = movies.drop(columns=["_votes", "_key"]).reset_index(drop=True)

    stats = {
        "n_movies": int(len(movies)),
        "n_ratings": int(len(ratings)),
        "n_users": int(ratings["userId"].nunique()),
        "n_tags_used": int(sum(len(t) for t in movies["tags"])),
        "movies_with_tags": int((movies["tags"].map(len) > 0).sum()),
        "movies_without_genres": int((movies["genres"].map(len) == 0).sum()),
        "duplicate_movies_merged": removed_duplicates,
        "tmdb_enriched_movies": int((movies["overview"] != "").sum()),
        "global_mean_rating": global_mean,
        "min_votes_threshold": m,
    }
    return PreparedData(movies=movies, ratings=ratings, stats=stats)
