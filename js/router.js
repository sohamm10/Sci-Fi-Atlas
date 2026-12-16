import { safeId } from "./format.js";

let onRoute = () => {};
let beforeRoute = () => {};
let lastHash = "";
let started = false;
let scrollTimer = 0;

export function parseRoute(hash = window.location.hash) {
  const value = hash.startsWith("#") ? hash.slice(1) : hash;
  if (value === "" || value === "/") return { name: "home", key: "home" };
  if (!value.startsWith("/")) return null;
  if (value === "/favorites") return { name: "favorites", key: "favorites" };
  if (value === "/making-of") return { name: "making-of", key: "making-of" };
  if (value.startsWith("/rankings")) {
    const [path, search = ""] = value.split("?", 2);
    if (path !== "/rankings") return { name: "not-found", key: "not-found" };
    return { name: "rankings", key: "rankings", search: new URLSearchParams(search) };
  }
  if (value.startsWith("/browse")) {
    const [path, search = ""] = value.split("?", 2);
    if (path !== "/browse") return { name: "not-found", key: "not-found" };
    return { name: "browse", key: "browse", search: new URLSearchParams(search) };
  }
  if (value.startsWith("/movie/")) {
    const id = safeId(value.slice("/movie/".length));
    return id ? { name: "movie", key: `movie:${id}`, id } : { name: "not-found", key: "not-found" };
  }
  if (value.startsWith("/compare")) {
    const [path, search = ""] = value.split("?", 2);
    if (path !== "/compare") return { name: "not-found", key: "not-found" };
    return { name: "compare", key: "compare", search: new URLSearchParams(search) };
  }
  return { name: "not-found", key: "not-found" };
}

function emitRoute({ focus = true, restore = false, initial = false } = {}) {
  const hash = window.location.hash || "#/";
  if (hash === lastHash && started) return;
  lastHash = hash;
  const route = parseRoute(hash);
  if (!route) return;
  document.documentElement.dataset.route = route.name;
  onRoute(route, { focus, restore, initial });
}

function saveCurrentScroll() {
  const state = window.history.state && typeof window.history.state === "object"
    ? window.history.state
    : {};
  window.history.replaceState({ ...state, __sfaScroll: window.scrollY }, "", window.location.href);
}

function handleScroll() {
  window.clearTimeout(scrollTimer);
  const hash = window.location.hash;
  scrollTimer = window.setTimeout(() => {
    if (window.location.hash === hash) saveCurrentScroll();
  }, 100);
}

function handlePopState(event) {
  window.clearTimeout(scrollTimer);
  const previous = parseRoute(lastHash);
  const next = parseRoute(window.location.hash);
  beforeRoute();
  emitRoute({ focus: !["browse", "rankings"].includes(next?.name) || previous?.name !== next?.name, restore: true });
  const scroll = Number(event.state?.__sfaScroll);
  window.requestAnimationFrame(() => window.scrollTo(0, Number.isFinite(scroll) ? scroll : 0));
}

function handleHashChange() {
  const hash = window.location.hash;
  if (hash === lastHash) return;
  const next = parseRoute(hash);
  if (!next) return;
  const previous = parseRoute(lastHash);
  emitRoute({ focus: !["browse", "rankings"].includes(next.name) || previous?.name !== next.name, restore: false });
  window.requestAnimationFrame(() => window.scrollTo(0, 0));
}

export function startRouter(renderRoute, flushBeforeRoute = () => {}) {
  onRoute = renderRoute;
  beforeRoute = flushBeforeRoute;
  if (started) return;
  started = true;
  lastHash = "";
  window.addEventListener("popstate", handlePopState);
  window.addEventListener("hashchange", handleHashChange);
  window.addEventListener("scroll", handleScroll, { passive: true });
  if (parseRoute(window.location.hash || "#/")) {
    emitRoute({ focus: false, restore: false, initial: true });
  } else {
    lastHash = window.location.hash;
    document.documentElement.dataset.route = "home";
    onRoute({ name: "home", key: "home" }, { focus: false, restore: false, initial: true });
  }
}

export function navigate(hash, { replace = false, focus = true } = {}) {
  const target = hash.startsWith("#") ? hash : `#${hash}`;
  if (target === window.location.hash) return;
  window.clearTimeout(scrollTimer);
  beforeRoute();
  saveCurrentScroll();
  const state = { __sfaScroll: focus ? 0 : window.scrollY };
  const url = `${window.location.pathname}${window.location.search}${target}`;
  if (replace) window.history.replaceState(state, "", url);
  else window.history.pushState(state, "", url);
  emitRoute({ focus, restore: false });
  if (focus) window.scrollTo(0, 0);
}

export function focusMain() {
  const main = document.getElementById("main");
  if (!main) return;
  main.focus({ preventScroll: true });
}

export function focusViewHeading(name) {
  const view = document.querySelector(`[data-view="${CSS.escape(name)}"]`);
  const heading = view?.querySelector("h1");
  heading?.focus({ preventScroll: true });
}
