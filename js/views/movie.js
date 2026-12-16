import { IMDB_BASE, TMDB_BASE } from "../constants.js";
import { list, one, setSafeHref, setText, template } from "../dom.js";
import { director, number, runtime, score, year } from "../format.js";
import { setImage } from "../images.js";
import { compareButtonState } from "../cards.js";
import { getMine, saveFailed } from "../store.js";

function hideIfEmpty(element, value) {
  if (!element) return;
  element.hidden = !value;
}

function renderChips(archive, movie) {
  const chips = list("chips");
  if (!chips) return;
  chips.replaceChildren();
  for (const id of movie.subgenres) {
    const subgenre = archive.subgenreById.get(id);
    if (!subgenre) continue;
    const chip = template("tpl-chip");
    if (!chip) continue;
    chip.dataset.sub = id;
    setText(one('[data-slot="name"]', chip), subgenre.name);
    const rank = movie.ranks?.[id];
    setText(one('[data-slot="rank"]', chip), rank ? `#${rank}` : "");
    chip.href = `#/browse?sub=${encodeURIComponent(id)}`;
    chips.append(chip);
  }
}

function renderCast(movie) {
  const cast = list("cast");
  if (!cast) return;
  cast.replaceChildren();
  for (const person of movie.cast || []) {
    const item = template("tpl-cast");
    if (!item) continue;
    setText(one('[data-slot="name"]', item), person?.name || "");
    setText(one('[data-slot="character"]', item), person?.character || "");
    cast.append(item);
  }
}

function renderNoteControls(movie) {
  const form = one("#my-notes");
  if (!form) return;
  const entry = getMine(movie.id);
  const rating = form.elements.namedItem("mine");
  const note = form.elements.namedItem("note");
  if (rating) rating.value = String(entry.rating ?? 7);
  if (note) note.value = entry.note || "";
  setText(one('[data-slot="mineOut"]', form), entry.rating == null ? "Not rated" : score(entry.rating, 1));
  setText(one('[data-slot="saveStatus"]', form), saveFailed() ? "Saving failed. Your changes remain on this page." : "");
}

export function syncMovieUser(movie, { protectActive = true } = {}) {
  if (!movie) return;
  const form = one("#my-notes");
  if (!form) return;
  const entry = getMine(movie.id);
  const rating = form.elements.namedItem("mine");
  const note = form.elements.namedItem("note");
  if (rating && (!protectActive || document.activeElement !== rating)) rating.value = String(entry.rating ?? 7);
  if (note && (!protectActive || document.activeElement !== note)) note.value = entry.note || "";
  if (!protectActive || (document.activeElement !== rating && document.activeElement !== note)) {
    setText(one('[data-slot="mineOut"]', form), entry.rating == null ? "Not rated" : score(entry.rating, 1));
  }
  setText(one('[data-slot="saveStatus"]', form), saveFailed() ? "Saving failed. Your changes remain on this page." : "");
}

export function renderMovie(archive, movie) {
  const view = one('[data-view="movie"]');
  if (!view || !movie) return;
  const values = {
    title: movie.title,
    originalTitle: movie.originalTitle && movie.originalTitle !== movie.title ? movie.originalTitle : "",
    tagline: movie.tagline || "",
    year: year(movie),
    runtime: runtime(movie.runtime),
    director: director(movie),
    rating: score(movie.rating),
    votes: number(movie.votes),
    weighted: score(movie.weighted, 2),
    overallRank: movie.overallRank ? `#${movie.overallRank}` : "—",
    ratingRank: movie.ratingRank ? `#${number(movie.ratingRank)} of ${number(archive.movies.length)}` : "—",
    overview: movie.overview || "",
    fallbackTitle: movie.title
  };
  for (const [name, value] of Object.entries(values)) {
    for (const element of view.querySelectorAll(`[data-slot="${CSS.escape(name)}"]`)) setText(element, value);
  }
  const original = one('[data-slot="originalTitle"]', view);
  hideIfEmpty(original, values.originalTitle);
  const tagline = one('[data-slot="tagline"]', view);
  hideIfEmpty(tagline, values.tagline);
  const overview = one('[data-slot="overview"]', view);
  const plot = overview?.closest("section");
  hideIfEmpty(plot, values.overview);
  const backdrop = one('[data-slot-img="backdrop"]', view);
  const poster = one('[data-slot-img="poster"]', view);
  setImage(backdrop, backdrop?.closest("[data-frame]"), archive, "backdrop", movie.backdrop, movie.title, { eager: true });
  setImage(poster, poster?.closest("[data-frame]"), archive, "poster", movie.poster, movie.title, { eager: true });
  renderChips(archive, movie);
  const chips = list("chips", view);
  if (chips) chips.hidden = !movie.subgenres.length;
  renderCast(movie);
  const tmdb = Number(movie.id) > 0 ? `${TMDB_BASE}${encodeURIComponent(movie.id)}` : "";
  const imdb = typeof movie.imdbId === "string" && /^tt\d{5,12}$/.test(movie.imdbId)
    ? `${IMDB_BASE}${encodeURIComponent(movie.imdbId)}/` : "";
  setSafeHref(one('[data-href="tmdb"]', view), tmdb);
  setSafeHref(one('[data-href="imdb"]', view), imdb);
  const take = archive.editorial?.takes?.[movie.id];
  const takeBlock = one('[data-block="take"]', view);
  if (takeBlock) {
    takeBlock.hidden = typeof take !== "string" || !take.trim();
    setText(one('[data-slot="take"]', takeBlock), take || "");
  }
  renderNoteControls(movie);
  compareButtonState(view, movie);
  document.title = `${movie.title} — Sci-Fi Atlas`;
}

export function currentMovieForRoute(archive, id) {
  return archive.movieById.get(String(id)) || null;
}
