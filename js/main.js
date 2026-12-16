import { DEFAULT_SORT, MAX_COMPARE, THEMES } from "./constants.js";
import { announce, byId, many, one, setText } from "./dom.js";
import { loadData, retryData } from "./data.js";
import { focusMain, focusViewHeading, navigate, startRouter } from "./router.js";
import { parseBrowse, routeForBrowse, serializeBrowse } from "./query.js";
import { flush, getCompare, getMine, initializeStore, setCompare, setMine, subscribe, toggleCompare, toggleWatch } from "./store.js";
import { initialTheme, applyTheme, bindThemeDialog, closeThemeDialog, openThemeDialog } from "./theme.js";
import { renderHome } from "./views/home.js";
import { readBrowseControls, renderBrowse, resetBrowseLimit, showMore } from "./views/browse.js";
import { currentMovieForRoute, renderMovie, syncMovieUser } from "./views/movie.js";
import { renderCompare } from "./views/compare.js";
import { renderMakingOf } from "./views/making-of.js";
import { parseRankings, rankingsRoute, renderRankings, scrollRankingsTable } from "./views/rankings.js";
import { renderTray } from "./tray.js";
import { movieForAction, compareButtonState, syncRankingMine } from "./cards.js";
import { shortDate } from "./format.js";
import { setUpSettings } from "./settings.js";
import { hideToast, showFavoriteToast } from "./toast.js";
import { renderFavoriteCount, renderFavorites } from "./views/favorites.js";

let archive = null;
let currentRoute = null;
let currentMovie = null;
let browseFilters = null;
let compareSearch = "";
let activeSuggestion = "";
let renderingRoute = false;

function setLoading(isLoading) {
  const loading = byId("loading");
  const error = byId("load-error");
  if (loading) loading.hidden = !isLoading;
  if (error) error.hidden = true;
}

function setLoadError() {
  const loading = byId("loading");
  const error = byId("load-error");
  if (loading) loading.hidden = true;
  if (error) error.hidden = false;
}

function setVisibleView(name) {
  for (const view of many("[data-view]")) view.hidden = view.dataset.view !== name;
  for (const link of many("[data-nav]")) {
    const active = link.dataset.nav === name || (name === "movie" && link.dataset.nav === "browse");
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function titleFor(route) {
  const titles = {
    home: "Sci-Fi Atlas",
    browse: "Browse the Atlas — Sci-Fi Atlas",
    rankings: "Rankings \u2014 Sci-Fi Atlas",
    favorites: "Favorites — Sci-Fi Atlas",
    compare: "Compare Films — Sci-Fi Atlas",
    "making-of": "Making of Sci-Fi Atlas",
    "not-found": "Page not found — Sci-Fi Atlas"
  };
  return titles[route.name] || "Sci-Fi Atlas";
}

function idsFromRoute(route) {
  const raw = route.search?.get("ids");
  if (raw == null) return null;
  const ids = raw.split(",").filter(Boolean).map(String);
  return [...new Set(ids.filter((id) => archive.movieById.has(id)))].slice(0, MAX_COMPARE);
}

function replaceCompareUrl(ids) {
  if (!currentRoute || currentRoute.name !== "compare") return;
  const hash = ids.length ? `#/compare?ids=${ids.map(encodeURIComponent).join(",")}` : "#/compare";
  navigate(hash, { replace: true, focus: false });
}

function renderRoute(route, meta) {
  if (!archive) return;
  renderingRoute = true;
  currentRoute = route;
  currentMovie = null;
  setVisibleView(route.name);
  const loading = byId("loading");
  const error = byId("load-error");
  if (loading) loading.hidden = true;
  if (error) error.hidden = true;
  document.title = titleFor(route);
  if (route.name === "browse") {
    browseFilters = parseBrowse(route.search, {
      subgenreIds: new Set(archive.subgenres.map((item) => item.id)),
      decades: archive.decades
    });
    renderBrowse(archive, browseFilters, storeApi, { preserveActive: !meta.restore });
  } else if (route.name === "home") {
    renderHome(archive);
  } else if (route.name === "rankings") {
    const rankingState = renderRankings(archive, route, storeApi);
    const canonical = rankingsRoute(rankingState || parseRankings(route.search));
    if (window.location.hash !== canonical) navigate(canonical, { replace: true, focus: false });
  } else if (route.name === "movie") {
    currentMovie = currentMovieForRoute(archive, route.id);
    if (!currentMovie) {
      route = { name: "not-found", key: "not-found" };
      currentRoute = route;
      setVisibleView(route.name);
      document.documentElement.dataset.route = route.name;
      document.title = titleFor(route);
    } else {
      renderMovie(archive, currentMovie);
    }
  } else if (route.name === "compare") {
    let ids = idsFromRoute(route);
    if (ids == null) {
      ids = getCompare();
      if (ids.length) {
        const url = new URL(window.location.href);
        url.hash = `#/compare?ids=${ids.map(encodeURIComponent).join(",")}`;
        window.history.replaceState(window.history.state, "", url);
      }
    } else {
      setCompare(ids);
      const canonicalIds = ids.join(",");
      if ((route.search.get("ids") || "") !== canonicalIds) {
        const url = new URL(window.location.href);
        url.hash = ids.length ? `#/compare?ids=${ids.map(encodeURIComponent).join(",")}` : "#/compare";
        window.history.replaceState(window.history.state, "", url);
      }
    }
    compareSearch = "";
    activeSuggestion = "";
    const input = one('#compare-add-input');
    if (input) input.value = "";
    renderCompare(archive, ids, storeApi, compareSearch, activeSuggestion);
  } else if (route.name === "favorites") {
    renderFavorites(archive, storeApi);
    hideToast();
  } else if (route.name === "making-of") {
    renderMakingOf(archive);
  }
  renderTray(currentRoute.name, archive.movieById);
  renderFavoriteCount(archive, storeApi);
  for (const item of many('[data-slot="fetchedAt"]')) setText(item, shortDate(archive.fetchedAt));
  renderingRoute = false;
  if (meta.focus && !meta.initial) focusViewHeading(currentRoute.name);
}

const storeApi = {
  getMine,
  hasWatch: (id) => getMine(id).watch === true
};

function syncMovieButtons(movie) {
  if (!movie) return;
  for (const button of many('[data-action="toggle-compare"], [data-action="toggle-watch"]')) {
    if (movieForAction(button)?.id === movie.id) compareButtonState(button.parentElement || button, movie);
  }
}

function syncCurrentCompare() {
  if (currentRoute?.name !== "compare") return;
  const ids = getCompare();
  replaceCompareUrl(ids);
  renderCompare(archive, ids, storeApi, compareSearch, activeSuggestion);
}

function handleStoreEvent(event) {
  if (!archive) return;
  if (event.type === "compare-change" || event.type === "compare-sync") {
    renderTray(currentRoute?.name || "", archive.movieById);
    if (!renderingRoute && currentRoute?.name === "compare") syncCurrentCompare();
    for (const movie of archive.movies) syncMovieButtons(movie);
    if (currentRoute?.name === "rankings") {
      for (const movie of archive.movies) syncRankingMine(movie);
    }
  }
  if (event.type === "user-change" || event.type === "user-sync" || event.type === "save") {
    if (event.type !== "save") {
      renderFavoriteCount(archive, storeApi);
      if (currentRoute?.name === "favorites") renderFavorites(archive, storeApi);
    }
    if (currentMovie) syncMovieUser(currentMovie, { protectActive: true });
    if (currentRoute?.name === "browse" && (browseFilters?.watch || event.type === "user-sync")) {
      renderBrowse(archive, browseFilters, storeApi, { resetLimit: false });
    }
    if (currentRoute?.name === "compare" && event.type === "user-sync") {
      renderCompare(archive, getCompare(), storeApi, compareSearch, activeSuggestion);
    }
    for (const movie of archive.movies) syncMovieButtons(movie);
    if (currentRoute?.name === "rankings") {
      for (const movie of archive.movies) syncRankingMine(movie);
    }
    if (event.type === "save") {
      const status = one('#my-notes [data-slot="saveStatus"]');
      if (status) setText(status, event.failed ? "Saving failed. Your changes remain on this page." : "Saved locally.");
    }
  }
  if (event.type === "theme-sync" && THEMES.includes(event.theme)) applyTheme(event.theme, { persist: false, updateUrl: false });
}

function commitBrowse(filters, replace = false) {
  const query = serializeBrowse(filters);
  const target = `#/browse${query ? `?${query}` : ""}`;
  navigate(target, { replace, focus: false });
}

function defaultDirection(sort) {
  return sort === "title" ? "asc" : "desc";
}

function clearBrowse() {
  browseFilters = {
    subs: [], decade: "", min: 0, rmin: "", rmax: "", q: "", watch: false,
    sort: DEFAULT_SORT, dir: "desc", view: "grid"
  };
  resetBrowseLimit();
  commitBrowse(browseFilters);
}

function movieForButton(button) {
  return movieForAction(button) || (button.closest('[data-view="movie"]') ? currentMovie : null);
}

function toggleMovieCompare(movie) {
  if (!movie) return;
  const result = toggleCompare(movie.id);
  if (result.refused) {
    announce(`Comparison is full. Remove a film before adding ${movie.title}.`);
    return;
  }
  announce(result.added ? `${movie.title} added to comparison.` : `${movie.title} removed from comparison.`);
  syncMovieButtons(movie);
  if (currentRoute?.name === "compare") syncCurrentCompare();
}

function addMovieToCompare(id) {
  const movie = archive.movieById.get(String(id));
  if (!movie) return;
  if (getCompare().includes(movie.id)) {
    announce(`${movie.title} is already in comparison.`);
    return;
  }
  const result = toggleCompare(movie.id);
  if (result.refused) {
    announce(`Comparison is full. Remove a film before adding ${movie.title}.`);
    return;
  }
  compareSearch = "";
  activeSuggestion = "";
  const input = one('#compare-add-input');
  if (input) input.value = "";
  syncCurrentCompare();
  announce(`${movie.title} added to comparison.`);
  input?.focus({ preventScroll: true });
}

function toggleFavorite(movie) {
  const onFavorites = currentRoute?.name === "favorites";
  const cards = () => many('[data-list="favorites"] [data-action="toggle-watch"]');
  const position = onFavorites ? cards().findIndex((button) => movieForAction(button)?.id === movie.id) : -1;
  const added = toggleWatch(movie.id);
  announce(`${movie.title} ${added ? "added to" : "removed from"} favorites.`);
  syncMovieButtons(movie);
  showFavoriteToast(movie, added, onFavorites);
  if (position >= 0 && !added) {
    // The card has gone, so keep keyboard users in place.
    const left = cards();
    if (left.length) left[Math.min(position, left.length - 1)].focus({ preventScroll: true });
    else focusViewHeading("favorites");
  }
}

function handleAction(action) {
  const name = action.dataset.action;
  if (name === "open-themes") openThemeDialog();
  if (name === "close-dialog") closeThemeDialog();
  if (name === "retry") loadArchive(true);
  if (name === "toggle-compare") toggleMovieCompare(movieForButton(action));
  if (name === "remove-compare") toggleMovieCompare(movieForButton(action));
  if (name === "toggle-watch") {
    const movie = movieForButton(action);
    if (!movie) return;
    toggleFavorite(movie);
  }
  if (name === "undo-favorite") {
    const movie = archive.movieById.get(byId("toast")?.dataset.movie || "");
    if (movie && !storeApi.hasWatch(movie.id)) toggleFavorite(movie);
  }
  if (name === "clear-compare") {
    setCompare([]);
    announce("Comparison selection cleared.");
    if (currentRoute?.name === "compare") syncCurrentCompare();
  }
  if (name === "clear-filters") clearBrowse();
  if (name === "rank-by" && currentRoute?.name === "rankings") {
    const state = parseRankings(currentRoute.search);
    navigate(rankingsRoute({ by: action.dataset.value === "weighted" ? "weighted" : "rating", page: 1, q: state.q }), { focus: false });
  }
  if (name === "toggle-dir") {
    const next = { ...browseFilters, dir: browseFilters.dir === "asc" ? "desc" : "asc" };
    browseFilters = next;
    commitBrowse(next);
  }
  if (name === "set-view") {
    const next = { ...browseFilters, view: action.dataset.value === "table" ? "table" : "grid" };
    browseFilters = next;
    commitBrowse(next);
  }
  if (name === "show-more") {
    showMore();
    renderBrowse(archive, browseFilters, storeApi, { resetLimit: false });
  }
  if (name === "clear-mine" && currentMovie) {
    setMine(currentMovie.id, { clear: true });
    syncMovieUser(currentMovie, { protectActive: false });
    announce("Your rating and note were cleared.");
  }
}

function updateBrowseFromForm(replace) {
  const filters = readBrowseControls(browseFilters);
  browseFilters = filters;
  commitBrowse(filters, replace);
}

function handleInput(event) {
  const target = event.target;
  if (target.matches?.("#rank-search") && currentRoute?.name === "rankings") {
    const state = parseRankings(currentRoute.search);
    navigate(rankingsRoute({ ...state, page: 1, q: target.value }), { replace: true, focus: false });
    return;
  }
  if (target.form?.id === "filters") {
    if (target.name === "q" || target.name === "min") updateBrowseFromForm(true);
    if (target.name === "min") {
      const output = one('[data-slot="minOut"]');
      if (output) output.textContent = target.value;
    }
    return;
  }
  if (target.matches?.('#my-notes input[name="mine"]') && currentMovie) {
    const rating = Number(target.value);
    setMine(currentMovie.id, { rating });
    const output = one('#my-notes [data-slot="mineOut"]');
    if (output) output.textContent = rating.toFixed(1);
    setText(one('#my-notes [data-slot="saveStatus"]'), "Saving…");
  } else if (target.matches?.('#my-notes textarea[name="note"]') && currentMovie) {
    setMine(currentMovie.id, { note: target.value });
    setText(one('#my-notes [data-slot="saveStatus"]'), "Saving…");
  } else if (target.matches?.('#compare-add-input')) {
    compareSearch = target.value;
    activeSuggestion = "";
    renderCompare(archive, getCompare(), storeApi, compareSearch, activeSuggestion);
  }
}

function handleChange(event) {
  const target = event.target;
  if (target.form?.id === "filters") {
    if (target.name === "q" || target.name === "min") return;
    if (target.name === "sort") {
      const filters = readBrowseControls(browseFilters);
      filters.dir = defaultDirection(filters.sort);
      browseFilters = filters;
      commitBrowse(filters);
      return;
    }
    updateBrowseFromForm(false);
    return;
  }
  if (target.matches?.('#my-notes input[name="mine"]') && currentMovie) {
    const rating = Number(target.value);
    setMine(currentMovie.id, { rating });
  }
}

function handleSubmit(event) {
  if (event.target.id === "filters") {
    event.preventDefault();
    updateBrowseFromForm(false);
    // Close the on-screen keyboard so the results are visible.
    if (document.activeElement?.id === "filter-q" && window.matchMedia("(pointer: coarse)").matches) document.activeElement.blur();
  } else if (event.target.id === "header-search") {
    event.preventDefault();
    const input = byId("header-q");
    const query = input?.value.trim() || "";
    if (!archive) return;
    if (input) {
      input.value = "";
      input.blur();
    }
    navigate(routeForBrowse({ subs: [], decade: "", min: 0, rmin: "", rmax: "", q: query, watch: false, sort: DEFAULT_SORT, dir: "desc", view: "grid" }));
  } else if (event.target.id === "my-notes") {
    event.preventDefault();
  }
}

function optionsForSearch() {
  return many('#compare-suggestions-list [role="option"]');
}

function handleCompareKeydown(event) {
  const input = event.target;
  if (!input.matches?.('#compare-add-input')) return;
  const options = optionsForSearch();
  const currentIndex = options.findIndex((option) => option.id === input.getAttribute("aria-activedescendant"));
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    if (!options.length) return;
    const next = event.key === "ArrowDown"
      ? (currentIndex + 1) % options.length
      : (currentIndex <= 0 ? options.length - 1 : currentIndex - 1);
    for (const [index, option] of options.entries()) option.setAttribute("aria-selected", String(index === next));
    input.setAttribute("aria-activedescendant", options[next].id);
    activeSuggestion = options[next].value;
  } else if (event.key === "Enter") {
    const option = options.find((item) => item.id === input.getAttribute("aria-activedescendant")) || options[0];
    if (option) {
      event.preventDefault();
      addMovieToCompare(option.value);
    }
  } else if (event.key === "Escape") {
    if (compareSearch) {
      event.preventDefault();
      compareSearch = "";
      activeSuggestion = "";
      input.value = "";
      renderCompare(archive, getCompare(), storeApi, "", "");
    }
  }
}

function handleClick(event) {
  const target = event.target;
  const skip = target.closest?.('a[href="#main"]');
  if (skip) {
    event.preventDefault();
    focusMain();
    return;
  }
  const routeLink = target.closest?.('a[href^="#/"]');
  if (routeLink && !event.defaultPrevented) {
    event.preventDefault();
    const previous = currentRoute?.name;
    const nextHash = routeLink.getAttribute("href");
    const nextIsRankings = nextHash.startsWith("#/rankings");
    const pageChange = previous === "rankings" && Boolean(routeLink.closest('[data-list="rankPages"], [data-list="rankPagesEnd"]'));
    navigate(nextHash, { focus: !(previous === "rankings" && nextIsRankings) });
    if (pageChange) window.requestAnimationFrame(scrollRankingsTable);
    return;
  }
  const option = target.closest?.('#compare-suggestions-list [role="option"]');
  if (option) {
    event.preventDefault();
    addMovieToCompare(option.value);
    return;
  }
  const themeChoice = target.closest?.("[data-set-theme]");
  if (themeChoice) {
    applyTheme(themeChoice.dataset.setTheme);
    closeThemeDialog();
    return;
  }
  const action = target.closest?.("[data-action]");
  if (action) {
    if (action.dataset.sortKey) {
      const key = action.dataset.sortKey;
      const next = {
        ...browseFilters,
        sort: key,
        dir: key === browseFilters.sort ? (browseFilters.dir === "asc" ? "desc" : "asc") : defaultDirection(key)
      };
      browseFilters = next;
      commitBrowse(next);
      return;
    }
    handleAction(action);
    return;
  }
  const sortButton = target.closest?.("[data-sort-key]");
  if (sortButton) {
    const key = sortButton.dataset.sortKey;
    const next = {
      ...browseFilters,
      sort: key,
      dir: key === browseFilters.sort ? (browseFilters.dir === "asc" ? "desc" : "asc") : defaultDirection(key)
    };
    browseFilters = next;
    commitBrowse(next);
  }
}

function setUpEvents() {
  document.addEventListener("click", handleClick);
  document.addEventListener("input", handleInput);
  document.addEventListener("change", handleChange);
  document.addEventListener("submit", handleSubmit);
  document.addEventListener("keydown", handleCompareKeydown);
  window.addEventListener("pagehide", flush);
  bindThemeDialog();
  subscribe(handleStoreEvent);
}

async function loadArchive(retry = false) {
  setLoading(true);
  try {
    archive = retry ? await retryData() : await loadData();
    const theme = initialTheme();
    initializeStore(archive.movies.map((movie) => movie.id), theme);
    applyTheme(theme, { persist: false, updateUrl: false });
    startRouter(renderRoute, flush);
  } catch {
    setLoadError();
  }
}

function collapseFiltersOnPhones() {
  const panel = byId("filter-panel");
  if (panel && window.matchMedia("(max-width: 900px)").matches) panel.open = false;
}

setUpEvents();
setUpSettings();
collapseFiltersOnPhones();
loadArchive(false);
