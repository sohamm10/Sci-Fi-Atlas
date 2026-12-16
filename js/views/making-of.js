import { list, one, setText, template } from "../dom.js";
import { shortDate, displayValue, number } from "../format.js";

const METRICS = ["time", "tokensIn", "tokensOut", "cost", "extraCost"];

function metricParts(value) {
  if (value && typeof value === "object" && "value" in value) {
    return { value: displayValue(value.value), basis: value.basis };
  }
  return { value: displayValue(value), basis: "" };
}

function renderAgent(target, row, { total = false } = {}) {
  const element = template("tpl-agent");
  if (!element) return;
  for (const key of ["name", "model", "built", "tasks", "contribution"]) {
    const cell = one(`[data-slot="${CSS.escape(key)}"]`, element);
    if (!cell) continue;
    const value = row?.[key];
    setText(cell, key === "contribution" && value != null ? `${number(value)}%` : displayValue(value));
  }
  for (const key of METRICS) {
    const cell = one(`[data-slot="${key}"]`, element);
    if (!cell) continue;
    const metric = metricParts(row?.[key]);
    setText(cell, metric.value);
    if (["measured", "estimated", "not available"].includes(metric.basis)) {
      cell.dataset.basis = metric.basis;
      const label = document.createElement("span");
      label.textContent = ` ${metric.basis}`;
      cell.append(label);
    }
  }
  if (total) {
    const name = one('[data-slot="name"]', element);
    setText(name, row?.name || "Total");
  }
  target.append(element);
}

function renderBars(target, rows) {
  if (!target) return;
  target.replaceChildren();
  for (const row of rows) {
    const element = template("tpl-bar");
    if (!element) continue;
    const contribution = Math.max(0, Math.min(100, Number(row.contribution) || 0));
    setText(one('[data-slot="title"]', element), row.name || "");
    setText(one('[data-slot="rating"]', element), `${contribution}%`);
    const bar = one('[aria-hidden="true"] > div', element);
    if (bar) bar.style.setProperty("--value", String(contribution / 100));
    target.append(element);
  }
}

export function renderMakingOf(archive) {
  const view = one('[data-view="making-of"]');
  if (!view) return;
  const report = archive.report || {};
  for (const [name, value] of Object.entries({
    intro: report.intro || "",
    elapsed: displayValue(report.elapsed),
    waiting: displayValue(report.waiting),
    generatedAt: shortDate(report.generatedAt)
  })) setText(one(`[data-slot="${CSS.escape(name)}"]`, view), value);
  const agents = list("agents", view);
  if (agents) {
    agents.replaceChildren();
    for (const row of report.agents || []) renderAgent(agents, row);
  }
  const total = list("agentTotal", view);
  if (total) {
    total.replaceChildren();
    renderAgent(total, report.total || { name: "Total" }, { total: true });
  }
  renderBars(list("contribution", view), report.agents || []);
  const notes = list("notes", view);
  if (notes) {
    notes.replaceChildren();
    for (const value of report.notes || []) {
      const item = document.createElement("li");
      item.textContent = String(value);
      notes.append(item);
    }
  }
}
