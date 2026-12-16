export function number(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? new Intl.NumberFormat().format(parsed) : "—";
}

export function score(value, digits = 1) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed.toFixed(digits) : "—";
}

export function runtime(minutes) {
  const parsed = Number(minutes);
  if (!Number.isFinite(parsed) || parsed <= 0) return "—";
  const hours = Math.floor(parsed / 60);
  const rest = parsed % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

export function director(movie) {
  return Array.isArray(movie?.directors) ? movie.directors.join(", ") : "";
}

export function shortDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC"
  }).format(date);
}

export function dateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(date);
}

export function year(movie) {
  const value = movie?.year ?? movie?.releaseDate?.slice?.(0, 4);
  return value ? String(value) : "—";
}

export function displayValue(value) {
  if (value == null || value === "") return "—";
  return String(value);
}

export function foldText(value) {
  return String(value ?? "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/ł/g, "l")
    .replace(/ø/g, "o")
    .replace(/ß/g, "ss")
    .replace(/æ/g, "ae")
    .replace(/đ/g, "d");
}

export function safeId(value) {
  const text = String(value ?? "");
  return /^[1-9]\d{0,11}$/.test(text) ? text : "";
}

export function safePath(value) {
  if (typeof value !== "string" || !value || value.startsWith("//")) return "";
  if (/[\\\u0000-\u001f]/.test(value)) return "";
  if (/^(?:javascript|data|vbscript):/i.test(value)) return "";
  const path = value.replace(/^\/+/, "");
  if (!/^[A-Za-z0-9._/-]+$/.test(path) || path.split("/").includes("..")) return "";
  return path;
}
