# Fumbo design

The visual direction, the logo and icons, and a clickable prototype of every screen in the web app. The prototype follows [the spec](../docs/spec.md) and [the architecture](../docs/architecture.md); where it disagrees with them, the documents win.

| Folder | What it holds |
| --- | --- |
| [`brand/`](brand/) | The logo, the mark and the app icons, all drawn from geometry by `build_brand.py`. Its README has the rules and says where each file goes in `web/`. |
| [`canvas/`](canvas/) | The design canvas: one `.dc.html` file per artboard, and `canvas.json`, which places them on two pages, *Prototype* and *Visual direction*. |
| [`prototype/`](prototype/) | The Python that writes the 22 prototype artboards into `canvas/`, and a small local preview. |
| [`screenshots/`](screenshots/) | A picture of every artboard, for reading this on GitHub. |

## The screens

Every screen is interactive: links go to the right screen, and buttons, tabs, filters, dialogs and forms work with sample data. The date is fixed at Friday 18 December 2026.

| Area | Screens |
| --- | --- |
| Sign in and set up | [Sign in](screenshots/SignIn.png), [sign up](screenshots/SignUp.png), [choose your own password](screenshots/ChangePassword.png), [first-time setup](screenshots/Setup.png) |
| Explore the data | [Home](screenshots/Home.png), [data tables](screenshots/Catalogue.png), [one table](screenshots/Table.png), [dashboards](screenshots/Dashboards.png), [one dashboard](screenshots/Dashboard.png), [Ask](screenshots/Ask.png) |
| Tasks and runs | [Tasks](screenshots/Tasks.png), [new task](screenshots/TaskNew.png), [one task](screenshots/Task.png), [runs](screenshots/Runs.png), [a live run](screenshots/RunLive_playing.png), [a run summary with rollback](screenshots/RunSummary.png), [a failed run](screenshots/RunFailed.png) |
| Approvals and admin | [Approvals](screenshots/Approvals.png), [one approval](screenshots/Approval.png), [access](screenshots/Access.png), [settings](screenshots/Settings.png), [users](screenshots/Users.png) |
| Visual direction | [The visual mix](screenshots/Main.png), [the logo and icon](screenshots/Logo.png) |

Home, data tables, one dashboard and Ask take a role (superuser, admin or explorer) as a property, to show what an explorer sees: fewer tables, a hidden widget and no admin menu.

## Decisions the screens rely on

- **Plain language, even for admins.** No SQL, column types or code-style names anywhere. Tables are named as people say them ("Exchange rates"), and an approval describes the change itself: "Correct 4 exchange rates for 11 December", with the stored and new values and the page they came from.
- **Dark, dense and square.** Neutrals from `#0B0B0B` to `#EFEFEF`, corner radii of 4 px and 2 px, Geist for text and Geist Mono with a slashed zero for figures.
- **Colour carries meaning.** Eight categorical colours for chart series, in a fixed order. Blue means up and red means down. Four status colours (good, warning, serious, critical) always come with a mark and a word, never colour alone.
- **The live run is the liveliest screen.** A loader, the current action typed out, a dot wave, dots filling for every value read from each page, a plan that ticks off, a scrolling log and counters. With reduced motion on, it shows a still snapshot and a "Play the run" button instead; every other animation stops too.

## Rebuilding

Each step needs Python 3; the brand step also needs Pillow. Run them from the repository root.

```bash
python3 design/brand/build_brand.py design/brand
```

```bash
python3 design/prototype/build.py
```

```bash
python3 design/brand/board/gen_canvas_data.py && python3 design/brand/board/build_canvas.py
```

The first writes the logo and icon files. The second refreshes the logo outlines the screens use and rewrites the 22 prototype artboards. The third rewrites the logo and icon board. `canvas/Main.dc.html`, the visual mix, is edited by hand.

To preview an artboard, serve `design/` and open it through the preview page:

```bash
python3 -m http.server 8765 --directory design
```

Then go to `http://localhost:8765/prototype/preview/h.html?file=../../canvas/RunLive.dc.html`. The preview is a small stand-in for the canvas runtime, good enough to click through and take screenshots: `design/prototype/shot.sh RunLive.dc.html 1270` writes one into `screenshots/` with reduced motion on, and `shot2.sh` takes one with motion playing. Both use Google Chrome.
