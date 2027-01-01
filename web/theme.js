"use strict";
const appearance = (() => {
  const scheme = matchMedia("(prefers-color-scheme: dark)");
  let mode = "auto";
  try { mode = localStorage.getItem("borg-theme") || mode; } catch {}
  function apply() {
    document.documentElement.dataset.theme = mode === "auto" ? (scheme.matches ? "dark" : "light") : mode;
  }
  scheme.addEventListener("change", apply);
  apply();
  return {
    get mode() { return mode; },
    set(value) {
      mode = value;
      try { localStorage.setItem("borg-theme", mode); } catch {}
      apply();
    }
  };
})();
