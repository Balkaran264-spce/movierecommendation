"""Shared fixtures. The dataset used here is SYNTHETIC (see tests/synthetic_data.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.synthetic_data import make_dataset  # noqa: E402


@pytest.fixture(scope="session")
def dataset_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("movielens")
    make_dataset(folder)
    return folder


@pytest.fixture(scope="session")
def trained(dataset_dir, tmp_path_factory):
    from ml.recommendation import Recommender
    from ml.catalog import Catalog
    from ml.train_model import train

    artifacts = train(dataset_dir, tmp_path_factory.mktemp("artifacts"), verbose=False)
    movies = artifacts["movies"]
    return {
        "artifacts": artifacts,
        "rec": Recommender(movies, artifacts["vectorizer"], artifacts["matrix"]),
        "catalog": Catalog(movies, artifacts["stats"]["min_votes_threshold"]),
    }


@pytest.fixture()
def app(dataset_dir, tmp_path):
    from app import create_app

    return create_app({
        "TESTING": True,
        "DATA_DIR": dataset_dir,
        "ARTIFACT_DIR": tmp_path / "artifacts",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        "INSTANCE_DIR": tmp_path,
    })


@pytest.fixture()
def client(app):
    return app.test_client()


class Api:
    """Tiny helper that attaches the CSRF token like the browser JavaScript does."""

    def __init__(self, client):
        self.c = client

    def _headers(self):
        token = self.c.get("/api/csrf").get_json()["csrf_token"]
        return {"X-CSRF-Token": token}

    def post(self, url, json=None):
        return self.c.post(url, json=json if json is not None else {}, headers=self._headers())

    def delete(self, url):
        return self.c.delete(url, headers=self._headers())

    def patch(self, url, json):
        return self.c.patch(url, json=json, headers=self._headers())

    def get(self, url):
        return self.c.get(url)

    def register(self, username="alice", email="alice@example.com", password="Passw0rdX"):
        return self.post("/register", {"username": username, "email": email, "password": password, "confirm": password})


@pytest.fixture()
def api(client):
    return Api(client)


@pytest.fixture()
def user_api(api):
    """An Api helper already signed in as a fresh user."""
    assert api.register().status_code == 201
    return api
