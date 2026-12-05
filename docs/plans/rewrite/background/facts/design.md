# Design artboards: facts for the UI refactor (R1) and gaps against R2–R7

Read-only survey. Artboard citations use short names for files in
`../designs/`:
**Main** = Main.dc.html, **Csv** = CsvExport.dc.html, **Task** = TaskDetail.dc.html, **Needs** = NeedsYou.dc.html, **Hub** = Hub.dc.html, **canvas** = canvas.json.
Repository citations are relative to `/home/tom/code/board`. "Inferred" means the claim is not read from a source.

Three kinds of content need to be kept apart:

- **Rendered**: markup you can see on the artboard.
- **Data-only**: present in the `<script type="text/x-dc">` data but never rendered.
- **Not designed**: a tab or link that is an inert `<span>` with no view behind it.

---

## 1. Design tokens

### Colors

The palette is monochrome warm gray with no accent hue. Status is shown by shape, not color. There is no dark theme.

| Hex | Role (evidence) |
| --- | --- |
| `#F6F5F1` | App and main background; background of the Thread and Review side panes (Main:19, Main:64) |
| `#EEEDE8` | Sidebar background (Main:20) |
| `#E2E0DA` | Hairline borders: sidebar edge, header underline, card and table borders, day-separator rules (94 uses) |
| `#CFCDC6` | Control borders: inputs, secondary buttons, composer, segmented controls, outlined T-id chips (Main:60, Csv:42) |
| `#1F1E1C` | Ink: primary text, primary-button fill, active-tab underline, count badge, "You" avatar, "You" blocker chip, status glyphs, "Open" pill (188 uses) |
| `#64625D` | Muted text and icons: timestamps, field labels, section headers, `#` prefix, descriptions (206 uses) |
| `#8A877F` | Input placeholder (Main:16) |
| `#A9A69F` | Dashed border on the "wanted role" chip ("any tester") and on the "Add a lead" avatar (Csv:49, Main:163) |
| `#E7E5DF` | Selected nav item, agent avatar fill, role tag ("lead"), filled chips (`# csv-export`, `1 of 5 tasks done`) (Main:29, Main:47) |
| `#ECEAE4` | Raised panel: selected message, code block, task group header rows, kanban columns, task property panel, open-thread row (Main:51, Csv:47, Csv:66, Task:45) |
| `#D9D7D0` | Neutral status pill: "working", "Closed" (Main:156, Task:52) |
| `#FAFAF8` | Composer toolbar strip; "add skill" row (Main:61, Hub:84) |
| `#fff` | Cards, inputs, secondary buttons, text on ink |
| `#000` | Link hover (Main:15) |

**Current app, for comparison.** Tokens live in `ui/src/view.rs:25-40`: BG `#fafafa`, INK `#191b1e`, MUTED `#50555b`, EDGE `#cdd0d3`, TINT `#eff0f1`, plus diff green/red and ERROR `#c70000`. Dark overrides are at `ui/src/view.rs:46-66`, and `BOARD_UI_THEME=light|dark` is documented at `ui/README.md:14`.

The designs have no diff, error or dark values. Keeping those is a decision for the plan, not something the designs show.

### Typography

- **Families.** Inter at 400/500/600/700 and JetBrains Mono at 400/500, loaded from Google Fonts (Main:12). Mono is used for code, paths, branches, spec files and skill folders. Model names are not mono: they are Inter 12px muted (Main:156).
- **Current app.** It embeds Inter through rune's `embedded-fonts` feature (`ui/Cargo.toml:15`, `ui/src/main.rs:92-94`). The `font()` helper nevertheless uses `rune::Family::SystemMono` (`ui/src/view.rs:71-75`). JetBrains Mono is not bundled: `ui/licenses/` has only Highlights, Inter, Lucide and Rune.
- **Scale.**

  | Size | Weight | Used for |
  | --- | --- | --- |
  | 22px | 700, letter-spacing −0.01em | Task title (Task:43) |
  | 18px | 700 | Role-name input (Hub:68) |
  | 15px | 700 | Channel name in header, page h1, settings h2 |
  | 14px | 600 | Brand |
  | 14px | 700 | Pane titles ("Thread", "Review") and the "Roles" heading |
  | 13px | 400–600 | Body, nav items, message text (line-height 1.5) |
  | 12px | 500 for chips, 600 for buttons | Secondary text, chips, buttons |
  | 11px | 600 for section labels and badges, 700 for avatar initials | Meta: timestamps, field labels, section labels, badges |

- **Line-heights.** 1.5 for messages, 1.4 for kanban cards, 1.55 for the task description.
- **Weight signals unread.** A non-active channel with a badge is 600 (Main:30, `#csv-export` with 3); a read channel is 500 (Main:31). The active row is also 600 (Main:29), so weight alone does not distinguish unread from active.

### Spacing and layout

- **Sidebar.** Fixed 216px with padding 14px 10px. Nav items are padded 6px 10px with a gap of 8px, and items are 2px apart.
- **Channel header.** Padding 0 24px. Tabs are 22px apart, each padded 14px 0 12px, with a 2px underline on the active tab (Main:41).
- **Content padding.**

  | View | Padding |
  | --- | --- |
  | Messages | 18px 24px |
  | Specs and Agents | 22px 24px |
  | Tasks | 16px 24px |
  | Task detail | 20px 28px 28px |
  | Needs you | 22px 28px |
  | Role editor | 24px 32px |
  | Settings | 24px 28px |

- **Maximum widths.** 640px for Needs you and Settings, 620px for the role editor, 760px for Agents and task detail.
- **Side pane.** Width basis 380px with a 300px minimum. Header padded 14px 18px; body padded 18px with an 18px gap.
- **Roles list column.** 240px.
- **Spec grid.** `repeat(auto-fill, minmax(260px, 1fr))` with a 14px gap.
- **Kanban column.** 240px minimum.
- **Gap scale.** 2, 4, 6, 7, 8, 10, 12, 14, 16, 18, 22, 24, 30.

### Radii

| Radius | Used on |
| --- | --- |
| 10px | Cards, tables, panels, composers |
| 7px | Buttons, inputs, 28px avatars, code blocks, segmented controls |
| 6px | Nav items, 24px brand mark, Send button |
| 5px | Chips |
| 4px | Status pills, role tags |
| 9px | 18px-tall count badges |
| 50% | Status dots, round Attach button |

### Badges and pills

- **Count badge.** Height 18px, minimum width 18px, radius 9px, ink background, white 11/600 text (Main:25, Main:30).
- **Role tag.** 11px muted text on `#E7E5DF`, padding 0 5px, radius 4px. It sits after the author name: "lead", "reviewer" (Main:80, Csv:121).
- **Status pill.** 11/600, padding 2px 7px, radius 4px. Neutral (`#D9D7D0`) for "working" and "Closed"; inverted ink for "Open" (Task:52).
- **Chips.** 12/500, padding 2px 8px, radius 5px. There are four variants:
  - filled `#E7E5DF`: channel link and progress;
  - outlined white with a `#CFCDC6` border at 600 weight: T-id in Blocked by / Blocks;
  - inverted ink: "You";
  - dashed `#A9A69F` on a transparent background: "any tester" and "any integrator".
- **Status glyph.** A 9px circle in three forms (Csv:47, Csv:51, Csv:53):
  - 2px dashed ring = Blocked;
  - 2px solid ring = In review;
  - filled = Done.

### Avatars, buttons and inputs

- **Avatars.** 28×28 squares with radius 7px and initials at 11/700.
  - Agents use a `#E7E5DF` fill with letter+number initials: L1, L2, I2, R1.
  - The human uses an ink fill with a white "Y".
  - The brand mark is 24×24, radius 6px, ink, reading "ac".
- **Buttons.**
  - Primary: ink fill, white 12/600 text, padding 7px 14px, radius 7px.
  - Secondary: white with a `#CFCDC6` border.
  - Text button: underlined "Remove" (Hub:99).
  - Icon button: the transparent close ✕.
  - Segmented control: `#CFCDC6` border with the selected segment inverted. It appears as List/Board (Csv:42) and as the effort scale low…max (Hub:77).
- **Inputs.** White, `#CFCDC6` border, radius 7px, padding 9px 12px, 13px text. A mono variant is used for paths.
- **Channel composer.** A toolbar of B, *I*, ~~S~~, link (⌁), list (≡) and `</>` on `#FAFAF8`, above an input with the placeholder "Message #leads" (Main:59-63).
- **Thread composer.** An input with the placeholder "Reply…", a round Attach (+) button, "@", and a 28×26 ink Send button (Main:107-115).

### Icons

- **What the designs use.** Inline SVG on a 24 viewBox, stroke-width 2, round caps and joins, drawn at 12–14px. The geometry matches the Feather set: inbox (Needs you), plus, x, send, external-link, file (spec), folder (skill) and trash-2 (Delete role). The users icon (Roles) matches Lucide's `users`. Settings is three horizontal lines with knobs, a sliders glyph that is not an exact Feather or Lucide icon. The family identification is **inferred** from path geometry.
- **Current app.** It uses Lucide 1.49.0 geometry at stroke 1.75 (`ui/src/view/icons.rs:1`), so every design icon has a Lucide equivalent.

---

## 2. Screen inventory

`canvas.json` names the project "agent-chat UI" (canvas:7). It defines five 1280×820 boards (NeedsYou is 1280×800), grouped under the notes "Channels" and "Inbox and hub setup" (canvas:13-81).

### A. `#leads` channel (Main): tabs "Messages", "Specs 6" and "Agents 2" (Main:41)

**Messages tab, with the Thread pane open** (Main:39-118)

- Day separators "Yesterday" and "Today" (Main:42, Main:50).
- Each root message card shows:
  - an avatar;
  - the author "You" and a time ("4:16 PM", "9:02 AM");
  - the text;
  - a reply summary, for example "**9 replies**  Last reply from lead-1" or "**4 replies**  Last reply from lead-1 at 10:12 AM";
  - chips: the channel link (`# flag-cleanup`, `# csv-export`) and progress ("1 of 2 tasks done", "1 of 5 tasks done") (Main:43-57).
- The selected card is highlighted `#ECEAE4` (Main:51).
- The composer has a formatting toolbar and the placeholder "Message #leads".
- The **Thread pane** (Main:64-116) contains:
  - the title "Thread" and a close ✕;
  - the root message, then a "4 replies" divider;
  - **lead-1** [lead] 9:03 AM: "I made a channel for this and posted the plan there. It has five tasks. I started an architect and two implementers, each in its own worktree." This message includes a **channel link card** reading "# csv-export" / "Plan: CSV export for reports. 5 tasks, 4 agents." (Main:81).
  - **lead-1** 9:41 AM: "The design is agreed and the spec is saved on T-1. …" This message includes a **spec card** (Main:88-90): file icon, title "CSV export for reports", the label "Spec", a summary, an **Open in editor** button (external-link icon) and `specs/csv-export.md`.
  - **You** 9:50 AM: "**@lead-1** use a semicolon separator when the locale is German."
  - **lead-1** 10:12 AM: "Added to the spec. T-2 is in review with a fresh reviewer. T-3 is waiting on a permission request in [Needs you]."
  - the reply composer.

**Specs tab** (Main:119-146)

A grid of six cards. Each card has:

- a file icon and title;
- a summary;
- a mono path;
- "author, date", for example "lead-1, today at 9:41 AM" or "lead-2, Nov 26";
- a secondary **Open in editor** button.

The six titles are: CSV export for reports, Remove unused billing flags, Invoice PDF layout, Rate limits on the public API, Audit log retention, Sign-in for the admin console. The paths are `specs/*.md`.

**Agents tab** (Main:147-169)

- Section "Leads 2". Each row has:
  - an avatar;
  - "lead-1" with a [lead] tag;
  - a subtitle such as "Running # csv-export: 5 tasks, 4 agents" or "Running # flag-cleanup: 2 tasks, 1 agent";
  - the model (`claude-opus-5-5`, `claude-sonnet-5-5`);
  - the pill "working";
  - a **Remove** button.
- A dashed-avatar row **Add a lead** (Main:163).
- Section "People 1" with one row: You, "Owner of this hub" (Main:166).

### B. Work channel `#csv-export` (Csv): tabs "Messages", "**Tasks 5**" and "Agents 4" (Csv:41)

The Messages and Agents tabs are **not designed**: they are inert `<span>`s. Only Tasks is a link.

**Tasks › List** (Csv:39-60)

- A List/Board segmented control.
- A table with the columns **ID · Task · Owner or wanted role · Blocked by · Threads** (Csv:45).
- Rows are grouped under status headers: "Blocked 3", "In review 1", "Done 1".
- Row examples:
  - T-3 "Export button and download flow", with the subline "Waiting on your permission to push the branch." Owner implementer-2; Blocked by the **You** chip, which links to Needs you; Threads 1.
  - T-4: owner chip "any tester", Blocked by "T-2, T-3", Threads 0.
  - T-5: "any integrator", Blocked by T-4.
  - T-2: reviewer-1, Blocked by "None", Threads 3.
  - T-1: architect-1, "None", Threads 1.

**Tasks › Board** (Csv:61-88)

- Kanban with three columns: Blocked, In review, Done.
- Each card shows the T-id and "N thread(s)", the title, an optional subline, and the owner or wanted-role chip with "Blocked by …".
- Lowercase "none" is used here, against "None" in the List view.

**Task** (Csv:89-143): the same layout as artboard C, reached inside the channel.

### C. Task detail (Task; the default is T-2)

- Breadcrumb "Tasks / T-2". Its back link returns to whichever of List or Board the user came from (Csv:165, Csv:172).
- An h1 title and a muted description (Task:42-44).
- A **property panel** on a 3-column grid (Task:45-49), with these fields:
  - **Status**: glyph plus label;
  - **Owner**;
  - **Next role**;
  - **Blocked by**: T-id chips, the "You" chip, or "None";
  - **Blocks**: T-id chips or "None";
  - **Branch**: mono text, or "None".
- A **Threads** list (Task:50-55). Each row has the name, a participants/outcome subline, a count and an Open/Closed pill. Open rows are shaded `#ECEAE4` and use the inverted pill.
- Empty state: "No threads yet. The lead starts one when an agent picks up this task." (Task:54).
- **Review pane** (Task:56-91): titled "Review", with the subtitle "Thread on T-2 in # csv-export". It is shown only for T-2 (`hasReview: raw.id === 'T-2'`, Task:120). Its messages:
  - lead-1: "@reviewer-1 review T-2 against the spec. The branch is t-2-csv-writer. Run the tests with npm test -- csv."
  - reviewer-1 [reviewer]: "The tests pass. I found two problems." followed by an ordered list of two findings.
  - lead-1: "Thanks. I sent both findings to @implementer-1 in the Implementation thread. I will ask you to look again when the branch changes."
- **States from the data** (Task:103-113):
  - T-1: Done, with a Design thread that is Closed.
  - T-2: In review, with three threads: Design (Closed), Implementation (Closed) and Review (Open).
  - T-3: Blocked by You, with an Implementation thread that is Open.
  - T-4 and T-5: Blocked, with no threads, so the empty state shows.
- **Data-only fields.** Each task's `saved` array holds named items:
  - T-1 has `Spec`;
  - T-2 has `Spec` and `Handoff`, the latter reading "Branch t-2-csv-writer. Run: npm test -- csv".

  No template iterates `t.saved` (Task:104-108).
- **Absent.** There are no action buttons: no claim, complete, reassign, edit or create-task.

### D. Needs you (Needs)

The header reads "Needs you" and "2 waiting" (Needs:42). There are two cards, 640px wide at most.

**Permission request** (Needs:44-50)

- Avatar I2.
- "**implementer-2 wants to run a command**", 4 minutes ago.
- "For [T-3 Export button and download flow] in # csv-export".
- A code block containing `git push origin t-3-export-button`.
- A grid with **Runs in** `~/code/reports-app/.worktrees/t-3` and **Why** "The task is done and the lead asked for the branch."
- Buttons: **Allow once** (primary), **Always allow**, **Deny**.

**Review and merge** (Needs:51-57)

- Avatar L1.
- "**T-2 is ready for your review and merge**", 1 minute ago.
- "For [T-2 Streaming CSV writer] in # csv-export".
- A summary paragraph.
- A grid with:
  - **Branch** `t-2-csv-writer into main`;
  - **Changes** "4 files, +212 −38";
  - **Tests**: a filled dot and "Passed, npm test -- csv";
  - **Review** "Approved by reviewer-1".
- Button: **Open merge request**, with the external-link icon.

### E. Roles and settings (Hub)

The sidebar's active item switches between Roles and Settings through component state (Hub:20-55).

**Roles** (Hub:57-93)

- **Left column** (240px): "Roles 8" and a **New role** button. Each item shows its name and "model · effort", for example "claude-opus-5-5 · high".
- **Editor**:
  - **Name** input;
  - **Delete role**, which turns into "Delete {name}?" with **Delete** and **Cancel** (Hub:69-72);
  - **Default model**: a select with only `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` and `claude-fable-5-2` (Hub:75);
  - **Default effort**: a segmented control with low, medium, high, xhigh and max (Hub:77, Hub:133);
  - **Skills**: "Folders of skills this role can use." It lists paths with a remove ✕, and has an input with the placeholder `~/.claude/skills/my-skill/` and an **Add** button (Hub:79-86).
- **Empty states**: "No skills yet. Add a folder below." (Hub:83) and "No roles yet. Use New role to make one." (Hub:90).
- **Defaults for a new role**: `new-role`, `claude-sonnet-5-5`, medium, no skills (Hub:143).
- **Seed roles** (Hub:115-124):

  | Role | Model | Effort |
  | --- | --- | --- |
  | lead | opus | high |
  | architect | opus | high |
  | implementer | sonnet | medium |
  | reviewer | opus | high |
  | integrator | sonnet | medium |
  | tester | sonnet | medium |
  | security | opus | high |
  | docs | haiku | low |

  Every seed role's skills are `~/.claude/skills/<name>/`.
- **Absent**: any system-prompt or description editor.

**Settings** (Hub:94-104)

- **Directories**: "Agents may read and write only inside these directories."
  - Rows `~/code/reports-app` and `~/code/billing`, each with an underlined **Remove**.
  - An "Add a directory" input with the placeholder `~/code/my-project`, and an **Add** button.
- **Agents**: "Keep work moving when an agent stops."
  - "Minutes of silence before a task is reopened", value `10`.
  - Footnote: "When an agent stops or goes quiet, the hub reopens its tasks and tells the lead."

---

## 3. Navigation

- **Sidebar** (identical on every artboard; Main:20-37):
  - the brand mark "ac" and "agent-chat";
  - **Needs you**, with an inbox icon and a count badge;
  - a "Channels" header with a **+** ("New channel");
  - channel rows with a `#` prefix, weight 600 plus a count badge when unread (`#csv-export` **3**), weight 500 otherwise;
  - a spacer, then a footer divider;
  - **Roles** (users icon) and **Settings** (sliders icon).

  The active item has a `#E7E5DF` fill. `#flag-cleanup` is an inert span.

  The sidebar has no search, profile switcher, Activity, Tasks or Swarms entry. That the "3" badge counts unread messages is **inferred**.
- **Channel tabs depend on the channel kind**:
  - `#leads`: Messages / Specs n / Agents n;
  - work channel: Messages / Tasks n / Agents n.
- **Breadcrumb.** "Tasks / T-n" sits above task detail. The back target is remembered (`from` state; Csv:165).
- **Side panes.**
  - The **Thread pane** opens beside Messages for the selected root (Main:64).
  - The **Review pane** is the same component with a subtitle naming the task and channel (Task:56-58).
- **Cross-links:**
  - the channel chip in `#leads` goes to the work channel;
  - "Needs you" links in lead messages go to Needs you;
  - the "You" blocker chip goes to Needs you;
  - T-id chips go to task detail;
  - "For T-n … in # channel" on a Needs-you card goes to the channel's tasks.
- **Not clickable in the mock**: thread rows in task detail and the Agents rows. How a closed phase thread is opened is not designed.

---

## 4. Implied domain model compared with Board

| Design entity | Fields the UI needs | Status | Board equivalent and evidence |
| --- | --- | --- | --- |
| Hub ("agent-chat", "Owner of this hub") | name, owner person | renamed | Board (`context.md:32`). The display name comes from `BOARD_NAME` (`ui/README.md:14`). `context.md` defines no board owner. Whether the access model has an owner or root actor was **not checked**; a test uses a `root` actor (`crates/board-core/tests/grant_policy.rs:96`). Naming hub/agent-chat against Board is a naming question to flag. |
| Channel (with unread count) | name, unread count | exists | `channels(name)` (`crates/board-core/src/core.rs:10`). Per-person unread state: `channel_seen(actor,channel,message)` (`crates/board-core/src/access.rs:30-31`); sidebar unread indicators (`ui/README.md:34`). |
| Channel kind (leads vs work) | kind, kind-specific tabs and counts | new | `channels` has only a name (`core.rs:10`). A kind, and therefore different tabs (Specs vs Tasks), is new. |
| Request thread in #leads | author, time, text, reply count, last replier/time | exists | Thread is root plus replies in one channel (`context.md:36-38`; `messages.re`, `core.rs:11-16`). |
| Request→work link and progress | linked channel, "k of n tasks done", "n tasks, m agents" | new | No link from a request thread to a work channel or plan with live progress. The closest existing concepts are a plan (`context.md:57`) and a swarm run's goal thread with linked work threads (`context.md:64-66`). |
| Lead | name, role tag, model, status ("working"), "Running #ch: n tasks, m agents", Remove, Add a lead | conflicts | The closest is the run **coordinator** (`swarm_runs.coordinator_actor`, `crates/board-core/src/swarm/schema.sql:6`; `context.md:68`), but a coordinator has no model or status row. Those columns live on workers (`schema.sql:18-19`). A per-file grep over `crates/`, `docs/`, `ui/src/`, `context.md` and `README.md` for `orchestrator\|\blead\b\|two-tier\|single-tier\|\btier\b` matched only test files: `lead` as an actor name in `crates/board-core/tests/grant_policy.rs:92` and `crates/board-api/src/work/tests.rs:190`. A run is per goal; the design's lead spans channels and persists. |
| Agent (swarm member, e.g. implementer-2) | name, role, model, status, worktree path, branch | renamed | Worker: `swarm_workers(name, actor, role_slug, workspace_path, branch_name, status, model, workspace_mode, session_ref, last_read_cursor, …)` (`schema.sql:12-24`). Worker status is `registered`, `working`, `done`, `stopped` or `launch_failed` (`schema.sql:18`). Workers start Registered and are not proof of life (`ui/README.md:27`; `context.md:68`). |
| Person ("You") | name, avatar | exists | Actor and profile (`context.md:44`). |
| Task | per-channel id **T-n**, title, description, status, owner, wanted role, next role, blocked by (tasks + You), blocks, branch, thread count | conflicts | `tasks(id REFERENCES messages(id), owner, assignee, state, holder, epoch, lease_until, result)` (`crates/board-core/src/automation.rs:22-25`). The **task ID is the board-global message ID**, so per-channel T-n numbering is **new**. |
| Task status | Blocked / In review / Done | conflicts | Board states are `waiting`, `ready`, `claimed`, `blocked`, `completed`, `failed`, `canceled` (`ui/README.md:42-43`; `crates/board-core/src/automation/tasks.rs:229,258`). The design's **Blocked** merges prerequisite-*waiting* (T-4, T-5) with on-hold *blocked* (T-3, by You), which Board keeps separate (`context.md:50`). **In review** matches no state string. Done corresponds to `completed`. Ready, claimed, failed and canceled have no group. |
| Task owner | "Owner", e.g. T-2 shows reviewer-1 | conflicts | In Board the owner is the *person* who created or adopted the task (`context.md:52`), with the explicit warning "_Avoid_: 'Owns the task' when you mean 'is assigned to it' or 'currently holds its lease.'" (`context.md:53`). The design's value changes by phase, so it corresponds to holder or assignee. |
| Wanted role ("any tester", "any integrator") | role slug with no named agent | conflicts | A task has no role field. ADR 0001: "Board coordinates named workers… Give a worker a brief and a thread" (`docs/adr/0001-explicit-work.md:3`). "The Ready view discovers tasks; it does not dispatch them" (`:9`). "Retire public label writes, label filters, and claim-next operations" (`:11`). A `labels` table still exists (`core.rs:23`). There are two readings, both **inferred**: (a) a role-keyed pull queue, supported by "when an agent picks up this task" (Task:54), which conflicts with the ADR; (b) a dispatch hint the lead acts on, supported by "The lead starts one" and "I started an architect…" (Main:81), which is compatible if the lead assigns by name. |
| Next role | role slug | new | No pipeline or next-role concept on tasks. The nearest equivalent is a handoff's `to`, which names an *actor*, not a role: the built-in example carries `"to":"reviewer"` (`crates/board-core/src/schemas.rs:155`), and a handoff "asks a named verifier" (`context.md:83`). |
| Blocked by (tasks) / Blocks | task refs | exists | `task_needs(task, need)` (`automation.rs:27-29`) with the reverse index `task_dependents` (`automation.rs:30`). In the mock, "Blocked by" lists only *unfinished* prerequisites (Task:117). `blocks` is hand-written and is not the inverse of `deps`: T-2 lists T-5 as blocked, but T-5 depends only on T-4 (Task:106,112). |
| Blocked by "You" (decision/hold) | human gate | exists | `blocked` state plus `task_holds(task, kind)` (`automation.rs:36`; `tasks.rs:87,1217-1227`), or a decision request (`context.md:87`). |
| Blocked by "You" (pending harness permission) | link from task to pending permission request | new | Nothing ties a task's state to a harness permission prompt. |
| Branch (on the task) | branch name | renamed | `swarm_workers.branch_name` is per worker, not per task (`schema.sql:16`). |
| Named phase threads (Design / Implementation / Review) | name, participants, outcome text, message count, Open/Closed | conflicts | A Board task *is* one thread (`context.md:50`; `tasks.id REFERENCES messages(id)`). A thread has exactly one root in one channel (`context.md:38`). There is no open/closed thread state in board-core (grep). Separate threads can be linked to work through a worker brief's `thread_id` (`schema.sql:17`; `context.md:72`), but there is no task→threads relation. |
| Saved item: Handoff (data-only) | name, subtitle (branch, test command) | exists | `swarm_evidence` kind `handoff` with a revision (`context.md:83-85`; index at `crates/board-core/src/swarm/orchestration.sql:1`). |
| Saved item: Spec (data-only) | name, subtitle | new | No "saved items" list per task. A spec as a saved item is new. |
| Spec | title, summary, repo-relative path, author (lead), date, Open in editor, attached to a task, listed per #leads | new | Attachments are immutable bytes, not repo files (`context.md:40`). Nothing in Board is named "spec". |
| Needs-you item: permission request | agent, age, task, channel, command, runs-in path, why, Allow once / Always allow / Deny | new | "Needs attention" exists for decision requests and blockers (`ui/README.md:29-31`; `ui/src/view/swarms.rs:480`; `decision-request` in `crates/board-core/src/schemas.rs:160`). Nothing brokers harness tool permissions (grep for "allow once", "always allow", "allowed_dir" found nothing). |
| Needs-you item: review and merge | lead, task, summary, branch→target, diffstat, test result and command, review verdict, Open merge request | new | As a card type this is new. Its parts partly exist: handoff and verification carry the revision, commands and pass/fail (`context.md:83`; `crates/board-core/src/roles.rs:13`). Diffstat, target branch and a merge-request URL do not exist. board-sync's GitHub connector syncs conversations, not merge requests (`context.md:98`). |
| Role | name, default model, default effort (low…max), skill folders | conflicts | `agent_roles(slug, name, description, is_builtin, system_prompt, default_system_prompt, version)` has no model and no effort (`crates/board-core/src/roles.sql:1-5`). Skills are SQLite *copies* imported from SKILL.md (`roles.sql:6-16`; `ui/README.md:47`), not folder paths. The design omits description and system prompt. Built-in roles are implementer, verifier, reviewer, architect, documenter and designer (`roles.rs:27-62`). Against the design's seed: lead, integrator, tester and security are new; docs ≈ documenter (renamed); tester ≈ verifier (**inferred**); verifier and designer are dropped. |
| Settings: allowed directories | path list | new | Board grants cover channels, not the filesystem (`context.md:46`). Enforcement belongs to the harness (`context.md:3`). |
| Settings: minutes of silence before reopen | integer, default 10 | conflicts | The closest is lease expiry: a claimed task whose `lease_until` passes returns to ready or waiting (`expire()`, `tasks.rs:282-297`). That is lease-based, not silence-based. "A lease… is neither a file lock nor proof that a process is running" (`context.md:55`). A check-in is "not continuous proof of life" (`context.md:68`). `expire()` publishes an `expired` board event (`tasks.rs:294`), but no notification addressed to a coordinator or lead was found. |
| UI-wide settings store | n/a | new | UI preferences live in `<db>.ui.json` (zoom and splits only; `ui/README.md:14`). There is no board-level settings table. |
| Agent read watermark (R4; not shown in designs) | per-agent read position | exists | `swarm_workers.last_read_cursor` (`schema.sql:20`), `swarm_public_seen(run_id, viewer, through)` (`orchestration.sql:5-8`), and per-actor `channel_seen` and `activity_seen` (`access.rs:29-31`). Board warns that cursors are not interchangeable (`context.md:94`). |

---

## 5. What R2–R7 need that the designs do not show

| Requirement | What is missing | Where it fits in the existing design language |
| --- | --- | --- |
| R2: mixed harnesses and subscriptions | There is no harness or subscription choice anywhere. Several things are Claude-only: the model select lists only Claude models (Hub:75); skill paths and the placeholder are `~/.claude/skills/…` (Hub:84,114); Agents rows show only a model (Main:156). The low…max effort scale matching Claude Code effort names is **inferred**. | A "Harness" select in the Roles editor's 2-column grid beside Default model (Hub:74-78), which makes the model list harness-dependent. A harness label in the Agents row beside the model text (Main:156). The "Add a lead" flow (Main:163) is not designed. |
| R3: MCP post and read tools | Agent-facing; no UI is implied. | Optional per-harness integration status (MCP installed, hooks installed) as a new **Settings section** following the Directories/Agents pattern (Hub:99-100). |
| R4: read watermark | Agents' read positions are not shown. Human unread counts are shown only as sidebar badges. | Optional "read up to…" or "unread n" text in Agents rows; the sidebar count badge pattern for humans. |
| R5: hook delivery | No delivered or not-delivered indicator. The current app's "who was notified" indicator (`ui/README.md:25`) has no place in the designs. | Meta line under a message (the "9 replies · Last reply…" style, Main:47), or a status pill in Agents rows (the `#D9D7D0` pill). |
| R6: #leads workflow | **Shown**: #leads, lead-created channels (channel link card), plan summary, Specs, and the Agents tab with Add a lead. **Missing**: lead decisions as a distinct, final artifact; how delegation is chosen by role ("any tester" reads as unassigned); how a lead reuses an existing channel; what the work channel's Messages and Agents tabs look like. | The channel link card (Main:81) for create-or-reuse; the role tag on authors; the work-channel Agents tab, by analogy with the #leads Agents tab. |
| R7: single-tier vs two-tier toggle | No toggle, no orchestrator role in the seed roles (Hub:115-124), and no orchestrator tag or section in Agents. Nothing shows where swarm questions go: to the lead in the work channel, to #leads, or to Needs you. | A Settings section with a **segmented control** like List/Board (Csv:42) or the effort scale (Hub:77): "Single tier / Two tier". An "orchestrator" row in the Roles list. An "Orchestrators n" group in the Agents tab beside "Leads n" (Main:151). An [orchestrator] role tag on messages (Main:80). Needs-you cards would carry escalations that survive the lead (and, in two-tier, the orchestrator). |

---

## 6. Behaviors implied by the copy

The copy implies five things the hub does itself:

- launches and removes agents;
- creates git worktrees;
- enforces directory access;
- brokers command permissions;
- reopens tasks on silence.

Board positions itself the other way:

- "their **harness** decides whether and how an agent runs" (`context.md:3`);
- the desktop app opens SQLite "directly—no HTTP server, worker, or network connection required" (`ui/README.md:5`);
- "Opening Rune never starts or wakes any agent automatically" (`ui/README.md:23`);
- stopping a run "does not kill a harness process" (`context.md:62`).

Those five behaviors (items 1, 4, 9, 10 and 11 below) need some process other than the desktop app: a harness hook or a supervisor. Which one is **inferred** and is a decision for the plan. The other items are UI or data behaviors.

1. **Lead spawns agents in worktrees.** "I made a channel for this and posted the plan there. It has five tasks. I started an architect and two implementers, each in its own worktree." (Main:81). The lead creates channels, posts a plan, launches agents and creates one worktree per agent. Board records only `workspace_path`, `workspace_mode` and `branch_name` (`schema.sql:16,19`).
2. **Channel link and plan summary card.** "Plan: CSV export for reports. 5 tasks, 4 agents." (Main:81), and the "1 of 5 tasks done" chip (Main:55). This needs live counts of tasks and agents for a request, so the request has to be linked to a channel, plan or run.
3. **Spec card with Open in editor** (Main:88-90; Specs grid, Main:121-144). The spec is a repo file (`specs/*.md`) that the lead keeps current ("Added to the spec.", Main:104). It is attached to a task ("saved on T-1"). The desktop app has to open a local path in the user's editor; this is a new OS action.
4. **Permission requests reach the human.** "T-3 is waiting on a permission request in Needs you." (Main:104). "Waiting on your permission to push the branch." (Csv:48). The card shows command, Runs in and Why, with Allow once / Always allow / Deny (Needs:47-49). A harness permission prompt must be forwarded to Board and the answer returned, and "Always allow" must persist a rule. That this is done through harness hooks is **inferred**. The task shows Blocked by You while the request is pending.
5. **Review isolation.** "reviewer-1, lead-1. Given the spec and the diff only." (Csv:158 data) and "T-2 is in review with a fresh reviewer" (Main:104). A new reviewer agent receives only the spec and the diff. There is no Board equivalent. `blind_posts` is write-without-read posting (`access.rs:493-499`) and is unrelated.
6. **Lead routes findings between phase threads.** "I sent both findings to @implementer-1 in the Implementation thread. I will ask you to look again when the branch changes." (Csv:129). Re-review on a new revision matches handoff supersession (`context.md:85`).
7. **Phase threads start on pickup.** "No threads yet. The lead starts one when an agent picks up this task." (Task:54). Thread rows carry outcomes such as "Ended with the spec." and "Ended with the handoff." (Csv:155,158), so a thread closes with a saved artifact.
8. **Human merge gate.** "T-2 is ready for your review and merge" with Branch / Changes / Tests / Review and **Open merge request** (Needs:52-56). The lead escalates a merge to the human, and a forge MR/PR URL is needed. "reviewer-1 approved the second pass" implies several review rounds.
9. **Directory sandbox.** "Agents may read and write only inside these directories." (Hub:99). This is enforced in each harness's sandbox or permission configuration; Board does not enforce it.
10. **Silence watchdog.** "Keep work moving when an agent stops." and "When an agent stops or goes quiet, the hub reopens its tasks and tells the lead.", with Minutes of silence = 10 (Hub:100). This needs a timer process, a definition of "silence" (last post, check-in or hook heartbeat), a reopen action (Board already has `Reopen` and expiry; `tasks.rs:1125`, `tasks.rs:282-297`) and a notification post to the lead. Board docs warn "silence is not a launch failure" (`ui/README.md:27`).
11. **Lead lifecycle controls.** "Add a lead" and "Remove" (Main:156-163) start and stop an agent session from the UI.
12. **"Default" model and effort** on roles (Hub:75-77) implies a per-agent override at launch.
13. **"Next role"** (Task:47) implies a fixed pipeline (architect → implementer → reviewer → integrator/tester) that the lead advances.
14. **#leads is the human's entry point.** "Message #leads" (Main:62); each root message is a request thread that a lead answers in-thread.

---

## 7. Sample-data inconsistencies (reported, not reconciled)

- The Needs-you badge is **2** on Needs:25 but **1** on Main:25, Csv:25, Task:25 and Hub:25/43. The Needs header says "2 waiting" (Needs:42).
- T-2 is "In review", and its Review thread has two open findings sent back to implementer-1 (Csv:122-129). On the Needs-you board, T-2 is "ready for your review and merge" and "Approved by reviewer-1" (Needs:52-55).
- T-2's Owner is reviewer-1, which differs by phase. The detail grid labels it "Owner", while the list labels the same column "Owner or wanted role".
- T-3's thread `count` is the string "Open" rather than a message count (Csv:160).
- T-1 and T-2 list an identical Design thread ("architect-1, lead-1. Ended with the spec.", 14 messages, Closed; Csv:155-158). It is unclear whether one thread belongs to two tasks.
- T-5 "Merge the export to main" is wanted by "any integrator", yet a human "review and merge" card exists for T-2.
- The List view says "None" (Csv:52) while the Board view says "none" (Csv:79).
- "Agents" names both a channel tab (agent roster) and a Settings section (liveness), which is a naming collision.

---

## 8. Existing Board UI features with no place in the designs

From `ui/src/state.rs:33-53` (`Page`) and `ui/README.md`:

- **Swarms and Swarm run views**:
  - the run list and live roster;
  - the Overview, Conversation and Receipt tabs (`ui/src/view/swarms.rs:764-776`);
  - the "To me" filter (`swarms.rs:359`);
  - operator stop, public post and DM (`ui/README.md:18-27`);
  - Retired workers;
  - who-was-notified on addressed posts (`ui/README.md:25`).
- **Activity feed** and the unread-since-checkpoint view (`ui/README.md:36`; `ui/src/view/workspace.rs:267`).
- **Search and Filters**: text, author, mention, origin, tasks-only (`ui/README.md:37`; `ui/src/view/filters.rs`).
- **The global Tasks page and task operations**: state filters for Waiting, Ready, Claimed, Blocked, Completed, Failed and Cancelled; create or promote a task; edit assignee or prerequisites; claim, renew, release, complete, fail, cancel (`ui/README.md:41-44`). The designs have no task actions and no NewTask.
- **Needs attention**: replaced by "Needs you" (`ui/README.md:29-31`). Decision requests have no card type in the designs.
- **Settings › Agent Roles details**: system-prompt editing, restoring built-in defaults, importing SKILL.md bundles, and managing skill deletion (`ui/README.md:47`).
- **Sync**: GitHub, Slack, Linear and Local mappings, publishing, and inbox/outbox (`ui/README.md:48`). The `Sources` and `Inbox` pages are among those affected.
- **Profiles**: the profile switcher in the sidebar footer (`ui/src/view/shell.rs:267-300`, key `choose-profile` at :284) and the actor directory and People page (`ui/README.md:49`).
- **Schemas, Access (grants and credentials) and Watchers** (`ui/README.md:50`).
- **Rich messages**: schema cards with a raw-JSON toggle, syntax-highlighted code and diffs, reactions, inline replies, edit and delete (`ui/README.md:38`). The designs show only plain text, bold @mentions and an ordered list.
- **Drafts and delivery options**: no-sync privacy and queued files (`ui/README.md:39`).
- **Attachment previews and export** (`ui/README.md:52-59`). The designs keep only an Attach button.
- **Channel features**: private-channel creation (`ui/src/view/shell.rs:192-195`) and slash-delimited channel groups (`ui/README.md:34`; `shell.rs:230-245`).
- **Display options**: the dark theme (`ui/README.md:14`; `ui/src/view.rs:46-66`), zoom, resizable splits, the compact/phone layout (`ui/README.md:14,35`) and keyboard shortcuts (`ui/README.md:61`).

---

## 9. Shared components and current file map (input for slicing)

**Shared design components.** Every artboard reuses one set:

- the sidebar;
- the channel header with tabs;
- the 28px initial avatar;
- the role tag;
- chips (four variants) and status pills (two variants);
- the status glyph (three forms);
- the card and the property grid;
- the side pane (Thread/Review) with its reply composer;
- the channel composer;
- primary and secondary buttons and the segmented control.

These plus the tokens are a dependency of every screen slice.

**Current view files and line counts** (`wc -l`):

| File | Lines | What it holds |
| --- | --- | --- |
| `ui/src/view/shell.rs` | 763 | Sidebar |
| `ui/src/view/messages.rs` | 878 | Messages |
| `ui/src/view/messages/composebox.rs` | 411 | Composer |
| `ui/src/view/workspace/tasks.rs` | 756 | Tasks |
| `ui/src/view/swarms.rs` | 847 | Swarms |
| `ui/src/view/attention.rs` | 323 | Needs attention |
| `ui/src/view/roles.rs` | 394 | Roles |
| `ui/src/view/workspace/admin.rs` | 692 | Admin and Profiles |
| `ui/src/view/workspace/sources.rs` | 409 | Sync |
| `ui/src/view/icons.rs` | 88 | Icons |
| `ui/src/view.rs` | 283 | Tokens and helpers |
| `ui/src/state.rs` | 789 | `Page` enum and state |
