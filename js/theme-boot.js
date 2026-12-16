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
})();
