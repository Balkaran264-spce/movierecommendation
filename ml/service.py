"""Loads (or trains) the model and bundles the catalogue + recommender used by the web app."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from ml.catalog import Catalog
from ml.preprocessing import DatasetMissingError, source_fingerprint
from ml.recommendation import Recommender
from ml.train_model import load_artifacts, train

log = logging.getLogger("cinematch")


class CatalogUnavailable(RuntimeError):
    """The dataset / model is not available yet (e.g. MovieLens has not been downloaded)."""


@dataclass
class Engine:
    catalog: Catalog
    recommender: Recommender
    meta: dict


def load_engine(data_dir: str | Path, artifact_dir: str | Path) -> Engine:
    """Use the saved model when it matches the dataset on disk; otherwise (re)train it first."""
    artifacts = load_artifacts(artifact_dir)
    try:
        current = source_fingerprint(data_dir)
    except DatasetMissingError:
        current = None  # dataset not present: fine if we already have a saved model

    if artifacts is None or (current is not None and artifacts["fingerprint"] != current):
        if current is None:
            raise CatalogUnavailable(
                "MovieLens dataset not found. Run `python data/download_data.py`, then restart CineMatch."
            )
        log.info("Training the recommendation model (first run or data changed)...")
        artifacts = train(data_dir, artifact_dir, verbose=False)

    movies = artifacts["movies"]
    return Engine(
        catalog=Catalog(movies, artifacts["stats"].get("min_votes_threshold", 5.0)),
        recommender=Recommender(movies, artifacts["vectorizer"], artifacts["matrix"]),
        meta={"built_at": artifacts["built_at"], **artifacts["stats"]},
    )
