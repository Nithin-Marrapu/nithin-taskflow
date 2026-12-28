/**
 * Light / dark mode.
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
