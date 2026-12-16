import { THEMES, THEME_KEY } from "./constants.js";
import { byId, many } from "./dom.js";
import { setThemeId } from "./store.js";

export function initialTheme() {
  let requested = "";
  let saved = "";
  try {
    requested = new URLSearchParams(window.location.search).get("theme") || "";
  } catch {
    requested = "";
  }
  try { saved = window.localStorage.getItem(THEME_KEY) || ""; } catch { saved = ""; }
  const value = THEMES.includes(requested) ? requested : THEMES.includes(saved) ? saved : "event-horizon";
  try {
    if (THEMES.includes(requested)) window.localStorage.setItem(THEME_KEY, requested);
  } catch {}
  return value;
}

export function applyTheme(id, { persist = true, updateUrl = true } = {}) {
  if (!THEMES.includes(id)) return false;
  document.documentElement.dataset.theme = id;
  for (const button of many("[data-set-theme]")) {
    button.setAttribute("aria-pressed", String(button.dataset.setTheme === id));
  }
  if (persist) setThemeId(id);
  if (updateUrl) {
    try {
      const url = new URL(window.location.href);
      if (url.searchParams.has("theme")) {
        url.searchParams.set("theme", id);
        window.history.replaceState(window.history.state, "", url);
      }
    } catch {}
  }
  return true;
}

let returnFocus = null;
let dialogBound = false;

export function openThemeDialog() {
  const dialog = byId("theme-dialog");
  if (!dialog) return;
  returnFocus = document.activeElement;
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

export function closeThemeDialog() {
  const dialog = byId("theme-dialog");
  if (!dialog) return;
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  returnFocus?.focus?.({ preventScroll: true });
  returnFocus = null;
}

export function bindThemeDialog() {
  const dialog = byId("theme-dialog");
  if (!dialog || dialogBound) return;
  dialogBound = true;
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeThemeDialog();
  });
  dialog.addEventListener("close", () => {
    if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true });
    returnFocus = null;
  });
}
