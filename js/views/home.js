import { list, one, setText } from "../dom.js";
import { director, number, runtime, score, shortDate, year } from "../format.js";
import { setImage } from "../images.js";
import { fillSlots, fillMovieLink, renderTile, renderTopItem } from "../cards.js";

function dailyIndex(length) {
  if (!length) return 0;
  const date = new Date();
  const day = Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate());
  return Math.floor(day / 86400000) % length;
}

function heroMovie(archive) {
  const ranked = [...archive.movies].sort((a, b) => a.overallRank - b.overallRank);
  const candidates = ranked.slice(0, 20).filter((movie) => movie.backdrop);
  return candidates[dailyIndex(candidates.length)] || null;
}

function bestTileMovie(subgenre, archive, used) {
  const ordered = subgenre.movieIds.map((id) => archive.movieById.get(id)).filter(Boolean);
  const candidate = ordered.find((movie) => movie.backdrop && !used.has(movie.backdrop));
  if (candidate) {
    used.add(candidate.backdrop);
    return candidate;
  }
  return ordered.find((movie) => movie.backdrop && !used.has(movie.backdrop)) || null;
}

export function renderHome(archive) {
  const view = one('[data-view="home"]');
  if (!view) return;
  const featured = heroMovie(archive);
  const hero = one("[data-hero]", view);
  if (featured && hero) {
    fillSlots(hero, {
      title: featured.title,
      tagline: featured.tagline || "",
      year: year(featured),
      runtime: runtime(featured.runtime),
      director: director(featured),
      rating: score(featured.rating),
      votes: `${number(featured.votes)} votes`,
      fallbackTitle: featured.title
    });
    fillMovieLink(hero, featured);
    const image = one('[data-slot-img="backdrop"]', hero);
    setImage(image, image?.closest("[data-frame]"), archive, "backdrop", featured.backdrop, featured.title, { eager: true });
  }
  const tiles = list("tiles", view);
  if (tiles) {
    tiles.replaceChildren();
    const used = new Set();
    for (const subgenre of archive.subgenres) {
      const movie = bestTileMovie(subgenre, archive, used);
      const tile = renderTile(subgenre, movie, archive);
      if (tile) tiles.append(tile);
    }
  }
  const top = list("top10", view);
  if (top) {
    top.replaceChildren();
    const ranked = [...archive.movies].sort((a, b) => a.overallRank - b.overallRank).slice(0, 10);
    ranked.forEach((movie, index) => {
      const item = renderTopItem(movie, archive, index + 1);
      if (item) top.append(item);
    });
  }
  setText(one('[data-slot="movieCount"]', view), number(archive.movies.length));
  for (const item of document.querySelectorAll('[data-slot="fetchedAt"]')) setText(item, shortDate(archive.fetchedAt));
}
