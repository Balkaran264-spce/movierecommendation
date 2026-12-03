# CineMatch: Intelligent Movie Recommendation System
### Project report (college project, Computer Science and Artificial Intelligence)

> **How to use this document.** It is written to match the code in this repository. Sections 22 (results and
> screenshots) and parts of 21 contain **fill-in blocks** that you complete by running the project on your own
> machine. No experimental numbers or screenshots are included on purpose: they must come from *your* run on
> the real MovieLens data. Diagrams use Mermaid (VS Code: install "Markdown Preview Mermaid Support", or paste
> the code into https://mermaid.live to export an image for your report).

---

## 1. Project Abstract

CineMatch is a web application that recommends movies using content-based machine learning. Every movie in the
MovieLens Latest Small dataset is converted into a numerical vector by applying TF-IDF to its genres and user-supplied
tags (and, optionally, plot overviews and keywords from TMDB). The similarity between two movies is the cosine of the
angle between their vectors. Given a movie the user likes, CineMatch ranks all other movies by similarity; given a
user's likes, ratings, watchlist and favourite genres it builds a weighted taste profile and ranks movies against it.
Each recommendation comes with a human-readable reason. The system is a complete full-stack application
(Flask, SQLite, vanilla JavaScript) with user accounts, watchlists, a dashboard, and an evaluation script that measures
Precision@K and Recall@K against popularity and random baselines.

## 2. Introduction

Streaming services host more titles than anyone can browse. Recommender systems reduce this overload by predicting what
a person will enjoy. Two main families exist: **content-based filtering** (recommend items whose *attributes* resemble
what the user liked) and **collaborative filtering** (recommend what *similar users* liked). CineMatch implements
content-based filtering as its primary algorithm because it is explainable, works for new users with a single liked
movie (cold start for users), and demonstrates text vectorisation clearly.

## 3. Problem Statement

Given a catalogue of movies with textual metadata, and a user who provides some signals of taste (a chosen movie,
favourite genres, likes, ratings, saved movies), produce a ranked list of movies the user is likely to enjoy, explain
why each was recommended, and deliver it through a usable web interface.

## 4. Project Objectives

1. Build a genuine content-based recommender using TF-IDF and cosine similarity on real data.
2. Support both "similar to this movie" and "personalised for me" recommendations.
3. Provide accounts, preferences, likes, ratings, watchlist and a dashboard.
4. Evaluate the recommender with Precision@K and Recall@K and be honest about the limitations.
5. Build a responsive, accessible, original cinematic interface.
6. Keep the system free to run locally with no paid service and no mandatory API key.

## 5. Scope of the Project

**In scope:** content-based recommendations, search and filtering, authentication, personalisation from explicit
feedback, offline evaluation, optional TMDB enrichment.
**Out of scope:** collaborative filtering as the primary method, real-time streaming, payments, a mobile app,
production deployment, recommendation of movies released after the dataset snapshot.

## 6. Existing System

Typical platforms (streaming services, review sites) mix collaborative filtering, content features and business rules,
trained on enormous interaction logs. They are accurate but opaque, need large amounts of data, and are not available
for study. Simple student projects often display "popular" or random movies, or compute similarity on a single genre
column without explaining the method.

## 7. Proposed System

CineMatch combines several text signals into one vector per movie and ranks by cosine similarity. It adds
(a) a weighted user taste profile, (b) a small quality prior so well-rated movies edge ahead of equal matches,
(c) explanations built from the terms that actually produced the match, and (d) an honest offline evaluation harness.

## 8. Technology Stack

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Standard for data science |
| Web | Flask, Flask-Login, Flask-SQLAlchemy | Small, easy to explain in a viva |
| ML | Pandas, NumPy, SciPy, scikit-learn | `TfidfVectorizer`, sparse matrices |
| DB | SQLite | Zero setup, a single file |
| Frontend | HTML5, CSS3, vanilla JS (ES modules) | No build step; required by the brief |
| Charts | Chart.js (bundled) | Works offline |
| Data | MovieLens Latest Small (GroupLens) | Standard research dataset |
| Optional | TMDB API | Overviews, keywords, posters |

## 9. System Requirements

**Hardware:** any laptop; about 300 MB RAM for the app; under 100 MB disk.
**Software:** Windows 10/11 (also works on macOS/Linux), Python 3.12, a modern browser (Chrome, Edge, Firefox, Safari),
internet for the first-time install and dataset download.
**Python packages:** see `requirements.txt` (Flask, Flask-SQLAlchemy, Flask-Login, pandas, numpy, scikit-learn, scipy, joblib).

## 10. System Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[HTML / CSS / JS pages]
  end
  subgraph Flask["Flask application (app.py)"]
    R[routes: auth, movies, recommendations, user]
    CAT[Catalog: search, filters, sorting]
    REC[Recommender: TF-IDF matrix + cosine]
  end
  DB[(SQLite: users, likes, watchlist, ratings, preferences)]
  ART[(data/processed: movies table + vectorizer + sparse matrix)]
  CSV[(MovieLens CSV files)]
  TM[TMDB API - optional]

  UI <-- JSON / HTML --> R
  R --> CAT
  R --> REC
  R <--> DB
  CSV --> PRE[preprocessing.py]
  TM -.-> PRE
  PRE --> TRN[train_model.py]
  TRN --> ART
  ART --> CAT
  ART --> REC
```

**Two phases.** *Offline/first start:* load CSVs, clean, build text, fit TF-IDF, save to `data/processed`. The app retrains
automatically if the CSVs change (a fingerprint of file sizes and timestamps is stored). *Online:* the app loads the
saved model and answers each request with one sparse matrix-vector product.

**Layers.** `ml/` knows nothing about Flask (testable on its own); `routes/` validates input and calls `ml/` and the
database; the JavaScript only talks to JSON endpoints.

## 11. Data Flow Diagram

```mermaid
flowchart TD
  U([User]) -->|1. picks a movie, genres or likes| W[Web page]
  W -->|2. HTTP request, CSRF token| F[Flask route]
  F -->|3. validate input| F
  F -->|4a. read likes, ratings, watchlist| D[(SQLite)]
  F -->|4b. build taste profile weights| E[Recommender]
  E -->|5. profile . TF-IDF matrix = scores| E
  E -->|6. rank, exclude seen, explain| F
  F -->|7. attach movie details| C[Catalog]
  C -->|8. JSON list with match % and reason| W
  W -->|9. render cards| U
```

## 12. Use Case Diagram

```mermaid
flowchart LR
  V([Visitor])
  M([Registered user])
  M -. is a .-> V
  subgraph CineMatch
    UC1(Browse and search movies)
    UC2(View movie details)
    UC3(Get similar movies)
    UC4(Get recommendations from genres or picks)
    UC5(Register / sign in / sign out)
    UC6(Like a movie)
    UC7(Rate a movie)
    UC8(Manage watchlist and mark watched)
    UC9(Save favourite genres)
    UC10(View dashboard and charts)
    UC11(Get personalised recommendations from saved activity)
  end
  V --> UC1 & UC2 & UC3 & UC4 & UC5
  M --> UC6 & UC7 & UC8 & UC9 & UC10 & UC11
```

## 13. Database ER Diagram

```mermaid
erDiagram
  USERS ||--o| USER_PREFERENCES : has
  USERS ||--o{ LIKED_MOVIES : likes
  USERS ||--o{ WATCHLIST : saves
  USERS ||--o{ MOVIE_RATINGS : rates
  USERS ||--o{ RECENTLY_VIEWED : views
  MOVIES ||--o{ LIKED_MOVIES : "liked in"
  MOVIES ||--o{ WATCHLIST : "saved in"
  MOVIES ||--o{ MOVIE_RATINGS : "rated in"
  MOVIES ||--o{ RECENTLY_VIEWED : "viewed in"
  USERS { int id PK; string username; string email UK; string password_hash; datetime created_at }
  MOVIES { int movie_id PK; string title; int year; string genres; float avg_rating; int rating_count }
  USER_PREFERENCES { int id PK; int user_id FK_UK; json favorite_genres; datetime updated_at }
  LIKED_MOVIES { int id PK; int user_id FK; int movie_id FK; datetime created_at }
  WATCHLIST { int id PK; int user_id FK; int movie_id FK; bool watched; datetime added_at; datetime watched_at }
  MOVIE_RATINGS { int id PK; int user_id FK; int movie_id FK; float rating; datetime rated_at }
  RECENTLY_VIEWED { int id PK; int user_id FK; int movie_id FK; datetime viewed_at }
```

Integrity rules (enforced by the database, tested in `tests/test_database.py`): unique `(user, movie)` pairs on likes,
watchlist, ratings and recently viewed; rating between 0.5 and 5; usernames unique ignoring case; emails unique;
foreign keys switched on for SQLite (`PRAGMA foreign_keys=ON`); deleting a user cascades to all their data.
The `movies` table is a mirror of the catalogue keys, filled automatically at start so that foreign keys can be real.

## 14. Dataset Description

**MovieLens Latest Small** (GroupLens Research, University of Minnesota). According to the dataset's own README it
contains roughly 100,000 ratings and 3,600 tag applications for about 9,700 movies from 610 users (March 1996 to
September 2018). *Verify these figures against the output of your own run; the training command prints the counts.*

| File | Columns | Use in CineMatch |
|---|---|---|
| movies.csv | movieId, title (with year), genres separated by `\|` | catalogue, genre features |
| ratings.csv | userId, movieId, rating 0.5 to 5, timestamp | rating statistics, trending, evaluation |
| tags.csv | userId, movieId, tag, timestamp | text features |
| links.csv | movieId, imdbId, tmdbId | lookup key for optional TMDB enrichment |

Important facts that shape the design: MovieLens contains **no plot summaries, keywords or posters**; only a minority of
movies have tags; many movies share the same genre set; ratings are explicit (1 to 5 stars), not watch logs.

## 15. Data Preprocessing

Implemented in `ml/preprocessing.py` and covered by tests.

1. **Loading and validation**: the four CSVs are read; missing files or columns raise a clear error.
2. **Missing values**: rows without movieId/title are dropped; ratings without a value are dropped; missing tags dropped.
3. **Duplicates**: duplicate movie ids dropped; duplicate *(user, movie)* ratings keep the latest; movies sharing the same
   title and year under different ids are merged (the id with most ratings is kept and the other's ratings are re-pointed).
4. **Invalid values**: ratings outside 0.5 to 5 are dropped; ratings of unknown movies are dropped.
5. **Titles**: `Matrix, The (1999)` becomes title `The Matrix`, year `1999`.
6. **Genres**: split on `|`, de-duplicated, `(no genres listed)` becomes an empty list.
7. **Tags**: lower-cased, punctuation removed, trimmed, very short/long tags dropped; the 20 most frequent per movie are kept.
8. **Statistics**: average rating, rating count, an IMDb-style *weighted rating*
   `WR = v/(v+m) * R + m/(v+m) * C` (R = movie average, v = its number of ratings, C = global mean, m = a minimum-votes
   threshold: the 80th percentile of rating counts, at least 5), and the number of ratings in the last year of the data
   (for "trending"). The weighted rating stops a movie with a single 5-star vote from outranking a well-established favourite.

## 16. Machine Learning Methodology

**Type:** content-based filtering. Similarity is computed between *movie content vectors*; other users' ratings are not
used to generate recommendations.

**Feature text ("soup")** per movie = genre tokens repeated twice + tags + (optional) TMDB keywords + overview.
Genre tokens are prefixed (`genre_scifi`) so they never collide with ordinary words. The repetition is a simple
weighting choice that makes genres count more than a single tag word; it is a hyper-parameter, not a proven optimum.
Titles are deliberately *not* included, so similarity reflects content, not shared title words.

**Vectoriser:** `TfidfVectorizer(stop_words="english", min_df=2, sublinear_tf=True)` with L2 normalisation.

**Taste profile (personalised mode).** For each signal the user has given, a weight is assigned:

| Signal | Weight |
|---|---|
| Liked movie | 1.0 |
| Rating r >= 3.5 | (r - 2.5) / 2.5, i.e. 3.5 gives 0.4, 4 gives 0.6, 5 gives 1.0 |
| Rating below 3.5 | 0 (not used as a taste signal) |
| In watchlist (not yet watched) | 0.3 |
| Chosen favourite genres | a genre vector added with relative weight 0.5 |

If a movie has several signals, the strongest wins (likes win ties). The profile is
`p = normalise( sum_i w_i * x_i ) + 0.5 * normalise(genre_vector)`, then normalised again.

**Scoring:** `score(m) = 0.9 * cos(p, x_m) + 0.1 * quality(m)` where `quality = weighted_rating / 5`; only movies with
`cos > 0` are candidates, so the quality prior can reorder related movies but never injects unrelated ones. Movies the
user already liked, rated, saved or watched are excluded; very rarely rated movies (fewer than 5 ratings) are skipped.
The 0.5 genre weight, the 0.1 quality weight and the minimum-votes threshold are **untuned defaults**: they are
reasonable starting points, and `ml/evaluation.py` can be used to compare settings.

**Cold start.** With no usable signal the API returns *popular* movies and labels the result `popular_fallback`; the
interface says so explicitly. It never presents popular movies as personalised.

## 17. TF-IDF Explanation

*Term frequency* asks "how often does this word occur in *this* movie?" *Inverse document frequency* asks "how rare is
the word across *all* movies?" A word that is frequent here but rare elsewhere (e.g. `heist`) identifies the movie;
a word that appears in many movies (e.g. `genre_drama`) says little.

scikit-learn's formulas (with default smoothing):

```
tf(t, d)    = 1 + ln(count of t in d)          (sublinear_tf=True)
idf(t)      = ln( (1 + N) / (1 + df(t)) ) + 1   N = number of movies, df = movies containing t
weight(t,d) = tf(t, d) * idf(t)
vector(d)   = weights divided by their Euclidean length (L2 normalisation)
```

**Worked example** (three toy movies, numbers produced by scikit-learn):

| Movie | Text |
|---|---|
| A | `genre_scifi genre_scifi genre_action genre_action space aliens` |
| B | `genre_scifi genre_scifi space robots` |
| C | `genre_romance genre_romance genre_drama genre_drama wedding` |

N = 3. Document frequencies: `genre_scifi` and `space` appear in 2 movies, so idf = ln(4/3) + 1 = **1.288**; words in one
movie (`aliens`, `robots`, `genre_action`, ...) get idf = ln(4/2) + 1 = **1.693**. After tf-idf and L2 normalisation:

| term | A | B | C |
|---|---|---|---|
| aliens | 0.405 | 0 | 0 |
| genre_action | 0.685 | 0 | 0 |
| genre_scifi | 0.521 | 0.716 | 0 |
| robots | 0 | 0.556 | 0 |
| space | 0.308 | 0.423 | 0 |
| (romance, drama, wedding) | 0 | 0 | 0.652, 0.652, 0.385 |

## 18. Cosine Similarity Explanation

```
cos(A, B) = (A . B) / (|A| * |B|)
```

It measures the angle between two vectors: 1 = same direction (identical content profile), 0 = nothing in common.
Because every vector is already normalised to length 1, the denominator is 1 and `cos(A, B) = A . B`.

Continuing the example: `cos(A, B) = 0.521*0.716 + 0.308*0.423 = 0.373 + 0.130 = 0.503`; `cos(A, C) = 0` (no shared
terms); so for movie A the engine recommends B (the only related movie). Cosine is preferred to Euclidean distance
because it ignores vector length: a movie with many tags and one with few tags but the same themes still match.

**Engineering note.** A full movie-by-movie similarity matrix for about 9,700 movies would hold roughly 94 million
numbers (about 380 MB as float32). CineMatch instead stores only the sparse TF-IDF matrix and computes the similarity row
for one movie on demand with a sparse product (milliseconds), keeping a small least-recently-used cache.
Results are ordered by score, with ties broken by popularity so output is deterministic.

## 19. Recommendation Workflow

**Similar movies** (`GET /api/recommendations/<id>?n=10`):
1. find the movie's row in the matrix; 2. compute cosine similarity to all movies; 3. exclude the movie itself and
zero-similarity movies; 4. sort (score, then popularity); 5. take the Top-N; 6. for each, list the genres and tag/keywords
with the largest weight products ("Shares genres Sci-Fi, Action"); 7. return JSON with the similarity as a percentage.

**Personalised** (`POST /api/recommendations/personalized`):
1. collect signals (from the request, plus the saved profile if signed in); 2. assign weights; 3. build the taste profile
vector; 4. score all movies; 5. blend with the quality prior; 6. exclude seen movies; 7. explain each result by the liked
movie it is closest to ("Because you liked X. Shares genres ...") or by matching genres; 8. fall back to popular movies
(clearly labelled) if there is no signal.

## 20. Implementation

| Module | Responsibility |
|---|---|
| `ml/preprocessing.py` | load, validate, clean, merge duplicates, statistics, text soup |
| `ml/train_model.py` | fit TF-IDF, save/load the model with a data fingerprint |
| `ml/recommendation.py` | `Recommender`: similarity, taste profile, ranking, explanations |
| `ml/catalog.py` | search, filter, sort, paginate, home sections |
| `ml/service.py` | load or train, build `Engine(catalog, recommender)` |
| `ml/evaluation.py` | Precision@K, Recall@K, baselines, diversity, coverage |
| `routes/*.py` | validation, authentication checks, JSON responses |
| `models/database_models.py`, `database/database.py` | ORM tables, SQLite foreign keys, auto-creation |
| `static/js/*.js` | API client, DOM-safe rendering, pages |

**Security measures implemented and tested:** password hashing (PBKDF2-SHA256 via Werkzeug); session cookies
(HttpOnly, SameSite=Lax); CSRF token on every state-changing request; input validation on every endpoint;
parameterised queries through SQLAlchemy; safe-redirect check on login; DOM built with `textContent` (no HTML injection);
Content-Security-Policy and other headers; generic login error message and equal-cost check for unknown users.
**Not implemented:** rate limiting, e-mail verification, password reset, HTTPS (development server).

## 21. Testing

Automated tests (`python -m pytest -q`, 57 tests) use a **synthetic** MovieLens-format dataset with deliberate dirty rows
(`tests/synthetic_data.py`). They verify:

* cleaning (titles, genres, tags, duplicates, invalid ratings), cosine against a manual calculation, ranking order, self-exclusion;
* personalised results follow the user's taste, exclude seen movies, fall back correctly;
* Precision@K / Recall@K against hand-computed values; diversity bounds; evaluation determinism;
* database constraints, cascades, foreign keys; every API endpoint including error codes, CSRF and authentication;
* graceful behaviour when the dataset is missing.

The development build was also driven through a real headless browser (registration, search, filters, likes, watchlist,
rating, both recommender tabs, dashboard charts, logout, and mobile/tablet widths) with no console errors. That check
used the synthetic data. **Tests on synthetic data prove the code behaves correctly; they say nothing about recommendation
quality on real data.**

> **Fill in after your own run on real data.** Date: ____ Python: ____  
> `python -m pytest -q` output: ____  
> Manual checklist (tick each): registration / login / logout / search / each filter / movie details / similar movies Top 5, 10, 20 /
> taste recommendations / like / rating / watchlist add, remove, watched / dashboard charts / phone-width layout.

## 22. Results and Screenshots

> **Run `python -m ml.evaluation` on the real dataset and paste its table here.** The script writes
> `reports/evaluation_results.json` and prints Precision@K, Recall@K (K = 5, 10, 20) for four methods: content only,
> content + quality prior, popularity baseline, random baseline; plus mean intra-list diversity, catalogue coverage and a
> genre-overlap check for similar-movie lists. *Do not edit or round the numbers to look better; explain them.*

Suggested way to discuss the numbers: (1) compare each content method with the popularity and random baselines;
(2) note that popularity is a strong baseline in MovieLens because test items are biased towards popular titles;
(3) discuss the diversity/coverage trade-off; (4) state the limitations printed by the script.

Screenshots to capture from your running app (store them in `docs/screenshots/` and reference them here):
home page with the featured film; explore page with a genre filter; movie details with "Movies like this";
recommendations (both tabs); dashboard with charts; watchlist; a phone-width view.

## 23. Limitations

* Genres and tags are a thin description of a film; many movies share identical genre sets, and most have no tags
  (TMDB overviews and keywords improve this).
* Content-based filtering cannot discover cross-genre taste that collaborative filtering finds, and tends to recommend
  "more of the same" (low serendipity).
* The dataset is a small snapshot ending in 2018; recent films are absent.
* Explicit 5-star ratings are used as "liked"; real viewing behaviour may differ.
* Offline evaluation is only a proxy for user satisfaction; unrated movies count as misses.
* Hyper-parameters (genre weight 2, profile weights, quality 0.1) were chosen by reasoning, not tuned.
* Development server, no rate limiting, no password reset or e-mail verification, no accessibility audit with real assistive technology.

## 24. Future Scope

Hybrid recommender (add item-based or matrix-factorisation collaborative filtering as a *separate* module and blend);
sentence-embedding features instead of TF-IDF; tuning the weights with cross-validation; negative feedback (dislikes);
diversity re-ranking (MMR); implicit signals (clicks); larger MovieLens versions; production deployment with a WSGI
server and PostgreSQL; accessibility audit; a user study to measure real satisfaction.

## 25. Conclusion

CineMatch demonstrates a complete, explainable machine-learning pipeline, from raw CSV files to a polished web
application. The recommender is a real TF-IDF and cosine-similarity engine whose behaviour is verified by automated
tests, whose reasoning is shown to the user, and whose quality can be measured honestly with the included evaluation
script. Its limitations are stated openly and point directly to the future work above.

## 26. References

1. Harper, F. M., and Konstan, J. A. (2015). The MovieLens Datasets: History and Context. *ACM Transactions on Interactive Intelligent Systems*, 5(4), Article 19. https://doi.org/10.1145/2827872
2. Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830.
3. Ricci, F., Rokach, L., and Shapira, B. (Eds.). *Recommender Systems Handbook*. Springer.
4. Manning, C. D., Raghavan, P., and Schutze, H. (2008). *Introduction to Information Retrieval*, chapters on tf-idf weighting and vector space scoring. Cambridge University Press (freely available online).
5. scikit-learn documentation: `TfidfVectorizer` and `cosine_similarity` (the exact idf formula and normalisation are documented there).
6. GroupLens Research, MovieLens Latest Small README (dataset description and licence).
7. Flask, Flask-SQLAlchemy and Flask-Login documentation.
8. The Movie Database (TMDB) API documentation (optional enrichment).

*(Check each reference against the original source before submitting; add the ones your department requires.)*
