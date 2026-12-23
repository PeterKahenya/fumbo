# Web: what was built, for review

A guide to reading `web/`: what each part does, the rules that must hold, the decisions made on the way, and what is still open. It's the companion of [`agent-review-plan.md`](agent-review-plan.md) and [`service-review-plan.md`](service-review-plan.md).

- **Design it follows:** [`architecture.md`](architecture.md) §7, [`DESIGN.md`](../DESIGN.md) and the design artifact. Section numbers below refer to the architecture.
- **Commits:** one per phase on `feat/web`. Read the files as they are now, and use the commits for the story.

## 1. How to review it

The first four are where a mistake would run something it shouldn't, show someone what isn't theirs, or change data by accident.

| Order | Read | Because |
|---|---|---|
| 1 | `proxy.ts`, `lib/api/client.ts`, `lib/api/server.ts` | The content security policy, the session, and the shape of every answer |
| 2 | `components/ui/Markdown.tsx`, `components/generated/` | They draw what a source or a language model wrote |
| 3 | `app/(app)/layout.tsx`, `app/(app)/(admin)/` | Who gets which page |
| 4 | `components/approvals/`, `components/runs/Rollback.tsx` | What people read before they change stored data |
| 5 | `lib/utils/run-view.ts`, `lib/hooks/useRunStream.ts` | The live run is worked out from its events |
| 6 | `components/ask/AskScreen.tsx`, `lib/stores/assistant-store.ts`, `lib/utils/sse.ts` | An answer arrives in pieces, and can be stopped, lost or read again |
| 7 | `lib/utils/charts.ts`, `components/charts/` | What a chart says about the data |
| 8 | Everything else | Smaller, and easier to fix later |

To run every check but the browser tests, and then those:

```bash
cd web && make install check
```

```bash
cd web && npx playwright install chromium && make e2e-stack e2e e2e-down
```

The browser tests need a new stack each time, because the first one sets Fumbo up.

## 2. Rules that must always hold

| # | Rule | Enforced in | Main test |
|---|---|---|---|
| 1 | Only Fumbo's own scripts run | The nonce in `proxy.ts` | `proxy.test.ts` |
| 2 | Text from sources and models has no links, pictures or HTML | `Markdown.tsx` | `text is formatted, and nothing in it is live` |
| 3 | An answer can only ask for components on the list, with contents that fit them | `generated/registry.tsx` | `registry.test.tsx` |
| 4 | An answer from the service in another shape is an error, not a broken page | `request` in `client.ts` | `an answer in another shape is an error people can read` |
| 5 | Pages for admins don't exist for anyone else | `(admin)/layout.tsx`; the service refuses the data anyway | `spec-01-sign-in` |
| 6 | Nobody sees a stored table or column name, or a "null" | The words in `lib/utils/` | `expectNoStoredNames` and `expectPlainText` in the browser tests |
| 7 | Components use the design's tokens, not colours of their own | `globals.css` | `design-tokens.test.ts`, `lint-rules.test.ts` |
| 8 | What someone is reading doesn't change under their pointer when another admin acts | `ApprovalScreen.tsx`, `Rollback.tsx` | `the change someone is reading stays when another admin decides it first` |
| 9 | The main screens meet WCAG 2.1 AA, as far as axe can tell | The components in `components/ui/` | `accessibility.spec.ts` |

## 3. The phases

| Commit | What it adds | Look closely at |
|---|---|---|
| Set up the web application | Tokens, fonts, the parts every screen uses | The policy's `style-src-attr` |
| Add names and the details the web screens show | **Service:** full names, Run now, a table's history, choosing where to pin | A migration |
| Add signing in, accounts, users and settings | The shell, setup, sign-up | Temporary passwords are shown once |
| Add tasks, runs, approvals and rollback | The admin's daily work | What a partial rollback says it left |
| Let one stack play a scripted model for each question | **Agent and service:** `said` in scripted models | Refused in production, as before |
| Add charts, data tables, access and dashboards | Exploring | Layouts save by themselves, and a failed save is sent again |
| Add Home and search | One Home per role | Explorers read nothing about runs |
| Add Ask | Streaming answers, pinning | A late read never replaces a newer answer |
| Add the browser tests | The end-to-end stack, CI, `seconds` in scripted models | The order: setup, seed, journeys |

## 4. Decisions made on the way

- **Where the prototype and the documents disagree, neither was built.** Each case is in an issue: [23](https://github.com/PeterKahenya/fumbo/issues/23) (undoing a decision on an approval), [24](https://github.com/PeterKahenya/fumbo/issues/24) (notifications for explorers), [25](https://github.com/PeterKahenya/fumbo/issues/25) (some colours and symbols) and [26](https://github.com/PeterKahenya/fumbo/issues/26) (features the spec doesn't have).
- **The policy has a nonce for each page,** because Next.js puts scripts in the page itself. `default-src 'self'` alone would block them. Styles on single elements are allowed, since charts and the dashboard grid place things with them.
- **Uploads skip `proxy.ts`,** which would hold up to 200 MB in memory.
- **TypeScript stays below 6.1 and ESLint at 9,** the newest that Next.js's lint rules accept.
- **The dashboard grid only reports drags.** Arrow keys are worked out in `lib/utils/placing.ts`. Listening to every change the grid reports made an endless loop when keys were pressed quickly.
- **What the service doesn't know isn't shown,** though the prototype has it: how many files match right now, the total pages of rows, and page-by-page progress on Home.

## 5. Not covered yet

- **No real model has written what these screens show.** Long answers and odd layouts were only tried with scripted ones.
- **Only Chromium** was used, in the browser tests and by hand. Nobody has listened to it with a screen reader.
- **What explorers may learn about hidden tables and tasks** isn't settled: [issue 27](https://github.com/PeterKahenya/fumbo/issues/27).
- **Small things the last review found, left as they are:**
  - Why a question failed is shown in whichever conversation is open.
  - An approval from long ago still says that its run "is carrying on".
  - Changing a task to run once starts it on saving, while the page says changes apply from the next run.
  - A column's "Added by" date is when its run was queued, not when the column was added.
  - The list of tasks reads the history of every table each time, so it slows down as runs pile up.
- **Two admins saving access for the same explorer within the same moment** can still undo each other. Each save reads what is stored right before it writes.
- **Very large dashboards and very long run logs** weren't measured.
