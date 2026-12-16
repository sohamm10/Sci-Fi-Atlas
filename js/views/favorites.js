import { list, one, block, setText } from "../dom.js";
import { number } from "../format.js";
import { renderCard } from "../cards.js";

export function favoriteMovies(archive, store) {
  return archive.movies
    .filter((movie) => store.hasWatch(movie.id))
    .sort((a, b) => a.ratingRank - b.ratingRank);
}

export function renderFavoriteCount(archive, store) {
  const count = favoriteMovies(archive, store).length;
  const link = one('[data-nav="favorites"]');
  const badge = one('[data-slot="favoriteCount"]');
  if (badge) {
    badge.textContent = number(count);
    badge.hidden = count === 0;
  }
  if (link) link.setAttribute("aria-label", `Favorites, ${number(count)} ${count === 1 ? "film" : "films"}`);
}

export function renderFavorites(archive, store) {
  const view = one('[data-view="favorites"]');
  if (!view) return;
  const movies = favoriteMovies(archive, store);
  const grid = list("favorites", view);
  const empty = block("favoritesEmpty", view);
  setText(one('[data-slot="favoriteTotal"]', view), `${number(movies.length)} ${movies.length === 1 ? "film" : "films"}`);
  if (empty) empty.hidden = movies.length > 0;
  if (!grid) return;
  grid.hidden = movies.length === 0;
  grid.replaceChildren();
  for (const movie of movies) {
    const card = renderCard(movie, archive, { rank: movie.ratingRank });
    if (card) grid.append(card);
  }
}
