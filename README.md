<picture>
  <source media="(prefers-color-scheme: dark)" srcset="design/brand/logo/fumbo-logo-white.svg">
  <img src="design/brand/logo/fumbo-logo-black.svg" height="40" alt="Fumbo">
</picture>

Fumbo collects data from documents, web pages and other sources, turns it into structured, related tables, and lets people explore it, both visually and by asking questions in plain language.

**Status:** being built. The [functional spec](docs/spec.md), the [architecture](docs/architecture.md), the UI design and the extraction agent are done. The service and the web application work, and are being reviewed.

![The Fumbo home screen: headline figures, charts and recent activity](design/screens/home.png)

## What it will do

An AI agent reads any source an admin points it at, such as a PDF bulletin, a spreadsheet or a web page. It pulls out the data and stores it in well-organised tables that are linked to each other.

- **Hands-off.** Tasks run once, on a schedule, or when a new file arrives. Nobody copies figures by hand.
- **Works with any source.** No source-specific setup. When a source adds or changes fields, the agent adapts the tables instead of breaking.
- **People stay in control.** New tables, changes that remove or alter data, and revised figures wait for an admin's approval. Any run can be rolled back.
- **Nothing is hidden.** Every run can be followed live, its history is kept, and every stored value can be traced to the source and run it came from.
- **Explore, then ask.** Explorers browse tables and dashboards with charts chosen to fit the data. They can also ask questions in plain language and get answers as text, charts, tables or other interface elements generated for the question.

Fumbo has two kinds of user. **Admins** set up the system and the extraction tasks, watch runs, approve changes and decide who sees which data. **Explorers** use the data. A superuser also manages users.

## What it will look like

Dark, dense and square, in the spirit of a financial terminal: near-black neutrals, 2 px and 4 px corners, Geist for text and Geist Mono with a slashed zero for figures. Chart series use eight colours in a fixed order; blue means up and red means down. Status colours always come with a word and a mark, never colour alone.

Everything is in plain language. No screen shows SQL, column types or code-style names, even to admins. An approval says what will change, with the old and new values and the page they came from. The live run screen is the busiest: it shows what Fumbo is doing now, fills in a dot for every value it reads from each page, and keeps a running log.

**The full design is on a canvas:** every screen, clickable with sample data, plus the visual direction and the logo. The link opens only for people it has been shared with. Where the canvas or the pictures below differ from `DESIGN.md`, `DESIGN.md` wins.

**→ [Open the Fumbo design canvas](https://claude.ai/artifact/USop8P66p85kZfkLsthPsk)**

<table>
  <tr>
    <td width="33%"><a href="design/screens/live-run.png"><img src="design/screens/live-run.png" alt="A live run"></a><br><b>A live run</b>: Fumbo reading the weekly bulletin, page by page</td>
    <td width="33%"><a href="design/screens/approval.png"><img src="design/screens/approval.png" alt="An approval"></a><br><b>An approval</b>: revised figures, old against new</td>
    <td width="33%"><a href="design/screens/run-summary.png"><img src="design/screens/run-summary.png" alt="A run summary"></a><br><b>A run summary</b>: what changed, with rollback</td>
  </tr>
  <tr>
    <td><a href="design/screens/data-tables.png"><img src="design/screens/data-tables.png" alt="Data tables"></a><br><b>Data tables</b>: everything stored, described in plain words</td>
    <td><a href="design/screens/table.png"><img src="design/screens/table.png" alt="One table"></a><br><b>One table</b>: its figures, charts and related tables</td>
    <td><a href="design/screens/dashboard.png"><img src="design/screens/dashboard.png" alt="A dashboard"></a><br><b>A dashboard</b>: charts arranged by the user</td>
  </tr>
  <tr>
    <td><a href="design/screens/ask.png"><img src="design/screens/ask.png" alt="Ask"></a><br><b>Ask</b>: questions in plain language, answered with charts and tables</td>
    <td><a href="design/screens/new-task.png"><img src="design/screens/new-task.png" alt="New task"></a><br><b>New task</b>: what to read, and when</td>
    <td><a href="design/screens/sign-in.png"><img src="design/screens/sign-in.png" alt="Sign in"></a><br><b>Sign in</b></td>
  </tr>
</table>

The rules for building the interface (colours, type, spacing, components, motion and how Fumbo writes) are in [`DESIGN.md`](DESIGN.md), in the [DESIGN.md format](https://github.com/google-labs-code/design.md). The logo, the mark and the app icons are in [`design/brand/`](design/brand/), with the rules for using them.

## How it will be built

Three applications share one PostgreSQL database, a Redis message broker and file storage. The details are in the [architecture](docs/architecture.md).

| Part | What it does | Built with |
| --- | --- | --- |
| `web` | Every screen, for admins and explorers | Next.js 16, React 19, TypeScript, Tailwind CSS 4, d3 |
| `service` | Sign-in, the API, access control, dashboards and the AI assistant | Python 3.13, FastAPI, SQLAlchemy 2, LangChain on LangGraph |
| `agent` | The extraction agent (a Celery worker) and its scheduler (Celery beat) | Python 3.13, Celery 5, LangChain on LangGraph, docling |

It needs an AI language model provider (any chat model LangChain supports) and an SMTP server for notification email. Development will run on Docker Compose and production on Kubernetes.

## Repository

```text
fumbo/
├── docs/
│   ├── spec.md            # what Fumbo does, and when each feature counts as done
│   └── architecture.md    # how it is built, stored, run and deployed
├── design/
│   ├── brand/             # logo, mark and app icons, with the usage rules
│   └── screens/           # pictures of the main screens
├── DESIGN.md              # the design system: tokens and rules for the interface
├── LICENSE
└── README.md
```

`agent/`, `service/`, `web/`, `deploy/`, `.github/workflows/`, `compose.yaml` and `.env.example` arrive with the code, laid out as in the architecture (§3).

## License

[MIT](LICENSE)
