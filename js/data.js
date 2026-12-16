import { EDITORIAL_URL, MOVIES_URL, REPORT_URL } from "./constants.js";
import { foldText, safeId } from "./format.js";

let loadPromise = null;
let archive = null;

async function fetchJson(url, required = true) {
  try {
    const response = await fetch(url, { cache: "no-cache" });
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    return await response.json();
  } catch (error) {
    if (required) throw error;
    return null;
  }
}

function validMovie(movie) {
  return movie && safeId(movie.id) && typeof movie.title === "string" && movie.title.length > 0;
}

function validBase(value) {
  if (typeof value !== "string" || !value.trim()) return "";
  if (/^(?:javascript|data|vbscript):/i.test(value) || value.startsWith("//")) return "";
  try {
    const parsed = new URL(value, window.location.href);
    if (!new Set(["http:", "https:"]).has(parsed.protocol) || parsed.username || parsed.password || parsed.search || parsed.hash) return "";
    return value;
  } catch {
    return "";
  }
}

function buildArchive(raw, editorial, report) {
  if (!raw || raw.schema !== 1 || !Array.isArray(raw.movies) || !Array.isArray(raw.subgenres)) {
    throw new Error("The film catalogue has an invalid format.");
  }
  const movies = raw.movies.filter(validMovie).map((movie) => {
    const normalized = {
      ...movie,
      id: String(movie.id),
      year: Number(movie.year) || Number(movie.releaseDate?.slice?.(0, 4)) || null,
      runtime: Number(movie.runtime) || null,
      rating: Number(movie.rating) || 0,
      votes: Number(movie.votes) || 0,
      weighted: Number(movie.weighted) || 0,
      overallRank: Number(movie.overallRank) || 0,
      ratingRank: Number(movie.ratingRank) || 0,
      subgenres: Array.isArray(movie.subgenres) ? movie.subgenres.map(String) : [],
      directors: Array.isArray(movie.directors) ? movie.directors.filter((item) => typeof item === "string") : [],
      cast: Array.isArray(movie.cast) ? movie.cast.slice(0, 8) : []
    };
    const searchFields = [normalized.title, normalized.originalTitle, ...normalized.directors,
      ...normalized.cast.flatMap((person) => [person?.name, person?.character])];
    normalized.searchText = foldText(searchFields.filter(Boolean).join(" "));
    return normalized;
  });
  const movieById = new Map(movies.map((movie) => [movie.id, movie]));
  const subgenres = raw.subgenres.filter((sub) => typeof sub.id === "string" && /^[a-z][a-z0-9-]{0,40}$/.test(sub.id))
    .map((sub) => ({ ...sub, id: sub.id, movieIds: Array.isArray(sub.movieIds) ? sub.movieIds.map(String) : [] }));
  const subgenreById = new Map(subgenres.map((sub) => [sub.id, sub]));
  const decades = new Set(movies.map((movie) => movie.year ? String(Math.floor(movie.year / 10) * 10) : "")
    .filter((decade) => /^\d{4}$/.test(decade)));
  return {
    fetchedAt: raw.fetchedAt,
    imageBase: validBase(raw.imageBase),
    ranking: raw.ranking || {},
    movies,
    movieById,
    subgenres,
    subgenreById,
    decades,
    editorial: editorial && typeof editorial === "object" ? editorial : { subgenres: {}, takes: {} },
    report: report && typeof report === "object" ? report : null
  };
}

export function loadData() {
  if (!loadPromise) {
    loadPromise = Promise.all([
      fetchJson(MOVIES_URL),
      fetchJson(EDITORIAL_URL, false),
      fetchJson(REPORT_URL, false)
    ]).then(([movies, editorial, report]) => {
      archive = buildArchive(movies, editorial, report);
      return archive;
    }).catch((error) => {
      loadPromise = null;
      throw error;
    });
  }
  return loadPromise;
}

export function getArchive() {
  return archive;
}

export function retryData() {
  archive = null;
  loadPromise = null;
  return loadData();
}
