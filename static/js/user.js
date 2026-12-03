// Dashboard and Watchlist pages (signed-in users only).
import { api, clear, emptyState, errorState, fmt, h, movieCard, renderMovies, skeletons, toast } from "./main.js";

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/* ============================================================ DASHBOARD */
export async function initDashboard() {
  const recs = document.getElementById("dash-recs");
  skeletons(recs, 6);
  let profile;
  try { profile = await api("/api/profile"); }
  catch (err) { errorState(recs, err, () => location.reload()); return; }

  const { user, summary } = profile;
  document.getElementById("dash-welcome").textContent = `Signed in as ${user.username}. Member since ${user.joined}.`;
  document.getElementById("profile-line").textContent = `${user.email}`;

  const stats = clear(document.getElementById("stats"));
  [["Liked", summary.liked], ["To watch", summary.watchlist], ["Watched", summary.watched], ["Rated", summary.rated]]
    .forEach(([label, value]) => stats.append(h("div", {}, h("dt", {}, label), h("dd", {}, fmt(value)))));

  drawCharts(profile);
  setupPreferences(profile.preferences.favorite_genres);

  const row = (id, movies, title, text, href, cta) => {
    const el = document.getElementById(id);
    if (movies.length) renderMovies(el, movies);
    else { el.className = ""; emptyState(el, title, text, href ? [h("a", { class: "btn btn-ghost", href }, cta)] : []); }
  };
  row("dash-liked", profile.liked, "No liked movies yet", "Tap the heart on any movie card to add it here.", "/explore", "Explore movies");
  row("dash-watch", profile.watchlist_preview, "Your watchlist is empty", "Tap the bookmark on a movie to save it for later.", "/explore", "Find something to watch");
  row("dash-recent", profile.recent, "Nothing viewed yet", "Movies you open will show up here.", "/explore", "Explore movies");

  try {
    const data = await api("/api/recommendations/personalized", { method: "POST", body: { n: 10 } });
    const note = document.getElementById("dash-rec-note");
    if (data.strategy !== "personalized" && data.basis.n_seed_movies > 0) {
      note.textContent = "The movies you picked have no genre or tag data to learn from, so these are popular movies instead";
      recs.removeAttribute("aria-busy");
      renderMovies(recs, data.items);
    } else if (data.strategy !== "personalized") {
      note.textContent = "";
      emptyState(recs, "Tell us what you like", "Choose favourite genres above, or like and rate a few movies, and your recommendations will appear here.");
    } else {
      note.textContent = "Built from your likes, ratings, watchlist and favourite genres";
      recs.removeAttribute("aria-busy");
      renderMovies(recs, data.items, { reason: true });
    }
  } catch (err) { errorState(recs, err); }
}

function drawCharts(profile) {
  const { summary, genre_breakdown: genres } = profile;
  const activityBox = document.getElementById("chart-activity").parentElement;
  const genreBox = document.getElementById("chart-genres").parentElement;
  if (typeof Chart === "undefined") { activityBox.hidden = genreBox.hidden = true; return; }
  Chart.defaults.color = css("--muted");
  Chart.defaults.font.family = css("--font-body");
  Chart.defaults.borderColor = css("--line");

  const values = [summary.liked, summary.watchlist, summary.watched, summary.rated];
  if (values.some(Boolean)) {
    new Chart(document.getElementById("chart-activity"), {
      type: "doughnut",
      data: { labels: ["Liked", "To watch", "Watched", "Rated"], datasets: [{ data: values, backgroundColor: ["#e11d48", "#8b5cf6", "#34d399", "#fbbf24"], borderColor: css("--midnight"), borderWidth: 3 }] },
      options: { maintainAspectRatio: false, cutout: "62%", plugins: { legend: { position: "right" } } },
    });
  } else {
    clear(activityBox).append(h("p", { class: "muted" }, "Your likes, saves and ratings will be charted here."));
  }

  if (genres.length) {
    new Chart(document.getElementById("chart-genres"), {
      type: "bar",
      data: { labels: genres.map((g) => g.genre), datasets: [{ data: genres.map((g) => g.count), backgroundColor: "#8b5cf6", borderRadius: 6 }] },
      options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { x: { ticks: { precision: 0 }, beginAtZero: true }, y: { grid: { display: false } } } },
    });
  } else {
    genreBox.hidden = true;
    document.getElementById("genre-empty").hidden = false;
  }
}

function setupPreferences(current) {
  const chosen = new Set(current);
  const chips = [...document.querySelectorAll("#pref-genres .chip-toggle")];
  chips.forEach((chip) => {
    chip.setAttribute("aria-pressed", String(chosen.has(chip.dataset.genre)));
    chip.addEventListener("click", () => {
      const g = chip.dataset.genre;
      if (chosen.has(g)) chosen.delete(g);
      else if (chosen.size >= 10) return toast("Pick at most 10 genres.", "error");
      else chosen.add(g);
      chip.setAttribute("aria-pressed", String(chosen.has(g)));
    });
  });
  const status = document.getElementById("prefs-status");
  document.getElementById("save-prefs").addEventListener("click", async () => {
    try {
      await api("/api/preferences", { method: "POST", body: { genres: [...chosen] } });
      status.textContent = "Saved. Reloading your recommendations";
      setTimeout(() => location.reload(), 700);
    } catch (err) { toast(err.message, "error"); }
  });
}

/* ============================================================ WATCHLIST */
export function initWatchlist() {
  const grid = document.getElementById("wl-grid");
  const meta = document.getElementById("wl-meta");
  const tabs = [...document.querySelectorAll(".tabs .tab")];
  let status = "all";

  tabs.forEach((tab) => tab.addEventListener("click", () => {
    status = tab.dataset.status;
    tabs.forEach((t) => { t.setAttribute("aria-selected", String(t === tab)); t.tabIndex = t === tab ? 0 : -1; });
    load();
  }));

  async function load() {
    skeletons(grid, 6); meta.textContent = "";
    try {
      const data = await api(`/api/watchlist?status=${status}`);
      if (!data.items.length) {
        meta.textContent = "";
        const text = { all: "Tap the bookmark on any movie to save it here.", to_watch: "Nothing left to watch. Time to find more.", watched: "Movies you mark as watched will appear here." }[status];
        return emptyState(grid, status === "watched" ? "No watched movies yet" : "Your watchlist is empty", text, [h("a", { class: "btn btn-primary", href: "/explore" }, "Explore movies")]);
      }
      meta.textContent = `${fmt(data.total)} movie${data.total === 1 ? "" : "s"}`;
      grid.removeAttribute("aria-busy");
      clear(grid).append(...data.items.map(buildItem));
    } catch (err) { errorState(grid, err, load); }
  }

  function buildItem(movie) {
    const card = movieCard(movie);
    const toggle = h("button", { class: "btn btn-ghost btn-sm", type: "button" }, movie.watched ? "Mark as not watched" : "Mark as watched");
    toggle.addEventListener("click", async () => {
      toggle.disabled = true;
      try {
        await api(`/api/watchlist/${movie.id}`, { method: "PATCH", body: { watched: !movie.watched } });
        toast(movie.watched ? "Moved back to your to-watch list" : "Marked as watched");
        load();
      } catch (err) { toast(err.message, "error"); toggle.disabled = false; }
    });
    card.querySelector(".card-body").append(h("div", { class: "card-foot" }, toggle,
      movie.watched ? h("span", { class: "tag" }, "Watched") : null));
    return card;
  }

  // Un-saving from a card's bookmark removes it from this page.
  document.addEventListener("cm:watchlist", (e) => {
    if (!e.detail.on) setTimeout(load, 350);
  });
  load();
}
