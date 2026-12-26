"use client";

import { IconButton } from "@/components/ui/Button";
import { useTheme } from "@/lib/providers/ThemeProvider";
import { keepTheme } from "@/lib/utils/theme";

/** A button to the other theme. Its icon shows which one the page is in now. */
export function ThemeToggle({ className }: { className?: string }) {
  const theme = useTheme();
  const other = theme === "dark" ? "light" : "dark";
  return (
    <IconButton
      icon={theme === "dark" ? "sun" : "moon"}
      label={`Use ${other} theme`}
      className={className}
      onClick={() => keepTheme(other)}
    />
  );
}
