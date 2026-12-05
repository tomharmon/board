# Board rewrite plan

Start here. This plan turns Board into one swarm that runs across Claude Code, Codex, OpenCode and Antigravity. A per-user Board server holds every board and runs the hub that launches and wakes agents, and the desktop app matches the five design artboards. The plan is written for build agents: one agent per slice, each in its own git worktree, merged wave by wave.

- `contracts.md` is the shared contract: schema, APIs, routing, adapter rules, UI seams, keys, the client-server design (section 15) and the authoritative ownership list (section 11).
- `slices/<id>.md` is one file per slice: goal, owned paths, steps, tests, acceptance commands and risks.
- `background/` holds what the plan rests on: `DECISIONS.md` (requirements R1 to R8, the 15 settled decisions and your answers), `facts/` (code and harness research) and `designs/` (the five artboard sources).
- `tools/` holds the scripts that regenerate contract section 11 and the README tables from `skeleton.json` and check the plan's ownership and wave rules (`tools/README.md`).
- Everything here is a plan. Apart from adding this directory (untracked), nothing in the repository was edited. Paths are repo-relative; a path ending in `/` means the whole directory.
- This directory is untracked, so a slice worktree will not contain it. Commit it to the integration branch first, or point build agents at this checkout's copy.

## What the plan delivers

**K. One Board server per person (your client-server decision).** One Board server runs per OS user. It is the only process that opens board files, and it hosts the hub, so agents keep running after the app quits. Every client goes through it: the desktop app, the `board` CLI, `board mcp`, `board hook`, the task and watcher runners, the sync connectors and REST (`board serve`). Nobody starts it by hand. Clients start it on demand, it exits after 10 idle minutes, and the person stops agents or the server from Settings › General › Server. It is local for now (a per-user socket, or a named pipe on Windows); remote use is designed for but not built (contract 15.14). The server phase builds it before anything else and changes nothing visible: P0 adds the server, then P1 (CLI, MCP, runners and connectors), P2 (desktop app) and P3 (REST) switch to it, with today's test suite as the oracle.

**R1. The desktop app looks like the five artboards.** board-ui gets the warm-gray light and dark look, a sidebar with Needs you, channels with unread badges, Roles and Settings, and per-channel tabs (Messages, Specs, Agents, Tasks). Messages open in a Thread pane, tasks have a List, a Board and a detail page with a Review pane, and Needs you shows decision, permission, merge and launch-failed cards. Settings holds General › Server, Directories, Agents, Accounts, Orchestration and an Advanced area for the old admin pages. F2 builds the frame; S08 to S17 fill the screens.

**R2. One swarm across four harnesses and several subscriptions.** The hub inside the Board server launches and wakes agents through one adapter trait with a module per harness (Claude Code, Codex, OpenCode, Antigravity). Roles carry a default harness, account, model and effort, and accounts give each subscription its own config home or API-key variable. Mixed teams (for example Claude implementers, a Codex reviewer, an OpenCode tester and an Antigravity docs agent) work in one run.

**R3. Agents post and read over MCP.** `board_post` and `board_read` work on a channel or a thread. New tools (`agent_launch`, `agent_stop`, `work_open`, `board_escalate`, `spec_save`, `task_update`, `task_thread`, `board_inbox`) are offered per connection role, so a worker never sees lead-only tools.

**R4. Read returns only what you have not read.** `board_read {target}` returns only unread replies and advances that agent's own read mark, so a second call returns nothing new. `full:true` returns the thread whether read or not: the root plus the newest `limit` replies (default 50), and it still advances the mark. Edits never resurface a message, and a message a hook delivered in full counts as read.

**R5. Messages reach agents, even after their turn ended.** Every message addressed to an agent (mention, reply, escalation, task assignment, #leads) becomes a pending notification with one cursor per agent. Hooks inject a framed digest mid-turn; when the agent is idle or its turn ended, the hub wakes it (stdin, resume, synthetic message or ACP prompt) with the same digest. Board text is always framed as untrusted data.

**R6. #leads, leads and work channels.** The human posts requests in #leads. Leads claim them in-thread, write specs, open or reuse a work channel with `work_open`, plan tasks, launch agents and decide design questions. Only what a lead cannot decide reaches the human, as a Needs you decision card. Agents never answer permission prompts; only the human does.

**R7. Single or two-tier orchestration.** Settings › Orchestration picks single tier (the lead runs the channel) or two tier (the lead launches an orchestrator that runs it and escalates upward). The tier is snapshotted per run, and legacy runs behave exactly as before.

**R8. Vertical slices with minimal overlap.** Seven foundation slices come first: the server phase (P0, then P1, P2 and P3) moves every client onto the Board server, and F0, F1 and F2 pre-register every schema change, seam and stub. Then 17 vertical slices own disjoint paths and run in parallel in two waves. Each slice lands green on fmt, clippy, nextest and doc tests.

## Assumptions and decisions you can overturn

Each line is a choice the plan makes, in plain words; the full text is in `contracts.md` section 14.1. Ask for any of them to change before P0 starts: P0 freezes the server's shape, and schema choices cannot change after F0.

### Most likely to change (client-server)

- **K6. Quitting the app leaves the server and agents running.** Closing the window quits the app. The server and its agents keep running, and the app reconnects when you reopen it. There is no tray, no keep-running window and no pause on quit. Settings › General › Server offers Stop agents (every agent on this board, for good), Stop server and Restart server.
- **K6. Stop server stays stopped.** After Stop server (or `board server stop`), a marker file keeps every client from starting the server again, a freshly typed `board` command included; that command fails and says how to start it. Only Start server in the app or `board server restart` clears the marker. Overturn this if a typed command should start the server anyway.
- **K9. Idle exit after 10 minutes.** The server exits after 10 minutes with no connections, no REST listener and no hub work. Hub work means a live or idle-but-resumable agent the hub launched, a pending hub request or a held digest. `BOARD_SERVER_IDLE_SECS` changes the delay, and 0 means never.
- **K17. The app needs the `board` program beside it.** Board is a desktop app; nobody runs a command to start it. The app starts its server by running the `board` program that ships next to it in the same install (inside `Board.app` on macOS). `BOARD_BIN` and then `PATH` are fallbacks for development builds only. If `board` is missing, the app launches nothing and shows "Board's server could not be started because the `board` program is missing. Reinstall Board."
- **K7. Stop server pauses agents; the next start resumes them.** Agents that were starting or busy resume with a short Board note, whichever client starts the server next. Idle ones stay idle and wake on their next message. A paused agent's task lease can expire meanwhile, and it then gets `claim_lost`, as after a crash. To keep agents stopped, press Stop agents first.
- **K5. Autostart rules.** You never start the server. The desktop app, every `board` command except `board server status` and `board server stop`, and `board mcp` start it when it is down. `board hook` starts it only when its environment names a Board identity, so an unrelated harness session costs one failed connect, not a server. An explicit `BOARD_SERVER` turns autostart off unless `BOARD_SERVER_AUTOSTART=1`.
- **K10. `board serve` attaches REST inside the server.** `board serve` attaches a loopback REST listener inside the server for as long as the command runs. Routes, headers and responses are unchanged. A persistent REST setting is a follow-up.

- **Harness overrides fall back to that harness's defaults.** When you launch a role on a different harness and the role's model or effort doesn't exist there, the hub quietly uses that harness's default model and drops the effort. It records a note on the launch. Only a model or effort you name in the request itself is rejected when invalid. (contract 15.16 item 36)
- **Hooks forward harness variables to the server.** `board hook` sends the server the hook's `CLAUDE_*`, `CODEX_*`, `OPENCODE_*`, `ANTIGRAVITY_*`, `AGY_*` and `GEMINI_*` variables plus `HOME`, `XDG_CONFIG_HOME` and `PWD`, because the adapters now run inside the server. Names containing KEY, TOKEN, SECRET or PASSWORD are never sent. (item 30)
- **A flag you type beats an environment variable.** `--board`, `--db`, `--name` and `--server` always win over `BOARD_ID`, `BOARD_DB`, `BOARD_NAME` and `BOARD_SERVER`, so an inherited `BOARD_ID` can't redirect a command you typed. (item 29)
- **`board server stop` with nothing running still leaves the stop marker,** so "stay stopped" holds either way. Only Start server in the app or `board server restart` clears it. (item 3)
- **Stop agents answers at once.** It queues a stop for every agent the hub launched on this board and returns the count. The agents finish stopping within about 10 seconds. Stop server pauses them first, so it can take up to about 15 seconds. (item 4)

### The rest of the client-server design

- K1. One Board server per OS user is the only process that opens board files. The desktop app, the CLI, `board mcp`, `board hook`, the task and watcher runners and the sync connectors are its clients. Engine tests, `board conformance` and the embedded example are the only exceptions.
- K2. The split lands first, as a behaviour-preserving server phase (P0 alone, then P1, P2 and P3 in parallel) before F0, with today's test suite as its oracle.
- K3. Local transport only for now: a per-user Unix socket, or a named pipe on Windows, carrying length-prefixed JSON frames. Remote use (TLS, sign-in, a shared team server) is designed for but not built.
- K4. A connection from the same OS user is a local owner with today's trust. Per-call actors work as today for owners, are checked for credentials, and must match the bound actor on a worker's connection.
- K8. `board server status`, `board server stop` and `board server restart` exist for scripts and support, and `board server run` is hidden. Normal use needs none of them. There is no `board hub` command.
- K11. Sync connectors and the task and watcher runners stay in the CLI process as clients, so provider tokens never enter the server. The claim-proof cache and the app's layout file move to the client's data and config directories, keyed by board id.
- K12. The desktop app calls the server synchronously on its UI thread with a 5 s timeout, so a hung server can freeze the window for up to 5 s before the app shows it as down. Remote use will move these calls off the UI thread.
- K13. Every write through the server moves the board's version. The app checks that version on its own 1 s poll, ignores its own writes, and treats server pushes only as a reason to check sooner, so it refreshes exactly when it does today. A 1 s monitor catches writers that open the file directly.
- K14. Upgrades: the server is stale when its executable changed on disk or a client's `board` is a newer version; equal versions from two installs never count. A client restarts a stale server only when no agent is busy. Otherwise the app asks before Restart server, and the CLI prints a one-line note.
- K15. With no allowed directories the hub launches nothing until you add one in Settings › Directories. `board init` never adds one.
- K16. A board's id is its existing random `claim_namespace` value, so no schema change is needed. Children and agents get `BOARD_ID` (plus `BOARD_SERVER` when not the default) and never `BOARD_DB`; `--db` and `BOARD_DB` stay valid for people and scripts.

### Earlier assumptions

- R1 deviation: built-in roles have no Delete (the artboard deletes any role); Restore default covers starting over.
- R5 user-owned limits: a user-owned Codex session is woken only when `codex queue` exists, and a user-owned Antigravity session only when the agent armed `board hook text wait`; hub-owned agents of all four harnesses are always wakeable.
- R8 split: S03 (the hub runtime in the server) and S17 (the server in the desktop app) are separate slices, making 17 post-foundation slices; the server phase adds four foundation slices (P0 to P3).
- `board init` picker: on a terminal, `board init` shows all four harnesses with their status, with the found and already-set-up ones checked; unchecked ones are left untouched, and `--yes`, `--only`, `--dry-run`, `--json` or no terminal keep today's behaviour.
- Accepted limits: hub liveness is now the server itself; hub-launched Codex has no Needs you permission prompts and Antigravity 1.5.12 to 1.5.15 has no permission bridge; a Codex app-server driver is not planned.
- D1 hub: the hub is code from the new crate crates/board-hub/ that the Board server runs for each open board; there is no `board hub` process, lock file or autostart variable. Callers ask it to act through the hub_requests table, which the change bus wakes.
- D1 liveness: the hub runs exactly while the server hosts the board, and `board server status` reports it. The lock file and heartbeat of the earlier plan are gone.
- D1 check-in watchdog: a hub-launched agent that has neither checked in (swarm_check_in or swarm_wait) nor shown any hook or tool activity 5 minutes after launch is stopped (15.16 item 34) and reported as a launch failure in Needs you, with a hint to check the harness's MCP config and workspace trust. Time the server was down never counts.
- D2 adapters: the crate is named board-hub, and each harness lives in crates/board-hub/src/adapters/<harness>/.
- D2 harness facts: S04 to S07 may append models and efforts to their INFO but never remove or rename seeded ids, change default_model or default_effort, or reorder efforts, so saved roles and presets keep working.
- D3 accounts: an account stores a home path and an env-var name, never credentials.
- D4 read watermark: read_marks (reader, channel, root 0 or thread id) plus read_receipts for messages a hook delivered in full.
- D5 delivery: swarm_notifications is extended (new actor column, nullable run_id and target_worker, new source kinds) rather than replaced, per Decision 6's 'extend'. delivery_cursors hold a cursor per actor.
- D5 limits: a session gets at most 5 Stop-hook continuations per 60 minutes.
- D5 at-most-once: a claimed digest is never re-delivered. If the hook gives up at its deadline, or a process dies between claiming and confirming, that notification is lost, but its messages stay unread, so `board_read` still returns them (contract 3.4).
- D5 duplicates: a worker that both receives hook deliveries and calls swarm_wait can see a run notification twice; DELIVERY.md and the worker protocol say swarm_wait is only a fallback.
- D5 read exclusion: actors who cannot read a channel are dropped when they claim (claim_deliveries consumes the row), not when Board routes, so pending_count may briefly overcount; no access.rs change.
- D6 hierarchy: there is one kind='leads' run on #leads, coordinated by the person, and leads are its workers with role lead.
- D6 routing: only the human (the trusted person) answers permission requests; supervisors get an FYI mention.
- D6 tier: the board-wide setting orchestration.tier can be changed only by the owner and defaults to single. work_open copies it into swarm_runs.tier, so toggling it affects new work only.
- D7 schema: DB_VERSION goes from 25 to 26 once, in F0. Existing boards refuse to open and there is no migration.
- D8 foundation: the server phase P0 (alone), then P1, P2 and P3 (in parallel), then F0 (core), then F1 (integration: board-hub, MCP, CLI, docs) and F2 (UI).
- D8 deleted tests: F2 deletes 29 UI tests of removed features (Activity, Attention, Swarms, legacy Roles, legacy Tasks and task drafts), listed by name in contracts section 12.
- D9 UI: the light palette is ported exactly and a dark one derived. The placeholder colour #6B6862 (5.09:1 on the page colour) replaces #8A877F (3.29:1).
- D9 additions: the Harness and Account selects go in the Roles editor, Accounts and Orchestration in Settings, the orchestrator role in the presets and the Agents tab, and a decision card in Needs you.
- D10 tasks: T-numbers are per channel. wanted_role is a hint and never a claim queue; S13 adds a note to ADR 0001.
- D10 branches: workers get task_update, limited to the branch and next role of a task they hold or are assigned; core enforces this, so `board --worker NAME tasks update` gives the same answers.
- D11 entities: the review and merge card is built from a merge-request@1 record that the lead posts, plus the existing handoff and verification evidence; Board does not run git for the diffstat. spec@1 and channel-link@1 are render-only built-in schemas.
- D11 permissions: identical pending hook asks from one session are coalesced into one request, so doubled harness hooks cannot create two Needs you cards.
- D11 merge requests: a merge request closes when its task completes, a newer one supersedes it, or the lead withdraws it with a `merge-withdrawal@1` record {task, reason}.
- D12 allowed directories: an empty list makes the hub refuse every launch, Settings › Directories explains this, and `board init` never adds a directory (K15).
- D12 first lead: with an empty allowed-directory list the hub refuses every launch, so Add a lead explains this inline and links to Settings › Directories; OpenCode is not offered for leads, because OpenCode agents need their own worktree.
- D13 version gates: Claude Code needs at least 2.1.224, with the permission bridge from 2.1.302.
- D14: the product stays Board; the design's 'agent-chat' text is never shipped.
- D15: planning edited nothing in the repo or the user's config; the plan itself was then copied, untracked, to docs/plans/rewrite/.
- Codex: hub-owned `codex exec` sessions have no permission bridge because exec rejects approvals.
- OpenCode: MCP identity comes from a per-worktree .opencode/opencode.jsonc, so every OpenCode agent gets its own worktree and shared-workspace launches are refused.
- Antigravity on the installed 1.5.12 has no permission bridge; `board init`, the launch record and docs/harnesses/antigravity.md say that ACP permission bridging needs 1.5.16.
- No REST endpoints change. REST now runs inside the server (K10); responses gain fields only where they share core structs (for example Task), and those additions are additive.
- Every existing role preset and prompt is kept. F0 adds five presets (lead, orchestrator, integrator, tester, security) plus the shared worker-protocol.md.
- No slice after foundation edits a Cargo manifest or Cargo.lock. P0 pre-adds the server phase's dependencies (the board-rpc and board-server crates, `tokio` and `base64` 0.22), all already in Cargo.lock. F1 pre-adds the rest: `dialoguer` 0.11 (for the `board init` picker) and `toml_writer` (pulled in by `toml_edit`), all in the offline registry cache.
- Tests never start a real harness or model session, and never touch the person's Board server: every test that spawns `board` or `board-ui` uses a TestServer. Adapter, hub and hook tests use fake executables and test-local adapters through the public HarnessAdapter trait.

## Architecture at a glance

```text
 desktop app (board-ui) ──┐                          ┌─ board host: one board file (schema v26)
 board CLI ───────────────┤                          │    Store: pooled connections, change bus, server-side waits
 board mcp (per agent) ───┼─► Board server ──────────┤    hub: adapters, wake pass, permission pass, sweeper, watchdog
 board hook (per event) ──┤   one per OS user,       │    REST listener while `board serve` runs
 sync, runners, serve ────┘   started on demand      └─ board host: another board file …
          framed JSON over a per-user socket (a named pipe on Windows)

 human ── desktop app ── Needs you · channels (Messages | Specs | Agents | Tasks) · Roles · Settings
   │
   ▼
 #leads ◄── leads ──► work channels ◄── orchestrator (two tier) ◄── workers
   ▲          │ MCP: board_read, board_post, work_open, agent_launch, board_escalate, spec_save …
   │          │ hooks: board hook <harness> <event> → server → framed <board-message> digest into context
   │          ▼
   │   hub_requests (launch | stop | wake), agent_sessions, swarm_notifications + delivery_cursors
   │          ▲ woken by the change bus
   └── hub inside the server (one per open board)
         ├─ HarnessAdapter: claude │ codex │ opencode │ antigravity → agent in <repo>/.worktrees/<name>
         ├─ wake pass: pending_count(actor) > 0 → claim_deliveries → digest → wake / resume
         ├─ permission pass: harness ask → permission_requests → Needs you → answer
         └─ silence sweeper and check-in watchdog; Stop server pauses agents, the next start resumes them
```

- **Board server (P0 to P3; desktop parts S17).** One per OS user, hosting any number of boards. Each open board is a board host with one `Store` (pooled connections), one change bus and one hub. It is the only process that opens board files (rule 0.11). P0 builds it without switching any client: the `Store`, the framed protocol, the call registry, `board_rpc::Client`, autostart, the lifecycle and `TestServer`. P1, P2 and P3 then switch the CLI and MCP, the desktop app and REST. Clients start it on demand, it exits after 10 idle minutes, and Settings › General › Server stops agents or the server (contract 15).
- **Clients (P1, P2, P3).** The desktop app, the `board` CLI, `board mcp`, `board hook`, the runners, the sync connectors and `board serve` each hold a `board_rpc::Client`. The registry generates a client method for each client-facing core method, so client code keeps calling the same names. Waits (`board wait`, `board tail`, `swarm_wait`, `board hook text wait`) block inside the server instead of polling the file.
- **Hub (S03, desktop parts S17).** The hub runs inside the server, one per open board; there is no `board hub` process. It is the only thing that starts agents. Callers write `hub_requests` through core APIs, and the change bus wakes the hub. Launches are refused outside Settings › Directories (a launch policy, not an OS sandbox). Stop server pauses working agents, and the next start resumes them.
- **Adapters (F1 trait; S04 to S07).** One frozen `HarnessAdapter`/`Session` trait in `crates/board-hub`, which runs inside the server. Each adapter owns its probe and version gates, launch, wake, resume, hook payload parsing and rendering, permission bridging and `board init` registration. User-owned sessions join with `board agents add` and `BOARD_WORKER=<run>/<name>`.
- **Delivery and watermark (F0, S01, S02).** One notification table and one cursor per actor. Run routing plus board-wide routing (mention, escalation, task, reply, leads) write rows; `claim_deliveries` turns them into a size-capped, framed digest; `mark_delivered` advances the cursor. `board hook` is a thin client: the server claims the digest and marks it delivered only after the hook confirms it printed it. `read_marks` per actor and thread drive `board_read`'s unread view.
- **Hierarchy and escalation (F0, S08).** Human → leads (#leads, leads run) → orchestrator (two tier only) → workers (work runs). Questions go one level up with `board_escalate`; the top lands in Needs you. Answers flow back as `decision-resolution@1`, and each level resolves its own lower request.
- **UI (F2 frame; S08 to S17 screens).** F2 freezes tokens, fonts, the kit, the shell, routes, the State API and every screen and card seam. Each screen slice fills its own view and state modules, plus standalone `ui/tests/screen_<name>.rs` tests. The app reaches boards only through the server: P2's `Connection` owns the Client, and S17 draws the server banner and Settings › General › Server.

## Waves and merge order

| Wave | Slices | Why this wave |
|---|---|---|
| 0 | P0 | Server foundation. Serial and alone; no client changes yet. |
| 1 | P1, P2, P3 | Client migrations: the CLI and MCP, the desktop app, and REST each switch to the server. Their files are disjoint and P0 pre-added every manifest dependency, so they run in parallel; the full existing suite is their oracle. |
| 2 | F0 | Core schema and seams on top of the server. Serial and alone. |
| 3 | F1, F2 | Integration and UI foundations. Their files are disjoint and both build only on F0. If the orchestrator wants strictly serial foundation work, run F1 then F2; nothing else changes. |
| 4 | S01, S02, S03, S08, S09, S10, S11, S13, S15, S16 | Everything that needs only the foundations. Each slice compiles against foundation stubs for the others. |
| 5 | S04, S05, S06, S07, S12, S14, S17 | Harness adapters need the hook dispatcher (S02), the hub (S03) and the permission bridge (S15) for end-to-end tests. S12 needs hub requests and sessions (S03) and the leads and role work of S08 and S09. S14 needs task cards (S13), the aside conversation renderer (S10) and routing (S02). S17 needs S03's hub host for Stop agents, pause and resume. |

Foundation slices (the server phase P0 to P3, then F0, F1 and F2) run first and freeze their files except the stubs they hand to one named later slice. See "How to run the build" for the merge order inside a wave.

## Slices

| Id | Wave | Title | What a user or agent can see when it lands | Depends on | Plan |
|---|---|---|---|---|---|
| P0 | 0 | Server foundation: Store, change bus, protocol, call registry, client, server and lifecycle | Nothing changes for users. `board server status` says no server is running; `board server run --detach` starts one on the per-user socket, `board server status` then shows it, a second start reports that it is already running, and `board server stop` stops it. Every existing client still opens the board file directly, and `cargo nextest run --workspace` stays green. | none | [slices/P0.md](slices/P0.md) |
| P1 | 1 | CLI, MCP and connectors through the server | Every `board` command and `board mcp` behaves as before, but goes through the per-user Board server, which the first command starts automatically. `board swarm wait`, `board wait`, `board tail` and MCP `swarm_wait` block inside the server instead of polling the file. Task and watcher children get BOARD_SERVER, BOARD_ID and their identity variables instead of BOARD_DB. | P0 | [slices/P1.md](slices/P1.md) |
| P2 | 1 | Desktop app through the server | The desktop app looks and behaves as before. If no server is running it starts one, quitting the app leaves the server running, and reopening reconnects. Changes made by agents and the CLI appear within a second as before, and at once in an open window when the server pushes them. | P0 | [slices/P2.md](slices/P2.md) |
| P3 | 1 | REST inside the server | `board serve --port N` prints the same `Board API: http://127.0.0.1:N/v1` line and token and serves the same API; the listener now lives in the Board server and closes when the command exits. Event long-polls and SSE streams answer as soon as a change lands. | P0 | [slices/P3.md](slices/P3.md) |
| F0 | 2 | Core foundation: schema v26, core seams and stubs | Nothing changes for users except that the board file format is now version 26. `board` refuses version-25 boards with the documented message, and `cargo nextest run --workspace` stays green. | P1, P2, P3 | [slices/F0.md](slices/F0.md) |
| F1 | 3 | Integration foundation: board-hub crate, MCP catalog, CLI commands, init through adapters, docs index | `board --help` lists hook, agents, accounts, settings, specs, permissions, work and server; there is no `board hub`. MCP clients see role-specific catalogs, and new tools answer `not_implemented`. On a terminal, `board init` shows a picker of the four harnesses with the detected ones checked; without a terminal, or with `--yes`, `--only`, `--dry-run` or `--json`, it configures Claude and Codex as it does today and also reports opencode and antigravity. `board settings get` and `set` work. | F0 | [slices/F1.md](slices/F1.md) |
| F2 | 3 | UI foundation: tokens, fonts, kit, shell, routes, screen and card seams, test harness | board-ui opens in the new warm-gray look in light and dark. The sidebar shows Needs you with a count, channels with unread badges and an inline + to create a channel, and Roles and Settings. Channels show their tab set; Messages and the thread pane work through the legacy views; other tabs show empty states. | F0 | [slices/F2.md](slices/F2.md) |
| S01 | 4 | Read watermark: board_read returns only unread unless full | An agent calling board_read {target} twice gets new replies the first time and nothing the second. After another agent replies it gets just that reply. `full:true` shows the whole thread. Edits never resurface a message, and messages a hook delivered in full do not show again. | F0, F1, F2 | [slices/S01.md](slices/S01.md) |
| S02 | 4 | Delivery: notification routing, digests, board hook and board_inbox | An agent mentioned in #leads, replied to in its thread, or assigned a task gets a framed digest from `board hook <harness> <event>` and from board_inbox, exactly once. `board hook text wait` blocks inside the server until something arrives. A bad payload or unknown identity prints the harness's no-op and exits 0. | F0, F1 | [slices/S02.md](slices/S02.md) |
| S03 | 4 | Hub runtime in the server: requests, sessions, launch, wake, pause and resume, worktrees and the directory policy | With a fake harness on PATH, `board agents launch --role implementer --brief …` (or agent_launch from a lead) creates a worktree under an allowed directory, and the server starts the agent, records its session, and wakes it when someone @mentions it after it goes idle. `board agents stop` stops it, and `board agents launch --wait` waits for the launch inside the server. Stopping the server pauses working agents and the next start resumes them. Launches outside the allowed directories fail with a clear error, and an agent that never checks in is reported as a launch failure in Needs you. | F0, F1 | [slices/S03.md](slices/S03.md) |
| S08 | 4 | Leads, work channels, tiers and escalation | The human posts a request in #leads. A lead answers in the thread, opens #csv-export with work_open (a '# csv-export · Plan … n tasks, m agents' card appears in the thread and the root shows progress chips), and later escalates a question that lands as a decision card in Needs you. With Two tier selected in Settings, new work channels route worker questions to an orchestrator first, and the human↔lead thread stays quiet. | F0, F1, F2 | [slices/S08.md](slices/S08.md) |
| S09 | 4 | Roles editor and accounts | In Roles, the human picks Codex as the reviewer's harness. The model list switches to Codex models and the Account select lists only Codex accounts. Effort is a low…max segmented control, and skill folders can be added and removed. In Settings › Accounts the human adds 'work-claude' with its own config directory; Board stores only the path and an env-var name. | F0, F1, F2 | [slices/S09.md](slices/S09.md) |
| S10 | 4 | Messages tab, thread pane, composer and search | #leads looks like the Main artboard. Clicking a root opens the Thread pane beside it, replies post from the pane, and the toolbar formats the selection. The search button opens an overlay that finds messages across readable channels. | F0, F2 | [slices/S10.md](slices/S10.md) |
| S11 | 4 | Specs: spec records, Specs tab, spec card, Open in editor | A lead calls spec_save for specs/csv-export.md on T-1 with reply_to its #leads thread. The thread shows the spec card, the #leads Specs tab lists it, and Open in editor opens the file in $VISUAL, $EDITOR or the OS opener. | F0, F1, F2 | [slices/S11.md](slices/S11.md) |
| S13 | 4 | Tasks: T-numbers, wanted and next role, branch, display status, List and Board | #csv-export › Tasks shows T-1 to T-5 grouped as Blocked, In review and Done, with 'any tester' dashed chips and a You chip on T-3 that opens Needs you. The Board toggle shows the same tasks as kanban columns, and T-ids open task detail. | F0, F1, F2 | [slices/S13.md](slices/S13.md) |
| S15 | 4 | Permission bridge: requests, always-allow rules, Needs you permission card | When an agent's harness asks to run `git push origin t-3-export-button`, Needs you shows the card and the task shows Blocked by You. Allow once lets that call through, Always allow also stores the rule ('git push *' under that directory) so the next identical request passes automatically, and Deny refuses it. | F0, F1, F2 | [slices/S15.md](slices/S15.md) |
| S16 | 4 | Settings › Advanced: Sync, Access, Schemas, Watchers, Profiles | Settings › Advanced has Sync, Access, Schemas, Watchers and Profiles tabs that work as the old pages did, in the new look. The profile switcher that left the sidebar lives under Profiles. | F2 | [slices/S16.md](slices/S16.md) |
| S04 | 5 | Claude Code adapter | An implementer on a Claude subscription account (its own CLAUDE_CONFIG_DIR), launched by the hub, receives board messages mid-turn through hooks and after its turn through stdin. Its `git push` prompt shows up as a Needs you permission card, and the human's answer unblocks it. | F1, S02, S03, S15 | [slices/S04.md](slices/S04.md) |
| S05 | 5 | Codex adapter | A reviewer on a second Codex account (its own CODEX_HOME), launched by the hub, finishes a turn. When the lead @mentions it, `codex exec resume` delivers the message and the reviewer replies in its thread, with the same Board identity as before. | F1, S02, S03, S15 | [slices/S05.md](slices/S05.md) |
| S06 | 5 | OpenCode adapter | A tester on OpenCode, launched by the hub in its own worktree, is woken by a synthetic message when the lead @mentions it. Its bash permission prompts appear in Needs you, and 'Always allow' is remembered. | F1, S02, S03, S15 | [slices/S06.md](slices/S06.md) |
| S07 | 5 | Antigravity adapter | A docs agent on Antigravity, launched by the hub, receives a digest through PreInvocation and Stop hooks and is woken over stdin (or ACP) when mentioned. On 1.5.12, `board init` and the launch record warn that permission bridging needs 1.5.16, and docs/harnesses/antigravity.md says so. (The one-sign-in note in Settings › Accounts is S09's static text.) | F1, S02, S03, S15 | [slices/S07.md](slices/S07.md) |
| S12 | 5 | Agents roster and liveness: Agents tabs, Add a lead, Remove, silence sweeper | In #leads › Agents the human clicks 'Add a lead', picks Claude, and lead-1 appears as 'working'; Remove stops it. When an implementer goes quiet past the configured minutes, its pill turns 'stalled', its claimed task reopens, and the lead gets a mention saying so. | F0, F1, F2, S03, S08, S09 | [slices/S12.md](slices/S12.md) |
| S14 | 5 | Task detail, named task threads, Review pane and merge card | Opening T-2 shows its fields and Design, Implementation and Review threads. The Review pane beside it shows the review conversation with a reply composer. When the lead posts merge-request@1, Needs you shows 'T-2 is ready for your review and merge', and Open merge request opens the URL. If the lead withdraws it with merge-withdrawal@1, the card goes away and T-2 shows 'Merge request withdrawn: <reason>'. | F0, F1, F2, S10, S13, S02 | [slices/S14.md](slices/S14.md) |
| S17 | 5 | The server in the desktop app: connection banner, Settings › General › Server and Settings › Directories | With no server running, the app starts one and shows 'Starting Board's server…' until it answers. If the server stops, a banner says so and offers Start server. Settings › General › Server shows the server's status and offers Stop agents (stops every agent on this board), Stop server (pauses working agents, which resume when the server starts again) and Restart server. After an update the app offers Restart server instead of restarting a server whose agents are busy. Settings › Directories lists, adds and removes allowed directories and explains that this is a launch policy, not an OS sandbox. | F0, F1, F2, S03 | [slices/S17.md](slices/S17.md) |

## How to run the build

1. **One agent per slice.** Give each build agent exactly one `slices/<id>.md` plus `contracts.md`. It touches only the paths listed for its slice in `contracts.md` section 11 (the ownership matrix below is the same list). If it needs any other file it stops and reports; it never edits outside its list.
2. **One worktree and branch per slice.** Branch from the integration branch after the previous wave has merged, for example:
   ```sh
   git worktree add ../board-S03 -b plan/S03 <integration-branch>
   ```
   Wave 0 (P0) branches from `main`. Every later wave branches from the integration branch with all earlier waves merged.
3. **Checks every slice must pass before it merges** (the repository's CI gate, plus the slice's own acceptance commands in its section "Acceptance commands"):
   ```sh
   cargo fmt --all -- --check
   cargo clippy --locked --workspace --all-targets -- -D warnings
   cargo nextest run --locked --workspace
   cargo test --locked --workspace --doc
   ```
   Frozen tests (contract ground rule 4) must stay green without edits. A slice never weakens or deletes an assertion it does not own.
4. **Merge order.** Rebase each branch on the integration branch and rerun the gate before merging it.
   - Wave 0: P0 alone. It adds the server, the protocol and the client but switches no client, and every existing test stays green unedited. Merge, then run the full gate on the integration branch.
   - Wave 1: P1, P2 and P3 in parallel. Their files are disjoint, and P0 pre-added every manifest dependency, so none of them touches a manifest or `Cargo.lock`. Their test edits are harness-only (start a TestServer and set its environment); no assertion changes, so today's suite is the oracle. Merge P2 first, then P3, then P1: once P1 lands, `board inspect` hands the app `BOARD_ID` instead of a path, which only P2's app understands.
   - Wave 2: F0 alone, on top of the server. Merge, then run the full gate.
   - Wave 3: F1 and F2 in parallel (disjoint files; of the two, only F1 touches `Cargo.toml` and `Cargo.lock`). Merge F1, then F2.
   - Wave 4: S01, S02, S03, S08, S09, S10, S11, S13, S15, S16 in parallel. Their files are disjoint, so any order works; to surface integration problems early, merge S02, S03, S15, S13, S08, S09, S10, S16, S01, S11.
   - Wave 5: S04, S05, S06, S07, S12, S14, S17 in parallel, the same way. Suggested order: S17, S12, S14, S04, S05, S06, S07.
5. **After each merge** rerun the full gate on the integration branch. A red gate blocks the next merge; the slice that broke it fixes it in its own paths.
6. **Defects in frozen foundation files (contract rule 0.15).** A slice that finds a defect in a file a foundation slice (P0 to P3, F0, F1, F2) froze, or in a frozen signature it owns (code, stub signatures, shared test support, frozen tests, manifests), does not fix it. It stops and reports. The orchestrator lands a patch owned by the foundation slice that wrote the file, labelled as that slice's fix, and reruns that slice's acceptance commands and the full gate on the integration branch. The finding slice then rebases and continues. A fix that changes a frozen signature updates every slice that consumes it in the same patch and is noted in `contracts.md`.
7. **Every test uses a TestServer, never the person's server (contract rule 0.13).** A test that spawns `board` or `board-ui` starts a `TestServer` (contract 15.12) and passes its `BOARD_SERVER` and `BOARD_SERVER_AUTOSTART=0`, through the shared helpers in `crates/board-cli/tests/mcp_stdio/client.rs` or `ui/tests/support/harness.rs`. Engine tests drive `Board` or `Store` in-process. Only P0's lifecycle tests start real server processes, under temp runtime and state directories, and they stop them.
8. **Do not** start an agent session against a real board, start, stop or restart the person's Board server, or edit the user's harness config, from a build agent. Adapter tests use fake harness scripts on `PATH`; real-binary smoke tests are `#[ignore]`d and run by hand.

## Ownership matrix

Every path any slice creates or modifies (401 paths), with its single owner after the foundations. The owner is the last post-foundation slice that lists the path (or a directory containing it); a path no post-foundation slice lists belongs to the last foundation slice that lists it, in wave order. "Hand-off" means one or more foundation slices write or edit the file first, in the order shown (their listed signatures are frozen), and the named slice owns it afterwards. "Frozen" means nobody edits it after that foundation wave; a defect found in it later is fixed by its foundation owner through the orchestrator (rule 0.15). Generated from `skeleton.json`; `contracts.md` section 11 is the same list by slice.

### Core (`crates/board-core/`)

| Path | Owner | How it gets there |
|---|---|---|
| `crates/board-core/Cargo.toml` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/access.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/access/registry.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/accounts.rs` | S09 | hand-off: F0 writes the stub |
| `crates/board-core/src/automation.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/automation/task_cards.rs` | S13 | hand-off: F0 writes the stub |
| `crates/board-core/src/automation/tasks.rs` | S13 | hand-off: P0 edits it first, then F0 edits it |
| `crates/board-core/src/automation/tasks/plans.rs` | S13 | hand-off: F0 edits it first |
| `crates/board-core/src/automation/watchers.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/core.rs` | F0 | foundation: P0 modifies then F0 modifies; frozen after |
| `crates/board-core/src/delivery.rs` | S02 | hand-off: F0 writes the stub |
| `crates/board-core/src/directory.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/drafts.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/errors.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/files.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/harnesses/antigravity.rs` | S07 | hand-off: F0 writes the stub |
| `crates/board-core/src/harnesses/claude.rs` | S04 | hand-off: F0 writes the stub |
| `crates/board-core/src/harnesses/codex.rs` | S05 | hand-off: F0 writes the stub |
| `crates/board-core/src/harnesses/mod.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/harnesses/opencode.rs` | S06 | hand-off: F0 writes the stub |
| `crates/board-core/src/hierarchy.rs` | S08 | hand-off: F0 writes the stub |
| `crates/board-core/src/hub.rs` | S03 | hand-off: F0 writes the stub |
| `crates/board-core/src/hub.sql` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/lib.rs` | F0 | foundation: P0 modifies then F0 modifies; frozen after |
| `crates/board-core/src/needs_you.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/permissions.rs` | S15 | hand-off: F0 writes the stub |
| `crates/board-core/src/read.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/read_marks.rs` | S01 | hand-off: F0 writes the stub |
| `crates/board-core/src/review.rs` | S14 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles.rs` | S09 | hand-off: F0 edits it first |
| `crates/board-core/src/roles.sql` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/roles/presets/integrator.md` | S09 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/lead-skill.md` | S08 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/lead.md` | S08 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/orchestrator-skill.md` | S08 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/orchestrator.md` | S08 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/security.md` | S09 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/tester.md` | S09 | hand-off: F0 writes the stub |
| `crates/board-core/src/roles/presets/worker-protocol.md` | S08 | hand-off: F0 writes the stub |
| `crates/board-core/src/roster.rs` | S12 | hand-off: F0 writes the stub |
| `crates/board-core/src/schemas.rs` | F0 | foundation: P0 modifies then F0 modifies; frozen after |
| `crates/board-core/src/settings.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/silence.rs` | S12 | hand-off: F0 writes the stub |
| `crates/board-core/src/sources/lookup.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/sources/media.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/sources/queue.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/sources/targets.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/specs.rs` | S11 | hand-off: F0 writes the stub |
| `crates/board-core/src/store.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/swarm.rs` | F0 | foundation: P0 modifies then F0 modifies; frozen after |
| `crates/board-core/src/swarm/assignment.rs` | F0 | foundation: P0 modifies then F0 modifies; frozen after |
| `crates/board-core/src/swarm/coordination.rs` | F0 | foundation: P0 modifies then F0 modifies; frozen after |
| `crates/board-core/src/swarm/feed.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/swarm/observe.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/swarm/orchestration.sql` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/swarm/schema.sql` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/swarm/threads.sql` | F0 | foundation, frozen after its wave |
| `crates/board-core/src/swarm/wait.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/src/task_threads.rs` | S14 | hand-off: F0 writes the stub |
| `crates/board-core/tests/accounts.rs` | S09 | created by this slice |
| `crates/board-core/tests/channel_marks.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/delivery_routing.rs` | S02 | created by this slice |
| `crates/board-core/tests/escalation_routing.rs` | S08 | created by this slice |
| `crates/board-core/tests/foundation_schema.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/hierarchy.rs` | S08 | created by this slice |
| `crates/board-core/tests/hub_requests.rs` | S03 | created by this slice |
| `crates/board-core/tests/merge_requests.rs` | S14 | created by this slice |
| `crates/board-core/tests/messages.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/permissions.rs` | S15 | created by this slice |
| `crates/board-core/tests/read_marks.rs` | S01 | created by this slice |
| `crates/board-core/tests/role_defaults.rs` | S09 | created by this slice |
| `crates/board-core/tests/role_library.rs` | S09 | hand-off: F0 edits it first |
| `crates/board-core/tests/roster.rs` | S12 | created by this slice |
| `crates/board-core/tests/schema_contract.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/silence.rs` | S12 | created by this slice |
| `crates/board-core/tests/specs.rs` | S11 | created by this slice |
| `crates/board-core/tests/store.rs` | P0 | foundation, frozen after its wave |
| `crates/board-core/tests/swarm_and_roles.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/swarm_attention.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/swarm_public_posts.rs` | F0 | foundation, frozen after its wave |
| `crates/board-core/tests/task_cards.rs` | S13 | created by this slice |
| `crates/board-core/tests/task_threads.rs` | S14 | created by this slice |
| `crates/board-core/tests/tasks.rs` | S13 | existing file, this slice only |

### Protocol, call registry and client (`crates/board-rpc/`)

| Path | Owner | How it gets there |
|---|---|---|
| `crates/board-rpc/Cargo.toml` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/address.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/autostart.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/access.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/accounts.rs` | S09 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/actors.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/delivery.rs` | S02 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/directory.rs` | F0 | foundation: P0 creates then F0 modifies; frozen after |
| `crates/board-rpc/src/calls/files.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/hierarchy.rs` | S08 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/hook.rs` | F1 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/hub.rs` | S03 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/messages.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/mod.rs` | F1 | foundation: P0 creates then F0 modifies then F1 modifies; frozen after |
| `crates/board-rpc/src/calls/needs_you.rs` | F0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/permissions.rs` | S15 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/read_marks.rs` | S01 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/review.rs` | S14 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/roles.rs` | S09 | hand-off: P0 writes the stub, then F0 edits it |
| `crates/board-rpc/src/calls/roster.rs` | S12 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/schemas.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/server.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/session.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/settings.rs` | F0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/sources.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/calls/specs.rs` | S11 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/swarm.rs` | F0 | foundation: P0 creates then F0 modifies; frozen after |
| `crates/board-rpc/src/calls/task_threads.rs` | S14 | hand-off: F0 writes the stub |
| `crates/board-rpc/src/calls/tasks.rs` | S13 | hand-off: P0 writes the stub, then F0 edits it |
| `crates/board-rpc/src/calls/watchers.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/client.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/lib.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/registry.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/transport.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/src/wire.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/tests/client.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/tests/registry.rs` | P0 | foundation, frozen after its wave |
| `crates/board-rpc/tests/registry_parity.rs` | P0 | foundation, frozen after its wave |

### Board server (`crates/board-server/`)

| Path | Owner | How it gets there |
|---|---|---|
| `crates/board-server/Cargo.toml` | F1 | foundation: P0 creates then F1 modifies; frozen after |
| `crates/board-server/src/connection.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/handlers/hook.rs` | S02 | hand-off: F1 writes the stub |
| `crates/board-server/src/handlers/mod.rs` | F1 | foundation: P0 creates then F1 modifies; frozen after |
| `crates/board-server/src/handlers/server.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/hosts.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/hub_host.rs` | S03 | hand-off: P0 writes the stub, then F1 edits it |
| `crates/board-server/src/identity.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/lib.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/lifecycle.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/listener.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/rest.rs` | P3 | foundation: P0 creates then P3 modifies; frozen after |
| `crates/board-server/src/testing.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/src/waits.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/tests/bus_and_waits.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/tests/handshake.rs` | P0 | foundation, frozen after its wave |
| `crates/board-server/tests/lifecycle.rs` | P0 | foundation, frozen after its wave |

### Hub and adapters (`crates/board-hub/`)

| Path | Owner | How it gets there |
|---|---|---|
| `crates/board-hub/Cargo.toml` | F1 | foundation, frozen after its wave |
| `crates/board-hub/assets/skills/` | S08 | hand-off: F1 writes the stub |
| `crates/board-hub/src/adapter.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/src/adapters/antigravity/` | S07 | hand-off: F1 writes the stub |
| `crates/board-hub/src/adapters/claude/` | S04 | hand-off: F1 writes the stub |
| `crates/board-hub/src/adapters/codex/` | S05 | hand-off: F1 writes the stub |
| `crates/board-hub/src/adapters/mod.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/src/adapters/opencode/` | S06 | hand-off: F1 writes the stub |
| `crates/board-hub/src/digest.rs` | S02 | hand-off: F1 writes the stub |
| `crates/board-hub/src/hook.rs` | S02 | hand-off: F1 writes the stub |
| `crates/board-hub/src/hub.rs` | S03 | hand-off: F1 writes the stub |
| `crates/board-hub/src/init.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/src/launch.rs` | S03 | hand-off: F1 writes the stub |
| `crates/board-hub/src/lib.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/src/permissions.rs` | S15 | hand-off: F1 writes the stub |
| `crates/board-hub/src/proc.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/src/skills.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/src/sweeper.rs` | S12 | hand-off: F1 writes the stub |
| `crates/board-hub/src/worktree.rs` | S03 | hand-off: F1 writes the stub |
| `crates/board-hub/tests/antigravity.rs` | S07 | created by this slice |
| `crates/board-hub/tests/claude.rs` | S04 | created by this slice |
| `crates/board-hub/tests/codex.rs` | S05 | created by this slice |
| `crates/board-hub/tests/hook_dispatch.rs` | S02 | created by this slice |
| `crates/board-hub/tests/hub_runtime.rs` | S03 | created by this slice |
| `crates/board-hub/tests/opencode.rs` | S06 | created by this slice |
| `crates/board-hub/tests/permission_bridge.rs` | S15 | created by this slice |
| `crates/board-hub/tests/support/mod.rs` | F1 | foundation, frozen after its wave |
| `crates/board-hub/tests/sweeper.rs` | S12 | created by this slice |
| `crates/board-hub/tests/worktrees.rs` | S03 | created by this slice |

### CLI (`crates/board-cli/`)

| Path | Owner | How it gets there |
|---|---|---|
| `crates/board-cli/Cargo.toml` | F1 | foundation: P0 modifies then F1 modifies; frozen after |
| `crates/board-cli/assets/board-swarm-SKILL.md` | F1 | foundation, frozen after its wave |
| `crates/board-cli/src/access_cli.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/src/accounts_cli.rs` | S09 | hand-off: F1 writes the stub |
| `crates/board-cli/src/agents_cli.rs` | S03 | hand-off: F1 writes the stub |
| `crates/board-cli/src/attachments.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/src/automation_cli.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-cli/src/automation_cli/cache.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/src/automation_cli/runner.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/src/cli.rs` | F1 | foundation: P0 modifies then P1 modifies then F1 modifies; frozen after |
| `crates/board-cli/src/hook_cli.rs` | S02 | hand-off: F1 writes the stub |
| `crates/board-cli/src/init.rs` | F1 | foundation, frozen after its wave |
| `crates/board-cli/src/init/config.rs` | F1 | foundation, frozen after its wave |
| `crates/board-cli/src/init/probe.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-cli/src/main.rs` | F1 | foundation: P0 modifies then P1 modifies then F1 modifies; frozen after |
| `crates/board-cli/src/permissions_cli.rs` | S15 | hand-off: F1 writes the stub |
| `crates/board-cli/src/read_cli.rs` | S01 | hand-off: F1 writes the stub |
| `crates/board-cli/src/roles_cli.rs` | S09 | hand-off: P1 edits it first |
| `crates/board-cli/src/serve_cli.rs` | P3 | foundation: P0 creates then P3 modifies; frozen after |
| `crates/board-cli/src/server_cli.rs` | P0 | foundation, frozen after its wave |
| `crates/board-cli/src/settings_cli.rs` | F1 | foundation, frozen after its wave |
| `crates/board-cli/src/skill_install.rs` | F1 | foundation, frozen after its wave |
| `crates/board-cli/src/specs_cli.rs` | S11 | hand-off: F1 writes the stub |
| `crates/board-cli/src/swarm_cli.rs` | F0 | foundation: P1 modifies then F0 modifies; frozen after |
| `crates/board-cli/src/sync_cli.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/src/task_fields_cli.rs` | S13 | hand-off: F1 writes the stub |
| `crates/board-cli/src/task_threads_cli.rs` | S14 | hand-off: F1 writes the stub |
| `crates/board-cli/src/work_cli.rs` | S08 | hand-off: F1 writes the stub |
| `crates/board-cli/tests/accounts_cli.rs` | S09 | created by this slice |
| `crates/board-cli/tests/agents_cli.rs` | S03 | created by this slice |
| `crates/board-cli/tests/delegation.rs` | P3 | foundation, frozen after its wave |
| `crates/board-cli/tests/foundation_cli.rs` | F1 | foundation, frozen after its wave |
| `crates/board-cli/tests/hook_cli.rs` | S02 | created by this slice |
| `crates/board-cli/tests/init.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-cli/tests/init_antigravity.rs` | S07 | created by this slice |
| `crates/board-cli/tests/init_claude.rs` | S04 | hand-off: F1 writes the stub |
| `crates/board-cli/tests/init_codex.rs` | S05 | hand-off: F1 writes the stub |
| `crates/board-cli/tests/init_opencode.rs` | S06 | created by this slice |
| `crates/board-cli/tests/init_upgrade.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-cli/tests/mcp_agents.rs` | S03 | created by this slice |
| `crates/board-cli/tests/mcp_inbox.rs` | S02 | created by this slice |
| `crates/board-cli/tests/mcp_reading.rs` | S01 | created by this slice |
| `crates/board-cli/tests/mcp_specs.rs` | S11 | created by this slice |
| `crates/board-cli/tests/mcp_stdio/` | P1 | foundation, frozen after its wave |
| `crates/board-cli/tests/mcp_stdio/client.rs` | F1 | foundation: P1 modifies (directory) then F1 modifies; frozen after |
| `crates/board-cli/tests/mcp_stdio/main.rs` | F1 | foundation: P1 modifies (directory) then F1 modifies; frozen after |
| `crates/board-cli/tests/mcp_stdio/protocol.rs` | F1 | foundation: P1 modifies (directory) then F1 modifies; frozen after |
| `crates/board-cli/tests/mcp_stdio/worker_identity.rs` | F1 | foundation: P1 modifies (directory) then F1 modifies; frozen after |
| `crates/board-cli/tests/mcp_task_threads.rs` | S14 | created by this slice |
| `crates/board-cli/tests/mcp_task_update.rs` | S13 | created by this slice |
| `crates/board-cli/tests/mcp_work.rs` | S08 | created by this slice |
| `crates/board-cli/tests/permissions_cli.rs` | S15 | created by this slice |
| `crates/board-cli/tests/processes.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/tests/server_clients.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/tests/server_lifecycle.rs` | P0 | foundation, frozen after its wave |
| `crates/board-cli/tests/swarm_cli.rs` | P1 | foundation, frozen after its wave |
| `crates/board-cli/tests/task_runner.rs` | P1 | foundation, frozen after its wave |

### MCP (`crates/board-mcp/`)

| Path | Owner | How it gets there |
|---|---|---|
| `crates/board-mcp/Cargo.toml` | P0 | foundation, frozen after its wave |
| `crates/board-mcp/src/lib.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-mcp/src/router.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-mcp/src/stdio.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-mcp/src/tools.rs` | F1 | foundation: P1 modifies then F0 modifies then F1 modifies; frozen after |
| `crates/board-mcp/src/tools/agents.rs` | S03 | hand-off: F1 writes the stub |
| `crates/board-mcp/src/tools/catalog.rs` | F1 | foundation: P1 modifies then F1 modifies; frozen after |
| `crates/board-mcp/src/tools/inbox.rs` | S02 | hand-off: F1 writes the stub |
| `crates/board-mcp/src/tools/read.rs` | S01 | hand-off: P1 edits it first, then F1 edits it |
| `crates/board-mcp/src/tools/specs.rs` | S11 | hand-off: F1 writes the stub |
| `crates/board-mcp/src/tools/task_meta.rs` | S13 | hand-off: F1 writes the stub |
| `crates/board-mcp/src/tools/task_threads.rs` | S14 | hand-off: F1 writes the stub |
| `crates/board-mcp/src/tools/wait.rs` | P1 | foundation, frozen after its wave |
| `crates/board-mcp/src/tools/work.rs` | S08 | hand-off: F1 writes the stub |

### Desktop app (`ui/`)

| Path | Owner | How it gets there |
|---|---|---|
| `ui/Cargo.toml` | P0 | foundation, frozen after its wave |
| `ui/README.md` | S10 | hand-off: P2 edits it first, then F2 edits it |
| `ui/assets/fonts/` | F2 | foundation, frozen after its wave |
| `ui/inspect-readability.mjs` | F2 | foundation, frozen after its wave |
| `ui/licenses/Inter-OFL.txt` | F2 | foundation, frozen after its wave |
| `ui/licenses/JetBrainsMono-OFL.txt` | F2 | foundation, frozen after its wave |
| `ui/src/main.rs` | F2 | foundation: P2 modifies then F2 modifies; frozen after |
| `ui/src/os.rs` | F2 | foundation, frozen after its wave |
| `ui/src/state.rs` | S10 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/state/browse.rs` | S10 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/state/compose_keys.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/state/connection.rs` | S17 | hand-off: P2 writes the stub |
| `ui/src/state/drafts.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/state/files.rs` | S10 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/state/files/avif.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/state/layout.rs` | F2 | foundation: P2 modifies then F2 modifies; frozen after |
| `ui/src/state/people.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/state/raster_motion.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/state/roles.rs` | F2 | foundation: P2 modifies then F2 modifies; frozen after |
| `ui/src/state/screens/agents.rs` | S12 | hand-off: F2 writes the stub |
| `ui/src/state/screens/cards.rs` | F2 | foundation, frozen after its wave |
| `ui/src/state/screens/cards/links.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/state/screens/cards/spec.rs` | S11 | hand-off: F2 writes the stub |
| `ui/src/state/screens/mod.rs` | F2 | foundation, frozen after its wave |
| `ui/src/state/screens/needs_you.rs` | F2 | foundation, frozen after its wave |
| `ui/src/state/screens/needs_you/decision.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/state/screens/needs_you/permission.rs` | S15 | hand-off: F2 writes the stub |
| `ui/src/state/screens/needs_you/review.rs` | S14 | hand-off: F2 writes the stub |
| `ui/src/state/screens/roles.rs` | S09 | hand-off: F2 writes the stub |
| `ui/src/state/screens/server.rs` | S17 | hand-off: F2 writes the stub |
| `ui/src/state/screens/settings.rs` | F2 | foundation, frozen after its wave |
| `ui/src/state/screens/settings/accounts.rs` | S09 | hand-off: F2 writes the stub |
| `ui/src/state/screens/settings/agents.rs` | S12 | hand-off: F2 writes the stub |
| `ui/src/state/screens/settings/directories.rs` | S17 | hand-off: F2 writes the stub |
| `ui/src/state/screens/settings/orchestration.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/state/screens/settings/server.rs` | S17 | hand-off: F2 writes the stub |
| `ui/src/state/screens/specs.rs` | S11 | hand-off: F2 writes the stub |
| `ui/src/state/screens/task_detail.rs` | S14 | hand-off: F2 writes the stub |
| `ui/src/state/screens/tasks.rs` | S13 | hand-off: F2 writes the stub |
| `ui/src/state/sources.rs` | S16 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/state/swarms.rs` | F2 | foundation: P2 modifies then F2 modifies; frozen after |
| `ui/src/state/task_drafts.rs` | F2 | foundation, frozen after its wave |
| `ui/src/state/templates.rs` | S16 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/state/workspace.rs` | S16 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/state/workspace/tests.rs` | S16 | hand-off: P2 edits it first, then F2 edits it |
| `ui/src/view.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/attention.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/cards/channel_link.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/view/cards/mod.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/cards/request_chips.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/view/cards/spec.rs` | S11 | hand-off: F2 writes the stub |
| `ui/src/view/delivery.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/filters.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/icons.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/kit.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/messages.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/messages/composebox.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/people.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/preview.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/properties.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/rich.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/rich/evidence.rs` | S10 | hand-off: F2 edits it first |
| `ui/src/view/roles.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/screens/agents.rs` | S12 | hand-off: F2 writes the stub |
| `ui/src/view/screens/messages.rs` | S10 | hand-off: F2 writes the stub |
| `ui/src/view/screens/mod.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/screens/needs_you.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/screens/needs_you/decision.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/view/screens/needs_you/permission.rs` | S15 | hand-off: F2 writes the stub |
| `ui/src/view/screens/needs_you/review.rs` | S14 | hand-off: F2 writes the stub |
| `ui/src/view/screens/review.rs` | S14 | hand-off: F2 writes the stub |
| `ui/src/view/screens/roles.rs` | S09 | hand-off: F2 writes the stub |
| `ui/src/view/screens/search.rs` | S10 | hand-off: F2 writes the stub |
| `ui/src/view/screens/server_banner.rs` | S17 | hand-off: F2 writes the stub |
| `ui/src/view/screens/settings.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/screens/settings/accounts.rs` | S09 | hand-off: F2 writes the stub |
| `ui/src/view/screens/settings/advanced.rs` | S16 | hand-off: F2 writes the stub |
| `ui/src/view/screens/settings/agents.rs` | S12 | hand-off: F2 writes the stub |
| `ui/src/view/screens/settings/directories.rs` | S17 | hand-off: F2 writes the stub |
| `ui/src/view/screens/settings/orchestration.rs` | S08 | hand-off: F2 writes the stub |
| `ui/src/view/screens/settings/server.rs` | S17 | hand-off: F2 writes the stub |
| `ui/src/view/screens/specs.rs` | S11 | hand-off: F2 writes the stub |
| `ui/src/view/screens/task_detail.rs` | S14 | hand-off: F2 writes the stub |
| `ui/src/view/screens/tasks.rs` | S13 | hand-off: F2 writes the stub |
| `ui/src/view/screens/thread.rs` | S10 | hand-off: F2 writes the stub |
| `ui/src/view/shell.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/swarms.rs` | F2 | foundation, frozen after its wave |
| `ui/src/view/workspace.rs` | S16 | hand-off: F2 edits it first |
| `ui/src/view/workspace/admin.rs` | S16 | hand-off: F2 edits it first |
| `ui/src/view/workspace/sources.rs` | S16 | hand-off: F2 edits it first |
| `ui/src/view/workspace/tasks.rs` | F2 | foundation, frozen after its wave |
| `ui/tests/inspector.rs` | F2 | foundation: P2 modifies then F2 modifies; frozen after |
| `ui/tests/inspector/` | F2 | foundation: P2 modifies then F2 modifies; frozen after |
| `ui/tests/inspector/attention.rs` | F2 | foundation: P2 modifies (directory) then F0 modifies then F2 modifies (directory); frozen after |
| `ui/tests/inspector/swarms_and_roles.rs` | F2 | foundation: P2 modifies (directory) then F0 modifies then F2 modifies (directory); frozen after |
| `ui/tests/legacy_advanced.rs` | S16 | hand-off: F2 writes the stub |
| `ui/tests/legacy_messages.rs` | S10 | hand-off: F2 writes the stub |
| `ui/tests/screen_advanced.rs` | S16 | created by this slice |
| `ui/tests/screen_agents.rs` | S12 | created by this slice |
| `ui/tests/screen_messages.rs` | S10 | created by this slice |
| `ui/tests/screen_needs_you_decision.rs` | S08 | created by this slice |
| `ui/tests/screen_needs_you_permission.rs` | S15 | created by this slice |
| `ui/tests/screen_needs_you_review.rs` | S14 | created by this slice |
| `ui/tests/screen_request_cards.rs` | S08 | created by this slice |
| `ui/tests/screen_roles.rs` | S09 | created by this slice |
| `ui/tests/screen_search.rs` | S10 | created by this slice |
| `ui/tests/screen_server_banner.rs` | S17 | created by this slice |
| `ui/tests/screen_settings_accounts.rs` | S09 | created by this slice |
| `ui/tests/screen_settings_agents.rs` | S12 | created by this slice |
| `ui/tests/screen_settings_directories.rs` | S17 | created by this slice |
| `ui/tests/screen_settings_orchestration.rs` | S08 | created by this slice |
| `ui/tests/screen_settings_server.rs` | S17 | created by this slice |
| `ui/tests/screen_specs.rs` | S11 | created by this slice |
| `ui/tests/screen_task_detail.rs` | S14 | created by this slice |
| `ui/tests/screen_tasks.rs` | S13 | created by this slice |
| `ui/tests/screen_thread.rs` | S10 | created by this slice |
| `ui/tests/support/harness.rs` | F2 | foundation, frozen after its wave |

### Docs (`docs/`)

| Path | Owner | How it gets there |
|---|---|---|
| `docs/ACCESS.md` | S16 | existing file, this slice only |
| `docs/AGENT-ROLES.md` | S08 | existing file, this slice only |
| `docs/AGENTS-AND-LIVENESS.md` | S12 | hand-off: F1 writes the stub |
| `docs/ANTIGRAVITY-SWARM-RESEARCH.md` | S07 | existing file, this slice only |
| `docs/AUTOMATION.md` | S13 | hand-off: P1 edits it first |
| `docs/DELIVERY.md` | S02 | hand-off: F1 writes the stub |
| `docs/DESKTOP-SERVER.md` | S17 | hand-off: F1 writes the stub |
| `docs/HUB.md` | S03 | hand-off: F1 writes the stub |
| `docs/INSTALL.md` | F1 | foundation, frozen after its wave |
| `docs/INTEGRATIONS.md` | F1 | foundation, frozen after its wave |
| `docs/LEADS.md` | S08 | hand-off: F1 writes the stub |
| `docs/MCP.md` | F1 | foundation, frozen after its wave |
| `docs/PERMISSIONS.md` | S15 | hand-off: F1 writes the stub |
| `docs/READING.md` | S01 | hand-off: F1 writes the stub |
| `docs/README.md` | F1 | foundation: P0 modifies then F1 modifies; frozen after |
| `docs/REST.md` | P3 | foundation, frozen after its wave |
| `docs/ROLES-AND-ACCOUNTS.md` | S09 | hand-off: F1 writes the stub |
| `docs/SERVER.md` | P0 | foundation, frozen after its wave |
| `docs/SPECS.md` | S11 | hand-off: F1 writes the stub |
| `docs/SYNC.md` | P1 | foundation, frozen after its wave |
| `docs/TASK-REVIEW.md` | S14 | hand-off: F1 writes the stub |
| `docs/adr/0001-explicit-work.md` | S13 | existing file, this slice only |
| `docs/adr/0002-board-server.md` | P0 | foundation, frozen after its wave |
| `docs/adr/0003-resident-hub.md` | F1 | foundation, frozen after its wave |
| `docs/harnesses/antigravity.md` | S07 | hand-off: F1 writes the stub |
| `docs/harnesses/claude-code.md` | S04 | hand-off: F1 writes the stub |
| `docs/harnesses/codex.md` | S05 | hand-off: F1 writes the stub |
| `docs/harnesses/opencode.md` | S06 | hand-off: F1 writes the stub |
| `docs/inspector-compact.png` | S10 | existing file, this slice only |
| `docs/inspector-dark.png` | S10 | existing file, this slice only |
| `docs/inspector-thread.png` | S10 | existing file, this slice only |
| `docs/inspector.png` | S10 | existing file, this slice only |

### Workspace, REST, sync, scripts and packaging

| Path | Owner | How it gets there |
|---|---|---|
| `.config/nextest.toml` | F2 | foundation, frozen after its wave |
| `Cargo.lock` | F1 | foundation: P0 modifies then F1 modifies; frozen after |
| `Cargo.toml` | F1 | foundation: P0 modifies then F1 modifies; frozen after |
| `README.md` | F1 | foundation, frozen after its wave |
| `THIRD_PARTY.md` | F2 | foundation, frozen after its wave |
| `context.md` | F1 | foundation, frozen after its wave |
| `crates/board-api/Cargo.toml` | P0 | foundation, frozen after its wave |
| `crates/board-api/src/` | P3 | foundation, frozen after its wave |
| `crates/board-sync/Cargo.toml` | P0 | foundation, frozen after its wave |
| `crates/board-sync/src/` | P1 | foundation, frozen after its wave |
| `packaging/smoke_init.py` | F1 | foundation, frozen after its wave |
| `scripts/inspect-source-settings.py` | S16 | existing file, this slice only |
| `scripts/inspect-visuals.py` | S10 | hand-off: F2 edits it first |
| `scripts/swarm_handoff.py` | S01 | existing file, this slice only |

## Requirement and artboard coverage

R = request requirements, D = design decisions, K = your client-server decision, A to E and N = artboard areas (A Main/#leads, B work channel, C task detail, D Needs you, E Roles and Settings, N navigation and shell). Each row lists every slice that delivers part of it. The rows come from `contracts.md` section 14.3; the D1, D8, K and N server rows changed with the client-server revision.

| Item | Slices |
|---|---|
| R1 UI looks like the five artboards | F2, S08, S09, S10, S11, S13, S15, S16, S12, S14, S17 |
| R2 one swarm across Claude Code, Codex, OpenCode, Antigravity and several subscriptions | F1, S03, S09, S04, S05, S06, S07 |
| R3 MCP post and read (channel or thread) | F1, S01 |
| R4 read returns only unread unless full | F0, S01 |
| R5 hooks deliver into context; reaches agents whose turn ended | F0, S02, S03, S04, S05, S06, S07 |
| R6 #leads, leads create or reuse channels, lead orchestrates and decides | F0, S03, S08, S12 |
| R7 orchestration tier toggle | F0, S08 |
| R8 vertical slices, minimal overlap | F0, F1, F2 |
| D1 resident hub, session map, wake, permission bridge, sweeper, ADR, user-owned sessions via init | P0, F1, S02, S03, S15, S12, S17 |
| K client-server: one per-user server opens board files, local transport, autostart, quit leaves agents running, stop and restart from the app, designed for remote later | P0, P1, P2, P3, F0, F1, F2, S02, S03, S17 |
| D2 adapter trait in crates/board-hub, one module per harness | F1, S04, S05, S06, S07 |
| D3 accounts; roles gain harness, account, model, effort | F0, S09 |
| D4 watermark keyed by actor, full:true, hook delivery counts as read, edits do not resurface | F0, S01, S02 |
| D5 one delivery query per actor, outside runs too, board hook, untrusted framing, Board cursor | F0, S02, S03 |
| D6 tree, supervisor routing, tier owner-only default single, snapshot per run, extend swarm runs | F0, S08 |
| D7 one DB_VERSION bump, no later DDL, fix positional inserts | F0 |
| D8 serial foundation pre-registering every seam, nextest green, deleted tests listed | P0, P1, P2, P3, F0, F1, F2 |
| D9 UI palette, dark, fonts, Harness and Account selects, Accounts and Orchestration settings, orchestrator role, decision card, Advanced, Swarms removed, search overlay, per-screen tests | F2, S08, S09, S10, S16, S12, S14 |
| D10 task numbers, wanted_role hint plus ADR note, next_role, branch, display status, named task threads | F0, S13, S14 |
| D11 specs, permission requests and rules, review/merge card, settings table | F0, S11, S15, S14 |
| D12 allowed directories as launch policy, silence sweeper | S03, S12, S17 |
| D13 version gates and fallbacks | S04, S05, S06, S07 |
| D14 branding stays Board | F2 |
| D15 planning agents do not edit the repo | F0 |
| A sidebar: Needs you count, channels with unread badges, Roles, Settings | F2 |
| A #leads Messages: day separators, root cards, reply summary, selected highlight, composer toolbar | S10 |
| A Thread pane with reply composer | S10 |
| A channel link card and request chips | S08 |
| A spec card with Open in editor | S11 |
| A Specs tab card grid | S11 |
| A Agents tab: Leads, Add a lead, People | S12 |
| A orchestrators in Agents tab | S12 |
| B Tasks List grouped by status | S13 |
| B Tasks Board kanban | S13 |
| B work channel Agents tab | S12 |
| B work channel Messages tab | S10 |
| C task detail breadcrumb, property panel, Threads list, empty state | S14 |
| C Review pane | S14 |
| C swarm receipts in task detail | S14 |
| D Needs you permission card | S15 |
| D Needs you review/merge card | S14 |
| D Needs you decision-request card | S08 |
| D Needs you list frame and empty state | F2 |
| E Roles list and editor, Harness and Account selects, effort, skills, delete confirm, empty states | S09 |
| E Settings Directories | S17 |
| E Settings Agents (silence minutes) | S12 |
| E Settings Accounts | S09 |
| E Settings Orchestration | S08 |
| E Settings Advanced: Sync, Access, Schemas, Watchers, Profiles | S16 |
| N channel tabs by channel kind, breadcrumb back target, side panes, cross-links | F2, S13, S14 |
| N search overlay | S10 |
| N server banner, autostart, and Settings › General › Server | S17 |

## Your answers (applied)

You answered the open questions on 2026-12-04, and then the client-server questions. `background/DECISIONS.md` records the answers, and the plan now builds all of them. No question is open.

- **Client-server desktop app.** You said: "We should have a client-server architecture for the desktop app". A per-user Board server is now the only process that opens board files, and it hosts the hub (contract 15, assumptions K1 to K17). The server phase P0 to P3 builds it before F0, S03 runs the hub inside it, and S17 puts it in the desktop app. Your three answers on its shape:
  - **Reach: local now, remote later.** Clients reach the server over a per-user socket (a named pipe on Windows). TLS, sign-in and a shared team server are designed for but not built; contract 15.14 lists what remote use still needs (K3).
  - **Clients: everything goes through the server.** The desktop app, the CLI, `board mcp`, `board hook`, the task and watcher runners, the sync connectors and REST (`board serve`) are all clients. Only the server opens board files (K1, K10, K11, contract rule 0.11).
  - **Lifetime: keep running.** Quitting the app leaves the server and its agents running, and the app reconnects when you reopen it. You stop them from inside the app: Settings › General › Server offers Stop agents, Stop server and Restart server, and a stopped server stays stopped until you press Start server (K5, K6, K7, K9, S17).
- **The app and empty allowed directories (old question 1).** You said: "the board app is a full desktop application, not something you run with the CLI like `board serve`; with no allowed directories set, no agents can launch until one is configured". The app starts its own server from the `board` program that ships beside it, so nobody runs a command (K17, P2, S17). With no allowed directories the hub launches nothing until you add one in Settings › Directories, which says so, and `board init` never adds one (K15, S03, S12, S17).
- **`board init` picker (old question 2).** On a terminal, `board init` shows a multi-select of Claude Code, Codex, OpenCode and Antigravity with each one's status. Found and already-set-up harnesses are checked. Checked harnesses get their MCP entry, hooks and skills (and the OpenCode plugin); unchecked ones are left untouched. A checked harness that is not on PATH gets what Board can write without its binary, plus a note to run `board init` again after installing it. `--yes`, `--only`, `--dry-run`, `--json` and runs without a terminal skip the picker and keep today's behaviour. F1 adds `dialoguer` for it. (F1, contract 8 and 5.3, S04 to S07)
- **Merge request withdrawal (old question 4).** F0 adds the `merge-withdrawal@1` record {task, reason} and its index. A lead posts it when review finds a problem after the merge request; the Needs you card goes away and task detail shows "Merge request withdrawn: <reason>". No column was needed, because the withdrawal is evidence like the merge request. `RosterMember` keeps no link fields; S12 adds `roster_links()` as planned. (F0, F1, S08, S13, S14)
- **Workers get `task_update` (old question 6).** Worker connections now see `task_update`. A worker may change only the branch and next role of a task it holds or is assigned; changing `wanted_role` gives `field_not_allowed`. Core enforces this, so the CLI gives the same answers. (F0, F1, S08, S13)
- **Accepted as planned (old questions 3 and 5).** Your answer 3 accepted the hub's lock file plus a 30 s heartbeat. The server has since replaced both: the hub runs exactly while the server hosts the board, and `board server status` reports it (assumption 28). Hub-launched Codex keeps running without Needs you permission prompts, Antigravity 1.5.12 to 1.5.15 keeps having no permission bridge, and no Codex app-server driver is planned. (contract 14.1, assumption 41)

## Known risks

- Harness facts not yet checked against real binaries: Claude `--setting-sources project,local` keeping `--settings`, the Claude CLI stream-json stdin envelope and messaging socket format; whether Codex passes `BOARD_WORKER` to hooks and how stable `codex queue` is; the OpenCode plugin API (documented for 2.4.x, 2.3.2 installed) and SSE status after reconnect; Antigravity workspace trust through `--settings` and ACP `sessionId` equal to the hook `conversationId`. Each adapter slice degrades with notes, and the check-in watchdog turns a silent MCP failure into a LaunchFailed card.
- **P0 is very large.** Its call registry covers about 229 client-facing core entry points, on top of the `Store`, the protocol, the client, the server and its lifecycle. The `calls!` macro keeps each entry to one line, the registry parity test checks every entry's parameter order against core, and every existing test must stay green unedited, so a gap shows up as a red gate rather than a silent change.
- F2 and S10 are the largest slices (UI frame and messaging restyle). S10 builds search last so an overrun only delays search.
- **Windows is not run in CI.** The Windows transport (a named pipe, with a token file for identity) is compiled and unit-tested, but CI is Ubuntu only, so it never runs there. Linux and macOS are the supported platforms.
- **Login-shell environment import.** When the app starts the server on Linux or macOS, the server merges the login shell's environment (`$SHELL -l -c 'env -0'`, 5 s timeout) so harness binaries and the variables accounts name are found. A failing or slow shell profile is logged and ignored, and agents may then not find their harness; Settings › General › Server shows the server's `PATH`.
- **A hook digest lost after the 5 s deadline stays unread.** A drain hook has 5 s in all. If the server claims a digest after the hook gave up, the digest is never injected or redelivered (at most once). Its messages stay unread, so `board_read` still returns them, but the agent is not told about them again (contract 3.4, 5.2).
- **Synchronous UI calls.** The app calls the server on its UI thread with a 5 s timeout, so a hung server can freeze the window for up to 5 s before the app shows it as down (K12).
- **Remote later has known gaps.** Remote use is designed for but not built. Many things are paths or processes on the server's machine today: backup and skill import, specs' repo root and Open in editor, allowed directories and worktrees, account homes and key variables, role skill folders, harness binaries and `PATH`, hub state, `--db` in `swarm add`'s command line, REST bound to 127.0.0.1, Windows peer identity, and the app's synchronous calls. Contract 15.14 lists them.
- Frozen foundation files cannot be edited by later slices. A defect or missing seam in a P0 to F2 file stops the slice that finds it; the orchestrator lands the fix as the foundation owner's patch and reruns its acceptance and the full gate (rule 0.15). That costs a pause in the wave, and a fix that changes a frozen signature also touches every slice that consumes it.
- Stop server pauses agents. A task lease that expires during the downtime gives the resumed agent `claim_lost`, as after a crash (K7).
- A worker that both receives hook deliveries and calls `swarm_wait` can see a run notification twice; the docs call `swarm_wait` a fallback.
- `request_launch`, `work_open` and the silence sweeper span several transactions. Each step is idempotent and a retry finishes the job; a crash between stall and reopen leaves the task claimed until its lease expires.
- The `board init` picker has no automated terminal test. Its decisions are pure functions with unit tests, and F1's acceptance includes a manual picker check.
