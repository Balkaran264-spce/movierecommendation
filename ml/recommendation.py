"""Content-based recommendation engine (TF-IDF vectors + cosine similarity).

Key idea
--------
Every movie is a row in a sparse TF-IDF matrix X (n_movies x n_terms). Rows are L2-normalised,
so the dot product of two rows IS their cosine similarity:

    cos(a, b) = (a . b) / (|a| |b|) = a . b      when |a| = |b| = 1

* Similar movies  : scores = X @ x_selected
* Personalised    : build a taste profile p = sum(weight_i * x_i) (+ genre vector), then scores = X @ p

We never store the full n x n similarity matrix: for ~9.7k movies it would need ~380 MB as float32.
Computing one row on demand is one sparse matrix-vector product (milliseconds), and the most
recent rows are kept in a small LRU cache.
"""
from __future__ import annotations

from collections import OrderedDict

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.linalg import norm as sparse_norm

from ml.preprocessing import GENRE_REPEAT, genre_token

LIKE_WEIGHT = 1.0           # an explicit "like" is the strongest signal
WATCHLIST_WEIGHT = 0.3      # saving a movie shows interest, but weaker than a like
MIN_POSITIVE_RATING = 3.5   # ratings below this are not treated as "taste" signals
GENRE_PROFILE_WEIGHT = 0.5  # how much chosen genres count next to movie-based taste
_REASON_VERB = {"liked": "liked", "rated": "rated highly", "watchlist": "saved"}


def rating_weight(rating: float) -> float:
    """Map a 0.5-5 star rating to a taste weight: 3.5 -> 0.4, 4 -> 0.6, 5 -> 1.0, below 3.5 -> 0."""
    return 0.0 if rating < MIN_POSITIVE_RATING else (rating - 2.5) / 2.5


def build_interactions(liked=(), ratings: dict | None = None, watchlist=()) -> tuple[dict, dict]:
    """Merge likes, ratings and watchlist into {movie_id: weight} (+ {movie_id: kind}).

    If a movie appears in several signals the strongest one wins (likes win ties).
    """
    weights: dict[int, float] = {}
    kinds: dict[int, str] = {}

    def offer(movie_id: int, weight: float, kind: str) -> None:
        if weight > 0 and weight >= weights.get(movie_id, 0.0):  # ties: later (stronger) signal wins
            weights[movie_id], kinds[movie_id] = weight, kind

    for movie_id in watchlist:
        offer(int(movie_id), WATCHLIST_WEIGHT, "watchlist")
    for movie_id, rating in (ratings or {}).items():
        offer(int(movie_id), rating_weight(float(rating)), "rated")
    for movie_id in liked:
        offer(int(movie_id), LIKE_WEIGHT, "liked")
    return weights, kinds


class Recommender:
    """Holds the TF-IDF matrix and answers similarity / personalisation queries."""

    def __init__(self, movies: pd.DataFrame, vectorizer, matrix: sparse.spmatrix, cache_size: int = 256):
        self.movies = movies.reset_index(drop=True)
        self.vectorizer = vectorizer
        self.matrix = sparse.csr_matrix(matrix)
        if self.matrix.shape[0] != len(self.movies):
            raise ValueError("TF-IDF matrix and movie table have different lengths")
        self.ids = self.movies["movieId"].to_numpy(dtype=np.int64)
        self.id_to_pos = {int(i): p for p, i in enumerate(self.ids)}
        self.votes = self.movies["rating_count"].to_numpy(dtype=float)
        self.quality = self.movies["weighted_rating"].to_numpy(dtype=float) / 5.0
        self.titles = self.movies["title"].tolist()
        self.genre_lists = self.movies["genres"].tolist()
        self.feature_names = np.asarray(vectorizer.get_feature_names_out())
        self._genre_names = {genre_token(g): g for gl in self.genre_lists for g in gl}
        self._cache: OrderedDict[int, np.ndarray] = OrderedDict()
        self._cache_size = cache_size

    # ------------------------------------------------------------------ similarity primitives
    def _scores_for_vector(self, vector: sparse.spmatrix) -> np.ndarray:
        return np.asarray((self.matrix @ vector.T).todense()).ravel()

    def _similarity_row(self, pos: int) -> np.ndarray:
        """Cosine similarity of one movie to all movies (LRU-cached)."""
        if pos in self._cache:
            self._cache.move_to_end(pos)
            return self._cache[pos]
        row = self._scores_for_vector(self.matrix[pos])
        self._cache[pos] = row
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return row

    def _rank(self, scores: np.ndarray, n: int, exclude=(), min_votes: int = 0, min_score: float = 0.0) -> np.ndarray:
        """Positions of the top-n scores. Ties are broken by popularity, so results are deterministic."""
        s = np.array(scores, dtype=float)
        s[self.votes < min_votes] = -np.inf
        s[s <= min_score] = -np.inf
        for pos in exclude:
            s[pos] = -np.inf
        valid = np.flatnonzero(np.isfinite(s))
        order = np.lexsort((-self.votes[valid], -np.round(s[valid], 6)))
        return valid[order][:n]

    # ------------------------------------------------------------------ explanations
    def shared_terms(self, pos_a: int, pos_b: int, max_genres: int = 3, max_terms: int = 3) -> dict:
        """Which terms made two movies similar? Largest products of TF-IDF weights first."""
        product = self.matrix[pos_a].multiply(self.matrix[pos_b]).tocoo()
        order = np.argsort(-product.data)
        genres, terms = [], []
        for idx in order:
            name = str(self.feature_names[product.col[idx]])
            if name.startswith("genre_"):
                if len(genres) < max_genres:
                    genres.append(self._genre_names.get(name, name[6:]))
            elif len(terms) < max_terms:
                terms.append(name)
        return {"genres": genres, "terms": terms}

    @staticmethod
    def _describe_shared(shared: dict) -> str:
        parts = []
        if shared["genres"]:
            parts.append("genres " + ", ".join(shared["genres"]))
        if shared["terms"]:
            parts.append("tags/keywords " + ", ".join(shared["terms"]))
        return "Shares " + " and ".join(parts) if parts else "Similar overall profile"

    # ------------------------------------------------------------------ public: similar movies
    def similar_to(self, movie_id: int, n: int = 10, min_votes: int = 0) -> list[dict]:
        """Top-n movies most similar to `movie_id` (the movie itself is excluded)."""
        pos = self.id_to_pos[int(movie_id)]
        scores = self._similarity_row(pos)
        results = []
        for other in self._rank(scores, n, exclude=(pos,), min_votes=min_votes):
            shared = self.shared_terms(pos, int(other))
            results.append(
                {
                    "movie_id": int(self.ids[other]),
                    "score": float(scores[other]),
                    "reason": self._describe_shared(shared),
                    "shared": shared,
                }
            )
        return results

    # ------------------------------------------------------------------ public: taste profile
    def genre_vector(self, genres: list[str]) -> sparse.csr_matrix | None:
        tokens = [genre_token(g) for g in genres if genre_token(g) in self._genre_names]
        if not tokens:
            return None
        vec = self.vectorizer.transform([" ".join(tokens * GENRE_REPEAT)])
        return vec if vec.nnz else None

    def build_profile(self, weights: dict[int, float], genres: list[str] | None = None):
        """Weighted sum of the user's movie vectors (+ a genre vector), L2-normalised.

        Returns (profile_vector | None, seed_positions, seed_weights).
        """
        seeds = [(self.id_to_pos[i], w) for i, w in weights.items() if i in self.id_to_pos and w > 0]
        profile = None
        positions = np.array([p for p, _ in seeds], dtype=int)
        seed_w = np.array([w for _, w in seeds], dtype=float)
        if len(seeds):
            movie_part = sparse.csr_matrix(seed_w.reshape(1, -1)) @ self.matrix[positions]
            norm = sparse_norm(movie_part)
            if norm > 0:
                profile = movie_part / norm
        genre_part = self.genre_vector(genres or [])
        if genre_part is not None:
            genre_part = genre_part / sparse_norm(genre_part)
            profile = genre_part if profile is None else profile + GENRE_PROFILE_WEIGHT * genre_part
        if profile is not None:
            profile = sparse.csr_matrix(profile / sparse_norm(profile))
        return profile, positions, seed_w

    def rank_for_profile(
        self,
        weights: dict[int, float],
        genres: list[str] | None = None,
        n: int = 10,
        min_votes: int = 5,
        quality_weight: float = 0.1,
        exclude_ids=(),
    ):
        """Score every movie against the taste profile. Returns (positions, scores) best first.

        final = (1 - qw) * cosine(profile, movie) + qw * (weighted_rating / 5)
        Only movies with cosine > 0 are candidates, so the quality prior can re-order but never
        introduce unrelated movies.
        """
        profile, seed_positions, _ = self.build_profile(weights, genres)
        if profile is None:
            return np.array([], dtype=int), np.array([])
        cosine = self._scores_for_vector(profile)
        blended = np.where(cosine > 0, (1 - quality_weight) * cosine + quality_weight * self.quality, 0.0)
        exclude = set(int(p) for p in seed_positions)
        exclude |= {self.id_to_pos[int(i)] for i in exclude_ids if int(i) in self.id_to_pos}
        top = self._rank(blended, n, exclude=exclude, min_votes=min_votes)
        return top, blended

    def recommend(
        self,
        weights: dict[int, float],
        kinds: dict[int, str] | None = None,
        genres: list[str] | None = None,
        n: int = 10,
        min_votes: int = 5,
        quality_weight: float = 0.1,
        exclude_ids=(),
    ) -> dict:
        """Personalised Top-N with a reason for each movie.

        Returns {"strategy": "personalized" | "popular_fallback", "items": [...]}.
        With no usable signal at all we fall back to popular movies and say so explicitly.
        """
        genres = genres or []
        top, scores = self.rank_for_profile(weights, genres, n, min_votes, quality_weight, exclude_ids)
        profile, seed_positions, seed_w = self.build_profile(weights, genres)
        if profile is None:
            return {"strategy": "popular_fallback", "items": self.popular(n, min_votes, exclude_ids)}

        kinds = kinds or {}
        seed_ids = [int(self.ids[p]) for p in seed_positions]
        sims = None
        if len(top) and len(seed_positions):
            sims = np.asarray((self.matrix[top] @ self.matrix[seed_positions].T).todense()) * seed_w
        chosen = {g.lower() for g in genres}
        items = []
        for row, pos in enumerate(top):
            pos = int(pos)
            reason, shared = None, None
            if sims is not None and sims[row].max() > 0:
                best = int(np.argmax(sims[row]))
                seed_pos = int(seed_positions[best])
                kind = kinds.get(seed_ids[best], "liked")
                shared = self.shared_terms(seed_pos, pos)
                reason = f"Because you {_REASON_VERB.get(kind, 'liked')} {self.titles[seed_pos]}"
                if shared["genres"] or shared["terms"]:
                    reason += ". " + self._describe_shared(shared)
            if reason is None:
                hits = [g for g in self.genre_lists[pos] if g.lower() in chosen]
                reason = "Matches your favourite genres: " + ", ".join(hits) if hits else "Matches your taste profile"
                shared = {"genres": hits, "terms": []}
            items.append({"movie_id": int(self.ids[pos]), "score": float(scores[pos]), "reason": reason, "shared": shared})
        return {"strategy": "personalized", "items": items}

    def popular(self, n: int = 10, min_votes: int = 5, exclude_ids=()) -> list[dict]:
        """Cold-start fallback: most-rated movies. Not personalised, and labelled as such."""
        exclude = {self.id_to_pos[int(i)] for i in exclude_ids if int(i) in self.id_to_pos}
        scores = np.where(self.votes >= min_votes, self.votes + 1.0, 0.0)
        top = self._rank(scores, n, exclude=exclude, min_votes=min_votes)
        return [
            {"movie_id": int(self.ids[p]), "score": None, "reason": "Popular with MovieLens raters", "shared": None}
            for p in top
        ]

