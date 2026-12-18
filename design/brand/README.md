# Fumbo brand

The logo and the app icons. `build_brand.py` draws every file here from geometry, so the set can be rebuilt exactly and the logo never depends on a font.

| Mark | Logo |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="logo/fumbo-mark-white.svg"><img src="logo/fumbo-mark-black.svg" height="64" alt="Fumbo mark"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="logo/fumbo-logo-white.svg"><img src="logo/fumbo-logo-black.svg" height="64" alt="Fumbo logo"></picture> |

## The idea

- **Mark, ∫±.** An integral sign beside a plus-minus. The integral is the sum of everything the agent extracts; the plus-minus says any value can be revised. The mark is a symbol on its own: it is not a letter and never stands in for one.
- **Name, fumbo.** Custom geometric lettering on 10.5-unit stems, with an ordinary f.
- **Logo.** The mark with the name to its right. The mark is 1.25 times the height of the name's ascenders and sits centred on them; the gap between the two is 0.4 of the mark's width.

Wherever the product is named (the sidebar, the sign-in and setup pages, documents, the README), use the logo. Where there is only room for a square (the collapsed sidebar, the assistant's avatar, the favicon and the app icons), use the mark alone. The name is never used without the mark.

## Rules

- **Clear space.** Keep the width of the ± clear on every side of the mark and of the logo.
- **Minimum size.** Mark 16 px tall, logo 20 px tall. Below 24 px, use the files in `icons/` for the mark: they are drawn on the pixel grid, so they stay sharp where the scaled-down mark would blur.
- **Colour.** One colour only: `#EFEFEF` on dark grounds (`#0B0B0B` to `#262626`), `#0B0B0B` on light ones. Never a chart or status colour, because those carry meaning in the app.
- **Don't** rearrange the logo, stack the name under the mark, or set the name in another typeface.

## Files

| File | What it is | Where it goes |
| --- | --- | --- |
| `logo/fumbo-logo.svg` | The logo in `currentColor`, with `-black` and `-white` copies | Sidebar, sign-in and setup pages, README |
| `logo/fumbo-mark.svg` | The mark in `currentColor`, with `-black` and `-white` copies | A `Logo` component in `web/components/ui/Logo.tsx`, the assistant's avatar, docs |
| `logo/png/*.png` | Transparent PNGs: mark 1024 px, logo 2048 px wide | Documents and slides |
| `icons/favicon.ico` | 16, 32 and 48 px, drawn on the pixel grid | `web/app/favicon.ico` |
| `icons/icon.svg` | The 16 px drawing as a vector, sharp on high-density screens | `web/app/icon.svg` |
| `icons/apple-icon.png` | 180 px with square corners; iOS rounds them | `web/app/apple-icon.png` |
| `icons/icon-192.png`, `icons/icon-512.png` | The tile with 12.5% corners | `web/public/`, listed in the web manifest |
| `icons/icon-maskable-512.png` | Full bleed, with the mark inside the 80% safe circle | `web/public/`, manifest `purpose: "maskable"` |
| `icons/avatar-1024.png` | Safe to crop to a circle | GitHub, chat and email avatars |

`currentColor` only takes the text colour when the SVG is inline. In the app, copy the paths into `web/components/ui/Logo.tsx` instead of loading the file with `<img>` or `next/image`, which would draw it black. Use the `-white` copy wherever the file is loaded as an image.

Next.js picks up `favicon.ico`, `icon.svg` and `apple-icon.png` by name from `web/app/`. The manifest (`web/app/manifest.ts`) lists the rest:

```ts
background_color: "#0B0B0B",
theme_color: "#0B0B0B",
icons: [
  { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
  { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
  { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
],
```

`web/proxy.ts` sends visitors without a session to `/login`, so its matcher must leave these files out, or the browser gets a redirect instead of an icon:

```ts
export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.svg|apple-icon.png|manifest.webmanifest|icon-.*\\.png|healthz).*)"],
};
```

## Rebuilding

The script needs Python 3 and Pillow. Run it from the repository root:

```bash
python3 design/brand/build_brand.py design/brand
```

The shape settings are the `MARK`, `WM` (the lettering) and `LOGO` (how the two sit together) dictionaries in the script.
