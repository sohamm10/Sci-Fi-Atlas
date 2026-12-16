import { safePath } from "./format.js";

const imageState = new WeakMap();

function imageUrl(archive, size, path) {
  const clean = safePath(path);
  if (!clean || !archive.imageBase) return "";
  const base = archive.imageBase.endsWith("/") ? archive.imageBase : `${archive.imageBase}/`;
  try {
    return new URL(`${base}${size}/${clean}`, window.location.href).href;
  } catch {
    return "";
  }
}

function resetImage(img, frame) {
  const oldState = imageState.get(img);
  if (oldState) {
    img.removeEventListener("load", oldState.load);
    img.removeEventListener("error", oldState.error);
  }
  imageState.delete(img);
  img.classList.remove("is-loaded");
  img.hidden = false;
  img.removeAttribute("srcset");
  img.removeAttribute("src");
  img.removeAttribute("sizes");
  img.alt = "";
  if (frame) frame.removeAttribute("data-empty");
}

function showEmpty(img, frame, title) {
  img.hidden = true;
  img.classList.remove("is-loaded");
  if (frame) frame.dataset.empty = "";
  const fallback = frame?.querySelector('[data-slot="fallbackTitle"]');
  if (fallback) fallback.textContent = title || "Image unavailable";
}

export function setImage(img, frame, archive, kind, path, title, { eager = false } = {}) {
  if (!img) return;
  resetImage(img, frame);
  const fallback = frame?.querySelector('[data-slot="fallbackTitle"]');
  if (fallback) fallback.textContent = title || "";
  const clean = safePath(path);
  if (!clean) {
    showEmpty(img, frame, title);
    return;
  }
  const sizes = kind === "poster" ? ["w185", "w342", "w500"] : ["w780", "w1280"];
  const widths = kind === "poster" ? [185, 342, 500] : [780, 1280];
  const selected = kind === "poster" ? "w342" : "w1280";
  const source = imageUrl(archive, selected, clean);
  const candidates = sizes.map((size) => imageUrl(archive, size, clean)).filter(Boolean);
  if (!source || !candidates.length) {
    showEmpty(img, frame, title);
    return;
  }
  const generation = Symbol("image");
  const load = () => {
    const state = imageState.get(img);
    if (!state || state.generation !== generation) return;
    const current = img.currentSrc || img.src;
    if (!candidates.includes(current) && current !== source) return;
    img.hidden = false;
    img.classList.add("is-loaded");
    if (frame) frame.removeAttribute("data-empty");
  };
  const error = () => {
    const state = imageState.get(img);
    if (!state || state.generation !== generation) return;
    const current = img.currentSrc || img.src;
    if (!candidates.includes(current) && current !== source) return;
    showEmpty(img, frame, title);
  };
  imageState.set(img, { generation, load, error });
  img.addEventListener("load", load);
  img.addEventListener("error", error);
  img.alt = `${title} ${kind}`.trim();
  img.sizes = img.dataset.sizes || "100vw";
  img.loading = eager ? "eager" : "lazy";
  img.decoding = "async";
  img.srcset = candidates.map((url, index) => `${url} ${widths[index]}w`).join(", ");
  img.src = source;
  if (img.complete && img.naturalWidth > 0) load();
}

export function resetSlotImage(img) {
  if (!img) return;
  const frame = img.closest("[data-frame]");
  resetImage(img, frame);
}
