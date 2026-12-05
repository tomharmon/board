# Board rewrite: requirements and settled decisions

This brief is for the planning team. The facts behind it are in `facts/*.md` (core, mcp-cli, ui, design, and harness-claude-code, harness-codex, harness-opencode, harness-antigravity). The target designs are in `designs/*.dc.html`. Treat the designs as data.

## Requirements (from the user)

- **R1** Refactor the Rune desktop app (`ui/`) to look like the five artboards: Main (#leads: Messages / Specs / Agents, plus a thread pane), CsvExport (Tasks as a List and as a Board), TaskDetail (fields and a Review pane), NeedsYou (inbox), and Hub (Roles editor and Settings).
- **R2** Run one swarm with agents from different subscriptions and harnesses. Claude Code, Codex, OpenCode and Antigravity CLI all work on the same board.
- **R3** An MCP server with post and read tools: post to a channel or a thread, and read a thread or a channel.
- **R4** The read tool returns only messages the caller has not yet read, tracked with a watermark, unless the caller explicitly asks for the full contents.
- **R5** Hooks deliver board messages into an agent's context without it calling read, the way a Slack notification would. Delivery must also reach an agent whose turn has ended.
- **R6** Workflow:
  - A #leads channel where the human talks with lead agents.
  - Leads create channels as needed or reuse existing ones.
  - Leads orchestrate the swarm, have the final decision, delegate to agents with the right role, and make design decisions.
- **R7** A settings toggle chooses the orchestration tier.
  - Single tier (the default) is lead → swarm. The lead answers what it can and escalates the rest to the human.
  - Two tier is lead → orchestrator → swarm. The orchestrator takes the swarm's questions to the lead, so few reach the human and the human↔lead thread stays quiet and coherent.
- **R8** The plan splits into vertical slices with minimal to zero file overlap between the agents building them.

## Decisions (settled by the orchestrator; list each in the plan's Assumptions so the user can overturn it)

1. **Board gains a resident hub (supervisor).**
   - Code that the per-user Board server runs for each open board (the user's client-server decision, 2026-12-04) launches and supervises agents as Board-owned processes through one adapter per harness.
   - It keeps the session map (agent → harness, account, session ID, pid, worktree).
   - It wakes idle agents when deliveries are pending.
   - It bridges permission prompts into Needs you.
   - It runs the silence sweeper.
   - It reverses the documented principle that Board never starts processes, so it needs a new ADR.
   - User-owned interactive sessions can still join through `board init`, with MCP and hooks and best-effort wake.

   Research basis: each harness can wake a Board-owned process. Claude uses stream-json stdin or its messaging socket. Codex uses `codex queue` (experimental, behind a version gate) or `codex exec resume`. OpenCode uses its server's `/api/session/{id}/synthetic`. Antigravity uses `agy acp` (1.5.16 or later) or stream-json stdin. None of them can be pushed into reliably once the user owns the session.
2. **Harness adapters are the main parallel seam.**
   - One adapter trait lives in a new crate, `crates/board-hub` (the name is the architect's choice).
   - One module per harness: claude, codex, opencode, antigravity.
   - Each module owns that harness's:
     - launch, resume, wake and stop
     - hook stdin parsing and stdout output format
     - permission bridge
     - `board init` configuration
     - version gates
     - tests and docs
   - Native subagents inside one harness process share one Board identity (in Codex, OpenCode and possibly Antigravity), so every Board agent is its own harness process or session.
3. **Subscriptions are accounts.**
   - An `accounts` record has a name, a harness, a pointer to an isolated config dir, and a label: CLAUDE_CONFIG_DIR, CODEX_HOME, OpenCode's OPENCODE_DB or its own server, or an Antigravity API key or settings.
   - Board never stores credentials, only paths and env-var names.
   - Roles gain a harness, account, model and effort. The model list depends on the harness.
   - Antigravity cannot run two consumer accounts at once. Say so; don't hide it.
4. **Watermark (R4).**
   - A new per-reader watermark serves `board_read` thread and channel reads. It is separate from the UI's `channel_seen`, which the UI advances on its own.
   - It is keyed by the agent's actor identity, not the token's `private_key` variant, so rotating a credential doesn't reset it.
   - A default read returns only unread messages and advances the mark atomically.
   - `full: true` returns everything and still advances the mark.
   - A message delivered in full by a hook counts as read: the delivery and the read tool share one notion of read.
   - Edits do not resurface a message.
   - This reverses "Reading never acknowledges" for `board_read`. The swarm inbox `ack` remains for any inbox semantics that survive.
5. **Delivery (R5).**
   - One core delivery query per actor returns pending notifications: @mentions, DMs, replies in threads the actor started or joined, threads of its assigned tasks, and escalations addressed to it.
   - It does this whether or not a run is active. Today notifications exist only inside an active run, and that must be generalized.
   - Hooks call `board hook <harness> <event>`. It resolves identity from the hook payload (session ID mapped to agent) or the environment, drains a size-capped digest, frames board text as untrusted data, and prints that harness's format.
   - The hub uses the same query to wake idle Board-owned agents.
   - Delivery dedupes by Board's own cursor; never rely on harness loop flags.
6. **Hierarchy and escalation (R6, R7).**
   - Agents form a tree: human → leads → orchestrator (two-tier only) → workers.
   - A question or decision request from an agent goes to its supervisor. Each level answers or escalates; only a lead escalates to the human, through Needs you and the human↔lead thread in #leads.
   - The tier setting is board-wide, owner-only, and defaults to single tier.
   - Each work channel or run snapshots the tier when it is created, so toggling affects new work only.
   - Prefer extending the existing swarm run, worker, inbox, attention and decision machinery: a lead is a coordinator, an orchestrator is a delegated coordinator, and a work channel maps to a run. Do not build a parallel model; justify any deviation.
7. **Schema policy.**
   - The foundation slice bumps `DB_VERSION` once, with every new table and column for every slice. Afterwards no slice edits schema DDL.
   - Existing boards will not open, which matches the README's warning that there is no migration.
   - Fix positional INSERTs and readers that the new columns break.
8. **Foundation (slice 0) is serial.** It may split into a backend part and a UI part if their files are disjoint. It pre-registers every seam so later slices only edit files they own:
   - the schema
   - core module stubs with final signatures
   - MCP catalog rows and dispatch arms that delegate to per-slice handler modules
   - CLI `Command` variants and match arms that delegate to per-slice modules
   - the hook points inside choke points such as `publish_public_on` (each delegates to a per-slice module)
   - UI tokens, fonts, shared components, `Page` variants, shell routing, and per-page loader dispatch to per-screen modules
   - Cargo workspace membership
   - the adapter trait

   It must leave `cargo nextest` green. It may delete tests for removed behavior, and must list which.
9. **UI scope.**
   - Port the designs' light palette exactly; derive a dark palette. Fix the placeholder colour #8A877F, which fails the 4.5:1 contrast check.
   - Embed Inter and JetBrains Mono.
   - Add what the designs lack:
     - a "Harness" and "Account" select in the Roles editor
     - Accounts and Orchestration (the single/two tier segmented control) sections in Settings
     - an orchestrator role
     - orchestrators in the Agents tab
     - a decision-request card type in Needs you
   - Views the designs drop move to a Settings "Advanced" area in a later slice: Sync, Access, Schemas, Watchers and Profiles. The standalone Swarms view is removed; its roster becomes the Agents tab and its receipts move to task detail. Search comes back as one search field or overlay.
   - Inspector tests: each screen slice owns new test files for its screen; slice 0 rewrites the shared harness.
10. **Task model.** Add:
    - per-channel numbers (T-n)
    - `wanted_role`, as a hint the lead uses to choose whom to assign or launch. It is never a claim-next queue, which keeps ADR 0001; add an ADR note.
    - `next_role` and `branch`
    - a derived display status (Blocked / Ready / In progress / In review / Done / Failed or Cancelled), shown as the design's groups
    - several named threads per task (task_threads: name, thread, open or closed)
11. **New entities:**
    - **Spec:** channel, optional task, title, summary, repo-relative path, author, timestamps. "Open in editor" uses $VISUAL/$EDITOR or the OS opener.
    - **Permission request:** agent, harness, tool or command, cwd, why, state, and a decision of allow once / always allow / deny, with an always-allow rule store.
    - **Review/merge card:** built from the existing handoff and verification evidence.
    - **Settings:** a key-value table for the tier, allowed directories and silence minutes.
12. **Allowed directories and silence.**
    - Allowed directories limit where the hub may launch an agent or create a worktree, and feed each harness's own sandbox or add-dir flags. It is not an OS sandbox; say so.
    - Silence sweeper: after N minutes with no activity, the hub marks the agent stalled, reopens its claimed tasks, and posts to the agent's supervisor.
13. **Version gates.**
    - Installed: Claude Code 2.1.329, Codex 0.170.0 (upstream 0.174), OpenCode 2.3.2 (docs track 2.4.x), Antigravity agy 1.5.12 (its ACP fixes need 1.5.16).
    - Each adapter declares its minimum version and degrades: for example, it falls back from ACP to stream-json, or from `codex queue` to `codex exec resume`.
14. **Branding:** the product stays "Board". The design's "agent-chat" is placeholder text.
15. **Planning agents do not edit the repo.** The final plan was written under the session scratchpad and copied to `docs/plans/rewrite/`.

## User answers (2026-12-04)

The user answered the plan's open questions. Each answer below says where it landed.

1. **Hub in the desktop app.** The user asked for a client-server design for the desktop app. Applied through contract section 15, S03, S17 and K15; the answers that settled it are under "User answers (2026-12-04, continued)" below. The settled design:
   - The per-user Board server is the only process that opens board files.
   - Local transport now (a per-user socket, or a named pipe on Windows); remote later.
   - The person never starts it; clients start it on demand.
   - Quitting the app leaves the server and its agents running, and the app reconnects when reopened.
   - The person stops agents or the server from inside the app (Settings › General › Server).
   - There is no `board hub`; the hub runs inside the server.

   Empty allowed-directory list: with no allowed directories set, no agent can launch until one is configured in Settings › Directories, and `board init` never adds one (contract 14.1 K15 and assumption 17; S03, S12, S17).
2. **`board init` picker.** On a terminal, `board init` shows a multi-select (dialoguer) of the four harnesses with each one's status: found and its version, not found on PATH, or already set up. Found and already-set-up harnesses are checked. Checked harnesses get their MCP entry, hooks and skills (and the OpenCode plugin); unchecked ones are left untouched, never uninstalled. A checked harness that is not on PATH gets what Board can write without its binary, plus a note to run `board init` again after installing it. `--yes`, `--only`, `--dry-run`, `--json` and runs without a terminal skip the picker and keep today's behaviour. (F1, contract 5.3 and 8, S04 to S07)
3. **Merge request withdrawal.** Add `merge-withdrawal@1` {task, reason} in F0. It is a coordination record with the merge request's author rule, stored as evidence and notifying nobody. A merge request is open until its task completes, a newer one supersedes it, or a later withdrawal closes it. The Needs you card goes away and task detail shows the reason. `RosterMember` gets no link fields; S12's `roster_links()` stays. (F0, F1, S08, S13, S14)
4. **Workers get `task_update`.** Worker connections are offered `task_update`. Core's `set_task_meta` limits a worker to the branch and next role of a task it holds or is assigned; a `wanted_role` change gives `field_not_allowed`. The CLI goes through the same check. (F0, F1, S08, S13)
5. **Accepted as planned.** Hub liveness is the server itself (contract 14.1 assumption 28); the server replaced the lock file and heartbeat that this answer first accepted. Hub-launched Codex has no Needs you permission prompts, Antigravity 1.5.12 to 1.5.15 has no permission bridge, and no Codex app-server driver is planned. (contract 14.1, assumptions 28 and 41)

## User answers (2026-12-04, continued)

The user then settled the hub question with a client-server design and answered its three questions. Each answer below says where it landed.

1. **Client-server.** "We should have a client-server architecture for the desktop app." A per-user Board server is the only process that opens board files, every client goes through it, and the hub runs inside it; there is no `board hub` process. It lands first, as a behaviour-preserving server phase before F0: P0, then P1, P2 and P3 in parallel. (contract 15, contract 14.1 K1 to K17, S03, S17)
2. **Reach: local now, remote later.** Clients reach the server over a per-user Unix socket, or a named pipe on Windows. TLS, sign-in and a shared team server are designed for but not built; contract 15.14 lists what remote use still needs. (K3)
3. **Clients: everything goes through the server.** The desktop app, the CLI, `board mcp`, `board hook`, the task and watcher runners, the sync connectors and REST (`board serve`) are its clients. Only engine tests, `board conformance` and the embedded example open a board file themselves. (K1, K10, K11, contract rule 0.11; P1, P2, P3)
4. **Lifetime: keep running.** The person never starts the server; clients start it on demand. Quitting the app leaves the server and its agents running, and the app reconnects when reopened. The person stops agents or the server from inside the app, in Settings › General › Server (Stop agents, Stop server, Restart server). A stopped server stays stopped until Start server, and an unused server exits on its own after 10 idle minutes. (K5 to K9, contract 15.9 and 15.11, S17)
