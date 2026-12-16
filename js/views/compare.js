import { list, one, setText, template } from "../dom.js";
import { director, number, runtime, score, year } from "../format.js";
import { getMine } from "../store.js";
import { compareButtonState } from "../cards.js";
import { setImage } from "../images.js";
import { matchesSearch } from "../query.js";

const ROW_KEYS = ["rating", "votes", "weighted", "year", "runtime", "director", "subgenres", "mine"];
const BEST_KEYS = new Set(["rating", "votes", "weighted", "mine"]);

function addHead(movie, archive, target) {
  const head = template("tpl-compare-head");
  if (!head) return;
  for (const [key, value] of Object.entries({ title: movie.title, year: year(movie), fallbackTitle: movie.title })) {
    setText(one(`[data-slot="${CSS.escape(key)}"]`, head), value);
  }
  const link = one('[data-href="movie"]', head);
  if (link) link.href = `#/movie/${encodeURIComponent(movie.id)}`;
  const button = one('[data-action="remove-compare"]', head);
  if (button) {
    button.setAttribute("aria-label", `Remove ${movie.title} from comparison`);
  }
  compareButtonState(head, movie);
  const image = one('[data-slot-img="poster"]', head);
  setImage(image, image?.closest("[data-frame]"), archive, "poster", movie.poster, movie.title);
  target.append(head);
}

function valueFor(key, movie, store, archive) {
  if (key === "rating") return { text: score(movie.rating), value: Number(movie.rating) };
  if (key === "votes") return { text: number(movie.votes), value: Number(movie.votes) };
  if (key === "weighted") return { text: score(movie.weighted, 2), value: Number(movie.weighted) };
  if (key === "year") return { text: year(movie), value: Number(movie.year) };
  if (key === "runtime") return { text: runtime(movie.runtime), value: Number(movie.runtime) };
  if (key === "director") return { text: director(movie), value: null };
  if (key === "subgenres") {
    const names = movie.subgenres.map((id) => archive.subgenreById.get(id)?.name).filter(Boolean);
    return { text: names.length ? names.join(", ") : "—", value: null };
  }
  if (key === "mine") {
    const rating = getMine(movie.id).rating;
    return { text: rating == null ? "Not rated" : score(rating, 1), value: rating == null ? null : Number(rating) };
  }
  return { text: "—", value: null };
}

function renderMetricRow(key, movies, archive, store, bestIndices) {
  const row = one(`[data-row="${CSS.escape(key)}"]`);
  if (!row) return;
  while (row.children.length > 1) row.lastElementChild.remove();
  const entries = movies.map((movie) => valueFor(key, movie, store, archive));
  for (let index = 0; index < movies.length; index += 1) {
    const cell = document.createElement("td");
    cell.textContent = entries[index].text;
    if (BEST_KEYS.has(key) && bestIndices.has(index)) {
      cell.classList.add("is-best");
      const hidden = document.createElement("span");
      hidden.className = "visually-hidden";
      hidden.textContent = " best";
      cell.append(hidden);
    }
    row.append(cell);
  }
}

function bestIndicesFor(key, movies, archive, store) {
  if (!BEST_KEYS.has(key)) return new Set();
  const values = movies.map((movie) => valueFor(key, movie, store, archive).value)
    .filter((value) => value != null && Number.isFinite(value));
  if (values.length < 2 || new Set(values).size === 1) return new Set();
  const best = Math.max(...values);
  return new Set(movies.flatMap((movie, index) => valueFor(key, movie, store, archive).value === best ? [index] : []));
}

function renderBars(movies, archive, target) {
  if (!target) return;
  target.replaceChildren();
  for (const movie of movies) {
    const item = template("tpl-bar");
    if (!item) continue;
    const value = Math.max(0, Math.min(10, Number(movie.rating) || 0));
    setText(one('[data-slot="title"]', item), movie.title);
    setText(one('[data-slot="rating"]', item), score(movie.rating));
    const fill = one('[aria-hidden="true"] > div', item);
    if (fill) fill.style.setProperty("--value", String(value / 10));
    target.append(item);
  }
}

function renderSuggestions(archive, query, selected, activeId = "") {
  const suggestions = list("suggestions");
  if (!suggestions) return;
  suggestions.replaceChildren();
  const input = one('#compare-add-input');
  suggestions.id = "compare-suggestions-list";
  suggestions.setAttribute("role", "listbox");
  if (input) {
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", suggestions.id);
  }
  if (!query.trim()) {
    input?.setAttribute("aria-expanded", "false");
    input?.removeAttribute("aria-activedescendant");
    return;
  }
  const results = archive.movies.filter((movie) => !selected.includes(movie.id) && matchesSearch(movie, query))
    .sort((a, b) => a.overallRank - b.overallRank).slice(0, 8);
  for (const movie of results) {
    const option = document.createElement("button");
    option.type = "button";
    option.tabIndex = -1;
    option.setAttribute("role", "option");
    option.id = `compare-option-${movie.id}`;
    option.value = movie.id;
    option.setAttribute("aria-selected", String(movie.id === activeId));
    option.textContent = `${movie.title} (${year(movie)})`;
    suggestions.append(option);
  }
  const active = suggestions.querySelector(`#${CSS.escape(`compare-option-${activeId}`)}`);
  input?.setAttribute("aria-expanded", String(results.length > 0));
  if (activeId && active) input?.setAttribute("aria-activedescendant", active.id);
  else input?.removeAttribute("aria-activedescendant");
}

export function renderCompare(archive, ids, store, searchText = "", activeId = "") {
  const view = one('[data-view="compare"]');
  if (!view) return;
  const movies = ids.map((id) => archive.movieById.get(String(id))).filter(Boolean);
  const empty = one('[data-block="compareEmpty"]', view);
  const table = one('[data-block="compareTable"]', view);
  const chart = one('[data-list="bars"]', view);
  const enough = movies.length >= 2;
  if (empty) {
    empty.hidden = enough;
    const paragraphs = empty.querySelectorAll("p");
    if (paragraphs[1]) paragraphs[1].textContent = movies.length ? "Add one more film to compare." : "No films selected for comparison.";
    if (paragraphs[2] && movies.length) paragraphs[2].textContent = "Choose another film from search or select Compare on any film.";
  }
  if (table) table.hidden = movies.length === 0;
  const chartSection = chart?.closest("section");
  if (chartSection) chartSection.hidden = !enough;
  const heads = list("heads", view);
  if (heads) {
    while (heads.children.length > 1) heads.lastElementChild.remove();
    for (const movie of movies) addHead(movie, archive, heads);
  }
  for (const key of ROW_KEYS) renderMetricRow(key, movies, archive, store, bestIndicesFor(key, movies, archive, store));
  renderBars(movies, archive, chart);
  renderSuggestions(archive, searchText, ids, activeId);
}

export function suggestionMovies(archive, query, selected) {
  if (!query.trim()) return [];
  return archive.movies.filter((movie) => !selected.includes(movie.id) && matchesSearch(movie, query))
    .sort((a, b) => a.overallRank - b.overallRank).slice(0, 8);
}
