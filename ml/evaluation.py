"""Offline evaluation of the recommender: Precision@K, Recall@K, diversity and coverage.

    python -m ml.evaluation                 # prints a table and writes reports/evaluation_results.json
    python -m ml.evaluation --k 5 10 20 --seed 7

Protocol (leave-some-out, per user)
-----------------------------------
1. "Liked" = a movie the user rated >= 4.0 (MovieLens has explicit ratings only, no real watch logs).
2. Only users with at least `--min-liked` liked movies are evaluated.
3. The user's liked movies are shuffled (fixed seed). 20% are HIDDEN as the test set; the other 80%
   build the taste profile (weighted by rating, the same code the web app uses).
4. Movies the user rated but that are not in the test set are excluded from the candidates.
5. We rank all remaining candidates and look at the top K:
       Precision@K = hits / K          Recall@K = hits / |test set|
   where a hit is a hidden liked movie that shows up in the top K.
6. The same users/splits are used for baselines so the numbers can be compared fairly:
   popularity (most-rated movies) and random.

Every number printed is computed by this script from the data on disk. Nothing is hard-coded.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ml.preprocessing import prepare
from ml.recommendation import Recommender, rating_weight
from ml.train_model import DEFAULT_ARTIFACT_DIR, DEFAULT_DATA_DIR, load_artifacts, train

LIMITATIONS = [
    "Offline evaluation measures agreement with past ratings, not real user satisfaction.",
    "'Liked' is defined as rating >= 4.0; users never saw our recommendations, so unrated movies "
    "that would have been enjoyed count as misses.",
    "Popular movies get more ratings, so hidden test items are biased toward popular titles; this "
    "favours the popularity baseline.",
    "Content-based filtering with genres/tags only has limited signal: many movies share identical "
    "genre sets and only a minority have user tags.",
    "Results depend on the random split (seed) and on the dataset version; with few eligible users "
    "differences between methods may not be statistically significant.",
]


# ----------------------------------------------------------------------------- metric functions
def precision_at_k(recommended: list, relevant: set, k: int) -> float:
    if k <= 0:
        return 0.0
    return len(set(recommended[:k]) & relevant) / k


def recall_at_k(recommended: list, relevant: set, k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(recommended[:k]) & relevant) / len(relevant)


def intra_list_diversity(matrix, positions) -> float:
    """Mean pairwise (1 - cosine) inside one list. 0 = all alike, 1 = nothing in common."""
    positions = list(positions)
    if len(positions) < 2:
        return float("nan")
    sims = (matrix[positions] @ matrix[positions].T).toarray()
    n = len(positions)
    off_diagonal = (sims.sum() - np.trace(sims)) / (n * (n - 1))
    return float(1.0 - off_diagonal)


# ----------------------------------------------------------------------------- experiments
def evaluate_users(
    rec: Recommender,
    ratings: pd.DataFrame,
    k_values=(5, 10, 20),
    min_liked: int = 10,
    like_threshold: float = 4.0,
    test_fraction: float = 0.2,
    seed: int = 42,
    min_votes: int = 5,
    quality_weight: float = 0.1,
    max_users: int | None = None,
) -> dict:
    rng = np.random.default_rng(seed)
    k_max = max(k_values)
    ratings = ratings[ratings["movieId"].isin(rec.id_to_pos)]
    methods = {"content_only": {}, "content_plus_quality": {}, "popularity_baseline": {}, "random_baseline": {}}
    acc = {m: {k: {"p": [], "r": []} for k in k_values} for m in methods}
    diversity = {m: [] for m in methods}
    covered = {m: set() for m in methods}
    n_users = 0

    for user_id, group in ratings.groupby("userId"):
        liked = group.loc[group["rating"] >= like_threshold]
        if len(liked) < min_liked:
            continue
        if max_users is not None and n_users >= max_users:
            break
        liked_ids = liked["movieId"].to_numpy()
        shuffled = rng.permutation(liked_ids)
        n_test = max(1, int(round(len(shuffled) * test_fraction)))
        test = {int(i) for i in shuffled[:n_test]}
        train_ids = [int(i) for i in shuffled[n_test:]]
        rating_of = dict(zip(group["movieId"], group["rating"]))
        weights = {i: rating_weight(rating_of[i]) for i in train_ids}
        # everything the user rated, except the hidden test items, is "already seen"
        exclude_ids = [int(i) for i in group["movieId"] if int(i) not in test]
        exclude_pos = [rec.id_to_pos[i] for i in exclude_ids]

        lists = {}
        for name, qw in (("content_only", 0.0), ("content_plus_quality", quality_weight)):
            top, _ = rec.rank_for_profile(weights, None, k_max, min_votes, qw, exclude_ids)
            lists[name] = [int(rec.ids[p]) for p in top]
            lists[name + "_pos"] = list(top)
        pop_top = rec._rank(rec.votes + 1.0, k_max, exclude=exclude_pos, min_votes=min_votes)
        lists["popularity_baseline"] = [int(rec.ids[p]) for p in pop_top]
        lists["popularity_baseline_pos"] = list(pop_top)
        rand_scores = rng.random(len(rec.ids)) + 1e-9
        rand_top = rec._rank(rand_scores, k_max, exclude=exclude_pos, min_votes=min_votes)
        lists["random_baseline"] = [int(rec.ids[p]) for p in rand_top]
        lists["random_baseline_pos"] = list(rand_top)

        for name in methods:
            for k in k_values:
                acc[name][k]["p"].append(precision_at_k(lists[name], test, k))
                acc[name][k]["r"].append(recall_at_k(lists[name], test, k))
            div = intra_list_diversity(rec.matrix, lists[name + "_pos"][:10])
            if not np.isnan(div):
                diversity[name].append(div)
            covered[name].update(lists[name + "_pos"][:10])
        n_users += 1

    results = {}
    for name in methods:
        results[name] = {
            "metrics": {
                f"@{k}": {
                    "precision": float(np.mean(acc[name][k]["p"])) if n_users else None,
                    "recall": float(np.mean(acc[name][k]["r"])) if n_users else None,
                }
                for k in k_values
            },
            "mean_intra_list_diversity@10": float(np.mean(diversity[name])) if diversity[name] else None,
            "catalogue_coverage@10": len(covered[name]) / len(rec.ids),
        }
    return {"users_evaluated": n_users, "methods": results}


def genre_consistency(rec: Recommender, k: int = 10, sample: int = 300, seed: int = 42) -> dict:
    """Intrinsic sanity check for 'similar movies': what fraction of the top-k share at least one
    genre with the query movie? (Weak but interpretable; it does not need any user data.)"""
    rng = np.random.default_rng(seed)
    candidates = [p for p, g in enumerate(rec.genre_lists) if g and rec.votes[p] >= 5]
    if not candidates:
        return {"movies_sampled": 0, "mean_genre_overlap_rate@%d" % k: None}
    chosen = rng.choice(candidates, size=min(sample, len(candidates)), replace=False)
    rates = []
    for pos in chosen:
        similar = rec.similar_to(int(rec.ids[pos]), n=k)
        if not similar:
            continue
        query_genres = set(rec.genre_lists[pos])
        hits = sum(bool(query_genres & set(rec.genre_lists[rec.id_to_pos[s["movie_id"]]])) for s in similar)
        rates.append(hits / len(similar))
    return {"movies_sampled": len(rates), f"mean_genre_overlap_rate@{k}": float(np.mean(rates)) if rates else None}


def run(data_dir, artifact_dir, k_values, seed, min_liked, output) -> dict:
    prepared = prepare(data_dir)
    artifacts = load_artifacts(artifact_dir) or train(data_dir, artifact_dir, verbose=False)
    rec = Recommender(artifacts["movies"], artifacts["vectorizer"], artifacts["matrix"])
    report = {
        "dataset": {k: prepared.stats[k] for k in ("n_movies", "n_ratings", "n_users")},
        "settings": {"k_values": list(k_values), "seed": seed, "min_liked": min_liked, "like_threshold": 4.0,
                     "test_fraction": 0.2, "min_votes": 5, "quality_weight": 0.1},
        "personalised_recommendations": evaluate_users(rec, prepared.ratings, k_values, min_liked, seed=seed),
        "similar_movies_check": genre_consistency(rec, seed=seed),
        "limitations": LIMITATIONS,
    }
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def print_report(report: dict) -> None:
    pr = report["personalised_recommendations"]
    print(f"\nUsers evaluated: {pr['users_evaluated']}  (dataset: {report['dataset']})")
    ks = report["settings"]["k_values"]
    header = f"{'method':<24}" + "".join(f"P@{k:<7}R@{k:<7}" for k in ks) + "diversity@10  coverage@10"
    print(header)
    for name, res in pr["methods"].items():
        cells = ""
        for k in ks:
            m = res["metrics"][f"@{k}"]
            cells += f"{m['precision']:<9.4f}{m['recall']:<9.4f}" if m["precision"] is not None else f"{'n/a':<9}{'n/a':<9}"
        div = res["mean_intra_list_diversity@10"]
        print(f"{name:<24}{cells}{(f'{div:.3f}' if div is not None else 'n/a'):<14}{res['catalogue_coverage@10']:.3f}")
    print("\nSimilar-movie genre check:", report["similar_movies_check"])
    print("\nLimitations:")
    for line in report["limitations"]:
        print(" -", line)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the CineMatch recommender")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--artifact-dir", default=str(DEFAULT_ARTIFACT_DIR))
    parser.add_argument("--k", type=int, nargs="+", default=[5, 10, 20])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-liked", type=int, default=10)
    parser.add_argument("--output", default=str(Path(__file__).resolve().parent.parent / "reports" / "evaluation_results.json"))
    args = parser.parse_args()
    try:
        report = run(args.data_dir, args.artifact_dir, args.k, args.seed, args.min_liked, args.output)
    except FileNotFoundError as exc:
        raise SystemExit(f"ERROR: {exc}")
    print_report(report)
    print("\nSaved", args.output)


if __name__ == "__main__":
    main()
