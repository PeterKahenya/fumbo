# Fumbo — Functional Specification

Fumbo collects data from documents, web pages and other sources, turns it into structured, related tables, and gives users an interactive way to explore it, both visually and by asking questions in plain language.

---

## 1. Summary

| Item | Description |
|---|---|
| **Overview** | An autonomous AI agent reads any source an admin points it at, such as a document of any format or a web page, pulls out the data, and stores it in well-organized tables that are linked to each other. When incoming data doesn't fit the existing structure, the agent adapts the structure (adds tables, adds columns, fixes types) before loading the data. High-impact changes pause for a person to approve, and any run can be rolled back.<br><br>Fumbo has two kinds of user. **Admins** configure the system and set up extraction tasks, which run once, on a schedule, or when a new file arrives. They also watch runs, approve or give feedback on the agent's proposed changes, and decide which data each explorer can see. **Explorers** browse the data on an interactive dashboard where each table, and the tables related to it, are shown as charts and tables suited to the data. The dashboard is in the spirit of a financial terminal or BI tool. Explorers can also ask an AI assistant about the data and get answers as text, charts, tables or generated interface elements. |
| **Benefits** | 1. **Hands-off ingestion**: data is pulled from one-off and recurring sources automatically, with no manual copying. This cuts the time from a source being published to its data being usable, and avoids manual data-entry errors.<br>2. **Works with any source**: no source-specific setup is needed. The agent works out the structure of whatever it is given, so data from many sources ends up in a single, consistent, connected place.<br>3. **Adapts to change**: when a source adds or changes fields, the data structure evolves with it rather than breaking.<br>4. **Human control**: new tables, changes that remove or alter existing data, and revised figures all need explicit admin approval. Any run can be rolled back.<br>5. **Transparency**: every run can be followed live, its full history is kept for review and audit, and every stored value can be traced to the source and run it came from. The result is a repeatable, predictable ingestion workflow.<br>6. **Intuitive exploration**: charts and tables are chosen to fit the data, and users can arrange their own dashboards or use shared ones.<br>7. **Ask, don't query**: users get answers from the data in plain language, so people without technical skills can explore it too. |

---

## 2. Functional Requirements

### 2.1 In Scope

Each point below says who uses the feature, what it does, what it depends on (where that applies), and when it counts as done.

1. **Sign up and log in**
   - **Who:** any user.
   - **What:** users can create an account (when self sign-up is turned on), log in and log out.
   - **Depends on:** the user management subsystem.
   - **Done when:** the account is created with a role, and after logging in the user sees only the screens their role allows.

2. **User and role management**
   - **Who:** the superuser.
   - **What:**
     - add users, and change a user's role between admin and explorer
     - turn self sign-up on or off
   - **Roles:**
     - the superuser has every admin ability, plus user management
     - there can be any number of admins and explorers
   - **Depends on:** the user management subsystem.
   - **Done when:**
     - a newly added user can log in
     - a role change takes effect on the user's next action
     - when self sign-up is off, only the superuser can create accounts

3. **First-time setup**
   - **Who:** an admin.
   - **What:** when an admin logs in to a system that has not been set up, they are taken to a setup screen first. There they enter the system settings (point 4) and can create their first extraction tasks.
   - **Depends on:** the configuration subsystem.
   - **Done when:** the system is marked as set up, later logins skip setup, and finishing setup with no tasks is allowed.

4. **System settings**
   - **Who:** an admin.
   - **What:** view and update the system settings, from setup onwards. They are:
     - how often the watched location is checked for new files
     - the **approval timeout**: how long a run waits for an approval decision (point 9)
     - which events email admins: a run needing approval, a run failing, an approval timing out, a new file that no task handles
     - whether new data tables are visible to all explorers straight away, or hidden until an admin grants access (point 12)
   - **Depends on:** the configuration subsystem.
   - **Done when:** changes are saved and take effect from the next check, run or notification.

5. **Extraction task management**
   - **Who:** an admin.
   - **What:** create, view, edit and delete extraction tasks. Each task has:
     - a name and a description
     - a source, which is one of:
       - a **file** of any document format, uploaded by the admin or given by its location
       - a **web page**, given by its web address
       - for file-arrival tasks, **which files in the watched location** the task handles, such as a sub-folder or a file-name pattern
     - a trigger:
       - **one-off**: runs once, straight away
       - **recurring**: runs on a schedule
       - **file arrival**: runs when a new file it handles appears in the watched location
     - special instructions passed to the agent
   - **Rules:**
     - a new file that no task handles is flagged to admins rather than ignored
     - runs of the same task never overlap: if a task is triggered while its previous run is still going (including while paused for approval), the new run waits until the previous one finishes
   - **Depends on:**
     - the data sources being reachable
     - a **watched file location**: a known location Fumbo checks for new files, as often as the system settings say
   - **Done when:**
     - tasks are saved and listed
     - one-off tasks start right away
     - recurring tasks start on schedule
     - file-arrival tasks start when a file they handle appears, and unhandled files are flagged

6. **Autonomous extraction**
   - **Who:** the agent, on behalf of an admin.
   - **What:** on each run, the agent
     - reads the task instructions and the source
     - reviews the current schema description, which starts out empty
     - decides which changes to the data structure are needed and applies them, asking for approval where required (point 9)
     - recognizes data that is already stored and does not store it again
     - treats a figure that was already stored but now has a different value as a **revision**, which needs approval before the stored value changes
     - loads the new data, linking it to related data where relevant, and records where each value came from (point 10)
   - **Depends on:**
     - an **AI language model provider** (Fumbo is vendor-agnostic: any capable provider can be used)
     - a **structured data store** that holds tables and the relationships between them
   - **Done when:**
     - for each agreed sample source (see Prerequisites), the stored data matches the expected result
     - running the same source twice stores no duplicate data
     - missing tables or columns and type mismatches are fixed before loading
     - related data is linked

7. **Schema adaptation**
   - **Who:** the agent.
   - **What:** create, change and remove tables and columns; query and search existing data; insert single or multiple rows; update rows; and delete rows. The full list, with which operations need approval, is in Appendix A.
   - **Done when:** the agent can carry out every operation in Appendix A, and every operation marked as needing approval goes through HITL approval (point 9).

8. **Schema description sync**
   - **Who:** the agent / system.
   - **What:** every time the data structure changes, update the **schema description**. This is a machine-readable description of every table and column, including what each one means, so the agent always knows what already exists.
   - **Done when:** the schema description matches the stored data after every run.

9. **Human-in-the-loop (HITL) approval**
   - **Who:** an admin.
   - **What:**
     - the operations marked in Appendix A pause the run: creating or removing a table, changing or removing a column, and updating or deleting rows (which includes revisions to stored figures)
     - admins are notified in the app and by email when a run is waiting
     - an admin sees the waiting operation, with what it would change, and can approve, reject, or give feedback. The agent then carries on accordingly
     - if no decision is made within the approval timeout, the operation is treated as rejected and the agent carries on without it
   - **Done when:**
     - no operation that needs approval ever runs without it
     - the run resumes once an admin decides, or once the approval timeout passes
     - any feedback is passed to the agent

10. **Provenance and run rollback**
    - **Who:** an admin (rollback); any user (provenance).
    - **What:**
      - **provenance:** every stored value records the source and the run it came from, and any user can see this for any value they can see
      - **rollback:** an admin can roll back a run. Data the run added is removed, and data it updated or deleted is restored to how it was before. Structure changes the run made are reverted too, unless data stored by a later run depends on them; in that case Fumbo lists the later runs that block the rollback
      - an admin must confirm a rollback before it happens, and the rollback is recorded in the run's log
    - **Done when:**
      - any stored value can be traced to its source and run
      - after a rollback, the stored data is as it was before the run, except for changes that later runs depend on, which are listed

11. **Run management and monitoring**
    - **Who:** an admin.
    - **What:**
      - see a list of all runs and their status: waiting to start, running, waiting for approval, completed, failed or rolled back
      - follow a run's progress live: status messages, the agent's output, each action it starts, and each action's result
      - open the full log of any past run
      - see a **summary** at the end of each run: tables and columns created or changed, rows added, updated or deleted, revisions, and operations that were rejected or timed out
      - when a run fails: see the reason and the changes made before the failure, be notified in the app and by email, and choose to re-run it, roll it back (point 10), or both
    - **Done when:**
      - progress appears live as the run happens
      - every run's log and summary are kept and can be retrieved later for review and audit
      - failed runs show their reason and the changes made so far, and can be re-run

12. **Data access control**
    - **Who:** an admin.
    - **What:**
      - choose which data tables each explorer can see
      - new data tables are visible to all explorers, or hidden until access is granted, depending on the system settings (point 4)
      - admins and the superuser can see all data
    - **Done when:** an explorer never sees data from a table they have no access to, whether on the dashboard, in search results, or in AI answers.

13. **Data exploration dashboard**
    - **Who:** explorers and admins.
    - **What:**
      - find data tables by searching or browsing a catalogue that shows each table's description from the schema description
      - open a data table to see it and its related tables, each as charts and tables picked to suit the data's type and format, next to a paged view of the raw data
      - the AI proposes a starting layout
      - move charts and tables around, remove them, and add or explore other data tables
      - **personal dashboards:** each user's own layouts are saved for them
      - **shared dashboards:** admins can publish dashboards that everyone sees. An explorer sees only the parts built from data tables they have access to
      - charts and tables pinned from AI answers (point 14) appear on the user's dashboard
    - **Depends on:** an AI language model provider (for the starting layout).
    - **Done when:**
      - every data table a user has access to can be found, and viewed as charts and tables and as paged raw data
      - the chart and table types suit the data
      - layout changes show immediately and are still there at the user's next login
      - shared dashboards appear for every user, limited to the data each can see

14. **AI-powered data interaction**
    - **Who:** explorers and admins.
    - **What:**
      - ask questions about the data in plain language and get answers as text, charts, tables or generated interface elements
      - pin a chart or table from an answer to the user's dashboard
      - the assistant only reads data. It never changes stored data, and it only uses data tables the user has access to
    - **Depends on:** an AI language model provider.
    - **Done when:**
      - for an agreed set of sample questions, answers match the stored data
      - answers come back in the most suitable form (text, chart, table or generated interface)
      - pinned answers appear on the dashboard
      - no question can change stored data or reveal data the user can't access

### 2.2 Out of Scope (current version)

1. Changing the watched file location. It is fixed in the current version.
2. A separate collection agent that fetches publications, such as tables from a web page, and drops them into the watched location so that file-arrival tasks pick them up. This is a candidate future enhancement.
3. Editing or correcting stored data by hand through the exploration screens. Bad data is fixed by rolling back the run that stored it (point 10) and re-running.

### 2.3 Assumptions

1. A superuser account exists from the start, for example the first account created.
2. When self sign-up is on, new users who sign up themselves get the explorer role until the superuser changes it.
3. Explorers can use the exploration dashboard and the AI data interaction for the data tables they have access to.
4. Sources used by recurring tasks are published in a consistent place and on a predictable schedule.
5. The agent may propose wrong changes. HITL approval, run summaries and rollback are the safeguards.

### 2.4 Prerequisites

1. Access to an AI language model provider.
2. A superuser account.
3. Access to at least one data source, for example the Central Bank of Kenya Weekly Bulletin.
4. A watched file location that the system can read.
5. The ability to send email, for admin notifications.
6. An agreed set of sample sources with their expected results, and sample questions with their expected answers, used to check that extraction and AI answers are correct.

### 2.5 Supporting Workflows / Process Diagrams

#### 2.5.1 Flowchart

```mermaid
flowchart TD
    A([Start]) --> B[/User signs up or logs in/]
    B --> C{Role?}

    %% Admin path
    C -- Admin or superuser --> D{System set up?}
    D -- No --> E[/First-time setup:<br/>system settings + optional initial tasks/]
    E --> F
    D -- Yes --> F[Manage extraction tasks]
    F --> G{Task trigger}
    G -- One-off --> H[Run triggered immediately]
    G -- Recurring --> H2[Run triggered at scheduled time]
    G -- File arrival --> H3[Run triggered when a file it handles<br/>appears in the watched location]
    H --> W
    H2 --> W
    H3 --> W
    W{Previous run of this task<br/>still going?}
    W -- Yes --> W2[Wait until it finishes] --> I
    W -- No --> I

    I[Agent reads task instructions,<br/>source and current schema description] --> J[Agent extracts data and plans structure<br/>changes and data loads, skipping data<br/>that is already stored]
    J --> K[Next planned operation]
    K --> L{Needs approval?<br/>see Appendix A}
    L -- No --> N[Apply operation and record<br/>the source and run of each value]
    L -- Yes --> M[/Run pauses, admins notified<br/>in the app and by email/]
    M --> M2{Admin decision}
    M2 -- Approve --> N
    M2 -- Reject or feedback --> J
    M2 -- Approval timeout passes --> M3[Treated as rejected] --> J
    N --> O[Update schema description<br/>if structure changed]
    O --> P{More operations?}
    P -- Yes --> K
    P -- No --> Q[Run completes,<br/>summary and full log stored]
    K -. Error at any step .-> X[Run fails, admins notified,<br/>reason and changes so far shown]
    Q --> Y{Admin happy with the run?}
    X --> Y
    Y -- No --> Y2[Roll back the run, re-run it, or both]
    Y -- Yes --> R
    Y2 --> R

    %% Explorer path
    C -- Explorer --> R{What does the user want?}
    R -- Explore visually --> S[/Search or browse the data tables<br/>they have access to/]
    S --> S1[/Dashboard: adaptive charts and tables<br/>+ raw paged data/]
    S1 --> S2[Arrange, remove or add charts and tables,<br/>or open a shared dashboard]
    S2 --> Z([End])
    R -- Ask a question --> T[/Ask the AI about the data/]
    T --> T2[Answer as text, chart, table<br/>or generated interface]
    T2 --> T3{Pin to dashboard?}
    T3 -- Yes --> S2
    T3 -- No --> Z

    %% Monitoring, alongside everything else
    F -. Monitor runs .-> V[/Runs view: live progress,<br/>summaries and full history/]
    V -.-> M
```

---

## Appendices

### Appendix A: Agent Data Operations

The operations available to the extraction agent, and which ones need admin approval. A revision to a stored figure is made by updating rows, so it needs approval too (point 9).

| Operation | Needs approval |
|---|---|
| Create a table | **Yes** |
| Change a table | No |
| Remove a table | **Yes** |
| Add a column | No |
| Change a column | **Yes** |
| Remove a column | **Yes** |
| Query existing data | No |
| Search data | No |
| Insert a single row | No |
| Insert multiple rows | No |
| Update one or more rows | **Yes** |
| Delete one or more rows | **Yes** |

### Appendix B: Key Terms

| Term | Definition |
|---|---|
| **Agent** | The autonomous AI that reads sources, adapts the data structure and loads data. |
| **Task** | A saved instruction for the agent: what to ingest, from where, and when. |
| **Run** | A single execution of a task. |
| **Run summary** | The end-of-run overview of what a run created, changed, added, deleted or had rejected. |
| **Schema description** | The machine-readable description of all tables and columns, including their meaning, kept in step with the stored data. |
| **HITL** | Human-in-the-loop: the run pauses for an admin to approve, reject or give feedback on an operation. |
| **Approval timeout** | How long a run waits for an approval decision before the operation is treated as rejected. |
| **Revision** | A figure that was already stored, republished by a source with a different value. |
| **Provenance** | The record of which source and run each stored value came from. |
| **Rollback** | Undoing a run's changes so the stored data is as it was before the run. |
| **Watched location** | The location Fumbo checks for new files that trigger tasks. |
| **Superuser** | The account that can add users, assign roles and turn self sign-up on or off, as well as doing everything an admin can. |
