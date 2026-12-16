export const DEFAULT_THEME = "event-horizon";
export const THEMES = [
  "event-horizon",
  "neo-kyoto",
  "orbital-white",
  "arrakis",
  "phosphor"
];
export const SORT_KEYS = ["weighted", "rating", "votes", "year", "runtime", "title", "mine"];
export const DEFAULT_SORT = "weighted";
export const PAGE_SIZE = 60;
export const RANK_PAGE_SIZE = 100;
export const MAX_COMPARE = 4;
export const USER_KEY = "sfa.user";
export const COMPARE_KEY = "sfa.compare";
export const THEME_KEY = "sfa.theme";
export const MOVIES_URL = new URL("../data/movies.json", import.meta.url);
export const EDITORIAL_URL = new URL("../data/editorial.json", import.meta.url);
export const REPORT_URL = new URL("../data/agent-report.json", import.meta.url);
export const TMDB_BASE = "https://www.themoviedb.org/movie/";
export const IMDB_BASE = "https://www.imdb.com/title/";
