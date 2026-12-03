"""End-to-end API and page tests using Flask's test client."""
import pytest


# ---------------------------------------------------------------- pages
@pytest.mark.parametrize("path", ["/", "/explore", "/recommendations", "/login", "/register", "/movie/1"])
def test_public_pages_render(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    assert b"CineMatch" in resp.data


def test_unknown_movie_page_is_404(client):
    assert client.get("/movie/999999").status_code == 404


def test_protected_pages_redirect_to_login(client):
    for path in ("/dashboard", "/watchlist"):
        resp = client.get(path)
        assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_security_headers(client):
    resp = client.get("/")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]


# ---------------------------------------------------------------- movie API
def test_movies_list_pagination_and_filters(client):
    data = client.get("/api/movies?per_page=10&page=2").get_json()
    assert len(data["items"]) == 10 and data["page"] == 2 and data["total"] > 10
    horror = client.get("/api/movies?genre=Horror&per_page=60").get_json()
    assert horror["total"] > 0 and all("Horror" in m["genres"] for m in horror["items"])
    both = client.get("/api/movies?genre=Horror&genre=Thriller&per_page=60").get_json()
    assert all({"Horror", "Thriller"} <= set(m["genres"]) for m in both["items"])
    yrs = client.get("/api/movies?year_from=2000&year_to=2005&per_page=60").get_json()
    assert yrs["total"] > 0 and all(2000 <= m["year"] <= 2005 for m in yrs["items"])
    rated = client.get("/api/movies?min_rating=3&per_page=60").get_json()
    assert all(m["avg_rating"] >= 3 for m in rated["items"])


def test_sorting(client):
    pop = [m["rating_count"] for m in client.get("/api/movies?sort=popularity&per_page=30").get_json()["items"]]
    assert pop == sorted(pop, reverse=True)
    years = [m["year"] for m in client.get("/api/movies?sort=year&per_page=30").get_json()["items"] if m["year"]]
    assert years == sorted(years, reverse=True)
    titles = [m["title"].lower() for m in client.get("/api/movies?sort=title&per_page=30").get_json()["items"]]
    assert titles == sorted(titles)


def test_search_and_details(client):
    found = client.get("/api/movies/search?q=silent").get_json()["items"]
    assert found and all("silent" in m["title"].lower() for m in found)
    assert client.get("/api/movies/search?q=").get_json()["items"] == []
    movie = client.get("/api/movies/1").get_json()
    assert movie["id"] == 1 and movie["title"] and "genres" in movie
    assert client.get("/api/movies/999999").status_code == 404


def test_bad_query_parameters_return_400(client):
    assert client.get("/api/movies?page=abc").status_code == 400
    assert client.get("/api/movies?min_rating=9").status_code == 400
    assert client.get("/api/movies?per_page=1000").status_code == 400


def test_home_payload(client):
    data = client.get("/api/home").get_json()
    for key in ("featured", "trending", "popular", "top_rated", "genres"):
        assert data[key]


# ---------------------------------------------------------------- recommendations
def test_similar_recommendations_endpoint(client):
    data = client.get("/api/recommendations/1?n=5").get_json()
    assert len(data["items"]) == 5
    assert all(m["id"] != 1 and 0 < m["score"] <= 1 and m["match"] >= 0 and m["reason"] for m in data["items"])
    assert client.get("/api/recommendations/999999").status_code == 404
    assert client.get("/api/recommendations/1?n=0").status_code == 400


def test_personalized_anonymous_with_genres_and_movies(api):
    resp = api.post("/api/recommendations/personalized", {"genres": ["Horror"], "movie_ids": [], "n": 5})
    data = resp.get_json()
    assert resp.status_code == 200 and data["strategy"] == "personalized" and len(data["items"]) <= 5
    cold = api.post("/api/recommendations/personalized", {"n": 4}).get_json()
    assert cold["strategy"] == "popular_fallback"


def test_personalized_validation(api):
    assert api.post("/api/recommendations/personalized", {"genres": ["Nope"]}).status_code == 400
    assert api.post("/api/recommendations/personalized", {"movie_ids": [999999]}).status_code == 404
    assert api.post("/api/recommendations/personalized", {"n": 999}).status_code == 400
    assert api.post("/api/recommendations/personalized", {"genres": "Horror"}).status_code == 400


# ---------------------------------------------------------------- auth
def test_csrf_required_for_unsafe_requests(client):
    assert client.post("/api/watchlist", json={"movie_id": 1}).status_code == 400
    assert client.post("/login", data={"identifier": "x", "password": "y"}).status_code == 400


def test_register_validation_errors(api):
    bad = api.post("/register", {"username": "a", "email": "nope", "password": "short", "confirm": "different"})
    assert bad.status_code == 400
    assert set(bad.get_json()["fields"]) == {"username", "email", "password", "confirm"}


def test_register_login_logout_flow(api):
    assert api.register().status_code == 201
    assert api.get("/api/profile").status_code == 200
    assert api.post("/logout").status_code == 200
    assert api.get("/api/profile").status_code == 401
    bad = api.post("/login", {"identifier": "alice", "password": "WrongPass1"})
    assert bad.status_code == 401
    ok = api.post("/login", {"identifier": "ALICE@example.com", "password": "Passw0rdX"})
    assert ok.status_code == 200
    assert api.get("/api/profile").get_json()["user"]["username"] == "alice"


def test_duplicate_registration_rejected(api):
    assert api.register().status_code == 201
    api.post("/logout")
    dup = api.register(username="ALICE", email="other@example.com")
    assert dup.status_code == 400 and "username" in dup.get_json()["fields"]
    dup_email = api.register(username="bob", email="alice@example.com")
    assert dup_email.status_code == 400 and "email" in dup_email.get_json()["fields"]


def test_login_form_redirects_and_blocks_open_redirect(client, api):
    api.register(); api.post("/logout")
    token = client.get("/api/csrf").get_json()["csrf_token"]
    ok = client.post("/login", data={"identifier": "alice", "password": "Passw0rdX", "csrf_token": token, "next": "/watchlist"})
    assert ok.status_code == 302 and ok.headers["Location"].endswith("/watchlist")
    client.post("/logout", data={"csrf_token": token})
    evil = client.post("/login", data={"identifier": "alice", "password": "Passw0rdX", "csrf_token": token, "next": "https://evil.example"})
    assert evil.status_code == 302 and "evil.example" not in evil.headers["Location"]


def test_api_requires_login(api):
    for method, url in (("get", "/api/watchlist"), ("get", "/api/profile"), ("post", "/api/like/1"), ("post", "/api/preferences")):
        assert getattr(api, method)(url).status_code == 401


# ---------------------------------------------------------------- user features
def test_like_unlike_idempotent(user_api):
    assert user_api.post("/api/like/1").get_json()["liked"] is True
    assert user_api.post("/api/like/1").status_code == 200           # no duplicate error
    assert user_api.get("/api/movies/1").get_json()["liked"] is True
    assert user_api.delete("/api/like/1").get_json()["liked"] is False
    assert user_api.get("/api/movies/1").get_json()["liked"] is False
    assert user_api.post("/api/like/999999").status_code == 404


def test_watchlist_lifecycle(user_api):
    assert user_api.post("/api/watchlist", {"movie_id": 2}).status_code == 201
    assert user_api.post("/api/watchlist", {"movie_id": 2}).status_code == 201
    assert user_api.post("/api/watchlist", {"movie_id": "x"}).status_code == 400
    items = user_api.get("/api/watchlist").get_json()["items"]
    assert [m["id"] for m in items] == [2] and items[0]["in_watchlist"] is True
    assert user_api.patch("/api/watchlist/2", {"watched": True}).get_json()["watched"] is True
    assert user_api.get("/api/watchlist?status=watched").get_json()["total"] == 1
    assert user_api.get("/api/watchlist?status=to_watch").get_json()["total"] == 0
    assert user_api.patch("/api/watchlist/3", {"watched": True}).status_code == 404
    assert user_api.delete("/api/watchlist/2").get_json()["in_watchlist"] is False
    assert user_api.get("/api/watchlist").get_json()["total"] == 0


def test_ratings(user_api):
    assert user_api.post("/api/ratings/1", {"rating": 4.5}).status_code == 200
    assert user_api.post("/api/ratings/1", {"rating": 3}).status_code == 200      # update, not duplicate
    assert user_api.get("/api/movies/1").get_json()["user_rating"] == 3.0
    for bad in (0, 6, 3.3, "5", True):
        assert user_api.post("/api/ratings/1", {"rating": bad}).status_code == 400
    assert user_api.delete("/api/ratings/1").get_json()["rating"] is None


def test_preferences_saved_and_validated(user_api):
    assert user_api.post("/api/preferences", {"genres": ["horror", "Drama", "Drama"]}).get_json()["favorite_genres"] == ["Horror", "Drama"]
    assert user_api.get("/api/profile").get_json()["preferences"]["favorite_genres"] == ["Horror", "Drama"]
    assert user_api.post("/api/preferences", {"genres": ["Nope"]}).status_code == 400
    assert user_api.post("/api/preferences", {"genres": "Drama"}).status_code == 400


def test_recently_viewed_recorded_on_page_visit(user_api):
    user_api.get("/movie/3"); user_api.get("/movie/4"); user_api.get("/movie/3")
    recent = user_api.get("/api/profile").get_json()["recent"]
    assert [m["id"] for m in recent] == [3, 4]


def test_profile_summary_and_genre_breakdown(user_api):
    user_api.post("/api/like/1"); user_api.post("/api/ratings/2", {"rating": 5})
    user_api.post("/api/watchlist", {"movie_id": 3})
    p = user_api.get("/api/profile").get_json()
    assert p["summary"] == {"liked": 1, "watchlist": 1, "watched": 0, "rated": 1, "recently_viewed": 0}
    assert p["genre_breakdown"] and p["genre_breakdown"][0]["genre"] == "Sci-Fi"
    assert p["user"]["email"] == "alice@example.com" and "password" not in str(p).lower()


def test_personalized_uses_saved_profile_and_excludes_seen(user_api):
    horror = [m["id"] for m in user_api.get("/api/movies?genre=Horror&per_page=5").get_json()["items"]]
    for mid in horror[:3]:
        user_api.post(f"/api/like/{mid}")
    user_api.post("/api/watchlist", {"movie_id": horror[3]})
    data = user_api.post("/api/recommendations/personalized", {"n": 10}).get_json()
    ids = {m["id"] for m in data["items"]}
    assert data["strategy"] == "personalized" and data["basis"]["used_saved_profile"] is True
    assert not ids & set(horror[:4])
    assert all(m["reason"] for m in data["items"])
    no_profile = user_api.post("/api/recommendations/personalized", {"n": 5, "use_profile": False}).get_json()
    assert no_profile["strategy"] == "popular_fallback"


def test_dashboard_and_watchlist_pages_render_when_signed_in(user_api):
    assert user_api.get("/dashboard").status_code == 200
    assert user_api.get("/watchlist").status_code == 200


# ---------------------------------------------------------------- missing dataset
def test_missing_dataset_is_handled_gracefully(tmp_path):
    from app import create_app
    app = create_app({"TESTING": True, "DATA_DIR": tmp_path / "empty", "ARTIFACT_DIR": tmp_path / "art",
                      "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'x.db').as_posix()}", "INSTANCE_DIR": tmp_path})
    c = app.test_client()
    page = c.get("/")
    assert page.status_code == 503 and b"download_data.py" in page.data
    api = c.get("/api/movies")
    assert api.status_code == 503 and api.get_json()["setup_required"] is True
