(function () {
  "use strict";

  const STORAGE_KEY = "meetnote-theme";
  const root = document.documentElement;

  function storedTheme() {
    try {
      return localStorage.getItem(STORAGE_KEY);
    } catch (e) {
      return null;
    }
  }

  function systemTheme() {
    try {
      return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    } catch (e) {
      return "light";
    }
  }

  function applyTheme(theme) {
    const safe = theme === "dark" ? "dark" : "light";
    root.setAttribute("data-theme", safe);
    root.style.colorScheme = safe;
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      const icon = btn.querySelector(".theme-icon");
      if (icon) icon.textContent = safe === "dark" ? "☀" : "☾";
      btn.setAttribute("aria-label", safe === "dark" ? "Switch to light theme" : "Switch to dark theme");
      btn.title = safe === "dark" ? "Switch to light theme" : "Switch to dark theme";
    });
  }

  function setTheme(theme, persist) {
    applyTheme(theme);
    if (persist) {
      try {
        localStorage.setItem(STORAGE_KEY, theme);
      } catch (e) {
        /* localStorage may be unavailable in private/file contexts */
      }
    }
  }

  // Apply before CSS paints to prevent a flash of the wrong theme.
  applyTheme(storedTheme() || systemTheme());

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        setTheme(next, true);
      });
    });

    try {
      const mq = window.matchMedia("(prefers-color-scheme: dark)");
      const onChange = function (e) {
        if (!storedTheme()) applyTheme(e.matches ? "dark" : "light");
      };
      if (mq.addEventListener) mq.addEventListener("change", onChange);
      else if (mq.addListener) mq.addListener(onChange);
    } catch (e) {
      /* ignore browsers without matchMedia */
    }
  });
})();
