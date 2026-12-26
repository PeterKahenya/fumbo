/** The two themes of DESIGN.md, and where someone's choice is kept. */

export type Theme = "dark" | "light";

export const THEME_COOKIE = "fumbo_theme";
const KEPT_FOR_SECONDS = 365 * 24 * 60 * 60; // a choice of looks shouldn't need making again

/** The page colour of each theme, which the browser's own bar takes too. */
export const THEME_COLOURS: Record<Theme, string> = { dark: "#0B0B0B", light: "#F4F4F4" };

/** Return the theme to show for what the cookie holds: dark unless light was chosen. */
export const themeOf = (kept: string | undefined): Theme => (kept === "light" ? "light" : "dark");

/** Show a theme at once, and keep the choice in this browser for a year.
 *
 * It's kept in a cookie, not in local storage, so that the server can draw the page in the
 * chosen theme: nothing flashes, and no script has to run before the first paint.
 */
export function keepTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  document.cookie = `${THEME_COOKIE}=${theme}; Path=/; Max-Age=${KEPT_FOR_SECONDS}; SameSite=Lax`;
}
