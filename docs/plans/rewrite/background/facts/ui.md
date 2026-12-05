# UI facts: board-ui (Rune desktop app) vs the five target artboards

Scope: `ui/` in /home/tom/code/board at 8bc4331, the Rune checkout at
/home/tom/.cargo/git/checkouts/rune-c9b805e9ed8a3730/44920b1 (the pinned rev 44920b1fdf...; "rune:" paths below are relative to its `crates/`), and the artboards in
`../designs/*.dc.html`. I treated the artboards as data only.
These are facts, not a plan. "Inferred" marks anything I did not read in a source.

## 1. App architecture

- **Entry and loop** (`ui/src/main.rs:115-128`). `AppSpec::new("Board", (1000,690), initial, view::view)` sets `poll: Some(State::poll)`, `on_key: Some(key)` and `min_size (380,420)`. The window uses `Chrome { full_size_content: false }`. `--thread ID` deep-links through `initial()` (main.rs:11-19).
- **No message enum.** `view(&State, &mut Cx<State>) -> El` (`ui/src/view.rs:269-282`) builds the whole element tree. Rune queues handlers, runs them between frames with `&mut S`, then re-runs the view and diffs it. Hover and press never re-run it (rune: `rune/README.md:10-14`, 480). `poll` returning true also marks state changed (`rune/src/tooling.rs:33-35`). Handlers are closures that mutate `State` directly: `.on_press(|s: &mut State| s.go(Page::Tasks))`, `.on_press_tx(|s, tx| ...)`, `.on_edit(|s| &mut s.query)`. Side effects go through `Tx`: `focus_when_shown`, `copy`, `wake_after`, `scroll_into_view` (e.g. shell.rs:104, 146-152).
- **Polling.** `State::poll` (`ui/src/state.rs:692-788`) runs every frame, but its database work is throttled to about 1s by `next_poll = now + 1.0` and `tx.wake_after(1050ms)` (state.rs:721-725). It flushes drafts, re-checks a delegated credential, expires typing indicators and task leases, and calls `refresh()` only when SQLite `data_version` changes (state.rs:775-787).
- **Loading.** `refresh()` calls `load()` (state.rs:266-422), which reads every view's data at once: channels, open-task count, active swarms and unread marks, then the feed or thread window, then `self.desk.load(db, actor, page, ...)` (state.rs:361-362). `Desk::load` (`ui/src/state/workspace.rs:213-405`) runs a `match page` that loads per-page data: Tasks/Task, Watchers, Schemas, Access/Workspace, Sources, Swarms/Swarm, Roles, Inbox and Profiles (workspace.rs ~309-401).
- **Routing.**
  - One `enum Page` (state.rs:32-53) with 19 variants: Feed, Compose, Thread(id), Activity, Attention, Tasks, Task(id), NewTask, Swarms, Swarm(id), Workspace, Roles, Watchers, Schemas, Access, Sources, Inbox, Profiles, People.
  - `State.channel: Option<String>` (state.rs:111) is independent of `Page`.
  - `go()` (state.rs:508-562) pushes history (capped at 64), flushes and restores drafts, and calls `desk.enter_from`. `back()` and `return_to()` are at state.rs:564-578.
  - `Page::` appears 170 times across main.rs, state*, and view*.
- **Shell owns layout, sidebar and navigation** (`ui/src/view/shell.rs`, 763 lines):
  - `sidebar()` 55-313: brand, nav links "needs attention", "activity", "tasks" and "swarms", channel groups, footer with settings and profile.
  - `resize()` 315-368 and `error()` 370-391.
  - `header()` 393-590, which picks the title and toolbar per page.
  - `main_pane()` 592-666. This is the routing switch: `access_blocked`, delivery, people, filters, then feed/thread, Tasks, Swarms, Attention, and finally `workspace::view`.
  - `thread_pane()` 668-710, the right pane for Thread and Task, which also hosts delivery, people, preview and properties.
  - `window()` 712-763: a split at a 900px breakpoint, a sidebar drawer when narrow, and absolutely positioned resize grips.
  - Settings sub-routing lives in `view/workspace.rs:468-491` (`view()`) and `settings_tabs()` 90-119.
- **Persisted layout** (`ui/src/state/layout.rs:8-23`): sidebar 224, thread 440, collapsed, zoom_percent from {85,100,110,125,150}. It is saved to `<db>.ui.json`.
- **Keyboard** (`main.rs:21-87`). `key()` routes Escape through about 12 page- and overlay-specific branches, and Cmd+N/L/F/Shift-F/=/-/0. The branches name `Page::{Feed,Activity,Task,Thread,Tasks,Workspace}` and the focus keys `thread-{id}`, `task-row-{id}`, `work-sections` and `activity-modes`.

## 2. Rune capabilities (pinned checkout 44920b1)

- **Flex layout.** `row()`, `col()`, `el()`, `spacer()` and `rule()` (rune: `rune/src/el.rs:267-301`). Methods include `w/h/w_full/w_frac/grow/shrink/min_w/max_w/gap/gaps/flex_wrap/center/justify_*/items_*/absolute/pin` (`rune/src/el/layout.rs:8-581`).
- **Grid.** CSS-grid-like layout exists only as `equal_columns(n)` and `grid_cell(col)` (layout.rs:547-559), i.e. `repeat(n,1fr)` with no auto-fill and no minmax. `rune/src/el/grid.rs` is a terminal cell grid, not a layout grid. The Specs card grid (`repeat(auto-fill, minmax(260px,1fr))` in Main) therefore needs `n` computed from the width, which `cx.layout_with` already provides (view.rs:280), or `flex_wrap` with fixed-width cards.
- **Tables.** `rune_kit::Table` (rune: `rune-kit/src/containers/table.rs`, builder in `table/view.rs:191-214`) is virtualised, with sortable and resizable columns and selection. Cells can be any element (`Cell::el`, table.rs:~160). Every row has the same height (`TableStyle.row_height`, default 28, table.rs:471/492), and a grep for `group` in table.rs and table/view.rs finds no group-header rows. The CsvExport List needs group headers ("Blocked 3") and two-line cells, so it would need one table per group or hand-rolled rows. The current task list is hand-rolled (`ui/src/view/workspace/tasks.rs:226-318`, 372+).
- **Kanban columns.** The Board view's `grid-template-columns: repeat(3, minmax(0,1fr))` maps directly to `equal_columns(3)` (layout.rs:547-553). Each column is a `col()` of cards. The artboard's only Board handlers are `go_tasks`/`go_board` (the List/Board toggle), with no drag between columns. Rune does have `.on_drag` (used at shell.rs:344) if drag is wanted later.
- **Tabs and segments.**
  - `rune_kit::SegmentedControl::new(&labels, Some(i))` (`rune-kit/src/controls/segmented.rs:20-71`) is already used in `ui/src/view/properties.rs:4`. It fits List/Board and the Default-effort picker.
  - Underline tabs are hand-rolled: `workspace::tab()` (`ui/src/view/workspace.rs:61-75`) and `seg()` (9-59).
  - `rune_kit::shell::tab_strip` is a browser-style strip (reorder and tear-out). It does not match the artboards' header tabs.
- **Side panel beside the main pane.** The app hand-rolls it (shell.rs:712-763 plus the `resize` grips). `rune_kit::shell::SplitView` (`rune-kit/src/shell/split.rs`, ~line 116-150) has sidebar, main and inspector panes with `PaneState`. It draws the main pane as an inset rounded card under a 48pt titlebar band (doc at split.rs ~116-131), which differs from the flush artboards.
- **Inputs, selects and toggles.**
  - Raw `text_input(&TextEdit, style)` is used throughout (view.rs:84-96).
  - Kit `TextInput`/`TextArea`/`Field` live in `rune-kit/src/controls/{text_input,field}.rs`.
  - `Select::new(key, &opts)` (`rune-kit/src/overlays/select.rs:21+`) is already used for the swarm picker (`ui/src/view/swarms.rs:668-690`). It is app-controlled through `.open()`, `.on_toggle()` and `.on_choose()`, and fits "Default model".
  - Also available: `Combobox` (`overlays/combobox.rs`) and `Menu`/`context_menu` (`overlays/menu.rs`).
  - `Switch::new(bool)` (`controls/switch.rs:8-85`) fits an R7 tier toggle. `Checkbox` is already used (shell.rs:191, delivery.rs, sources.rs).
- **Markdown.** `rune_kit::Markdown` and `MarkdownStyle` (feature `markdown`, `ui/Cargo.toml` rune-kit features) are used at `ui/src/view/rich.rs:222-273`. Message content gets no URL opener or image resolver (rich.rs:264).
- **Fonts.**
  - Feature `embedded-fonts` (`ui/Cargo.toml`) bundles Inter Regular, Medium and SemiBold only, with no Bold 700 (rune: `rune-text/src/fonts/default_fonts.rs:5-10`). IBM Plex Mono is bundled only on wasm.
  - `AppSpec.fonts` and `families` default to `&[]` and `("Inter","Inter")` (`rune/src/tooling.rs:26-30,53-54`).
  - A non-empty `fonts` list **replaces** the embedded set (`rune-text/src/lib.rs:374`, `if fonts.is_empty() { DEFAULT_FONTS } else { fonts }`). Adding JetBrains Mono therefore means also shipping Inter's bytes.
  - `Family::Named("JetBrains Mono")` loads an installed font on first use and otherwise falls back to the sans slot (`rune-core/src/tok.rs:26-38`).
  - No JetBrains Mono file is in the Rune checkout (find over *.ttf/otf/woff2). Locally, `fc-list` shows only "JetBrainsMono Nerd Font".
  - The precedent for custom fonts is `themes/opencode/src/lib.rs:27-35` (`FONTS` with `include_bytes!` and `FAMILIES`).
  - Artboard text at weight 700 resolves to an unknown face. Inferred: CSS weight matching picks SemiBold, since Rune's synthetic bold (`rune-text/src/fonts/system_weight.rs:73-84`) covers Windows system faces.
  - **Today every UI string is monospace.** `font()` sets `family: rune::Family::SystemMono` (`ui/src/view.rs:71-76`), and `label`, `mono` and `short_input` all go through it.
  - Licences: embedding a font touches `ui/licenses/*` and `--ui-notices` (`main.rs:90-98`).
- **Icons.** `rune::Icon { name, view, body: SVG string }`. The app defines 17 Lucide icons in `ui/src/view/icons.rs` (PREVIOUS_FRAME ... REPLY) and uses `rune_kit::glyphs` (29 icons: CHECK, CLOSE, SEARCH, ARROW_RIGHT, ...). `PLUS`, `AT_SIGN`, `PAPERCLIP` and `SETTINGS` already exist in icons.rs. The artboards also use Lucide inbox, users, sliders-horizontal and send, which can be pasted from their inline SVGs as new `Icon` statics.
- **Theming APIs.**
  - `rune_kit::Kit` tokens (`rune-kit/src/tokens/kit.rs`): a Palette with page, bg_*, text_*, border_* and state colors, plus Type, Radius and Elevation.
  - Ways to build one: `Kit::neutral(dark)` (tokens/neutral.rs:17), `Kit::from_palette(PaletteSeed{bg,fg,accent})` (tokens/palette.rs:10-14,110), or a full theme as `rune-theme-opencode` does.
  - `cx.system_dark()`, `cx.foreground()`, `cx.caption_color()` and `cx.focus_ring()` are used at view.rs:276-279.
- **OS notifications.** `rune-notify` exists (rune: `rune-notify/src/lib.rs:1-14`). It works on macOS and Windows only; elsewhere `available` is false. board-ui does not depend on it (not in `ui/Cargo.toml`).

## 3. Theming today

- **One token table.**
  - `ui/src/view.rs:25-40` defines 16 `&str` tokens (BG, INK, DIM, MUTED, FAINT, EDGE, TINT, AVATAR, CONTROL, ADD_BG/INK, DEL_BG/INK, ERROR, ACCENT=INK, PANEL=TINT).
  - `c(token)` (view.rs:47-70) maps each light hex to a dark hex when `DARK` is set.
  - `DARK` is a thread_local set each frame from `BOARD_UI_THEME=light|dark` or `cx.system_dark()` (view.rs:43-46, 271-276).
  - All 28 hex literals in ui/src are in view.rs.
- **Usage counts.** About 400 identifier references to those tokens across 18 view files, a lower bound by regex, outside view.rs:25-70. The largest are swarms.rs 51, shell.rs 43, messages.rs 43, admin.rs 36, attention.rs 32 and tasks.rs 31. Colour literals outside the table are `Color::BLACK.alpha(0.22)` (shell.rs:750) and 7× `Color::TRANSPARENT`. The 6× `.alpha(` sites mostly apply to `c(INK)`, so they derive from the table (e.g. view.rs:131-134).
- **A second palette bypasses `c()`.**
  - 6× `Kit::neutral(dark())`: shell.rs:194, swarms.rs ×2, delivery.rs, properties.rs, workspace/sources.rs.
  - `MarkdownStyle::neutral(dark())` (rich.rs:222), partly overridden with `c()` tokens.
- **No typography or spacing tokens.** Font sizes (11-15), weights (400-600), radii (18 `.radius(n)` literals), padding and heights (`HEADER = 46.0`, shell.rs:4; inset 20) are inline literals in every view file.
- **Artboard palette.**
  - Light only; no `prefers-color-scheme` in any artboard.
  - Warm neutrals: page #F6F5F1, sidebar #EEEDE8, selected #E7E5DF, border #E2E0DA, input border #CFCDC6, ink #1F1E1C, muted #64625D, placeholder #8A877F, faint #A9A69F.
  - Fonts: Inter 400/500/600/700 and JetBrains Mono 400/500 (16 uses).
  - Sizes are mostly 13, 11 and 12px. Radii are 6, 7 and 10px.

## 4. Current view modules vs target screens

Basis: function lists of each module and the artboard outlines.

**Artboard structure.**
- All five share a 216px left nav: brand "agent-chat", "Needs you" with a count badge, a "Channels" header with +, channel rows with "#" and unread count pills, and a footer with Roles and Settings.
- Main (#leads) has header tabs **Messages / Specs 6 / Agents 2** and a 380px (min 300) Thread `<aside>`.
- CsvExport (#csv-export) has tabs **Messages / Tasks 5 / Agents 4**, a List/Board toggle, a List table grouped by status (Blocked / In review / Done) with columns ID, Task, Owner or wanted role, Blocked by, Threads, and a Board of three kanban columns.
- **TaskDetail's markup duplicates CsvExport's `is_task` branch**: breadcrumb, Status, Owner, Next role, Blocked by, Blocks, Branch, Threads list, and a Review `<aside>`.
- NeedsYou has permission-request cards (command, "Runs in" cwd, "Why", Allow once / Always allow / Deny) and a review/merge card (Branch, Changes, Tests, Review, "Open merge request").
- Hub has a Roles list (240px) and an editor: Name, Default model `<select>`, Default effort low/medium/high/xhigh/max, Skills as folder paths with add/remove, Delete role. Its Settings has Directories (list, add, remove) and "Minutes of silence before a task is reopened".

| Current module | Lines | Target |
|---|---|---|
| view/shell.rs (sidebar, header, main_pane/thread_pane routing, split) | 763 | All screens: the nav becomes Needs you, Channels, Roles, Settings; the header gains per-channel tabs; the thread pane becomes the Thread/Review aside |
| view/messages.rs (feed, conversation, thread_body, task_details) + messages/composebox.rs | 878 + 411 | Main **Messages** tab and the Thread aside; TaskDetail **Review** aside. The artboard composer has a Bold/Italic/Strike/Link/List/Code toolbar; today only Cmd+B/I/E exist (`state/compose_keys.rs:10`) |
| view/rich.rs + rich/evidence.rs (markdown, schema/evidence cards) | 307 + 140 | Message bodies in Messages and the asides. The Main "spec" card (Spec, path, Open in editor) and the "# csv-export" channel-link card have no renderer today |
| view/attention.rs (`view` = "Your actions", `banner`, `receipt`) | 323 | **NeedsYou**: `view` maps to it. The banner has no target (the nav badge replaces it). The receipt (exact revisions, checks, superseded handoffs, per `ui/README.md` "Swarms"; I did not read `attention::receipt` itself) may partly map to the review/merge card |
| view/swarms.rs (run list, roster, overview, feed, composer, receipt) | 847 | Roster maps to the **Agents** tab (name, role, model, status, "Running #x: n tasks, m agents"). Run list, feed, composer and stop have no target |
| view/workspace/tasks.rs (list, task_row, composer, new_task, banner, detail) | 756 | CsvExport **Tasks** List/Board and **TaskDetail**. The quick-task composer, new_task and the filter form have no target |
| view/workspace.rs (activity history, settings_tabs, seg/tab, pager) | 491 | Settings tabs map to Hub **Settings**. Activity history has no target |
| view/roles.rs + state/roles.rs | 394 + 281 | Hub **Roles**. Fields differ: today name, slug, description, system prompt and imported skill bundles (`crates/board-core/src/roles.rs:71-80`, `Role` has no model or effort) |
| view/workspace/admin.rs (access, grants, credentials, schemas, watchers, profiles) | 692 | No target: fold into Settings or drop |
| view/workspace/sources.rs (GitHub/Slack/Linear/Local sync) | 409 | No target: fold into Settings or drop |
| view/people.rs (actor directory and mention picker) | 175 | "People" section of the Agents tab. The mention picker stays behind the composer's "@" |
| view/properties.rs (message reactions, edit, delete) | 302 | No target (thread-pane mode) |
| view/preview.rs (attachment preview) | 88 | No target (thread-pane mode) |
| view/delivery.rs (draft privacy and guard options) | 97 | No target |
| view/filters.rs (message filters) | 129 | No target (no search or filter in the artboards) |
| view/icons.rs | 88 | Shared; add the artboard icons |
| (none) | – | Main **Specs** tab is new; no spec concept in the UI |

**Data gaps behind the artboards.** One labelled grep per term over `crates/board-core/src`:
- `allowed_dir|allowed dir|allowed_directories`: 0 hits.
- `silence`: 0.
- `permission_request|PermissionRequest|permission request`: 0.
- `\beffort\b`: 0.
- `\blead\b|\bleads\b`: 0.
- `\btier\b`: 0.
- `\bspecs?\b`: 3 hits, all `WatchSpec` in automation/watchers.rs.
- `\bbranch\b`: 1 hit in crates/board-core/src/swarm.rs. `SwarmWorker.branch_name` exists (crates/board-core/src/swarm.rs:131).
- `model`: `SwarmWorker.model` exists (crates/board-core/src/swarm.rs:141, "Self-reported").

**Task model vs the artboards.** `Task` (`crates/board-core/src/automation/tasks.rs:17-50`) has:
- `id, channel, text, owner, assignee, state ∈ {waiting, ready, claimed, blocked, completed, failed, canceled}`, `holder, needs: Vec<i64>, hold_kind`.

It has no title/description split, no "In review" state, no next role, no branch, and no multiple named threads per task. Today a task *is* one thread: `Page::Task(id)` uses the root message id, state.rs:63-68. "Blocks" would have to be derived from other tasks' `needs`.

**Scoping per channel is possible from the data.** `Task.channel`, `SwarmRun.channel` (crates/board-core/src/swarm.rs:65) and its `workers` (crates/board-core/src/swarm.rs:75, 120-141: role_slug, model, branch_name, status) can scope tasks and agents to a channel. `Channel` (`crates/board-core/src/read.rs:58-63`) has only name, threads, messages and last; unread is a per-actor read mark (state.rs:299-317), so channel unread is boolean today, not a count.

## 5. Tests

- **Inspector suite.** `ui/tests/inspector.rs` (2483 lines, 32 tests) plus 11 modules in `ui/tests/inspector/*.rs`, with 47 more tests (`sidebar.rs` is included at inspector.rs:2482-2483).
  - Each test spawns the **shipped binary** `CARGO_BIN_EXE_board-ui` with `--script steps.json --tree tree.json --fps 12 --size WxH --at T --scale 1`, optionally `--snap x.png` (inspector.rs:80-156).
  - The environment sets `BOARD_DB` (temp), `BOARD_USER=reader`, `BOARD_UI_THEME` and `RUNE_DIRS_ROOT`, and uses SwiftShader when there is no /dev/dri.
  - Script step types used: tap (317), key (74), mark (22), ime, wheel and drag. They come from rune: `rune/src/tooling/script.rs:122-283`.
  - Tests find elements by **element `.key()`**: `Tree::has_key/bounds/expect_key`, plus `expect_text` over the tree's `text` (inspector.rs:209-240). At least 178 distinct literal keys are referenced; keys built with `format!` (e.g. `thread-{id}`, `task-row-{id}`) are not counted.
  - Every tree must have empty `warnings` (inspector.rs:183-189). `--tree` enables key warnings (rune: `rune/src/tooling/headless.rs:188`). They are filled from sibling-key diagnostics (`rune/src/runtime/commit/measure.rs:156-159`, `rune/src/input/key_diagnostics.rs:1-9`: "A sibling key used twice under one parent") and from duplicate matched ids (`runtime/motion/flights.rs:497-499`). So keys must stay unique among siblings.
  - Nextest caps the desktop-renderer group at 2 threads (`.config/nextest.toml`). CI runs `cargo nextest run --locked --workspace` (`.github/workflows/ci.yml:49`).
- **In-process view tests.** `ui/src/state/workspace/tests.rs` (6 tests) drives `crate::view::view` through `rune::Runtime::new(...)` and taps keys such as `workspace, tasks, task-criteria, criteria-*, add-resource, work-sources, work-schemas, work-watchers, source-*, empty-new-task, message-body, send`. These also break if keys or routes change. Other `#[cfg(test)]` modules in browse.rs, sources.rs, files.rs and templates.rs are state-only.
- **Hard-coded geometry and pixels a restyle would hit.**
  - `desktop_shell_...` asserts sidebar 224±2 and thread 440±2, panes flush at y=0 to 800, header bars aligned (`panel_header`), and `check_surface` light and dark (inspector.rs:334-440).
  - `check_surface` (inspector.rs:255-276) wants more than 98% neutral pixels (channel spread ≤16), at least half "paper" (light: min channel ≥225; dark: max ≤55) and ink pixels (light max ≤110; dark min ≥175). **Computed against these thresholds, not run, the artboard palette passes for light**: #F6F5F1 and #EEEDE8 are paper, #1F1E1C and #64625D are ink, and every spread is ≤11. **It defines no dark palette**, yet tests render `"dark"` in inspector.rs (384+), presentation.rs, attention.rs and swarms_and_roles.rs.
  - `presentation.rs:37-85` requires a ≥4.5:1 contrast prompt and placeholder ink, plus a dashed `task-composer` border (contrast ≥3). By WCAG luminance, computed and not run, the artboard placeholder **#8A877F is 3.29:1** on #F6F5F1, below this 4.5 bar; #64625D is 5.58:1.
  - Phone sizes (390x844, 390x760, other 3xx widths) are tested in inspector.rs (compact shell), attention.rs, presentation.rs, source_settings.rs, swarms_and_roles.rs (109-111, 584-587) and work_views.rs. The artboards define no compact layout; all are 1280 wide.
  - Exact UI strings asserted include "Your actions · 1", "No tasks yet", "Local only", "Page 1", "Checks passed" and "Publishing off".
- **What a full layout rewrite breaks.** Essentially all of them, by key:
  - Shell and geometry: inspector.rs (desktop and compact shell, zoom), sidebar.rs, zoom.rs, reading.rs.
  - Navigation keys `needs-attention`, `tasks`, `swarms`, `workspace`, `open-nav` and `all-threads`: attention.rs, work_views.rs, presentation.rs, source_settings.rs.
  - Tasks: composing.rs, task_conversation.rs, work_views.rs.
  - Roles and swarms: swarms_and_roles.rs (11 tests).
  - Settings: source_settings.rs and `state/workspace/tests.rs`.
- **Precedent for keeping tests green.** `view/workspace.rs:18-25` keeps old keys `segment1/2/3` when labels change ("Preserve established selectors").
- **`ui/inspect-readability.mjs`** is a manual Node script, not in CI. It snapshots the views `activity`, `tasks` (tap `tasks`) and `access` (tap `workspace`) in dark and light at 1100x680 into a new directory, for before/after comparison, and fails on tree warnings.
- **`scripts/inspect-visuals.py`** is manual. It seeds a board through the `board` CLI, then renders activity and thread at light/dark 1200x800 and light 390x844. It asserts geometry "observed in the reference browser": channels (0,0,224,h), sidebar-header 224x46, feed-header height 46, main composer box height 136/137, thread-header at width-440, reply-composer height 100 (inspect-visuals.py:12-32, 79-100).

## 6. Hotspots and seams

- **Contention files.**
  - `ui/src/view.rs` (283): tokens, `font`, `label`, `click`, `tool`, `action` and `avatar`. Every view module starts with `use super::*`, so a change to tokens or primitives reaches all of them.
  - `ui/src/view/shell.rs` (763): all routing and every header.
  - `ui/src/state.rs` (789): the `Page` enum, the `State` struct, `load`, `go` and `poll`.
  - `ui/src/state/workspace.rs` (827): the `Desk` struct holds tasks, attention, swarm, roles, source, access and schemas; it has the per-page `match` in `Desk::load` and `enter()` resets.
  - `ui/src/main.rs` `key()`: Escape routing by Page.
  - `ui/tests/inspector.rs`: the shared harness plus 32 tests.
  - Largest leaf files: messages.rs 878, swarms.rs 847, tasks.rs 756, admin.rs 692.
- **Natural seams** (files a screen owns almost alone):
  - Messages: messages.rs, composebox.rs, rich*, properties.rs, preview.rs, delivery.rs, people.rs, filters.rs; state/browse.rs, drafts.rs, files.rs, compose_keys.rs, people.rs. Tests: composing.rs, reading.rs, picker.rs.
  - Tasks and TaskDetail: workspace/tasks.rs, state/task_drafts.rs, and the Tasks arms of `Desk`. Tests: task_conversation.rs, work_views.rs.
  - NeedsYou: attention.rs and the decision fields of `Desk` and `state/swarms.rs`. Tests: attention.rs.
  - Agents tab: swarms.rs and state/swarms.rs. Tests: swarms_and_roles.rs (swarm half).
  - Hub Roles: roles.rs and state/roles.rs. Tests: swarms_and_roles.rs (role half).
  - Hub Settings: workspace.rs settings, admin.rs, sources.rs, state/sources.rs, templates.rs. Tests: source_settings.rs and `state/workspace/tests.rs`.
- **Shared contention between screens.**
  - Adding a screen needs edits to the `Page` enum (state.rs), the routing branches (shell.rs `main_pane`/`thread_pane`/`header`), `Desk::load` arms and `main.rs` Escape.
  - Every screen inherits the token and font change in view.rs.
  - Rendering tasks or agents inside a channel's tabs needs a new state, such as a per-channel tab, because `State.channel` and `Page` are independent today.

## 7. Implications (which files each requirement touches)

- **R1 tokens and fonts.** Hex values and font family live in `ui/src/view.rs:25-76`, plus `Kit::neutral` at 6 sites and `MarkdownStyle` at rich.rs:222. Changing the token values restyles all 18 view files without editing them. Moving `font()` from `SystemMono` to Sans/Inter changes every text width, which the geometry tests and `scripts/inspect-visuals.py` measure. JetBrains Mono needs font bytes in `ui/` (with Inter's bytes too, because a non-empty `AppSpec.fonts` replaces the embedded set), `AppSpec.fonts/families` in `ui/src/main.rs`, and `ui/licenses` plus `--ui-notices`.
- **R1 nav and shell.** The 216px nav (Needs you, Channels with count pills, Roles, Settings), per-channel header tabs and the 380px aside belong to `ui/src/view/shell.rs`. Defaults 224/440 in `ui/src/state/layout.rs:20-21` are asserted at `ui/tests/inspector.rs:356-357` and in `scripts/inspect-visuals.py:16-31`.
- **R1 per-channel tabs** (Messages/Specs/Agents, Messages/Tasks/Agents) need state that ties a tab to `State.channel`. Today `Page::Tasks` and `Page::Swarms` are global pages (`ui/src/state.rs:32-53`) loaded in `Desk::load` (`ui/src/state/workspace.rs:213-405`).
- **R1 Tasks List/Board/Detail** touch `ui/src/view/workspace/tasks.rs` and the Tasks arms of `ui/src/state/workspace.rs`. Status groups "In review", Next role, Branch and per-task named threads have no fields in `crates/board-core/src/automation/tasks.rs:17-50`.
- **R1 NeedsYou** touches `ui/src/view/attention.rs`. Permission-request cards need a data source; pattern `permission_request|PermissionRequest|permission request` finds 0 hits in board-core, so this ties R1 to the R5 hooks work.
- **R1 Hub Roles** touches `ui/src/view/roles.rs` and `ui/src/state/roles.rs`. Default model and effort have no `Role` fields (`crates/board-core/src/roles.rs:71-80`). Skills are imported bundle slugs, not folder paths.
- **R1 Hub Settings and R7.** Directories and silence minutes have no board-core storage (0 hits). The tier toggle has no artboard control, though Rune has `Switch` and `SegmentedControl`. The only persisted UI setting today is `<db>.ui.json` (`ui/src/state/layout.rs`).
- **R8 tests.** Every inspector test and `ui/src/state/workspace/tests.rs` finds controls by `.key()`. Keeping keys, as in the precedent at `ui/src/view/workspace.rs:18-25`, keeps tests green across slices; renaming them puts edits into the shared `ui/tests/inspector.rs`.

## 8. Open questions

- The tier toggle (R7) has no control in Hub's Settings artboard. Where does it go, and where is it persisted (board database or `<db>.ui.json`)?
- The artboards define no dark palette and no compact or phone layout, but tests snapshot dark and 390px widths. Keep and extend those, or drop them?
- Which face does Inter weight 700 resolve to with only Regular/Medium/SemiBold embedded? Not verified; inferred SemiBold.
- Should the rewrite keep existing element keys so the tests stay green, or rewrite the tests with each screen?
- What data backs the Specs tab (title, summary, `specs/*.md` path, author, "Open in editor")? Nothing in board-core or the UI matches.
- What happens to views with no target: activity history, access/grants/credentials, schemas, watchers, sync sources, message properties, attachment preview, delivery options, filters and search, and the swarm run list/feed/receipt? Fold into Settings, or drop?
- Channel unread is boolean today (read marks); the artboards show per-channel counts. Is a count query needed?
- Do multiple named threads per task (Design/Implementation/Review) become a domain concept? Today a task is one thread.
