/**
 * Light / dark mode, and the optional festive (Christmas) look.
 *
 * The choice is stored in the browser (localStorage) so it's remembered next
 * time. With no saved choice we follow the computer's own setting.
 * Dark mode itself is pure CSS: [data-theme="dark"] in styles.css swaps the
 * colour variables, so no component needs to know about it.
 */

const THEME_KEY = "taskflow_theme";

/** "light" or "dark": the saved choice, else the operating system's preference. */
export function savedTheme() {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // Storage can be blocked (private mode): just fall through to the system setting.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** Switch the whole page to a theme and remember it. */
export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Not saved, but the page still switches.
  }
}

// ---------------------------------------------------------------------------
// Festive (Christmas) look: off by default, switched with the 🎄 button.
// It sets <html data-season="festive">; all festive CSS starts with that.
// ---------------------------------------------------------------------------
const SEASON_KEY = "taskflow_season";

/** True if the festive look is switched on in this browser. */
export function festiveEnabled() {
  try {
    return localStorage.getItem(SEASON_KEY) === "festive";
  } catch {
    return false; // storage blocked: use the normal look
  }
}

/** Switch the festive look on or off and remember it. */
export function applyFestive(on) {
  if (on) document.documentElement.dataset.season = "festive";
  else delete document.documentElement.dataset.season;
  try {
    localStorage.setItem(SEASON_KEY, on ? "festive" : "normal");
  } catch {
    // Not saved, but the page still switches.
  }
}
