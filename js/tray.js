import { byId, setSafeHref, setSlot } from "./dom.js";
import { getCompare } from "./store.js";

export function renderTray(routeName, movieById) {
  const tray = byId("compare-tray");
  if (!tray) return;
  const ids = getCompare();
  tray.hidden = routeName === "compare" || ids.length === 0;
  const count = ids.filter((id) => movieById.has(id)).length;
  setSlot("trayCount", count, tray);
  setSafeHref(tray.querySelector('[data-href="compare"]'), `#/compare?ids=${ids.join(",")}`);
}
