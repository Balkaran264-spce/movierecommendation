# CineMatch: Viva Preparation

Answers are written for this exact implementation. Where an answer depends on *your* results, it says so.
Practise saying the answers in your own words; examiners can tell when words are memorised.

## A. The big picture

**1. What does your project do, in one minute?**
It recommends movies. I turn each movie's genres and tags into a TF-IDF vector, measure how close two movies are with
cosine similarity, and rank the closest ones. For a signed-in user I combine their likes, ratings, watchlist and favourite
genres into a taste profile and rank movies against it. Every result shows why it was recommended.

**2. Which type of recommender is it?**
Content-based filtering. It recommends items whose *attributes* resemble what the user liked. It does not use other users'
ratings to recommend (that would be collaborative filtering).

**3. Why content-based and not collaborative?**
It is explainable, it works for a brand-new user who gives one liked movie, and it shows the text-vectorisation pipeline
the project is meant to demonstrate. The MovieLens ratings matrix is also very sparse. Collaborative filtering is in my future scope.

**4. Where does your data come from? Is any of it made up?**
MovieLens Latest Small from GroupLens: real movies, ratings and tags. Nothing is invented. MovieLens has no plot summaries,
so the app shows none unless the optional TMDB step adds real ones. The automated tests use synthetic data, clearly labelled, only to test the code.

## B. Machine learning

**5. What is TF-IDF?**
Term frequency times inverse document frequency. A word scores high for a movie if it occurs often in that movie but in few
other movies. `heist` is informative; `genre_drama` appears everywhere so it counts less.

**6. Write the formula you use.**
`tf = 1 + ln(count)`, `idf = ln((1+N)/(1+df)) + 1`, weight = tf * idf, then each vector is divided by its length.
These are scikit-learn's defaults with `sublinear_tf=True`.

**7. What is cosine similarity and why not Euclidean distance?**
`cos(A,B) = A.B / (|A||B|)`, the cosine of the angle between the vectors. It ignores length, so a movie with many tags and
one with few tags but the same themes still match. My vectors are length 1, so cosine is just the dot product.

**8. Walk me through a tiny example.**
See section 17 of the report: three toy movies; A and B share `genre_scifi` and `space`, cos = 0.503; C shares nothing, cos = 0.

**9. Why do you repeat genres twice in the text?**
It gives genres more weight than a single tag word. It is a design choice (a hyper-parameter), not a proven optimum. I could tune it with the evaluation script.

**10. Why `min_df=2` and stop words?**
Words that occur in only one movie can never make two movies similar, so they only add noise and memory. Stop words carry no meaning.

**11. Why don't you store the full similarity matrix?**
About 9,700 x 9,700 floats is roughly 380 MB. Computing one row on demand is a single sparse product and takes milliseconds, and I cache recent rows.

**12. How does personalisation work?**
Likes weigh 1.0, ratings of 3.5 to 5 weigh 0.4 to 1.0, watchlist items 0.3, ratings below 3.5 are ignored. The weighted sum of movie
vectors (plus a genre vector for chosen genres) is the taste profile. Movies are scored by cosine with the profile, blended 90/10 with a
quality prior, and movies the user already knows are excluded.

**13. What is the quality prior and why?**
The IMDb-style weighted rating shrinks the average of rarely-rated movies toward the global mean. It breaks ties between equally relevant movies in favour of better-rated ones. It only reorders movies that already have cosine > 0.

**14. How do you handle cold start?**
A new user can pick one movie or a few genres and get results immediately. With no signal at all the API returns popular movies and labels it `popular_fallback`; the UI says they are not personalised.

**15. How do you explain each recommendation?**
For similar movies: the genres and tag words with the largest TF-IDF weight product between the two movies. For personalised: the liked movie it is closest to, plus shared terms.

**16. What are the weaknesses of your recommender?**
Many movies have identical genre sets and no tags, so ties are common; it cannot find cross-genre taste; it tends towards more-of-the-same; the dataset ends in 2018; hyper-parameters are untuned.

**17. How did you handle duplicate movies in the data?**
Movies with the same title and year under different ids are merged: the id with most ratings is kept and the other's ratings are re-pointed. Duplicate (user, movie) ratings keep the latest.

## C. Evaluation

**18. How do you evaluate it?**
For each user with at least 10 liked movies (rating >= 4), I hide 20% of their liked movies, build the profile from the other 80%, recommend K movies excluding what they already rated, and count how many hidden movies appear.

**19. Define Precision@K and Recall@K.**
Precision@K = hits / K (how much of the list was right). Recall@K = hits / number of hidden liked movies (how much of what they like was found).

**20. What results did you get?**
*(Answer only with what `python -m ml.evaluation` printed on your machine, and say the seed and the number of users evaluated. Do not quote numbers you did not produce.)*

**21. Is Precision@10 = 0.05 bad?**
Not by itself. In offline evaluation most unrated movies count as misses even if the user would enjoy them, so absolute numbers are low. What matters is the comparison with the popularity and random baselines on the same users.

**22. Why do you compare with a popularity baseline?**
It is a strong, simple baseline in MovieLens because hidden items are biased toward popular movies. A recommender that cannot beat it is not adding much.

**23. What do diversity and coverage mean?**
Diversity = average (1 - cosine) between movies in one list; coverage = fraction of the catalogue that ever appears in a top-10 list. They show whether the recommender only repeats the same safe movies.

**24. What are the limitations of your evaluation?**
Offline proxy for satisfaction; "liked" defined by a rating threshold; users never saw my recommendations; single random split; no statistical significance testing. The script prints these limitations.

**25. Why are your unit tests using synthetic data? Isn't that cheating?**
Tests check that the code is *correct* (cleaning, maths, constraints, endpoints). They are not used to claim accuracy. Quality is measured only by the evaluation script on real MovieLens data.

## D. Web, database, security

**26. Explain the architecture.**
Browser (HTML/CSS/JS) calls Flask JSON endpoints. Flask routes validate input, use the `ml` package (Catalog and Recommender) and SQLite through SQLAlchemy. The ML package has no Flask code, so it is testable on its own.

**27. How are passwords stored?**
Never in plain text. Werkzeug hashes them with PBKDF2-SHA256 and a random salt; login compares hashes.

**28. What is CSRF and how do you prevent it?**
A malicious site could make your browser send a request to CineMatch using your session cookie. Every state-changing request must carry a secret token stored in the session (form field or `X-CSRF-Token` header); a foreign site cannot read it. Cookies are also SameSite=Lax.

**29. How do you prevent SQL injection and XSS?**
SQLAlchemy uses parameterised queries. The JavaScript builds the page with `textContent` and DOM calls rather than inserting HTML, and a Content-Security-Policy blocks inline scripts.

**30. Describe your database design.**
Users, Movies (key mirror), UserPreferences, LikedMovie, WatchlistItem, MovieRating, RecentlyViewed. Unique (user, movie) constraints, a CHECK on rating range, foreign keys with cascade delete. SQLite does not enforce foreign keys by default, so I switch them on with a pragma on every connection.

**31. Why SQLite and Flask?**
Zero setup and a single file, ideal for a local demo; Flask is small and easy to explain. For production I would use PostgreSQL and a WSGI server.

**32. What happens if the dataset is missing?**
The app still starts and shows a page telling the user how to download it; API calls return 503 with `setup_required`. It retries loading when a request arrives.

**33. What happens when the data changes?**
The saved model stores a fingerprint of the CSV files (name, size, modified time). If it differs at start-up, the model is retrained automatically.

**34. How is the TMDB integration optional?**
`ml/tmdb_enrich.py` downloads overviews, keywords and poster paths into a local cache using the user's own free key. Without it, posters are generated placeholders. When the cache exists, overviews and keywords are added to the feature text.

## E. Improvement questions

**35. How would you improve it?**
Add a separate collaborative-filtering recommender and blend; use sentence embeddings; tune weights by cross-validation; add diversity re-ranking; include negative feedback; run a small user study.

**36. How would you add collaborative filtering without confusing it with your current method?**
As its own module (for example item-item similarity on the rating matrix or matrix factorisation) with its own evaluation, then a documented hybrid that blends scores. The report must say which method produced which result.

**37. What would you do with more time to prove the system is good?**
Tune hyper-parameters on a validation split, test on a held-out split, report confidence intervals over several seeds, and ask real users to rate the recommendations.

**38. What was the hardest bug or problem you met?**
*(Be honest and specific, for example: duplicate movie titles under different ids, ties from identical genre sets, SQLite foreign keys being off by default, or a movie with no genres or tags producing an empty vector. One real example is better than a generic answer.)*
