const warned = new Set();

function warnOnce(selector) {
  if (warned.has(selector)) return;
  warned.add(selector);
  console.warn(`Sci-Fi Atlas: missing element ${selector}`);
}

export function byId(id, root = document) {
  const result = root.getElementById ? root.getElementById(id) : root.querySelector(`#${CSS.escape(id)}`);
  if (!result) warnOnce(`#${id}`);
  return result;
}

export function one(selector, root = document) {
  const result = root.querySelector(selector);
  if (!result) warnOnce(selector);
  return result;
}

export function many(selector, root = document) {
  return Array.from(root.querySelectorAll(selector));
}

export function slot(name, root = document) {
  return one(`[data-slot="${CSS.escape(name)}"]`, root);
}

export function list(name, root = document) {
  return one(`[data-list="${CSS.escape(name)}"]`, root);
}

export function block(name, root = document) {
  return one(`[data-block="${CSS.escape(name)}"]`, root);
}

export function template(id) {
  const source = byId(id);
  if (!source) return null;
  const fragment = document.importNode(source.content, true);
  const element = fragment.firstElementChild;
  if (!element) warnOnce(`#${id} > *`);
  return element;
}

export function setText(element, value) {
  if (element) element.textContent = value == null ? "" : String(value);
}

export function setSlot(name, value, root = document) {
  setText(slot(name, root), value);
}

export function setHidden(element, hidden) {
  if (element) element.hidden = Boolean(hidden);
}

export function announce(message) {
  const target = byId("announcer");
  if (!target) return;
  window.clearTimeout(announce.timer);
  target.textContent = "";
  announce.timer = window.setTimeout(() => {
    target.textContent = String(message || "");
  }, 80);
}

export function setSafeHref(element, url) {
  if (!element) return;
  if (!url) {
    element.removeAttribute("href");
    element.hidden = true;
    return;
  }
  const internal = typeof url === "string" && url.startsWith("#/");
  let validExternal = false;
  try {
    const parsed = new URL(url, window.location.href);
    validExternal = parsed.protocol === "https:" || parsed.protocol === "http:";
  } catch {}
  if (!internal && !validExternal) {
    element.removeAttribute("href");
    element.hidden = true;
    return;
  }
  element.href = url;
  element.hidden = false;
}
