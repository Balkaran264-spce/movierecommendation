// CineMatch shared front-end code (ES module). Page-specific code is loaded on demand below.
// All DOM is built with textContent / attributes (never innerHTML with data), so movie titles
// and tags from the dataset cannot inject markup.

const SVG_NS = "http://www.w3.org/2000/svg";
export const AUTH = document.body.dataset.auth === "1";
const nf = new Intl.NumberFormat();
export const fmt = (n) => nf.format(n);

/* ------------------------------------------------------------------ DOM helpers */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === false || value == null) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else if (key === "style") el.style.cssText = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}

export function icon(name) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

export function clear(el) { el.replaceChildren(); return el; }

export function toast(message, kind = "info") {
  const box = document.getElementById("toasts");
  const node = h("div", { class: `toast toast-${kind}`, role: kind === "error" ? "alert" : "status" }, message);
  box.append(node);
  setTimeout(() => node.remove(), 4200);
}

/* ------------------------------------------------------------------ API client */
export class ApiException extends Error {
  constructor(message, status, data) { super(message); this.status = status; this.data = data; }
}

export async function api(path, { method = "GET", body, signal } = {}) {
  const headers = { Accept: "application/json" };
  if (method !== "GET") headers["X-CSRF-Token"] = document.querySelector('meta[name="csrf-token"]').content;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined, signal, credentials: "same-origin" });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiException("Could not reach the CineMatch server. Is it still running?", 0, null);
  }
  let data = null;
  try { data = await response.json(); } catch { /* empty body */ }
  if (!response.ok) throw new ApiException((data && data.error) || `Request failed (${response.status})`, response.status, data);
  return data;
}

export function loginRedirect() {
  location.href = `/login?next=${encodeURIComponent(location.pathname + location.search)}`;
}

/* ------------------------------------------------------------------ posters & ring */
function hueFor(text) {
  let hash = 0;
  for (const ch of text) hash = (hash * 31 + ch.codePointAt(0)) % 360;
  return hash;
}

export function poster(movie, extraClass = "") {
  const makePlaceholder = () => {
    const ph = h("div", { class: `poster poster-ph ${extraClass}`.trim(), role: "img", "aria-label": `${movie.title}, no poster available`, "data-initial": movie.title.trim().charAt(0).toUpperCase() },
      h("span", { class: "ph-title" }, movie.title), movie.year ? h("span", { class: "ph-year" }, String(movie.year)) : null);
    ph.style.setProperty("--h", hueFor(movie.title));
    return ph;
  };
  if (!movie.poster) return makePlaceholder();
  const img = h("img", { class: `poster ${extraClass}`.trim(), src: movie.poster, alt: `${movie.title} poster`, loading: "lazy" });
  img.addEventListener("error", () => img.replaceWith(makePlaceholder()), { once: true });
  return img;
}

export function ring(percent, small = false) {
  const r = 19, c = 2 * Math.PI * r;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 46 46");
  svg.setAttribute("aria-hidden", "true");
  const mk = (cls) => {
    const circle = document.createElementNS(SVG_NS, "circle");
    circle.setAttribute("cx", 23); circle.setAttribute("cy", 23); circle.setAttribute("r", r);
    circle.setAttribute("fill", "none"); circle.setAttribute("stroke-width", 4); circle.setAttribute("class", cls);
    return circle;
  };
  const meter = mk("meter");
  meter.style.strokeDasharray = c;
  meter.style.strokeDashoffset = c;
  svg.append(mk("track"), meter);
  requestAnimationFrame(() => requestAnimationFrame(() => { meter.style.strokeDashoffset = c * (1 - Math.min(percent, 100) / 100); }));
  return h("div", { class: `ring${small ? " ring-sm" : ""}`, title: `${percent}% match`, role: "img", "aria-label": `${percent} percent match` }, svg, h("b", {}, `${percent}`));
}

export function ratingLine(movie) {
  if (movie.avg_rating == null) return h("span", { class: "rating muted" }, "Not rated yet");
  return h("span", { class: "rating", title: `${fmt(movie.rating_count)} ratings` }, icon("star"), movie.avg_rating.toFixed(1), h("span", { class: "muted" }, `(${fmt(movie.rating_count)})`));
}

/* ------------------------------------------------------------------ like / watchlist actions */
export async function setLike(movie, on) {
  if (!AUTH) return loginRedirect();
  await api(`/api/like/${movie.id}`, { method: on ? "POST" : "DELETE" });
  movie.liked = on;
}

export async function setWatchlist(movie, on) {
  if (!AUTH) return loginRedirect();
  if (on) await api("/api/watchlist", { method: "POST", body: { movie_id: movie.id } });
  else await api(`/api/watchlist/${movie.id}`, { method: "DELETE" });
  movie.in_watchlist = on;
  if (!on) movie.watched = false;
  document.dispatchEvent(new CustomEvent("cm:watchlist", { detail: { id: movie.id, on } }));
}

function toggleButton(kind, movie) {
  const isLike = kind === "like";
  const labels = isLike
    ? (on) => (on ? `Unlike ${movie.title}` : `Like ${movie.title}`)
    : (on) => (on ? `Remove ${movie.title} from watchlist` : `Add ${movie.title} to watchlist`);
  const state = () => (isLike ? !!movie.liked : !!movie.in_watchlist);
  const btn = h("button", { class: "icon-btn", type: "button", "aria-pressed": String(state()), "aria-label": labels(state()), title: labels(state()) }, icon(isLike ? "heart" : "bookmark"));
  btn.addEventListener("click", async (event) => {
    event.preventDefault();
    if (!AUTH) return loginRedirect();
    const next = !state();
    btn.disabled = true;
    try {
      await (isLike ? setLike(movie, next) : setWatchlist(movie, next));
      btn.setAttribute("aria-pressed", String(next));
      btn.setAttribute("aria-label", labels(next)); btn.title = labels(next);
      toast(isLike ? (next ? "Added to your liked movies" : "Removed from liked movies") : (next ? "Added to your watchlist" : "Removed from your watchlist"));
    } catch (err) {
      toast(err.message, "error");
    } finally { btn.disabled = false; }
  });
  return btn;
}

/* ------------------------------------------------------------------ movie card */
export function movieCard(movie, { reason = false } = {}) {
  const href = `/movie/${movie.id}`;
  return h("article", { class: "card" },
    h("a", { class: "card-poster", href, "aria-label": `${movie.title}${movie.year ? ` (${movie.year})` : ""}` }, poster(movie), movie.match != null ? ring(movie.match) : null),
    h("div", { class: "card-actions" }, toggleButton("like", movie), toggleButton("watch", movie)),
    h("div", { class: "card-body" },
      h("h3", { class: "card-title" }, h("a", { href }, movie.title)),
      h("div", { class: "card-meta" }, movie.year ? h("span", {}, String(movie.year)) : null, ratingLine(movie)),
      reason ? h("p", { class: "card-reason" }, movie.reason || "") : h("div", { class: "card-genres" }, movie.genres.slice(0, 2).join(", "))));
}

export function renderMovies(container, movies, options = {}) {
  clear(container).append(...movies.map((m) => movieCard(m, options)));
}

export function skeletons(container, count = 8) {
  clear(container).append(...Array.from({ length: count }, () =>
    h("div", { class: "skeleton-card", "aria-hidden": "true" }, h("div", { class: "skeleton" }), h("div", { class: "skeleton line" }))));
  container.setAttribute("aria-busy", "true");
}

export function emptyState(container, title, text, actions = []) {
  container.removeAttribute("aria-busy");
  clear(container).append(h("div", { class: "empty" }, h("h3", {}, title), text ? h("p", {}, text) : null, ...actions));
}

export function errorState(container, err, retry) {
  container.removeAttribute("aria-busy");
  const setup = err.data && err.data.setup_required;
  clear(container).append(h("div", { class: "empty error-box", role: "alert" },
    h("h3", {}, setup ? "Movie data is not set up yet" : "Something went wrong"),
    h("p", {}, err.message),
    setup ? h("a", { class: "btn btn-primary", href: "/" }, "See setup steps") : (retry ? h("button", { class: "btn btn-ghost", type: "button", onclick: retry }, "Try again") : null)));
}

/* ------------------------------------------------------------------ title autocomplete */
export function attachAutocomplete(input, list, { onSelect, limit = 8 } = {}) {
  let timer, controller, items = [], active = -1;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-expanded", "false");

  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); active = -1; };
  const highlight = (index) => {
    active = index;
    [...list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === index)));
  };
  const choose = (movie) => { close(); onSelect(movie); };
  const render = () => {
    clear(list);
    if (!items.length) list.append(h("li", { class: "s-empty" }, "No movies found"));
    items.forEach((m, i) => {
      const li = h("li", { role: "option", "aria-selected": "false" }, h("span", {}, m.title), h("span", { class: "s-meta" }, m.year || ""));
      li.addEventListener("mousedown", (e) => { e.preventDefault(); choose(m); });
      li.addEventListener("mousemove", () => highlight(i));
      list.append(li);
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };

  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) { close(); return; }
    timer = setTimeout(async () => {
      controller?.abort();
      controller = new AbortController();
      try {
        const data = await api(`/api/movies/search?q=${encodeURIComponent(q)}&limit=${limit}`, { signal: controller.signal });
        items = data.items; render();
      } catch (err) { if (err.name !== "AbortError") close(); }
    }, 180);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown") { e.preventDefault(); highlight(Math.min(active + 1, items.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); highlight(Math.max(active - 1, 0)); }
    else if (e.key === "Enter" && active >= 0 && items[active]) { e.preventDefault(); choose(items[active]); }
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(close, 120));
}

/* ------------------------------------------------------------------ boot */
const navToggle = document.querySelector(".nav-toggle");
navToggle?.addEventListener("click", () => {
  const open = document.getElementById("site-nav").classList.toggle("open");
  navToggle.setAttribute("aria-expanded", String(open));
});

const loaders = {
  home: () => import("./movies.js").then((m) => m.initHome()),
  explore: () => import("./movies.js").then((m) => m.initExplore()),
  details: () => import("./movies.js").then((m) => m.initDetails()),
  recommendations: () => import("./recommendations.js").then((m) => m.initRecommendations()),
  dashboard: () => import("./user.js").then((m) => m.initDashboard()),
  watchlist: () => import("./user.js").then((m) => m.initWatchlist()),
};
const boot = loaders[document.body.dataset.page];
if (boot) boot().catch((err) => { console.error(err); toast("This page hit an unexpected error. Try reloading.", "error"); });
