"""SYNTHETIC MovieLens-format data used ONLY by the automated tests.

It is generated (seeded) so tests run without downloading anything. It is NOT real movie data and
no result obtained from it should ever be reported as a model result. Real evaluation = run
`python -m ml.evaluation` on the real MovieLens files.

The data has structure on purpose (6 genre "worlds", users who prefer one world) so we can check
that the algorithms behave sensibly, plus deliberately dirty rows to test the cleaning code.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

CLUSTERS = {
    "space": (["Sci-Fi", "Action", "Adventure"], ["space", "aliens", "futuristic", "spaceship", "robots"]),
    "romance": (["Romance", "Drama", "Comedy"], ["love", "wedding", "relationship", "heartbreak", "feel good"]),
    "horror": (["Horror", "Thriller", "Mystery"], ["haunted", "ghost", "slasher", "scary", "supernatural"]),
    "family": (["Animation", "Children", "Fantasy"], ["talking animals", "magic", "kids", "friendship", "pixar"]),
    "crime": (["Crime", "Drama", "Thriller"], ["heist", "mafia", "detective", "gangster", "noir"]),
    "docs": (["Documentary", "War", "Musical"], ["true story", "history", "interviews", "archive", "music"]),
}
_FIRST = ["Silent", "Crimson", "Hidden", "Last", "Golden", "Broken", "Electric", "Midnight", "Frozen", "Wild", "Lost", "Burning"]
_SECOND = ["Harbor", "Protocol", "Garden", "Signal", "Kingdom", "Letters", "Orbit", "Shadow", "Parade", "Machine", "Tide", "Summit"]


def make_dataset(folder: Path, seed: int = 7, n_users: int = 90) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    movies, tags, cluster_of = [], [], {}
    movie_id = 1
    for ci, (name, (genres, words)) in enumerate(CLUSTERS.items()):
        for k in range(12):
            title = f"{_FIRST[(ci * 2 + k) % 12]} {_SECOND[(k * 5 + ci) % 12]}"
            year = int(rng.integers(1990, 2019))
            g = [genres[0]] + [x for x in genres[1:] if rng.random() < 0.6]
            movies.append((movie_id, f"{title} ({year})", "|".join(g)))
            cluster_of[movie_id] = name
            if k % 2 == 0:  # only half the movies get tags, like the real dataset
                for w in rng.choice(words, size=3, replace=False):
                    tags.append((int(rng.integers(1, n_users)), movie_id, w, 1_500_000_000 + movie_id))
            movie_id += 1

    # --- deliberately dirty rows -------------------------------------------------------------
    movies.append((900, "Matrix Echo, The (1999)", "Sci-Fi|Action"))   # article moved to the end
    cluster_of[900] = "space"
    movies.append((901, "Bare Title", "(no genres listed)"))            # no genres, no year
    movies.append((902, "Silent Harbor (2003)", "Sci-Fi"))              # duplicate title of another id
    movies.append((903, "Broken Row", "Drama"))
    first = movies[0]
    movies.append((904, first[1], first[2]))                            # same title + year as movie 1
    cluster_of[904] = "space"
    movies_df = pd.DataFrame(movies, columns=["movieId", "title", "genres"])
    movies_df.loc[len(movies_df)] = [905, None, "Drama"]                # missing title -> must be dropped

    # --- ratings: each user prefers one cluster ----------------------------------------------
    ratings = []
    names = list(CLUSTERS)
    real_ids = [m[0] for m in movies if m[0] < 900]
    for u in range(1, n_users + 1):
        fav = names[u % len(names)]
        chosen = rng.choice(real_ids, size=int(rng.integers(30, 50)), replace=False)
        for mid in chosen:
            if cluster_of[mid] == fav:
                r = float(rng.choice([4.0, 4.5, 5.0, 3.5], p=[0.35, 0.3, 0.25, 0.1]))
            else:
                r = float(rng.choice([1.0, 2.0, 2.5, 3.0, 4.0], p=[0.2, 0.3, 0.2, 0.2, 0.1]))
            ratings.append((u, int(mid), r, int(rng.integers(1_400_000_000, 1_540_000_000))))
    ratings_df = pd.DataFrame(ratings, columns=["userId", "movieId", "rating", "timestamp"])
    dirty = pd.DataFrame(
        [
            (1, 1, 6.0, 1_500_000_000),            # invalid rating -> dropped
            (2, 904, 4.0, 1_530_000_000),          # rating of the duplicate id -> remapped to movie 1
            (3, 999, 4.0, 1_500_000_000),          # unknown movie -> dropped
        ],
        columns=ratings_df.columns,
    )
    ratings_df = pd.concat([ratings_df, dirty, ratings_df.iloc[:5]], ignore_index=True)  # + 5 duplicate rows

    tags_df = pd.DataFrame(tags, columns=["userId", "movieId", "tag", "timestamp"])
    tags_df.loc[len(tags_df)] = [1, 2, "  Heist!!  ", 1]                # messy tag
    tags_df.loc[len(tags_df)] = [1, 3, None, 1]                         # missing tag -> dropped

    links_df = pd.DataFrame({"movieId": movies_df["movieId"], "imdbId": 1000 + movies_df["movieId"],
                             "tmdbId": [float(i) if i % 7 else np.nan for i in movies_df["movieId"]]})

    movies_df.to_csv(folder / "movies.csv", index=False)
    ratings_df.to_csv(folder / "ratings.csv", index=False)
    tags_df.to_csv(folder / "tags.csv", index=False)
    links_df.to_csv(folder / "links.csv", index=False)
    return {"cluster_of": cluster_of, "n_users": n_users}
