import { template, setText, setSafeHref, many } from "./dom.js";
import { director, number, runtime, score, year } from "./format.js";
import { setImage } from "./images.js";
import { getMine, getCompare, hasWatch } from "./store.js";

const actionMovies = new WeakMap();

export function movieForAction(element) {
  return actionMovies.get(element) || null;
}

function registerActions(root, movie) {
  for (const button of many('[data-action="toggle-compare"], [data-action="toggle-watch"], [data-action="remove-compare"]', root)) {
    actionMovies.set(button, movie);
  }
}

export function fillSlots(root, values) {
  for (const [key, value] of Object.entries(values)) {
    for (const element of many(`[data-slot="${CSS.escape(key)}"]`, root)) setText(element, value);
  }
}

export function fillMovieLink(root, movie) {
  setSafeHref(root.querySelector('[data-href="movie"]'), `#/movie/${encodeURIComponent(movie.id)}`);
}

function syncButtons(root, movie) {
  const compared = getCompare().includes(movie.id);
  const watch = hasWatch(movie.id);
  for (const button of many('[data-action="toggle-compare"]', root)) {
    button.setAttribute("aria-pressed", String(compared));
    button.setAttribute("aria-label", `${compared ? "Remove" : "Add"} ${movie.title} ${compared ? "from" : "to"} comparison`);
  }
  for (const button of many('[data-action="toggle-watch"]', root)) {
    button.setAttribute("aria-pressed", String(watch));
    button.setAttribute("aria-label", `${watch ? "Remove" : "Add"} ${movie.title} ${watch ? "from" : "to"} watchlist`);
  }
  registerActions(root, movie);
}

export function renderCard(movie, archive, options = {}) {
  const row = options.table === true;
  const element = template(row ? "tpl-row" : "tpl-card");
  if (!element) return null;
  const mine = getMine(movie.id);
  const rank = options.rank ?? movie.overallRank;
  const mineScore = mine.rating == null ? "" : score(mine.rating, 1);
  const mineText = row ? mineScore || "—" : mineScore && `My rating ${mineScore}`;
  fillSlots(element, {
    title: movie.title,
    year: year(movie),
    rank: rank ? `#${rank}` : "—",
    rating: score(movie.rating),
    votes: row ? number(movie.votes) : `${number(movie.votes)} votes`,
    runtime: runtime(movie.runtime),
    director: director(movie),
    mine: mineText
  });
  const mineSlot = element.querySelector('[data-slot="mine"]');
  if (mineSlot) mineSlot.hidden = !mineText;
  fillMovieLink(element, movie);
  const image = element.querySelector('[data-slot-img="poster"]');
  setImage(image, image?.closest("[data-frame]"), archive, "poster", movie.poster, movie.title);
  syncButtons(element, movie);
  return element;
}

export function renderTile(subgenre, movie, archive) {
  const element = template("tpl-tile");
  if (!element) return null;
  element.dataset.sub = subgenre.id;
  fillSlots(element, { name: subgenre.name, count: `${number(subgenre.count)} films`, fallbackTitle: movie?.title || subgenre.name });
  setSafeHref(element, `#/browse?sub=${encodeURIComponent(subgenre.id)}`);
  const image = element.querySelector('[data-slot-img="backdrop"]');
  setImage(image, image?.closest("[data-frame]"), archive, "backdrop", movie?.backdrop, movie?.title || subgenre.name);
  return element;
}

export function renderTopItem(movie, archive, rank) {
  const element = template("tpl-top");
  if (!element) return null;
  fillSlots(element, {
    rank: String(rank),
    title: movie.title,
    year: year(movie),
    rating: score(movie.rating),
    votes: `${number(movie.votes)} votes`,
    director: director(movie),
    fallbackTitle: movie.title
  });
  fillMovieLink(element, movie);
  const image = element.querySelector('[data-slot-img="poster"]');
  setImage(image, image?.closest("[data-frame]"), archive, "poster", movie.poster, movie.title);
  return element;
}

export function compareButtonState(root, movie) {
  syncButtons(root, movie);
}
