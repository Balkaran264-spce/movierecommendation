"""Fit the TF-IDF model and save it to disk.

    python -m ml.train_model                # uses data/ and writes data/processed/
    python -m ml.train_model --data-dir D --artifact-dir A

Pipeline: load -> clean -> build text soup -> TfidfVectorizer -> save (movies table + vectorizer + matrix).
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from ml.preprocessing import FEATURE_VERSION, prepare, source_fingerprint

ARTIFACT_NAME = "cinematch_model.joblib"
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_ARTIFACT_DIR = DEFAULT_DATA_DIR / "processed"


def fit_vectorizer(soups) -> tuple[TfidfVectorizer, "np.ndarray"]:
    """TF-IDF over the movie soups.

    * stop_words='english'  - drop 'the', 'and', ...
    * min_df=2              - ignore words that appear in only one movie (they can never create a match)
    * sublinear_tf=True     - use 1 + ln(tf), so a word repeated 10x isn't 10x as important
    * rows are L2-normalised (default) so dot product == cosine similarity
    """
    for min_df in (2, 1):  # tiny datasets may have no word shared by two movies
        vectorizer = TfidfVectorizer(stop_words="english", min_df=min_df, sublinear_tf=True, dtype=np.float32)
        try:
            matrix = vectorizer.fit_transform(soups)
        except ValueError:
            continue
        if matrix.shape[1] > 0:
            return vectorizer, matrix
    raise ValueError("No usable text features: every movie has an empty genre/tag/overview text.")


def train(data_dir=DEFAULT_DATA_DIR, artifact_dir=DEFAULT_ARTIFACT_DIR, verbose: bool = True) -> dict:
    started = time.time()
    prepared = prepare(data_dir)
    vectorizer, matrix = fit_vectorizer(prepared.movies["soup"])
    artifacts = {
        "feature_version": FEATURE_VERSION,
        "fingerprint": source_fingerprint(data_dir),
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "movies": prepared.movies.drop(columns=["soup"]),
        "vectorizer": vectorizer,
        "matrix": matrix.tocsr(),
        "stats": {**prepared.stats, "n_features": int(matrix.shape[1]), "matrix_nnz": int(matrix.nnz)},
    }
    artifact_dir = Path(artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifacts, artifact_dir / ARTIFACT_NAME, compress=3)
    if verbose:
        s = artifacts["stats"]
        print(f"Movies: {s['n_movies']:,}   Ratings: {s['n_ratings']:,}   Users: {s['n_users']:,}")
        print(f"Movies with tags: {s['movies_with_tags']:,}   Movies without genres: {s['movies_without_genres']:,}")
        print(f"Duplicate movies merged: {s['duplicate_movies_merged']}   TMDB-enriched movies: {s['tmdb_enriched_movies']:,}")
        print(f"TF-IDF matrix: {matrix.shape[0]:,} x {matrix.shape[1]:,} ({matrix.nnz:,} non-zero values)")
        print(f"Saved {artifact_dir / ARTIFACT_NAME} in {time.time() - started:.1f}s")
    return artifacts


def load_artifacts(artifact_dir=DEFAULT_ARTIFACT_DIR) -> dict | None:
    """Load a saved model; returns None if missing, unreadable or from an older feature recipe."""
    path = Path(artifact_dir) / ARTIFACT_NAME
    if not path.is_file():
        return None
    try:
        artifacts = joblib.load(path)
    except Exception:  # corrupt file or incompatible library versions -> rebuild instead of crashing
        return None
    if not isinstance(artifacts, dict) or artifacts.get("feature_version") != FEATURE_VERSION:
        return None
    return artifacts


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the CineMatch TF-IDF model")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--artifact-dir", default=str(DEFAULT_ARTIFACT_DIR))
    args = parser.parse_args()
    try:
        train(args.data_dir, args.artifact_dir)
    except FileNotFoundError as exc:
        raise SystemExit(f"ERROR: {exc}")


if __name__ == "__main__":
    main()
