import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = { title: { default: "Fumbo", template: "%s · Fumbo" } };
export const viewport: Viewport = { themeColor: "#0B0B0B", colorScheme: "dark" };

export default async function RootLayout({ children }: { children: ReactNode }) {
  await connection(); // a page built ahead of time couldn't carry the policy's nonce
  return (
    <html lang="en-GB" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
