import { DEFAULT_SORT, SORT_KEYS } from "./constants.js";
import { foldText } from "./format.js";

const DEFAULTS = Object.freeze({
  subs: [],
  decade: "",
  min: 0,
  rmin: "",
  rmax: "",
  q: "",
  watch: false,
  sort: DEFAULT_SORT,
  dir: "desc",
  view: "grid"
});

function allowed(value, values) {
  return values.has(value) ? value : "";
}

export function parseBrowse(search, { subgenreIds = new Set(), decades = new Set() } = {}) {
  const params = search instanceof URLSearchParams ? search : new URLSearchParams(search);
  const subs = Array.from(new Set((params.get("sub") || "").split(",")
    .map((item) => item.trim())
    .filter((item) => subgenreIds.has(item))));
  const decade = allowed(params.get("decade") || "", decades);
  const rminValue = params.get("rmin");
  const rmaxValue = params.get("rmax");
  const rmin = rminValue != null && /^\d{1,3}$/.test(rminValue) && Number(rminValue) <= 600 ? rminValue : "";
  const rmax = rmaxValue != null && /^\d{1,3}$/.test(rmaxValue) && Number(rmaxValue) <= 600 ? rmaxValue : "";
  const sort = SORT_KEYS.includes(params.get("sort")) ? params.get("sort") : DEFAULT_SORT;
  const defaultDir = sort === "title" ? "asc" : "desc";
  const dir = params.get("dir") === "asc" || params.get("dir") === "desc" ? params.get("dir") : defaultDir;
  const view = params.get("view") === "table" ? "table" : "grid";
  const minRaw = params.get("min");
  const minNumber = minRaw == null ? 0 : Number(minRaw);
  const parsedMin = Number.isFinite(minNumber) && minNumber >= 0 && minNumber <= 9 && Number.isInteger(minNumber * 2)
    ? minNumber : 0;
  const query = (params.get("q") || "").slice(0, 160);
  return {
    ...DEFAULTS,
    subs,
    decade,
    min: parsedMin,
    rmin,
    rmax,
    q: query,
    watch: params.get("watch") === "1",
    sort,
    dir,
    view
  };
}

export function serializeBrowse(filters) {
  const params = new URLSearchParams();
  if (filters.subs.length) params.set("sub", [...new Set(filters.subs)].sort().join(","));
  if (filters.decade) params.set("decade", filters.decade);
  if (filters.min > 0) params.set("min", String(filters.min));
  if (filters.rmin !== "") params.set("rmin", String(filters.rmin));
  if (filters.rmax !== "") params.set("rmax", String(filters.rmax));
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.watch) params.set("watch", "1");
  if (filters.sort !== DEFAULT_SORT) params.set("sort", filters.sort);
  const defaultDir = filters.sort === "title" ? "asc" : "desc";
  if (filters.dir !== defaultDir) params.set("dir", filters.dir);
  if (filters.view !== "grid") params.set("view", filters.view);
  return params.toString();
}

export function routeForBrowse(filters) {
  const query = serializeBrowse(filters);
  return `#/browse${query ? `?${query}` : ""}`;
}

export function matchesSearch(movie, query) {
  const words = foldText(query).trim().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const text = movie.searchText || "";
  return words.every((word) => text.includes(word));
}

export function filterMovies(movies, filters, store) {
  const subs = filters.subs;
  const minYear = filters.decade ? Number(filters.decade) : null;
  const rmin = filters.rmin === "" ? null : Number(filters.rmin);
  const rmax = filters.rmax === "" ? null : Number(filters.rmax);
  return movies.filter((movie) => {
    if (subs.length && !subs.some((id) => movie.subgenres.includes(id))) return false;
    if (minYear != null && (movie.year == null || movie.year < minYear || movie.year >= minYear + 10)) return false;
    if (Number(movie.rating) < filters.min) return false;
    if (rmin != null && (!movie.runtime || movie.runtime < rmin)) return false;
    if (rmax != null && (!movie.runtime || movie.runtime > rmax)) return false;
    if (!matchesSearch(movie, filters.q)) return false;
    if (filters.watch && !store.hasWatch(movie.id)) return false;
    return true;
  });
}

const titleOrder = new Intl.Collator(undefined, { numeric: true });

function sortValue(movie, key, store) {
  if (key === "title") return foldText(movie.title).replace(/^(?:the|an?)\s+/, "");
  if (key === "mine") return store.getMine(movie.id).rating ?? null;
  return Number(movie[key]);
}

export function sortMovies(movies, filters, store) {
  const direction = filters.dir === "asc" ? 1 : -1;
  const key = filters.sort;
  return [...movies].sort((a, b) => {
    const av = sortValue(a, key, store);
    const bv = sortValue(b, key, store);
    if (key === "mine") {
      if (av == null && bv != null) return 1;
      if (bv == null && av != null) return -1;
    }
    if (typeof av === "string" && typeof bv === "string") {
      const order = titleOrder.compare(av, bv);
      if (order) return order * direction;
    } else {
      const order = (Number(av) || 0) - (Number(bv) || 0);
      if (order) return order * direction;
    }
    return Number(a.overallRank) - Number(b.overallRank);
  });
}

export function selectMovies(movies, filters, store) {
  return sortMovies(filterMovies(movies, filters, store), filters, store);
}
