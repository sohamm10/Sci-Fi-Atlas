import { COMPARE_KEY, MAX_COMPARE, THEME_KEY, USER_KEY } from "./constants.js";
import { safeId } from "./format.js";

let knownIds = null;
let userData = {};
let compareIds = [];
let themeId = "event-horizon";
let saveTimer = 0;
let pendingUserWrite = false;
let userWriteFailed = false;
const subscribers = new Set();
const dirtyFields = new Map();

function read(key) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key, value) {
  try {
    window.localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

function parseJson(raw, fallback) {
  if (!raw) return fallback;
  try {
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function validUser(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const next = {};
  for (const [rawId, entry] of Object.entries(value)) {
    const id = safeId(rawId);
    // Keep entries for films that are not in the current data, so a refresh never deletes notes.
    if (!id || !entry || typeof entry !== "object") continue;
    const clean = {};
    const rating = Number(entry.rating);
    if (Number.isFinite(rating) && rating >= 1 && rating <= 10 && Number.isInteger(rating * 2)) {
      clean.rating = rating;
    }
    if (typeof entry.note === "string") clean.note = entry.note.slice(0, 1000);
    if (entry.watch === true) clean.watch = true;
    if (Object.keys(clean).length) next[id] = clean;
  }
  return next;
}

function validCompare(value) {
  if (!Array.isArray(value)) return [];
  const seen = new Set();
  const result = [];
  for (const candidate of value) {
    const id = safeId(candidate);
    if (!id || (knownIds && !knownIds.has(id)) || seen.has(id)) continue;
    seen.add(id);
    result.push(id);
    if (result.length === MAX_COMPARE) break;
  }
  return result;
}

function emit(type, detail = {}) {
  for (const callback of subscribers) callback({ type, ...detail });
}

function saveUserNow() {
  if (!pendingUserWrite) return !userWriteFailed;
  pendingUserWrite = false;
  userWriteFailed = !write(USER_KEY, JSON.stringify(userData));
  if (!userWriteFailed) dirtyFields.clear();
  emit("save", { failed: userWriteFailed });
  return !userWriteFailed;
}

function mergeDirtyFields(incoming) {
  const merged = { ...incoming };
  for (const [id, fields] of dirtyFields) {
    const local = userData[id] || {};
    const entry = { ...(merged[id] || {}) };
    for (const field of fields) {
      if (Object.hasOwn(local, field)) entry[field] = local[field];
      else delete entry[field];
    }
    if (Object.keys(entry).length) merged[id] = entry;
    else delete merged[id];
  }
  return merged;
}

export function initializeStore(ids, initialTheme) {
  knownIds = new Set(ids.map(String));
  userData = validUser(parseJson(read(USER_KEY), {}));
  compareIds = validCompare(parseJson(read(COMPARE_KEY), []));
  themeId = initialTheme;
  window.removeEventListener("storage", onStorage);
  window.addEventListener("storage", onStorage);
}

function onStorage(event) {
  if (event.key === null) {
    userData = mergeDirtyFields({});
    compareIds = [];
    emit("user-sync", { user: getUser() });
    emit("compare-sync", { compare: [] });
    return;
  }
  if (event.key === USER_KEY) {
    userData = mergeDirtyFields(validUser(parseJson(event.newValue, {})));
    if (dirtyFields.size) {
      pendingUserWrite = true;
      window.clearTimeout(saveTimer);
      saveTimer = window.setTimeout(saveUserNow, 450);
    }
    emit("user-sync", { user: getUser() });
  } else if (event.key === COMPARE_KEY) {
    compareIds = validCompare(parseJson(event.newValue, []));
    emit("compare-sync", { compare: [...compareIds] });
  } else if (event.key === THEME_KEY && typeof event.newValue === "string") {
    emit("theme-sync", { theme: event.newValue });
  }
}

export function subscribe(callback) {
  subscribers.add(callback);
  return () => subscribers.delete(callback);
}

export function getUser() {
  return userData;
}

export function getMine(id) {
  return userData[String(id)] || {};
}

export function hasWatch(id) {
  return getMine(id).watch === true;
}

export function setMine(id, patch, { immediate = false } = {}) {
  const key = safeId(id);
  if (!key || (knownIds && !knownIds.has(key))) return;
  const next = { ...getMine(key), ...patch };
  const fields = dirtyFields.get(key) || new Set();
  for (const field of ["rating", "note", "watch"]) {
    if (Object.hasOwn(patch, field)) fields.add(field);
  }
  if (patch.clear) {
    fields.add("rating");
    fields.add("note");
  }
  dirtyFields.set(key, fields);
  if (patch.clear) {
    delete next.rating;
    delete next.note;
    delete next.clear;
  }
  const rating = Number(next.rating);
  if (next.rating != null && (!Number.isFinite(rating) || rating < 1 || rating > 10 || !Number.isInteger(rating * 2))) {
    delete next.rating;
  } else if (next.rating != null) {
    next.rating = rating;
  }
  if (typeof next.note === "string") next.note = next.note.slice(0, 1000);
  if (next.watch !== true) delete next.watch;
  if (Object.keys(next).length) userData[key] = next;
  else delete userData[key];
  pendingUserWrite = true;
  userWriteFailed = false;
  window.clearTimeout(saveTimer);
  if (immediate) saveUserNow();
  else saveTimer = window.setTimeout(saveUserNow, 450);
  emit("user-change", { id: key, entry: getMine(key) });
}

export function toggleWatch(id) {
  const key = String(id);
  setMine(key, { watch: !hasWatch(key) });
  return hasWatch(key);
}

export function saveFailed() {
  return userWriteFailed;
}

export function flush() {
  window.clearTimeout(saveTimer);
  return saveUserNow();
}

export function getCompare() {
  return [...compareIds];
}

export function setCompare(ids) {
  compareIds = validCompare(ids);
  const ok = write(COMPARE_KEY, JSON.stringify(compareIds));
  emit("compare-change", { compare: [...compareIds], failed: !ok });
  return { ids: [...compareIds], addedAll: compareIds.length === ids.length, saved: ok };
}

export function toggleCompare(id) {
  const key = String(id);
  if (compareIds.includes(key)) {
    setCompare(compareIds.filter((item) => item !== key));
    return { added: false, refused: false };
  }
  if (compareIds.length >= MAX_COMPARE) return { added: false, refused: true };
  setCompare([...compareIds, key]);
  return { added: true, refused: false };
}

export function setThemeId(id) {
  themeId = id;
  return write(THEME_KEY, themeId);
}

export function getThemeId() {
  return themeId;
}
