import { PAGE_SIZE } from "../constants.js";
import { block, list, one, setText, template } from "../dom.js";
import { number } from "../format.js";
import { selectMovies } from "../query.js";
import { renderCard } from "../cards.js";

let builtSubOptions = false;
let visibleLimit = PAGE_SIZE;

function ensureControls(archive) {
  const options = list("subOptions");
  if (!options || builtSubOptions) return;
  options.replaceChildren();
  for (const subgenre of archive.subgenres) {
    const label = template("tpl-sub-option");
    if (!label) continue;
    label.dataset.sub = subgenre.id;
    const checkbox = label.querySelector("input");
    if (checkbox) {
      checkbox.type = "checkbox";
      checkbox.name = "sub";
      checkbox.value = subgenre.id;
    }
    const name = label.querySelector('[data-slot="name"]');
    if (name) name.textContent = subgenre.name;
    options.append(label);
  }
  const decade = one('#filters select[name="decade"]');
  if (decade) {
    const current = decade.value;
    decade.replaceChildren(new Option("All decades", ""));
    [...archive.decades].sort((a, b) => Number(b) - Number(a)).forEach((value) => {
      decade.append(new Option(`${value}s`, value));
    });
    if ([...archive.decades].includes(current)) decade.value = current;
  }
  builtSubOptions = true;
}

export function syncBrowseControls(archive, filters, { preserveActive = true } = {}) {
  ensureControls(archive);
  const form = one("#filters");
  if (!form) return;
  const q = form.elements.namedItem("q");
  const decade = form.elements.namedItem("decade");
  const min = form.elements.namedItem("min");
  const rmin = form.elements.namedItem("rmin");
  const rmax = form.elements.namedItem("rmax");
  const watch = form.elements.namedItem("watch");
  const sort = form.elements.namedItem("sort");
  if (q && (!preserveActive || document.activeElement !== q)) q.value = filters.q;
  if (decade) decade.value = filters.decade;
  if (min && (!preserveActive || document.activeElement !== min)) min.value = String(filters.min);
  if (rmin && (!preserveActive || document.activeElement !== rmin)) rmin.value = filters.rmin;
  if (rmax && (!preserveActive || document.activeElement !== rmax)) rmax.value = filters.rmax;
  if (watch) watch.checked = filters.watch;
  if (sort) sort.value = filters.sort;
  const out = one('[data-slot="minOut"]');
  if (out) out.textContent = String(filters.min);
  const direction = one('[data-action="toggle-dir"]');
  if (direction) {
    direction.dataset.dir = filters.dir;
    direction.setAttribute("aria-label", `Sort ${filters.dir === "asc" ? "ascending" : "descending"}`);
    const label = direction.querySelector("span");
    if (label) label.textContent = filters.dir === "asc" ? "Asc" : "Desc";
  }
  for (const checkbox of document.querySelectorAll('#filters input[name="sub"]')) {
    checkbox.checked = filters.subs.includes(checkbox.value);
  }
  for (const button of document.querySelectorAll('[data-action="set-view"]')) {
    button.setAttribute("aria-pressed", String(button.dataset.value === filters.view));
  }
}

function rankFor(movie, filters) {
  if (filters.subs.length === 1) return movie.ranks?.[filters.subs[0]] ?? "—";
  return movie.overallRank;
}

function setSortAria(filters) {
  for (const button of document.querySelectorAll("[data-sort-key]")) {
    const header = button.closest("th");
    if (!header) continue;
    if (button.dataset.sortKey === filters.sort) {
      header.setAttribute("aria-sort", filters.dir === "asc" ? "ascending" : "descending");
    } else {
      header.removeAttribute("aria-sort");
    }
  }
}

function renderIntro(archive, filters) {
  const target = block("subIntro");
  if (!target) return;
  if (filters.subs.length !== 1) {
    target.hidden = true;
    return;
  }
  const subgenre = archive.subgenreById.get(filters.subs[0]);
  const intro = archive.editorial?.subgenres?.[filters.subs[0]]?.intro || "";
  target.hidden = !subgenre || !intro;
  if (!subgenre) return;
  setText(one('[data-slot="subName"]', target), subgenre.name);
  setText(one('[data-slot="subIntro"]', target), intro);
}

export function renderBrowse(archive, filters, store, { resetLimit = true, preserveActive = true } = {}) {
  const view = one('[data-view="browse"]');
  if (!view) return;
  if (resetLimit) visibleLimit = PAGE_SIZE;
  syncBrowseControls(archive, filters, { preserveActive });
  renderIntro(archive, filters);
  const results = selectMovies(archive.movies, filters, store);
  setText(one('[data-slot="resultCount"]', view), `${number(results.length)} films`);
  const grid = list("grid", view);
  const rows = list("rows", view);
  const gridMode = filters.view === "grid";
  const tableBlock = block("table", view);
  const empty = block("empty", view);
  const more = one('[data-action="show-more"]', view);
  if (grid) grid.hidden = !gridMode;
  if (tableBlock) tableBlock.hidden = gridMode;
  if (empty) empty.hidden = results.length > 0;
  const shown = results.slice(0, visibleLimit);
  if (grid) {
    grid.replaceChildren();
    if (gridMode) {
      for (const movie of shown) {
        const card = renderCard(movie, archive, { rank: rankFor(movie, filters) });
        if (card) grid.append(card);
      }
    }
  }
  if (rows) {
    rows.replaceChildren();
    if (!gridMode) {
      for (const movie of shown) {
        const row = renderCard(movie, archive, { table: true, rank: rankFor(movie, filters) });
        if (row) rows.append(row);
      }
    }
  }
  if (more) more.hidden = results.length <= visibleLimit;
  setSortAria(filters);
  return { results, shown: shown.length, visibleLimit };
}

export function showMore() {
  visibleLimit += PAGE_SIZE;
}

export function resetBrowseLimit() {
  visibleLimit = PAGE_SIZE;
}

export function readBrowseControls(current) {
  const form = one("#filters");
  if (!form) return current;
  const selectedSubs = [...form.querySelectorAll('input[name="sub"]:checked')].map((input) => input.value);
  const read = (name) => form.elements.namedItem(name);
  const min = Number(read("min")?.value || 0);
  return {
    ...current,
    subs: selectedSubs,
    decade: read("decade")?.value || "",
    min: Number.isFinite(min) ? min : 0,
    rmin: read("rmin")?.value || "",
    rmax: read("rmax")?.value || "",
    q: read("q")?.value || "",
    watch: Boolean(read("watch")?.checked),
    sort: read("sort")?.value || current.sort
  };
}

export function browseViewState() {
  return { visibleLimit, pageSize: PAGE_SIZE };
}
