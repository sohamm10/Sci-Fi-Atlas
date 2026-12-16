(function () {
  "use strict";
  var valid = ["event-horizon", "neo-kyoto", "orbital-white", "arrakis", "phosphor"];
  var theme = "event-horizon";
  try {
    var query = window.location.search;
    var requested = new URLSearchParams(query).get("theme");
    if (valid.indexOf(requested) !== -1) {
      theme = requested;
      try { window.localStorage.setItem("sfa.theme", theme); } catch (error) {}
    } else {
      var saved = window.localStorage.getItem("sfa.theme");
      if (valid.indexOf(saved) !== -1) theme = saved;
    }
  } catch (error) {
    theme = "event-horizon";
  }
  try { document.documentElement.dataset.theme = theme; } catch (error) {}
  try {
    var fonts = JSON.parse(window.localStorage.getItem("sfa.fonts")) || {};
    if (/^[a-z0-9-]{2,30}$/.test(fonts.head)) document.documentElement.dataset.fontHead = fonts.head;
    if (/^[a-z0-9-]{2,30}$/.test(fonts.text)) document.documentElement.dataset.fontText = fonts.text;
  } catch (error) {}
})();
