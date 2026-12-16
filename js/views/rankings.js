import { RANK_PAGE_SIZE } from "../constants.js";
import { list, one, block, setText, template } from "../dom.js";
import { director, number, runtime, score, year } from "../format.js";
import { matchesSearch } from "../query.js";
import { renderRankingRow } from "../cards.js";
import { setImage } from "../images.js";

const sortedCache = new WeakMap();

export function parseRankings(search) {
  const params = search instanceof URLSearchParams ? search : new URLSearchParams(search);
  const by = params.get("by") === "weighted" ? "weighted" : "rating";
  const rawPage = params.get("page") || "1";
  const page = /^\d{1,6}$/.test(rawPage) && Number(rawPage) > 0 ? Number(rawPage) : 1;
  return { by, page, q: (params.get("q") || "").slice(0, 160) };
}

export function rankingsRoute(state) {
  const params = new URLSearchParams();
  if (state.by === "weighted") params.set("by", "weighted");
  if (state.page > 1 && !state.q.trim()) params.set("page", String(state.page));
  if (state.q.trim()) params.set("q", state.q);
  const query = params.toString();
  return `#/rankings${query ? `?${query}` : ""}`;
}

function orderedMovies(archive, by) {
  let cache = sortedCache.get(archive);
  if (!cache) {
    cache = new Map();
    sortedCache.set(archive, cache);
  }
  if (!cache.has(by)) {
    const ordered = [...archive.movies].sort((a, b) => {
      const aRank = Number(by === "rating" ? a.ratingRank : a.overallRank);
      const bRank = Number(by === "rating" ? b.ratingRank : b.overallRank);
      if (aRank && bRank && aRank !== bRank) return aRank - bRank;
      if (by === "rating") {
        const ratingOrder = Number(b.rating) - Number(a.rating);
        if (ratingOrder) return ratingOrder;
        const votesOrder = Number(b.votes) - Number(a.votes);
        if (votesOrder) return votesOrder;
        return String(a.id).localeCompare(String(b.id), undefined, { numeric: true });
      }
      return String(a.id).localeCompare(String(b.id), undefined, { numeric: true });
    });
    cache.set(by, ordered);
  }
  return cache.get(by);
}

function rankFor(movie, by, fallback) {
  const rank = Number(by === "rating" ? movie.ratingRank : movie.overallRank);
  return rank > 0 ? rank : fallback;
}

function renderPodium(movies, archive, by, visible) {
  const podium = list("podium");
  if (!podium) return;
  podium.hidden = !visible;
  podium.replaceChildren();
  if (!visible) return;
  for (const [index, movie] of movies.slice(0, 3).entries()) {
    const item = template("tpl-podium");
    if (!item) continue;
    for (const [key, value] of Object.entries({
      rank: `#${number(rankFor(movie, by, index + 1))}`,
      title: movie.title,
      year: year(movie),
      director: director(movie),
      rating: score(movie.rating),
      votes: `${number(movie.votes)} votes`,
      fallbackTitle: movie.title
    })) {
      setText(item.querySelector(`[data-slot="${CSS.escape(key)}"]`), value);
    }
    const link = item.querySelector('[data-href="movie"]');
    if (link) link.href = `#/movie/${encodeURIComponent(movie.id)}`;
    const image = item.querySelector('[data-slot-img="backdrop"]');
    if (image) {
      const frame = image.closest("[data-frame]");
      setImage(image, frame, archive, "backdrop", movie.backdrop, movie.title);
    }
    podium.append(item);
  }
}

function renderPages(target, page, pages, total) {
  if (!target) return;
  target.replaceChildren();
  target.hidden = pages <= 1;
  if (pages <= 1) return;
  for (let current = 1; current <= pages; current += 1) {
    const link = template("tpl-rank-page");
    if (!link) continue;
    const start = (current - 1) * RANK_PAGE_SIZE + 1;
    const end = Math.min(current * RANK_PAGE_SIZE, total);
    setText(link.querySelector('[data-slot="label"]'), `${number(start)}\u2013${number(end)}`);
    link.href = rankingsRoute({ by: activeBy, page: current, q: "" });
    if (current === page) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
    target.append(link);
  }
}

let activeBy = "rating";

export function renderRankings(archive, route, store) {
  const view = one('[data-view="rankings"]');
  if (!view) return;
  const state = parseRankings(route.search);
  activeBy = state.by;
  const input = one("#rank-search", view);
  if (input && input.value !== state.q) input.value = state.q;
  for (const button of view.querySelectorAll('[data-action="rank-by"]')) {
    button.setAttribute("aria-pressed", String(button.dataset.value === state.by));
  }
  const ordered = orderedMovies(archive, state.by);
  const searching = Boolean(state.q.trim());
  const matches = searching ? ordered.filter((movie) => matchesSearch(movie, state.q)) : ordered;
  const pageCount = Math.ceil(matches.length / RANK_PAGE_SIZE);
  const page = searching || state.page > pageCount ? 1 : state.page;
  const shown = searching
    ? matches.slice(0, RANK_PAGE_SIZE)
    : matches.slice((page - 1) * RANK_PAGE_SIZE, page * RANK_PAGE_SIZE);
  const rankCount = one('[data-slot="rankCount"]', view);
  setText(rankCount, searching ? `${number(matches.length)} of ${number(ordered.length)} films` : `${number(ordered.length)} films`);
  setText(one('[data-slot="rankNote"]', view), state.by === "rating"
    ? "Ordered by TMDB rating, before rounding. Ties go to the film with more votes."
    : "Ordered by weighted score, which trusts ratings more when more people have voted.");
  const rows = list("rankRows", view);
  const table = block("rankTable", view);
  const empty = block("rankEmpty", view);
  if (table) table.hidden = matches.length === 0;
  if (empty) empty.hidden = matches.length > 0;
  if (rows) {
    rows.replaceChildren();
    for (const [index, movie] of shown.entries()) {
      const rank = rankFor(movie, state.by, (searching ? ordered.indexOf(movie) : (page - 1) * RANK_PAGE_SIZE + index) + 1);
      const row = renderRankingRow(movie, archive, rank);
      if (row) rows.append(row);
    }
  }
  renderPodium(ordered, archive, state.by, !searching && page === 1);
  renderPages(list("rankPages", view), page, searching ? 1 : pageCount, matches.length);
  renderPages(list("rankPagesEnd", view), page, searching ? 1 : pageCount, matches.length);
  return { ...state, page };
}

export function scrollRankingsTable() {
  const table = block("rankTable", one('[data-view="rankings"]') || document);
  if (!table) return;
  // Jump instead of gliding: the rows are new, and their heights settle while a smooth scroll runs.
  table.scrollIntoView({ behavior: "instant", block: "start" });
}
