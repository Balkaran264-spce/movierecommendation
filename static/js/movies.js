// Home, Explore and Movie Details pages.
import { AUTH, ApiException, api, attachAutocomplete, clear, emptyState, errorState, fmt, h, icon, movieCard, poster, ratingLine, renderMovies, ring, setLike, setWatchlist, skeletons, toast, loginRedirect } from "./main.js";

/* ============================================================ HOME */
export async function initHome() {
  const form = document.getElementById("hero-search");
  attachAutocomplete(form.querySelector("input"), document.getElementById("hero-suggest"), { onSelect: (m) => { location.href = `/movie/${m.id}`; } });

  const rows = { trending: "row-trending", popular: "row-popular", top_rated: "row-top" };
  Object.values(rows).forEach((id) => skeletons(document.getElementById(id), 7));
  loadForYou();

  let data;
  try {
    data = await api("/api/home");
  } catch (err) {
    Object.values(rows).forEach((id) => errorState(document.getElementById(id), err, () => location.reload()));
    errorState(document.getElementById("featured"), err);
    return;
  }
  for (const [key, id] of Object.entries(rows)) renderMovies(document.getElementById(id), data[key]);
  clear(document.getElementById("genre-chips")).append(
    ...data.genres.map((g) => h("a", { class: "chip", href: `/explore?genre=${encodeURIComponent(g)}` }, g)));
  renderFeatured(data.featured);
}

async function renderFeatured(movie) {
  const box = document.getElementById("featured");
  if (!movie) { clear(box); return; }
  const matches = h("ul", { class: "mini-matches" });
  clear(box).append(
    h("div", { class: "featured-poster" }, poster(movie)),
    h("div", { class: "featured-body" },
      h("p", { class: "featured-tag" }, "Featured today"),
      h("h2", {}, movie.title),
      h("div", { class: "card-meta" }, movie.year ? h("span", {}, String(movie.year)) : null, ratingLine(movie), h("span", {}, movie.genres.slice(0, 3).join(", "))),
      h("div", { class: "featured-actions" },
        h("a", { class: "btn btn-primary btn-sm", href: `/movie/${movie.id}` }, "View details"),
        h("a", { class: "btn btn-ghost btn-sm", href: `/recommendations?movie=${movie.id}` }, "Find similar movies")),
      h("div", {}, h("p", { class: "mini-label" }, "Closest matches by genre and tag similarity"), matches)));
  try {
    const sim = await api(`/api/recommendations/${movie.id}?n=3`);
    matches.append(...sim.items.map((m) => h("li", {}, ring(m.match, true), h("a", { href: `/movie/${m.id}` }, m.title))));
    if (!sim.items.length) matches.parentElement.remove();
  } catch { matches.parentElement.remove(); }
}

async function loadForYou() {
  const row = document.getElementById("row-for-you");
  if (!AUTH) {
    row.className = "";
    emptyState(row, "Sign in for picks made for you", "CineMatch builds a taste profile from the movies you like and rate.",
      [h("a", { class: "btn btn-primary", href: "/login" }, "Sign in"), " ", h("a", { class: "btn btn-ghost", href: "/recommendations" }, "Try the recommender")]);
    return;
  }
  skeletons(row, 7);
  try {
    const data = await api("/api/recommendations/personalized", { method: "POST", body: { n: 12 } });
    if (data.strategy !== "personalized" && !data.basis.n_seed_movies) {
      row.className = "";
      emptyState(row, "Tell us what you like", "Like a few movies or choose favourite genres and your picks will appear here.",
        [h("a", { class: "btn btn-primary", href: "/dashboard" }, "Choose favourite genres")]);
    } else renderMovies(row, data.items);
  } catch (err) { row.className = ""; errorState(row, err); }
}

/* ============================================================ EXPLORE */
export function initExplore() {
  const form = document.getElementById("filters");
  const grid = document.getElementById("results");
  const meta = document.getElementById("results-meta");
  const pager = document.getElementById("pager");
  const fields = ["q", "genre", "year_from", "year_to", "min_rating", "sort"];
  const params = new URLSearchParams(location.search);
  fields.forEach((name) => { if (params.has(name)) form.elements[name].value = params.get(name); });
  let page = Math.max(1, parseInt(params.get("page") || "1", 10) || 1);
  let controller;

  const queryString = () => {
    const qs = new URLSearchParams();
    fields.forEach((name) => { const v = form.elements[name].value.trim(); if (v && !(name === "sort" && v === "popularity")) qs.set(name, v); });
    if (page > 1) qs.set("page", page);
    return qs;
  };

  async function load() {
    const from = form.elements.year_from.value, to = form.elements.year_to.value;
    if (from && to && Number(from) > Number(to)) { meta.textContent = "The 'From year' must not be after the 'To year'."; return; }
    history.replaceState(null, "", `${location.pathname}${queryString().size ? "?" + queryString() : ""}`);
    controller?.abort(); controller = new AbortController();
    skeletons(grid, 12); meta.textContent = "Loading movies";
    clear(pager);
    const qs = queryString(); qs.set("per_page", "24");
    try {
      const data = await api(`/api/movies?${qs}`, { signal: controller.signal });
      page = data.page;
      if (!data.items.length) {
        meta.textContent = "No movies match these filters.";
        emptyState(grid, "No movies found", "Try a shorter title, a wider year range or a lower minimum rating.",
          [h("button", { class: "btn btn-ghost", type: "button", onclick: reset }, "Reset filters")]);
        return;
      }
      grid.removeAttribute("aria-busy");
      meta.textContent = `${fmt(data.total)} movie${data.total === 1 ? "" : "s"}, page ${data.page} of ${data.pages}`;
      renderMovies(grid, data.items);
      renderPager(data.page, data.pages);
    } catch (err) {
      if (err.name === "AbortError") return;
      meta.textContent = "";
      errorState(grid, err, load);
    }
  }

  function renderPager(current, total) {
    if (total <= 1) return;
    const go = (p) => { page = p; load(); window.scrollTo({ top: 0, behavior: "smooth" }); };
    const btn = (label, p, { disabled = false, currentPage = false } = {}) =>
      h("button", { type: "button", disabled, "aria-current": currentPage ? "page" : false, "aria-label": typeof label === "number" ? `Page ${label}` : label, onclick: () => go(p) }, String(label));
    const nums = new Set([1, total, current - 1, current, current + 1]);
    const shown = [...nums].filter((n) => n >= 1 && n <= total).sort((a, b) => a - b);
    const items = [btn("Prev", current - 1, { disabled: current === 1 })];
    shown.forEach((n, i) => {
      if (i && n - shown[i - 1] > 1) items.push(h("span", { class: "muted" }, "…"));
      items.push(btn(n, n, { currentPage: n === current }));
    });
    items.push(btn("Next", current + 1, { disabled: current === total }));
    pager.append(...items);
  }

  function reset() { form.reset(); page = 1; load(); }

  let timer;
  form.addEventListener("input", (e) => {
    page = 1;
    clearTimeout(timer);
    timer = setTimeout(load, e.target.type === "search" || e.target.type === "number" ? 350 : 0);
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); page = 1; load(); });
  document.getElementById("f-reset").addEventListener("click", reset);
  load();
}

/* ============================================================ DETAILS */
export async function initDetails() {
  const root = document.getElementById("details");
  const id = Number(root.dataset.movieId);
  const similar = document.getElementById("similar");
  const nSelect = document.getElementById("similar-n");

  let movie;
  try { movie = await api(`/api/movies/${id}`); }
  catch (err) { errorState(similar, err); return; }

  clear(document.getElementById("details-poster")).append(poster(movie));
  clear(document.getElementById("details-genres")).append(
    ...(movie.genres.length ? movie.genres.map((g) => h("a", { class: "chip", href: `/explore?genre=${encodeURIComponent(g)}` }, g)) : [h("span", { class: "muted" }, "No genres listed")]));

  const ratingBox = clear(document.getElementById("details-rating"));
  if (movie.avg_rating != null) ratingBox.append(h("span", { class: "big" }, movie.avg_rating.toFixed(1)), h("span", { class: "rating" }, icon("star"), "out of 5"), h("span", {}, `${fmt(movie.rating_count)} MovieLens rating${movie.rating_count === 1 ? "" : "s"}`));
  else ratingBox.append(h("span", {}, "No ratings in the dataset yet"));

  const overview = document.getElementById("details-overview");
  if (movie.overview) overview.textContent = movie.overview;
  else overview.replaceWith(h("p", { class: "notice", id: "details-overview" }, "No description is available for this movie. The MovieLens dataset has genres, tags and ratings but no plot summaries. Running the optional TMDB step adds them."));
  clear(document.getElementById("details-tags")).append(...movie.tags.map((t) => h("span", { class: "tag" }, t)));

  // like / watchlist buttons
  const actions = clear(document.getElementById("details-actions"));
  const likeBtn = h("button", { class: "btn btn-ghost", type: "button" });
  const watchBtn = h("button", { class: "btn btn-ghost", type: "button" });
  const paint = () => {
    likeBtn.setAttribute("aria-pressed", String(!!movie.liked));
    likeBtn.replaceChildren(icon("heart"), movie.liked ? "Liked" : "Like");
    watchBtn.setAttribute("aria-pressed", String(!!movie.in_watchlist));
    watchBtn.replaceChildren(icon("bookmark"), movie.in_watchlist ? "In your watchlist" : "Add to watchlist");
  };
  const wire = (btn, action) => btn.addEventListener("click", async () => {
    if (!AUTH) return loginRedirect();
    btn.disabled = true;
    try { await action(); paint(); } catch (err) { toast(err.message, "error"); } finally { btn.disabled = false; }
  });
  wire(likeBtn, () => setLike(movie, !movie.liked));
  wire(watchBtn, () => setWatchlist(movie, !movie.in_watchlist));
  actions.append(likeBtn, watchBtn, h("a", { class: "btn btn-primary", href: `/recommendations?movie=${movie.id}` }, "Open in recommender"));
  paint();

  renderYourRating(movie);

  async function loadSimilar() {
    skeletons(similar, Number(nSelect.value));
    try {
      const data = await api(`/api/recommendations/${id}?n=${nSelect.value}`);
      if (!data.items.length) return emptyState(similar, "No similar movies found", "This title has no genre or tag information to compare, so there is nothing to match against.");
      similar.removeAttribute("aria-busy");
      renderMovies(similar, data.items, { reason: true });
    } catch (err) { errorState(similar, err, loadSimilar); }
  }
  nSelect.addEventListener("change", loadSimilar);
  loadSimilar();
}

function renderYourRating(movie) {
  const box = clear(document.getElementById("your-rating"));
  if (!AUTH) { box.append(h("span", {}, "Want to rate this movie? "), h("a", { href: `/login?next=${encodeURIComponent(location.pathname)}` }, "Sign in")); return; }
  const stars = h("div", { class: "stars", role: "group", "aria-label": "Your rating" });
  const status = h("span", { class: "small", role: "status" });
  const clearBtn = h("button", { class: "btn btn-ghost btn-sm", type: "button" }, "Clear rating");
  const paint = () => {
    [...stars.children].forEach((b, i) => b.classList.toggle("on", movie.user_rating != null && i < Math.round(movie.user_rating)));
    status.textContent = movie.user_rating != null ? `Your rating: ${movie.user_rating} of 5` : "Not rated by you yet";
    clearBtn.hidden = movie.user_rating == null;
  };
  for (let i = 1; i <= 5; i++) {
    stars.append(h("button", { type: "button", "aria-label": `Rate ${i} out of 5`, onclick: async () => {
      try { await api(`/api/ratings/${movie.id}`, { method: "POST", body: { rating: i } }); movie.user_rating = i; paint(); toast("Rating saved"); }
      catch (err) { toast(err.message, "error"); } } }, icon("star")));
  }
  clearBtn.addEventListener("click", async () => {
    try { await api(`/api/ratings/${movie.id}`, { method: "DELETE" }); movie.user_rating = null; paint(); }
    catch (err) { toast(err.message, "error"); }
  });
  box.append(h("span", {}, "Your rating"), stars, status, clearBtn);
  paint();
}
