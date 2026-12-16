import { byId, one, setText } from "./dom.js";

let timer = 0;

export function hideToast() {
  window.clearTimeout(timer);
  const toast = byId("toast");
  if (toast) toast.hidden = true;
}

export function showFavoriteToast(movie, added, onFavoritesPage) {
  const toast = byId("toast");
  if (!toast) return;
  window.clearTimeout(timer);
  toast.dataset.movie = movie.id;
  setText(one('[data-slot="toastText"]', toast), added ? "Added to favorites" : "Removed from favorites");
  const link = one("[data-toast-link]", toast);
  if (link) link.hidden = onFavoritesPage || !added;
  const undo = one('[data-action="undo-favorite"]', toast);
  if (undo) undo.hidden = added;
  toast.hidden = false;
  timer = window.setTimeout(() => {
    // Leave it open while someone is using it.
    if (toast.matches(":hover, :focus-within")) timer = window.setTimeout(hideToast, 4000);
    else hideToast();
  }, 5000);
}
