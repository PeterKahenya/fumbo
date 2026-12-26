"use client";

import { createContext, useContext, useSyncExternalStore, type ReactNode } from "react";
import { THEME_COLOURS, themeOf, type Theme } from "@/lib/utils/theme";

const ServedTheme = createContext<Theme>("dark");

/** Tell the components below which theme the server drew the page in. */
export function ThemeProvider({ served, children }: { served: Theme; children: ReactNode }) {
  return (
    <ServedTheme value={served}>
      <BarColour />
      {children}
    </ServedTheme>
  );
}

// React draws this tag, not the page's metadata: Next.js would bring back the colour it had
// fetched before the choice each time someone went to another page.
function BarColour() {
  return <meta name="theme-color" content={THEME_COLOURS[useTheme()]} />;
}

/** Return the theme the page shows now, following `<html>` as it changes. */
export function useTheme(): Theme {
  const served = useContext(ServedTheme);
  return useSyncExternalStore(
    watch,
    () => themeOf(document.documentElement.dataset.theme),
    () => served,
  );
}

function watch(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}
