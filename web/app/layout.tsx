import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import { connection } from "next/server";
import type { ReactNode } from "react";
import { ThemeProvider } from "@/lib/providers/ThemeProvider";
import { THEME_COOKIE, themeOf, type Theme } from "@/lib/utils/theme";
import "./globals.css";

export const metadata: Metadata = { title: { default: "Fumbo", template: "%s · Fumbo" } };

export async function generateViewport(): Promise<Viewport> {
  return { colorScheme: await keptTheme() };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  await connection(); // a page built ahead of time couldn't carry the policy's nonce
  const theme = await keptTheme();
  return (
    <html
      lang="en-GB"
      data-theme={theme}
      className={`${GeistSans.variable} ${GeistMono.variable}`}
    >
      <body>
        <ThemeProvider served={theme}>{children}</ThemeProvider>
      </body>
    </html>
  );
}

/** The theme this browser chose, read on the server so that the first paint is right. */
async function keptTheme(): Promise<Theme> {
  return themeOf((await cookies()).get(THEME_COOKIE)?.value);
}
