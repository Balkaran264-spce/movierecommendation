"""Tests for cleaning, TF-IDF features, similarity, personalisation and evaluation metrics."""
import numpy as np
import pytest

from ml.evaluation import evaluate_users, intra_list_diversity, precision_at_k, recall_at_k
from ml.preprocessing import clean_tag, genre_token, normalize_genres, prepare, split_title
from ml.recommendation import build_interactions, rating_weight
from tests.synthetic_data import CLUSTERS, make_dataset


# ---------------------------------------------------------------- cleaning
def test_split_title_moves_article_and_extracts_year():
    assert split_title("Matrix, The (1999)") == ("The Matrix", 1999)
    assert split_title("American President, The (1995)") == ("The American President", 1995)
    assert split_title("No Year Movie") == ("No Year Movie", None)
    assert split_title("City, The (La Cité) (1995)")[0] == "The City (La Cité)"


def test_normalize_genres_and_tokens():
    assert normalize_genres("Action|Sci-Fi|action") == ["Action", "Sci-Fi"]
    assert normalize_genres("(no genres listed)") == []
    assert genre_token("Sci-Fi") == "genre_scifi"


def test_clean_tag():
    assert clean_tag("  Heist!!  ") == "heist"
    assert clean_tag(None) == ""
    assert clean_tag("x") == ""


def test_prepare_cleans_dirty_rows(dataset_dir):
    data = prepare(dataset_dir)
    movies, ratings = data.movies, data.ratings
    assert movies["movieId"].is_unique
    assert 905 not in set(movies["movieId"])                  # missing title dropped
    assert 904 not in set(movies["movieId"])                  # duplicate title+year merged into id 1
    assert data.stats["duplicate_movies_merged"] == 1
    assert movies.loc[movies.movieId == 900, "title"].iloc[0] == "The Matrix Echo"
    assert ratings["rating"].between(0.5, 5).all()            # the 6.0 rating is gone
    assert not ratings.duplicated(["userId", "movieId"]).any()
    assert 999 not in set(ratings["movieId"])                 # rating for unknown movie dropped
    assert not (ratings["movieId"] == 904).any()              # remapped to movie 1
    assert ratings.loc[(ratings.userId == 2) & (ratings.movieId == 1)].shape[0] == 1
    assert movies["weighted_rating"].notna().all()
    assert "heist" in movies.loc[movies.movieId == 2, "tags"].iloc[0]


# ---------------------------------------------------------------- similarity
def _cluster_of(catalog_rec, info_cluster, movie_id):
    return info_cluster.get(movie_id)


def test_similar_movies_exclude_self_and_are_sorted(trained):
    rec = trained["rec"]
    out = rec.similar_to(1, n=10)
    assert len(out) == 10
    assert all(r["movie_id"] != 1 for r in out)
    scores = [r["score"] for r in out]
    assert scores == sorted(scores, reverse=True)
    assert all(0 < s <= 1.0001 for s in scores)
    assert all(r["reason"] for r in out)


def test_similar_movies_share_genres_with_query(trained):
    rec, catalog = trained["rec"], trained["catalog"]
    query = catalog.get(2)      # a "space" movie
    top = rec.similar_to(2, n=5)
    for r in top:
        assert set(catalog.get(r["movie_id"])["genres"]) & set(query["genres"])


def test_cosine_matches_manual_calculation(trained):
    rec = trained["rec"]
    a, b = rec.matrix[0].toarray().ravel(), rec.matrix[5].toarray().ravel()
    manual = a @ b / (np.linalg.norm(a) * np.linalg.norm(b))
    assert rec._similarity_row(0)[5] == pytest.approx(manual, abs=1e-5)


def test_unknown_movie_raises(trained):
    with pytest.raises(KeyError):
        trained["rec"].similar_to(123456)


def test_movie_without_features_has_no_similar_results(trained):
    assert trained["rec"].similar_to(901, n=5) == []   # "Bare Title": no genres, no tags


# ---------------------------------------------------------------- personalisation
def test_rating_weight_and_interactions():
    assert rating_weight(2.0) == 0.0
    assert rating_weight(5.0) == pytest.approx(1.0)
    assert rating_weight(3.5) == pytest.approx(0.4)
    weights, kinds = build_interactions(liked=[1], ratings={1: 5.0, 2: 4.0, 3: 1.0}, watchlist=[4, 2])
    assert weights[1] == 1.0 and kinds[1] == "liked"
    assert kinds[2] == "rated" and 3 not in weights
    assert weights[4] == pytest.approx(0.3)


def test_personalised_recommendations_follow_taste_and_skip_seen(trained):
    rec, catalog = trained["rec"], trained["catalog"]
    horror_ids = [m["id"] for m in catalog.query(genres=["Horror"], per_page=60)["items"]][:3]
    weights, kinds = build_interactions(liked=horror_ids)
    out = rec.recommend(weights, kinds, n=8, min_votes=1)
    assert out["strategy"] == "personalized"
    ids = [i["movie_id"] for i in out["items"]]
    assert not set(ids) & set(horror_ids)
    share = np.mean([("Horror" in catalog.get(i)["genres"]) or ("Thriller" in catalog.get(i)["genres"]) for i in ids])
    assert share >= 0.75
    assert all(i["reason"].startswith("Because you liked") for i in out["items"])


def test_genre_only_profile(trained):
    out = trained["rec"].recommend({}, {}, genres=["Animation"], n=5, min_votes=1)
    assert out["strategy"] == "personalized"
    cat = trained["catalog"]
    assert all("Animation" in cat.get(i["movie_id"])["genres"] or "Children" in cat.get(i["movie_id"])["genres"] or "Fantasy" in cat.get(i["movie_id"])["genres"] for i in out["items"])
    assert out["items"][0]["reason"].startswith("Matches your favourite genres")


def test_cold_start_falls_back_to_popular_and_says_so(trained):
    out = trained["rec"].recommend({}, {}, [], n=5)
    assert out["strategy"] == "popular_fallback"
    assert len(out["items"]) == 5 and out["items"][0]["score"] is None


def test_exclude_ids_respected(trained):
    rec = trained["rec"]
    base = rec.recommend({1: 1.0}, {1: "liked"}, n=5, min_votes=1)["items"]
    banned = base[0]["movie_id"]
    again = rec.recommend({1: 1.0}, {1: "liked"}, n=5, min_votes=1, exclude_ids=[banned])["items"]
    assert banned not in [i["movie_id"] for i in again]


# ---------------------------------------------------------------- evaluation
def test_precision_recall_known_values():
    rec = [1, 2, 3, 4, 5]
    relevant = {2, 5, 9}
    assert precision_at_k(rec, relevant, 5) == pytest.approx(2 / 5)
    assert recall_at_k(rec, relevant, 5) == pytest.approx(2 / 3)
    assert precision_at_k(rec, relevant, 2) == pytest.approx(1 / 2)
    assert recall_at_k(rec, set(), 5) == 0.0


def test_diversity_bounds(trained):
    rec = trained["rec"]
    same = intra_list_diversity(rec.matrix, [0, 0])
    assert same == pytest.approx(0.0, abs=1e-5)
    assert 0 <= intra_list_diversity(rec.matrix, [0, 20, 40, 60]) <= 1.0001


def test_evaluate_users_returns_consistent_structure(trained, dataset_dir):
    data = prepare(dataset_dir)
    report = evaluate_users(trained["rec"], data.ratings, k_values=(5, 10), min_liked=8, seed=1)
    assert report["users_evaluated"] > 0
    for name in ("content_only", "content_plus_quality", "popularity_baseline", "random_baseline"):
        for k in ("@5", "@10"):
            m = report["methods"][name]["metrics"][k]
            assert 0 <= m["precision"] <= 1 and 0 <= m["recall"] <= 1
    # same seed -> identical numbers (no hidden randomness)
    again = evaluate_users(trained["rec"], data.ratings, k_values=(5, 10), min_liked=8, seed=1)
    assert again == report


def test_model_is_reproducible(tmp_path):
    from ml.train_model import train
    make_dataset(tmp_path / "d", seed=3)
    a = train(tmp_path / "d", tmp_path / "a1", verbose=False)
    b = train(tmp_path / "d", tmp_path / "a2", verbose=False)
    assert (a["matrix"] != b["matrix"]).nnz == 0
