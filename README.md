# CineMatch: Discover Movies That Match Your Taste

CineMatch is a movie recommendation web app built as a Computer Science and AI college project.
It recommends movies with a **real content-based machine-learning engine**: TF-IDF vectors built from
movie genres and tags (plus overviews/keywords when available), ranked with **cosine similarity**.
Nothing is random or hard-coded.

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, vanilla JavaScript (ES modules), Chart.js (bundled, works offline) |
| Backend | Python 3.12, Flask, Flask-SQLAlchemy, Flask-Login, Werkzeug password hashing |
| Machine learning | Pandas, NumPy, SciPy, scikit-learn (`TfidfVectorizer`, cosine similarity) |
| Database | SQLite (created automatically) |
| Data | MovieLens Latest Small (GroupLens). TMDB is optional |

## Quick start on Windows (Command Prompt)

You need **Python 3.12** with "Add python.exe to PATH" ticked, and an internet connection for the first run.

```bat
cd path\to\CineMatch
setup.bat
run.bat
```

Then open **http://127.0.0.1:5000** in your browser.

* `setup.bat` creates a virtual environment, installs the packages with `python -m pip` (not `pip.exe`, so it
  works with Windows Device Guard restrictions), downloads the MovieLens dataset, and trains the model.
* `run.bat` runs setup automatically on the first run, then starts the server. Leave the window open while you use the app.
  Press `Ctrl+C` to stop it.

### Doing it by hand (if you prefer, or if a script fails)

```bat
cd path\to\CineMatch
python -m venv venv
venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python data\download_data.py
python -m ml.train_model
python app.py
```

If `venv\Scripts\activate.bat` is blocked on your machine, skip the venv and run the same `python -m pip ...`
commands with your system Python.

## Dataset

The MovieLens files are **not bundled** (GroupLens licence: free for education, no redistribution).
`python data\download_data.py` downloads them for you. Manual alternative:

1. Open https://grouplens.org/datasets/movielens/latest/ and download **ml-latest-small.zip**.
2. Copy `movies.csv`, `ratings.csv`, `tags.csv` and `links.csv` into the `data` folder.

If the files are missing, the app still starts and shows a page explaining exactly what to do.

## Optional: posters and descriptions from TMDB

CineMatch works fully without TMDB. Without it, movies show generated poster placeholders and have no plot
summary (MovieLens does not contain plot summaries, and CineMatch never invents them).

1. Create a free account at https://www.themoviedb.org and request an API key (Settings > API).
2. Copy `.env.example` to `.env` and set `TMDB_API_KEY=your_key`.
3. Run `python -m ml.tmdb_enrich` (about 10 to 15 minutes for all movies; use `--limit 500` to try it out).
4. Restart CineMatch. It detects the new data, retrains, and now also uses overviews and keywords as features.

This feature needs your own key and internet access. It was written against TMDB's public API documentation but
could not be exercised in the build environment, so test it with `--limit 20` first.

## Using the app

| Page | What you can do |
|---|---|
| Home | Search with autocomplete, featured film with its closest matches, trending / popular / top-rated rows, genre browsing, personal picks |
| Explore | Title search, genre, year range, minimum rating, sorting, pagination (filters are kept in the URL) |
| Movie details | Genres, tags, ratings, like, watchlist, rate 1 to 5 stars, "Movies like this" Top 5/10/20 with reasons |
| Recommendations | (1) similar to a chosen movie, (2) taste profile from favourite genres and liked movies, with scores and reasons |
| Dashboard | Personalised picks, activity chart, genre chart, favourite genres editor, liked, watchlist, recently viewed |
| Watchlist | Add, remove, mark as watched / not watched, filter |

Create an account with **Create account** (no email is sent; data stays in `instance/cinematch.db`).

## How the recommendation engine works (short version)

1. **Clean**: drop broken rows and duplicates, merge duplicate titles, fix titles like `Matrix, The (1999)`, clean tags.
2. **Features**: one text "soup" per movie: genre tokens (weighted x2) + user tags + (optional) TMDB keywords and overview.
3. **TF-IDF**: `TfidfVectorizer` turns each soup into a sparse vector; rare, informative words weigh more.
4. **Cosine similarity**: with L2-normalised vectors, `similarity(a, b) = a . b`.
5. **Similar movies**: rank all movies by similarity to the chosen one (self excluded), ties broken by popularity.
6. **Personalised**: build a taste profile `p = sum(weight_i * vector_i)` from likes (1.0), ratings (3.5 stars = 0.4 up to 5 stars = 1.0),
   watchlist (0.3) and favourite genres, then score movies with `0.9 * cosine + 0.1 * quality`, where quality is a
   Bayesian-shrunk average rating. Movies you already know are excluded.
7. **Explanations**: each result lists the genres/tags that contributed most, or the liked movie it is closest to.

This is **content-based filtering**. It does not use other users' ratings to make recommendations
(collaborative filtering is listed as future work). User ratings are used only for rating statistics,
for the quality prior, and for evaluation.

Full explanation with formulas: `docs/PROJECT_REPORT.md`.

## Evaluation

```bat
python -m ml.evaluation
```

Computes Precision@K and Recall@K (K = 5, 10, 20) with a hidden-liked-movies protocol, compares with popularity and
random baselines, and reports list diversity and catalogue coverage. The results are written to
`reports\evaluation_results.json` and **come only from what the script computes on your data**. No numbers are
hard-coded anywhere. Read the limitations it prints before quoting results.

## Tests

```bat
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The 57 tests use a small **synthetic** MovieLens-format dataset generated by `tests/synthetic_data.py`
(including deliberately dirty rows), so they run without a download. They check cleaning, TF-IDF and cosine maths,
recommendation behaviour, evaluation metrics, database constraints, authentication, CSRF protection and every API endpoint.
They do not measure recommendation quality on real data. Use `ml.evaluation` for that.

## Project structure

```
CineMatch/
  app.py                  Flask application factory, CSRF, error handlers, security headers
  config.py               Settings (works without any configuration; optional .env)
  requirements.txt        Runtime packages          requirements-dev.txt  + pytest
  setup.bat / run.bat     Windows setup and start scripts
  data/                   download_data.py; MovieLens CSVs go here (not bundled)
  ml/
    preprocessing.py      load, clean, merge duplicates, rating statistics, text soup
    train_model.py        fit TF-IDF, save/load the model (data/processed/)
    recommendation.py     Recommender: similar movies, taste profile, explanations
    catalog.py            search, filters, sorting, pagination, home sections
    service.py            loads or trains the model for the web app
    evaluation.py         Precision@K, Recall@K, diversity, coverage, baselines
    tmdb_enrich.py        optional TMDB download
  models/database_models.py   User, Movie, UserPreferences, LikedMovie, WatchlistItem, MovieRating, RecentlyViewed
  database/database.py        SQLAlchemy setup, SQLite foreign keys, auto-creation
  routes/                 auth.py, movies.py, recommendations.py, user.py (+ shared helpers)
  templates/              Jinja pages (home, explore, details, recommendations, dashboard, watchlist, auth, errors)
  static/                 css/style.css, js/ (ES modules + bundled Chart.js), fonts/ (bundled), images/ (logo)
  tests/                  pytest suite and synthetic data generator
  docs/                   PROJECT_REPORT.md, VIVA_QUESTIONS.md, PRESENTATION_OUTLINE.md
```

## API overview

All data endpoints return JSON. State-changing requests need the CSRF token (`X-CSRF-Token` header, from `GET /api/csrf`).

| Method and path | Purpose | Auth |
|---|---|---|
| `POST /register`, `POST /login`, `POST /logout` | Account handling (forms or JSON) | no |
| `GET /api/home` | Featured, trending, popular, top-rated, genres | no |
| `GET /api/movies` | Browse: `q, genre, year_from, year_to, min_rating, sort, order, page, per_page` | no |
| `GET /api/movies/search?q=` | Title autocomplete | no |
| `GET /api/movies/<id>` | Movie details (+ your like/watchlist/rating state) | no |
| `GET /api/recommendations/<id>?n=` | Similar movies (TF-IDF + cosine) | no |
| `POST /api/recommendations/personalized` | Taste-profile recommendations `{genres, movie_ids, n, use_profile}` | optional |
| `GET/POST /api/watchlist`, `DELETE/PATCH /api/watchlist/<id>` | Watchlist, mark watched | yes |
| `POST/DELETE /api/like/<id>` | Like / unlike | yes |
| `POST/DELETE /api/ratings/<id>` | Rate 0.5 to 5 / clear | yes |
| `GET /api/profile`, `POST /api/preferences` | Profile summary, favourite genres | yes |

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognised | Reinstall Python 3.12 and tick "Add python.exe to PATH"; reopen Command Prompt |
| `pip.exe` blocked by Device Guard | Always use `python -m pip ...` (the scripts already do) |
| Page says "CineMatch needs its movie data" | Run `python data\download_data.py` or copy the four CSVs into `data\`, restart |
| Download fails (firewall / offline) | Download the zip manually (see Dataset) |
| Port 5000 already in use | Close the other program, or change the port at the bottom of `app.py` |
| Changed the data and want a fresh model | Delete `data\processed` and restart (it also retrains automatically when the CSVs change) |
| Want to reset all accounts | Stop the app and delete `instance\cinematch.db` |

## Known limitations

* Content-based filtering with genres and tags only: many movies share identical genre sets, and only a minority of
  MovieLens movies have tags, so similarity is coarse for them (TMDB enrichment helps).
* MovieLens Latest Small is a small, older snapshot (ratings up to 2018): newer films are absent.
* Flask's development server is used (fine for a demo, not for production). No rate limiting, e-mail verification or password reset.
* The "trending" row means "most ratings in the last year of the dataset's own timeline", not live trends.

## Credits and licences

* Movie data: F. Maxwell Harper and Joseph A. Konstan. The MovieLens Datasets: History and Context. ACM TiiS 5(4), 2015. https://doi.org/10.1145/2827872
* Chart.js (MIT), Bricolage Grotesque and Figtree fonts (SIL OFL): bundled under `static/`, licence files included.
* This product uses the TMDB API (only if you enable the optional step) but is not endorsed or certified by TMDB.
* The CineMatch logo is original artwork made for this project.
