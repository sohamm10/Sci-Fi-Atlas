import { announce, byId, many, one, setText } from "./dom.js";
import { PRINT_FONTS } from "./fonts.js";

const FONT_KEY = "sfa.fonts";
const fontById = new Map(PRINT_FONTS.map((font) => [font.id, font]));
const root = document.documentElement;

let choice = { head: "", text: "" };
let target = "both";

function clean(value) {
  const pick = (id) => (typeof id === "string" && fontById.has(id) ? id : "");
  return { head: pick(value?.head), text: pick(value?.text) };
}

function read() {
  try {
    return clean(JSON.parse(window.localStorage.getItem(FONT_KEY)));
  } catch {
    return clean(null);
  }
}

function save() {
  try {
    if (choice.head || choice.text) window.localStorage.setItem(FONT_KEY, JSON.stringify(choice));
    else window.localStorage.removeItem(FONT_KEY);
    return true;
  } catch {
    return false;
  }
}

function apply() {
  if (choice.head) root.dataset.fontHead = choice.head;
  else delete root.dataset.fontHead;
  if (choice.text) root.dataset.fontText = choice.text;
  else delete root.dataset.fontText;
}

function nameOf(id) {
  return fontById.get(id)?.name || "Theme font";
}

function isSelected(id) {
  if (target === "head") return choice.head === id;
  if (target === "text") return choice.text === id;
  return choice.head === id && choice.text === id;
}

function sync() {
  for (const button of many("#settings-dialog [data-font-choice]")) {
    button.setAttribute("aria-pressed", String(isSelected(button.dataset.fontChoice)));
  }
  setText(one('#settings-dialog [data-slot="headFont"]'), nameOf(choice.head));
  setText(one('#settings-dialog [data-slot="textFont"]'), nameOf(choice.text));
}

function choose(id) {
  if (id && !fontById.has(id)) return;
  if (target !== "text") choice.head = id;
  if (target !== "head") choice.text = id;
  apply();
  sync();
  const saved = save();
  const what = { both: "Headings and text", head: "Headings", text: "Text" }[target];
  announce(`${what}: ${nameOf(id)}.${saved ? "" : " This choice could not be saved."}`);
}

function buildList() {
  const list = one('#settings-dialog [data-list="fonts"]');
  if (!list || list.children.length) return;
  for (const group of new Set(PRINT_FONTS.map((font) => font.group))) {
    const section = document.createElement("section");
    section.className = "font-group";
    const heading = document.createElement("h3");
    heading.textContent = group;
    const grid = document.createElement("div");
    grid.className = "font-grid";
    for (const font of PRINT_FONTS.filter((item) => item.group === group)) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "font-choice";
      button.dataset.fontChoice = font.id;
      const name = document.createElement("span");
      name.className = "font-name";
      name.dataset.font = font.id;
      name.textContent = font.name;
      const hint = document.createElement("span");
      hint.className = "font-hint";
      hint.textContent = font.hint;
      button.append(name, hint);
      grid.append(button);
    }
    section.append(heading, grid);
    list.append(section);
  }
}

export function setUpSettings() {
  const dialog = byId("settings-dialog");
  const opener = one('[data-action="open-settings"]');
  choice = read();
  apply();
  if (!dialog || !opener) return;
  opener.addEventListener("click", () => {
    buildList();
    sync();
    dialog.showModal();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog || event.target.closest("[data-close-settings]")) {
      dialog.close();
      return;
    }
    const button = event.target.closest("[data-font-choice]");
    if (button) choose(button.dataset.fontChoice);
    if (event.target.closest("[data-reset-fonts]")) {
      choice = { head: "", text: "" };
      apply();
      sync();
      save();
      announce("Using the theme's own fonts.");
    }
  });
  dialog.addEventListener("change", (event) => {
    if (event.target.name !== "fontTarget") return;
    target = event.target.value;
    sync();
  });
  window.addEventListener("storage", (event) => {
    if (event.key !== FONT_KEY && event.key !== null) return;
    choice = read();
    apply();
    sync();
  });
}
