"""OPTIONAL: add posters, overviews and keywords from TMDB (free API key required).

    1. Create a free account at https://www.themoviedb.org and request an API key
       (Settings > API). Put it in .env as TMDB_API_KEY=...
    2. python -m ml.tmdb_enrich              # all movies (about 10-15 minutes, resumable)
       python -m ml.tmdb_enrich --limit 500  # only the 500 most-rated movies

Results are cached in data/tmdb_cache.json. The next start of CineMatch notices the new file and
retrains the model automatically, so overviews and keywords also improve the recommendations.
CineMatch works without this step: posters fall back to generated placeholders.

This product uses the TMDB API but is not endorsed or certified by TMDB.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

from config import load_dotenv
from ml.preprocessing import TMDB_CACHE_NAME, find_dataset_dir

API = "https://api.themoviedb.org/3/movie/{id}?api_key={key}&append_to_response=keywords"


def fetch_movie(tmdb_id: int, key: str) -> dict | None:
    try:
        with urllib.request.urlopen(API.format(id=tmdb_id, key=key), timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {}                      # movie unknown to TMDB: remember that and move on
        if exc.code == 401:
            raise SystemExit("TMDB rejected the API key (401). Check TMDB_API_KEY in .env.")
        return None                        # temporary problem (e.g. rate limit): retry next run
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    return {
        "overview": data.get("overview") or "",
        "poster_path": data.get("poster_path") or "",
        "release_date": data.get("release_date") or "",
        "keywords": [k["name"] for k in data.get("keywords", {}).get("keywords", [])][:15],
    }


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Fetch TMDB metadata for MovieLens movies")
    parser.add_argument("--data-dir", default=str(Path(__file__).resolve().parent.parent / "data"))
    parser.add_argument("--limit", type=int, default=None, help="only the N most-rated movies")
    args = parser.parse_args()

    key = os.environ.get("TMDB_API_KEY", "").strip()
    if not key:
        raise SystemExit("TMDB_API_KEY is not set. See the instructions at the top of ml/tmdb_enrich.py.")

    folder = find_dataset_dir(args.data_dir)
    links = pd.read_csv(folder / "links.csv").dropna(subset=["tmdbId"])
    ratings = pd.read_csv(folder / "ratings.csv", usecols=["movieId"])
    popularity = ratings["movieId"].value_counts()
    links["votes"] = links["movieId"].map(popularity).fillna(0)
    links = links.sort_values("votes", ascending=False)
    if args.limit:
        links = links.head(args.limit)

    cache_path = Path(args.data_dir) / TMDB_CACHE_NAME
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.is_file() else {}
    todo = [(int(r.movieId), int(r.tmdbId)) for r in links.itertuples() if str(int(r.movieId)) not in cache]
    print(f"{len(cache)} cached, {len(todo)} to fetch")

    for i, (movie_id, tmdb_id) in enumerate(todo, 1):
        result = fetch_movie(tmdb_id, key)
        if result is not None:
            cache[str(movie_id)] = result
        if i % 100 == 0 or i == len(todo):
            cache_path.write_text(json.dumps(cache), encoding="utf-8")
            print(f"  {i}/{len(todo)}")
        time.sleep(0.05)
    cache_path.write_text(json.dumps(cache), encoding="utf-8")
    print("Saved", cache_path)


if __name__ == "__main__":
    main()
