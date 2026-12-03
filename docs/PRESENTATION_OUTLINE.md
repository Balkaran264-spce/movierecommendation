# CineMatch: Presentation Outline (12 slides, about 10 minutes + 3 minutes demo)

Keep slides visual and sparse; say the detail out loud.

1. **Title.** CineMatch: Discover Movies That Match Your Taste. Your name, course, guide, date. Logo.
2. **Problem.** Too many movies, too little time. One sentence on recommender systems and the three kinds
   (content-based, collaborative, hybrid). Say which one you built.
3. **Objectives.** Real ML engine, explainable results, full web app, honest evaluation, runs free and offline.
4. **Data.** MovieLens Latest Small: movies, ratings, tags, links. Show your own counts from `python -m ml.train_model`.
   Point out what is missing (no plot summaries) and that nothing is invented.
5. **Architecture.** Diagram from the report (section 10). Offline phase vs online phase. `ml/` separate from Flask.
6. **Preprocessing.** Before/after of one messy title (`Matrix, The (1999)`), duplicates merged, tags cleaned, weighted rating.
7. **TF-IDF.** Words that identify a movie score high. Show the 3-movie worked example table (report section 17).
8. **Cosine similarity.** The angle picture, formula, A vs B = 0.503 vs C = 0. Why cosine, not Euclidean.
9. **Personalised recommendations.** Signal weights table, taste profile, 90/10 quality blend, exclusions, cold-start fallback.
10. **Evaluation.** Protocol in three lines. **Your** table from `python -m ml.evaluation` (content vs popularity vs random).
    One honest sentence on what the numbers do and do not mean. Limitations.
11. **Live demo (3 minutes).** Script: search "a movie you know" > details > Movies like this (read one reason aloud) >
    sign up > pick 3 genres + like 2 movies > dashboard recommendations and charts > add to watchlist > mark watched > phone-width view.
12. **Limitations, future scope, conclusion.** Collaborative/hybrid, embeddings, tuning, user study. Thank you / questions.

## Demo checklist (do this the day before)

- [ ] `setup.bat` finished without errors on the presentation laptop; `run.bat` opens the app at http://127.0.0.1:5000
- [ ] An account already created as a backup, plus one that is new (to show registration)
- [ ] Two or three movies you know well picked in advance, with their recommendations checked for sense
- [ ] `python -m ml.evaluation` run once; the table copied into slide 10
- [ ] Internet-free: the app works offline after setup (fonts and charts are bundled); TMDB posters need internet if you enabled them
- [ ] Browser zoom at 100%, notifications off, a second browser tab with the report open

## If something fails during the demo

* Page says "needs its movie data": run `python data\download_data.py`, restart.
* Port in use: close the previous black server window.
* Blank recommendations for one movie: say why (that movie has no genre/tag data, so there is nothing to compare). It shows you understand the method.
