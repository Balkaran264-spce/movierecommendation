// Recommendation page: "similar to a movie" and "based on my taste".
import { AUTH, api, attachAutocomplete, clear, emptyState, errorState, h, icon, renderMovies, skeletons, toast } from "./main.js";

const MAX_GENRES = 10;

export async function initRecommendations() {
  const tabs = [document.getElementById("tab-similar"), document.getElementById("tab-taste")];
  const panels = [document.getElementById("panel-similar"), document.getElementById("panel-taste")];
  const results = document.getElementById("rec-results");
  const meta = document.getElementById("rec-meta");

  function selectTab(index) {
    tabs.forEach((t, i) => { t.setAttribute("aria-selected", String(i === index)); t.tabIndex = i === index ? 0 : -1; panels[i].hidden = i !== index; });
    clear(results); meta.textContent = "";
  }
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => selectTab(i));
    t.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { const j = (i + 1) % 2; selectTab(j); tabs[j].focus(); }
    });
  });

  /* ---------- tab 1: similar to a movie ---------- */
  let picked = null;
  const goSimilar = document.getElementById("go-similar");
  const pickedLabel = document.getElementById("picked-movie");
  const movieInput = document.getElementById("movie-q");
  const setPicked = (m) => {
    picked = m; movieInput.value = m.title;
    pickedLabel.textContent = `Selected: ${m.title}${m.year ? ` (${m.year})` : ""}`;
    goSimilar.disabled = false;
  };
  attachAutocomplete(movieInput, document.getElementById("movie-suggest"), { onSelect: setPicked });
  movieInput.addEventListener("input", () => { picked = null; goSimilar.disabled = true; pickedLabel.textContent = "No movie selected yet."; });

  async function runSimilar() {
    if (!picked) return;
    const n = document.getElementById("n-similar").value;
    skeletons(results, Number(n)); meta.textContent = "Calculating similarities";
    try {
      const data = await api(`/api/recommendations/${picked.id}?n=${n}`);
      if (!data.items.length) {
        meta.textContent = "";
        return emptyState(results, "No similar movies found", `${picked.title} has no genre or tag information to compare, so there is nothing to match against. Try another movie.`);
      }
      meta.textContent = `Top ${data.items.length} movies similar to ${picked.title}, ranked by cosine similarity of TF-IDF vectors. The ring shows the similarity score as a percentage.`;
      results.removeAttribute("aria-busy");
      renderMovies(results, data.items, { reason: true });
    } catch (err) { meta.textContent = ""; errorState(results, err, runSimilar); }
  }
  goSimilar.addEventListener("click", runSimilar);

  /* ---------- tab 2: taste profile ---------- */
  const selectedGenres = new Set();
  document.querySelectorAll("#taste-genres .chip-toggle").forEach((chip) => chip.addEventListener("click", () => {
    const genre = chip.dataset.genre;
    if (selectedGenres.has(genre)) selectedGenres.delete(genre);
    else if (selectedGenres.size >= MAX_GENRES) return toast(`Pick at most ${MAX_GENRES} genres.`, "error");
    else selectedGenres.add(genre);
    chip.setAttribute("aria-pressed", String(selectedGenres.has(genre)));
  }));

  const seeds = new Map();
  const seedChips = document.getElementById("seed-chips");
  const paintSeeds = () => clear(seedChips).append(...[...seeds].map(([id, title]) =>
    h("span", { class: "chip" }, title, h("button", { type: "button", "aria-label": `Remove ${title}`, onclick: () => { seeds.delete(id); paintSeeds(); } }, icon("close")))));
  const seedInput = document.getElementById("seed-q");
  attachAutocomplete(seedInput, document.getElementById("seed-suggest"), { onSelect: (m) => {
    if (seeds.size >= 20) return toast("You can add up to 20 movies.", "error");
    seeds.set(m.id, m.title); seedInput.value = ""; paintSeeds();
  } });

  async function runTaste() {
    const n = Number(document.getElementById("n-taste").value);
    const useProfile = document.getElementById("use-profile");
    skeletons(results, n); meta.textContent = "Building your taste profile";
    try {
      const data = await api("/api/recommendations/personalized", { method: "POST", body: {
        genres: [...selectedGenres], movie_ids: [...seeds.keys()], n, use_profile: useProfile ? useProfile.checked : false } });
      if (data.strategy !== "personalized") {
        meta.textContent = data.basis.n_seed_movies
          ? "The movies you picked have no genre or tag data to learn from, so these are popular movies instead. Try adding genres or other movies."
          : "We did not have enough information to personalise this list, so these are popular movies instead. Choose a few genres or movies and try again.";
      } else {
        const parts = [];
        if (data.basis.genres.length) parts.push(`genres: ${data.basis.genres.join(", ")}`);
        if (data.basis.n_seed_movies) parts.push(`${data.basis.n_seed_movies} movie${data.basis.n_seed_movies === 1 ? "" : "s"} from your picks${data.basis.used_saved_profile ? " and saved activity" : ""}`);
        meta.textContent = `Personalised from ${parts.join(" and ")}. The ring shows how closely each movie matches your taste profile.`;
      }
      if (!data.items.length) return emptyState(results, "Nothing to recommend yet", "Try adding more genres or movies.");
      results.removeAttribute("aria-busy");
      renderMovies(results, data.items, { reason: true });
    } catch (err) { meta.textContent = ""; errorState(results, err, runTaste); }
  }
  document.getElementById("go-taste").addEventListener("click", runTaste);

  /* ---------- deep link: /recommendations?movie=ID ---------- */
  const id = new URLSearchParams(location.search).get("movie");
  if (id && /^\d+$/.test(id)) {
    try { setPicked(await api(`/api/movies/${id}`)); runSimilar(); } catch { /* invalid id: ignore */ }
  }
}
