# Facts: board-mcp and board-cli (MCP, CLI, init, skills, hooks, supervision, tests)

Repo: `/home/tom/code/board` at commit `8bc4331`. All paths below are relative to the repo root unless they are absolute. Anything not read from a source is marked *inferred* or *unknown*.

## Summary

- **MCP server.** `board-mcp` is a hand-rolled, newline-delimited JSON-RPC server over stdio.
  - rmcp is used only for model types and schema helpers.
  - The server advertises only `{"tools":{}}` and never sends notifications from the server to the client.
- **Tool catalog.** One `tools!` macro table generates the input structs, the `Call` enum and `TOOLS`.
  - `Tool::offered` and `coordinator_tool` decide which tools a connection sees: default or `--full`, worker or coordinator.
  - `tools.rs::execute` is an exhaustive match, so adding a variant without a dispatch arm fails to compile.
- **Posting and reading.**
  - `board_post` already posts to a channel (as a new thread) or replies in a thread.
  - `board_read` has three forms (thread, run feed, channel/search) and writes no read state at all. That is what "never acknowledges" literally means.
- **Watermarks today.** The only per-reader positions are:
  - the swarm inbox ack cursor (one per run participant);
  - `channel_seen` and `activity_seen`, which only the UI uses.
  - No per-thread watermark exists.
- **`board init`.** It knows only Claude Code and Codex.
  - It never writes their config files itself. It runs `claude mcp add …` or `codex mcp add …` and then re-reads `~/.claude.json` or `$CODEX_HOME/config.toml` to verify.
  - Every other harness gets one generic printed line.
- **Hooks.** No `hook` command exists, and the repo contains no hook code.
  - The closest command is `board --worker RUN/NAME swarm wait --timeout 0s`. Its limits are listed in §19.
- **Supervision.** Reusable process-supervision code lives privately in `automation_cli/runner.rs`.
  - Docs and tool text repeatedly say that Board never launches or stops agent processes.

## MCP transport and protocol

1. **Transport.**
   - `serve_stdio_with_tools(board, actor, selector, toolset)` (`crates/board-mcp/src/stdio.rs:16-74`):
     - One stdin reader thread feeds `mpsc::sync_channel(8)`.
     - The event loop owns the `Board`, stdout and the task leases.
     - Frames are capped at 2 MiB (`stdio.rs:14, 83-111`).
   - At most one parked `swarm_wait` per connection. It is re-polled every 200 ms (`crates/board-mcp/src/tools/wait.rs:40-48`), and `notifications/cancelled` drops it (`router.rs:103-110`).
   - EOF ends the session.
   - The server only sends replies:
     - `initialize` returns `capabilities: {"tools":{}}`, `instructions` and `serverInfo.name = "board-mcp"`.
     - Supported protocol versions are `2025-11-25` and `2025-06-18` (`router.rs:121-133`).
   - rmcp is a dependency with only the `server` feature, used for `CallToolResult`, `Tool` and `schema_for_input/output` (`crates/board-mcp/Cargo.toml`, `catalog.rs:3-6`).
2. **Instructions.** `ActorContext::instructions()` (`router.rs:43-56`) builds different text for workers and coordinators.
   - It ends with "Use board_post …, board_read …, swarm_wait …, swarm_observe … Reading does not acknowledge a message."
   - The coordinator text says "Board never starts or stops their processes".
3. **Results.**
   - Success is wrapped by `CallToolResult::structured`; a non-object result is wrapped as `{"items": …}`.
   - Errors become `structured_error({code, message})` using `board_local::errors::classify` (`router.rs:68-88`).
   - Requests made before `initialize` get -32002 (`router.rs:136-138`). Unknown tools or tools outside the catalog get -32602 (`router.rs:145-156`).

## Tool catalog, toolsets and schemas

4. **Catalog macro.** `tools!` (`crates/board-mcp/src/tools/catalog.rs:93-113`) takes rows of the form `Ty, "name", "description", [required: Type,…], [optional: Type,…]`.
   - It generates:
     - an input struct with `deny_unknown_fields`;
     - optional fields as `Option` plus `"not":{"type":"null"}`;
     - one `Call` enum variant per row;
     - the `TOOLS` table.
   - The form `tools!(@input Ty, Ident)` reuses a hand-written type, which is how `BoardRead` uses `read::Read` (`catalog.rs:104, 140`).
   - There are 35 rows (`catalog.rs:115-149`).
   - Bounded argument types are declared with `bounded!` (`catalog.rs:18-43`), for example `Limit` 1..500, `Seconds` ≤300 and `Lease` 30..3600.
5. **Schemas.**
   - Input schemas come from `schema_for_input::<T>()` (schemars) (`catalog.rs:90-92`).
   - `publish()` then post-processes them (`catalog.rs:173-210`):
     - `board_post`: `oneOf` channel|reply_to, `dependentRequired` schema↔schema_data and run→reply_to, and an `allOf` of the built-in handoff, verification and decision schemas;
     - `swarm_start`: `oneOf`;
     - `worker_assignment`: `dependentRequired`;
     - `swarm_wait`: `not{ack & after}`;
     - `swarm_observe`: `not` rules.
   - Output schemas exist only for `tasks_plan` and `swarm_observe` (`catalog.rs:217-221`).
   - Calls are validated by a lazily built `jsonschema` validator first, then decoded with serde (`catalog.rs:57-71`).
6. **Toolset selection.**
   - `Toolset::{Board (default), Full}` (`crates/board-mcp/src/lib.rs:11-17`) is chosen with `board mcp [--full]` (`crates/board-cli/src/cli.rs:120-124`, `main.rs:493-505`).
   - `Tool::offered(set, worker)` (`catalog.rs:74-89`):
     - **Default:** `board_post`, `board_read`, `swarm_wait` and `swarm_observe` always. Add `worker_assignment` for a worker, or `swarm_start`, `swarm_add`, `swarm_stop` and `tasks_plan` for a non-worker.
     - **Full:** a worker gets everything except `coordinator_tool` (`catalog.rs:151-164`, 9 names). A non-worker gets everything except `worker_assignment`.
   - Resulting counts:

     | Connection | Tools |
     | --- | --- |
     | Default, coordinator | 8 |
     | Default, worker | 5 |
     | Full, coordinator | 34 |
     | Full, worker | 26 |

   - The catalog is cached per session in a `OnceCell` (`router.rs:38-41`).
   - The toolset controls discovery and dispatch, not authorization (`docs/MCP.md:48`).
7. **Places to edit to add an MCP tool.**
   - (a) A row in `tools!` (`catalog.rs:114-150`).
   - (b) The visibility match in `offered` (`catalog.rs:82-87`) and/or `coordinator_tool` (`catalog.rs:151-164`).
   - (c) Schema tweaks or an output schema in `publish` (`catalog.rs:173-221`).
   - (d) An arm in `execute` (`crates/board-mcp/src/tools.rs:104-348`). The match is exhaustive.
   - (e) If the tool blocks, special-case it in `router.rs:161-177` and model it on `Parked` (`tools/wait.rs`).
   - (f) If it should be advertised to agents, the instruction text (`router.rs:43-56`).
   - (g) The exact-set test pins (§24).
   - (h) The tool tables in `docs/MCP.md`.

## Identity binding

8. **How `board mcp` picks the actor.** `main.rs` resolves the actor before it serves:
   - **Worker.** `--worker RUN/NAME` (env `BOARD_WORKER`, `cli.rs:20-22`) calls `board.worker_binding(selector)`, which takes the actor from the roster row (`main.rs:461-467`; `crates/board-core/src/swarm.rs:309-330`). The selector grammar is `slug(≤64)/slug(≤24)` (`swarm.rs:153-158`).
   - **Credential.** Otherwise `BOARD_TOKEN` goes to `board.bind_env()`, which fixes the actor to the credential's actor (`crates/board-core/src/access.rs:625-631`). `--as` cannot override it (`main.rs:468-475`).
   - **Profile.** Otherwise `--as`/`BOARD_PROFILE` gives `"{person}/{profile}"`, where person is `BOARD_USER`, then `USER`, then `USERNAME`, then `"local"` (`main.rs:476-480`; `crates/board-core/src/local.rs:86-91`).
     - In a swarm context (the `Swarm` or `Mcp` command, `--worker`, or `BOARD_SWARM_RUN` set), profiles use the looser `agent_profile_name` grammar (`main.rs:417-447`; `local.rs:113-120`).
   - **Default run.** `serve_stdio_with_tools` re-binds the selector to set `session.worker` and `default_run`. A coordinator's `default_run` comes from `BOARD_SWARM_RUN` (`stdio.rs:22-30`).
   - **Tool arguments never select an actor** (`router.rs:7-8`). The test `protocol.rs:243-246` denies an `actor` argument.
   - **Worker actor name.** A worker's actor is always `{coordinator's person}/{name}` (`swarm.rs:530-531`).
   - **`cli_args`.** `swarm_add` returns `cli_args = ["--db", PATH, "--worker", "RUN/NAME"]` only to a trusted (owner) caller (`swarm.rs:537-541`).
   - **Database selection.** `--db`/`BOARD_DB`, then `--name`/`BOARD_NAME`, then the XDG default (`main.rs:413-416`; `local.rs:74-84`).

## Current semantics of `board_post`, `board_read` and `swarm_wait`

9. **`board_post`** (`catalog.rs:139`, `tools.rs:187-204`).
   - Arguments: `text` (required); optional `channel`, `reply_to`, `run`, `no_sync`, `schema` (NAME@VERSION) with `schema_data`, `idempotency_key` and `attachment_ids`.
   - Exactly one of `channel` or `reply_to` must be given, and `run` requires `reply_to`.
   - Routing:
     - `channel` calls `Board::post` and creates a new root. The channel is created implicitly (`core.rs:772`).
     - `reply_to` with `run` calls `swarm_post_to_thread`, which requires the thread to be linked to that run (`crates/board-core/src/swarm/feed.rs:200-207`).
     - `reply_to` alone calls `Board::reply`.
   - Every path goes through `publish_public_on` (`core.rs:580-595, 639`; `feed.rs:231-340`).
   - @mentions and coordination targets notify a run's roster only when the thread is linked to exactly one active run (`feed.rs:256-280, 316-329`). The code comment says: "A top-level channel post never belongs to a swarm just by proximity" (`feed.rs:257`).
   - The returned message carries `notified` and `suppressed`.
10. **`board_read`** (`crates/board-mcp/src/tools/read.rs:42-134`, `catalog.rs:140`) is an untagged union with `deny_unknown_fields`:
    - **Thread** `{target, text?, by?, mentions?, after?≥1, limit? 1..500}` calls `conversation_window(id, filter, Some(limit or 50))`.
      - It returns the root plus the newest N replies in chronological order.
      - When `after` is given, it must be a message in that thread (`crates/board-core/src/read.rs:319-386`, error `invalid_after` at :347).
    - **Run** `{run, kind? public|dm|addressed, worker?, after?≥0, limit?}` calls `swarm_read_filtered(after or 0, limit or 50, include_dms=true)` (`feed.rs:394-403`).
    - **Search** `{channel?, text?, by?, mentions?, after?≥0, limit?}` calls `messages_window` and returns a flat message list (`read.rs:390-438`).
      - With `after`, it reads ascending from that point. Without it, it returns the newest N, reversed into chronological order.
      - It returns `{snapshot, cursor, older, rows}`.
    - **"Never acknowledges" is literal.** None of the forms writes `channel_seen`, `activity_seen` or the swarm `last_read_cursor`; they only open read transactions.
    - **Cursor units.**
      - `after` filters on message IDs (`m.id>?`, `read.rs:206`).
      - A message ID is the `events` rowid of its `message.posted` event (`core.rs:774-779`), so message IDs and event cursors share one monotonic space.
      - The returned `cursor` is the event head, `max(events.cursor)` (`read.rs:570-575`). It can be larger than the last message ID returned.
11. **`swarm_wait`** (`catalog.rs:130, 205-206`; `router.rs:161-177`; `tools/wait.rs`; core `crates/board-core/src/swarm/wait.rs`).
    - Arguments: `run?`, `after?`, `ack?` and `timeout_seconds` 0..300 (default 90). `ack` and `after` cannot be combined.
    - Outcomes: `{status:"messages", cursor, notifications, messages, dms}`, `still_waiting` or `stopped` (`wait.rs:4-19`).
    - **Delivery does not consume.** Only an explicit `ack` advances the stored position, which is applied at the start of the next call (`wait.rs:21-22, 134-140, 298-324`).
      - Workers store it in `swarm_workers.last_read_cursor`; the coordinator uses `swarm_runs.coordinator_cursor`.
      - An unacknowledged batch replays, as shown by `crates/board-cli/tests/mcp_stdio/protocol.rs:371-384`.
    - **Only participants have an inbox.** That means the run operator ("coordinator") or a roster worker for this actor (`wait.rs:33-45, 204-229`).
    - **Batch rules.**
      - A batch holds at most 256 notifications (`wait.rs:266-268`).
      - A non-empty delivery requires Post permission (`wait.rs:269-275`).
      - The first real wait or the first delivered batch records the worker's check-in, known as first contact (`wait.rs:152-159`).
    - **What creates notifications** (`feed.rs`): @mentions and coordination targets on linked threads (`route_public` at :81-107), DMs (:373) and the coordinator's `budget_reached` system notice (:57-75).
      - Peer notifications are capped by `max_notifications`; notifications to the coordinator are exempt (`feed.rs:93-104`).
      - No notification exists for an actor outside a swarm run, for example a human and a lead talking in `#leads`.
12. **Other read-position stores.**
    - **`channel_seen(actor, channel, message)`** (`access.rs:29-31`; `crates/board-core/src/directory.rs:31-77`). It keeps the maximum, and only the UI calls it (`ui/src/state.rs:299, 317`).
    - **`activity_seen(actor, cursor)`** (`crates/board-core/src/feed.rs:282-330`). Callers are UI only: `ui/src/state/workspace.rs:243-244, 493` and `ui/src/state/files.rs:261`.
    - **Keys.** Both are keyed by `private_key(actor)`. For a scoped credential that key also hashes the credential's capabilities (`access.rs:254-264`).
    - **Watchers** are durable named subscriptions (`crates/board-core/src/automation/watchers.rs`): `next_event` peeks one event, and `ack_event`/`settle_delivery` acknowledge it (:696-720, :818).
    - No per-thread watermark exists. No per-actor "unread messages addressed to me" store exists outside swarm runs.

## CLI structure

13. **Structure.**
    - The CLI uses clap derive.
      - Global flags (`crates/board-cli/src/cli.rs:4-31`): `--db` (`BOARD_DB`), `--name`, `--as`, `--worker` (`BOARD_WORKER`), `--avatar` and `--json`.
      - The `Command` enum is at `cli.rs:95-316`.
      - Subcommand groups live in their own modules: `swarm_cli::Swarm`, `roles_cli::{Roles,Skills}`, `skill_install::Skill`, `access_cli::{Grants,Credentials}`, `sync_cli::{Sources,Sync,Inbox}`, and `automation_cli::Commands` (tasks and watchers, flattened in at `cli.rs:314-315`).
    - **Dispatch** is `main.rs::run` (`main.rs:383-906`):
      - `init`, `skill`, `conformance` and `commands` return before any database is opened (`:387-406`);
      - `inspect` spawns `board-ui` (`:317-344, 456-458`);
      - every other command goes through `Board::open`, `bind_env`, worker binding, and then an exhaustive match (`:459-904`).
    - **`accepts_worker`** (`main.rs:346-381`) is an allowlist. Any command missing from it fails with `swarm_coordinator_required` when `--worker`/`BOARD_WORKER` is set (`:384-386`).
    - **`commands`** prints the clap tree as JSON (`:396-405`).
    - **Errors.** With `--json`, errors go to stderr as JSON. Exit code is 2 for Invalid and 1 otherwise; `RunExit` carries the child's exit code (`:908-938`).
14. **Adding a subcommand such as `board hook`.** Touch:
    - the `Command` enum (`cli.rs:95-316`);
    - a `mod` line (`main.rs:1-10`);
    - either the match arm (`main.rs:485-904`) or the early-return block (`:387-406`) if it must not open the database;
    - `accepts_worker` (`:346-381`) if it must work while `BOARD_WORKER` is set, which is required inside a worker session;
    - `in_swarm` (`:417-419`) if it needs the agent profile grammar.

    `tests/processes.rs:367-397` asserts that `schedule`, `schedules` and `worker` are not commands, so those names are unavailable.

## `board init`, harness configuration and skills

15. **Detection and registration** (`crates/board-cli/src/init.rs`, `init/config.rs`, `init/probe.rs`).
    - **Harnesses and flags.** The `Harness` enum is `{Codex, Claude}` (`init.rs:13-31`). Flags: `--dry-run`, `--only codex,claude` and `--board-bin` (`:32-43`).
    - **Detection.** A harness is detected when an executable named `codex` or `claude` sits in an absolute `PATH` directory (`config.rs:136-153`; `init.rs:162-166`).
    - **Probe (non-dry runs).** `probe::verify` runs `<exe> mcp` in a temporary directory (`probe.rs:60-102`):
      - It removes every `BOARD_*` variable and sets `BOARD_DB=tmp/probe.sqlite3` and `BOARD_USER=init-check`.
      - It sends `initialize`, `notifications/initialized` and `tools/list`.
      - It requires `serverInfo.name=="board-mcp"` and a `swarm_start` tool with an object input schema.
      - Limits are 15 s and 1 MiB (`probe.rs:13-49`).
    - **Registration check** (`config.rs:104-117`).
      - Codex: `$CODEX_HOME/config.toml` or `~/.codex/config.toml`, table `[mcp_servers.board]`, parsed with toml_edit (`config.rs:31-66`).
      - Claude: `$CLAUDE_CONFIG_DIR/.claude.json` or else `~/.claude.json`, which sits beside `.claude/`, not inside it. Key `mcpServers.board` (`config.rs:67-103, 107-115`).
      - An entry counts as **Same** only when all of these hold (`config.rs:22-30, 49-60, 87-97`):
        - `command == exe`;
        - `args` is exactly `["mcp"]` or `["mcp","--full"]`;
        - there are no extra keys (Codex allows command, args, enabled, env and env_vars; Claude allows command, args, type and env);
        - env is empty, `enabled` is not false, and `type` is stdio.
      - Anything else is **Conflict**, and init replaces nothing (`init.rs:91-96`).
    - **When the entry is missing**, Board does not write the harness's config itself. It runs the harness's own CLI from the scratch directory (`init.rs:101-139`):
      - `codex mcp add board -- <exe> mcp`, or
      - `claude mcp add --scope user --transport stdio board -- <exe> mcp`, with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` and `DISABLE_AUTOUPDATER=1`.
      - It then re-reads the config and requires Same (`:140-143`) before installing the skill (`:149`).
    - **Binary check.** `installed_path` refuses a Cargo `target/{debug,release}` binary unless `--board-bin` is given (`config.rs:154-182`).
16. **Output of init.**
    - **JSON** (`init.rs:50-73, 186-192`): `{ok, dry_run, server_verified, harnesses:[…], manual:{…}}`.
      - Each harness entry has `name`, `detected`, `registration`, `skill`, `skill_path`, `verified` and an optional `error`.
      - `registration` is one of `not-installed`, `unchanged`, `registered`, `would-register` or `needs-attention`.
      - `skill` is one of `not-installed`, `unchanged`, `customized`, `would-upgrade`, `would-install`, `installed` or `upgraded`.
      - `manual` is `{transport:"stdio", command, args:["mcp"], skill:"board skill install path --dest <user-skills-directory>"}`.
    - **Text** (`init.rs:193-235`) prints, in order:
      - "Board MCP server: verified over stdio (swarm_start available).";
      - one line per detected harness;
      - "No client was configured; …" when nothing was detected;
      - **"Other harnesses: register stdio command "<exe>" with arguments ["mcp"]. Install the coordinator skill with: board skill install path --dest <user-skills-directory>"**;
      - "Open a new coding chat and invoke board-swarm. …".
    - Init exits non-zero if any harness needs attention.
    - **No support for other harnesses.** OpenCode, Antigravity, Gemini and Cursor have no code anywhere under `crates/`. The only references are prose in `docs/MCP.md:3` and `docs/ANTIGRAVITY-SWARM-RESEARCH.md` (`grep -rniI "opencode|antigravity|gemini|\bagy\b" crates docs scripts README.md ui/src`).
17. **`skill_install.rs`.**
    - One skill, `assets/board-swarm-SKILL.md` (17 lines), is embedded with `include_str!` (`skill_install.rs:10`).
    - Command: `board skill install {claude|codex|path} [--dest DIR]` (`:14-29`).
    - Destinations (`:104-115`); the file lands at `<root>/board-swarm/SKILL.md`:
      - Claude: `$CLAUDE_CONFIG_DIR/skills`, else `~/.claude/skills`.
      - Codex: `~/.agents/skills`. This does **not** use `CODEX_HOME`.
      - `path`: requires `--dest`.
    - **Receipt.** Install appends `\n<!-- board-installed-sha256: <sha256(body)> -->\n` (`:11, 62-65`).
    - **States** (`:67-99, 128-133`): Missing, Current, Previous (the receipt hash matches the body) or Custom.
      - The file counts as Custom if it is over 64 KiB, is not UTF-8, its directory holds extra files, or the receipt doesn't match.
    - **Upgrade.** Only Previous is upgraded to Current, using a staged temporary directory, a rename and `persist_noclobber`, so a concurrent edit is never overwritten (`:162-197`).
    - A Custom skill makes `skill install` fail (`:210-214`).
    - No worker, lead or orchestrator skill exists.
18. **What the bundled skill tells the coordinator** (`crates/board-cli/assets/board-swarm-SKILL.md:1-17`).
    - **Roles.** The harness launches agents; Board only records.
    - **Setup.** Decide ownership and scope. Use a stable slug with `swarm_start` (goal plus thread_id or channel). Use `tasks_plan` for tracked prerequisites.
    - **Workers.** Call `swarm_add` per worker; it returns a selector. Launch through the harness.
      - A dedicated worker MCP calls `worker_assignment`.
      - On a shared connection the worker uses `board <cli_args> swarm assignment`.
    - **Review in the thread.** Use `board_post(reply_to)`. Handoffs are `handoff@1` answered by `verification@1`; human decisions are `decision-request@1` and `decision-resolution@1`. Never relay through the coordinator.
    - **Reading.** Use `board_read(target)` or `board_read(run)`, and `swarm_wait` followed by `ack`. On reconnect, call `swarm_observe`.
    - **Closing.** Close on evidence and call `swarm_stop`.
    - **Not mentioned:** a `#leads` channel, lead or orchestrator tiers, when to create channels, or how to escalate to the human (beyond `decision-request@1`).

## Hooks and notification delivery (R5)

19. **No purpose-built hook command exists.** No hook code exists in `crates/`, `docs/`, `scripts/` or the README (`grep -rniI hook`; the only hits are signal-hook, webhook and test helpers).
    - **Closest: `board --worker RUN/NAME --json swarm wait --timeout 0s [--ack C]`** (`crates/board-cli/src/swarm_cli.rs:735-760`; core `wait.rs:65-86`).
      - A zero timeout means the first poll counts as timed out, so the command returns at once with messages, `still_waiting` or `stopped`.
      - Limits:
        - It needs a run and a roster identity.
        - It replays until acknowledged, and the ack applies at the start of the *next* call, so a stateless hook can't deliver and ack in one call.
        - A non-empty delivery requires Post and triggers the first-contact check-in.
        - It installs SIGINT/SIGTERM handlers (`swarm_cli.rs:345-405`).
      - Tests: `tests/swarm_cli.rs:264-300` and `tests/mcp_stdio/protocol.rs:371-384`.
    - **Other candidates:**
      - `board wait` and `board tail` (`main.rs:244-315`) follow the event log from a given cursor but store no position.
      - `board watchers next NAME [--wait D]` with `watchers ack NAME CURSOR` (`automation_cli.rs:709-760`) has durable per-event acknowledgment, but returns one event per call.
        - Watcher names are the global `watchers.name` key for trusted local callers (no `BOARD_TOKEN`).
        - For credential-scoped callers they are scoped per (bound actor, name) through `watcher_registry`, with an internal `@uuid` key (`crates/board-core/src/automation/watchers.rs:73-75, 182-193, 342-369`).
      - `board swarm read` has no watermark.
    - **Unused probes.** The public read-only probes `Board::swarm_poll_wait` and `swarm_wait_target` (`wait.rs:200-238`) have no CLI or MCP caller; only core tests use them (`grep -rn swarm_poll_wait crates ui`).
20. **What a `board hook <event>` would need from core.** *Inferred* from the facts above.
    - A per-actor pending-notification query that also covers mentions outside swarm runs, for example `#leads`. Inboxes exist only for run participants (§11).
    - A durable watermark, with an atomic "deliver and mark" or a separate mark step.
      - The existing public API can deliver and then ack in-process with two `swarm_inbox_wait` calls (the second with `ack=Some(cursor)`), but not atomically (`wait.rs:87-113`).
      - Reusable pieces: the `mentions(message_id, handle)` table (`core.rs:21`), `Filter{mentions, after}` (`read.rs:9-33, 206`), and the private-position pattern of `channel_seen`/`activity_seen` (`directory.rs:31-77`).
    - Compact text output.
    - A fast `Board::open` (`core.rs:292`). Its latency is *unknown*; it was not measured.
    - On the CLI side:
      - a `Command` variant;
      - an entry in `accepts_worker`;
      - identity inherited from the harness process environment (`BOARD_WORKER`, `BOARD_PROFILE`, `BOARD_TOKEN`). That hook subprocesses inherit this environment is *inferred*.

## Long-running and supervision code (R2 launcher)

21. **`crates/board-cli/src/automation_cli/runner.rs`.**
    - **`Job(Child)`** (`:31-52`). The child runs in its own process group (`process_group(0)`). Stopping or dropping a `Job` sends SIGKILL to the whole group.
    - **`Interrupt`** (`:54-88`). SIGINT and SIGTERM set an atomic flag through `signal_hook_registry`.
    - **`start()`** (`:90-135`):
      - scrubs `BOARD_REQUEST_TOKEN`, `BOARD_CLAIM_*`, `BOARD_CALLBACK_TOKEN` and `BOARD_DELIVERY_RECEIPT`;
      - sets `BOARD_DB`, `BOARD_USER` and `BOARD_PROFILE` from the actor;
      - with `--json`, sends the child's stdout to stderr.
    - **`run()`** (`:138-215`) is a 50 ms supervision loop. It renews the task lease every lease/3 and completes or fails the task when the child exits (`board tasks run ID -- CMD`).
    - **`watch()`** (`:218-313`) leases watcher events, pipes the event JSON to the handler's stdin and settles it (`board watchers run NAME -- CMD`).
    - **Visibility.** Everything here is `pub(super)` or private.
    - **Missing:** PTY handling, restart or backoff policy, log capture, and support for several concurrent children.
    - `swarm_cli.rs:345-386` (`WaitSignals`) duplicates `Interrupt`.
22. **Design statements against Board launching processes** (would need revisiting for a launcher):
    - `router.rs:47` and `catalog.rs:115` ("Does not launch workers");
    - `docs/AGENT-ROLES.md:10, 92, 94, 118`;
    - `docs/MCP.md:97`;
    - `context.md:62, 96`;
    - `docs/ANTIGRAVITY-SWARM-RESEARCH.md` ("No vendor executable … process supervisor is needed").

## Tests (what pins what)

23. **Test layout.**
    - All MCP tests are integration tests in `crates/board-cli/tests/mcp_stdio/` (one target: `main.rs` plus `client.rs`, `protocol.rs` and `worker_identity.rs`). They spawn `env!("CARGO_BIN_EXE_board")`.
    - `crates/board-mcp` has no tests (`grep #[test] crates/board-mcp/src` returns nothing).
    - The `Client` helper (`client.rs:10-93`) speaks newline-delimited JSON-RPC with a 10 s read timeout. Its `initialize` **asserts `capabilities == {"tools":{}}`** (`client.rs:68`), so adding resources, prompts or logging capabilities breaks every MCP test.
    - CI (`.github/workflows/ci.yml`) runs:
      - `cargo fmt --check` (:43);
      - `cargo clippy --workspace --all-targets -D warnings` (:46);
      - `cargo nextest run --locked --workspace` (:49);
      - doc tests (:52).

      `.config/nextest.toml` exists.
    - Two scripts are not referenced by `ci.yml` (`grep 'scripts/|smoke_init'`):
      - `scripts/swarm_handoff.py:51-125` drives `board_post`, `board_read` and `swarm_wait` (ack and replay) over MCP;
      - `packaging/smoke_init.py` pins init dry-run output.
24. **Catalog pins.**
    - `protocol.rs:44-114` checks the **exact default sets** for the coordinator (8) and a worker (5), and that tools absent from that catalog return -32602:
      - `swarm_post` and `tasks_create`, which exist only in `--full`;
      - `board_reply`, which is absent from every catalog (`protocol.rs:88`);
      - `tasks_claim`.
    - `protocol.rs:117-157` checks the **exact accepted and rejected `board_read` argument forms**, for example `{}` is valid, `{"worker":…}` is invalid, and `target` with `after` must be in the thread.
    - `protocol.rs:160-248` checks the **exact sorted full catalog (34 names)**, and that every schema except `board_read` has `additionalProperties:false`.
    - `mcp_stdio/main.rs:84-88` requires `tasks_plan`, `swarm_observe`, `board_post` and `board_read` in the default catalog, and `tasks_claim` absent.
    - The init probe requires `swarm_start` in the default coordinator catalog (`crates/board-cli/src/init/probe.rs:87-99`; test `tests/init.rs:205-227`).
    - Other MCP behavior pins:
      - `protocol.rs:338-404` (wait and cancellation under lock contention);
      - `protocol.rs:569-641` (`board_post` and run reads);
      - `protocol.rs:870-1010` (live wakeups and restart replay).
25. **Init pins.**
    - `tests/init.rs:69-92` uses fake shell harnesses that assert the exact argv `mcp add board --` and `mcp add --scope user --transport stdio board --`.
    - `tests/init.rs:113-136` checks the JSON fields and the text substrings "verified over stdio", "No client was configured", "Other harnesses: register stdio command" and "Open a new coding chat", and that nothing is written under `.codex`, `.claude`, `.claude.json` or `.agents` when no harness is present.
    - `tests/init.rs:154-201` checks repeated init, a customized skill, and foreign or disabled registrations (`enabled=false`, `cwd`, `disabled_tools`, `url`), which must be neither run nor replaced.
    - `tests/init_upgrade.rs:95-118` checks that `["mcp","--full"]` is accepted and `["mcp","--queue"]` conflicts. `:121-180` checks receipt upgrades and that custom bundles are left alone.
    - `packaging/smoke_init.py:20-25` checks that a dry run reports `manual.args == ["mcp"]` and writes nothing to home.
    - Other tests:
      - `tests/delegation.rs` covers REST/CLI grants, credentials and `conformance` (:578), not MCP or init.
      - `tests/swarm_cli.rs` covers the CLI wait/ack loop (:239-300) and interrupted waits (:461-478).
      - `tests/task_runner.rs:196-423` covers the supervisor and watcher handlers.
      - `src/conformance.rs` is an operator smoke test on a disposable database.

## Other context

26. **board-api** has no swarm or MCP code. Its "inbox" is the connector sync inbox (`crates/board-api/src/catalog.rs:16`, `sources.rs:245`). The only thing the CLI shares with it is `board discovery`, which calls `board_api::discovery_document()` (`main.rs:506-509`).
27. **Harness binaries on this machine** (`command -v claude codex opencode antigravity agy gemini board; readlink -f`):

    | Binary | Location |
    | --- | --- |
    | `claude` | mise wrapper |
    | `codex` | mise wrapper |
    | `opencode` | mise shim |
    | `agy` | `/nix/store/j1gknvbi4gfkjcf6glqqp8w7ams4azrn-antigravity-cli-1.5.12/bin/agy` (Antigravity CLI 1.5.12; matches `docs/ANTIGRAVITY-SWARM-RESEARCH.md`) |
    | `board` | `/home/tom/.local/bin/board` |

    There is no `gemini` and no `antigravity` on `PATH`. The hook formats of these harnesses were not examined here; they belong to the other fact files.
28. **`docs/ANTIGRAVITY-SWARM-RESEARCH.md` (2026-11-21) is partly stale against the code.**
    - It says the handshake sends no instructions, but `router.rs:43-56` sends them now.
    - It names a `board_reply` tool, which is absent from the current catalog; `protocol.rs:88` asserts -32602 for it.
    - It counts 36/35/28 tools at `cf8c989`. The current code has 35 rows, 34 in the full coordinator catalog and 26 in the full worker catalog.
29. **No setting for orchestration tiers.**
    - There is no board-wide settings table for a single-tier versus two-tier toggle. The only settings tables are `composer_settings` (`crates/board-core/src/drafts.rs:52`) and `sync_settings` (`crates/board-core/src/sources/mod.rs:256`).
    - A run has one `coordinator_actor` and up to 128 workers (`swarm.rs:548`).
    - The only tiering in MCP is the binary worker versus non-worker gate (`catalog.rs:74-89, 151-164`).
    - No concept of a lead, an orchestrator or nested runs exists.

## Hotspots (files any MCP or CLI feature touches)

| Path | Lines | Why |
| --- | --- | --- |
| /home/tom/code/board/crates/board-mcp/src/tools/catalog.rs | 227 | tool table, visibility, schema post-processing |
| /home/tom/code/board/crates/board-mcp/src/tools.rs | 349 | exhaustive `execute` dispatch |
| /home/tom/code/board/crates/board-mcp/src/tools/read.rs | 134 | `board_read` union; where unread/full semantics would go |
| /home/tom/code/board/crates/board-mcp/src/router.rs | 185 | initialize/instructions/capabilities, parking |
| /home/tom/code/board/crates/board-mcp/src/stdio.rs | 111 | session construction, `BOARD_SWARM_RUN` |
| /home/tom/code/board/crates/board-mcp/src/tools/wait.rs | 49 | parked wait poller |
| /home/tom/code/board/crates/board-cli/src/main.rs | 938 | dispatch, identity, `accepts_worker` |
| /home/tom/code/board/crates/board-cli/src/cli.rs | 346 | the `Command` enum |
| /home/tom/code/board/crates/board-cli/src/init.rs | 240 | Harness enum, configure, report |
| /home/tom/code/board/crates/board-cli/src/init/config.rs | 182 | per-harness config readers, strict Same/Conflict |
| /home/tom/code/board/crates/board-cli/src/init/probe.rs | 102 | MCP handshake probe pinning `swarm_start` |
| /home/tom/code/board/crates/board-cli/src/skill_install.rs | 237 | skill destinations, receipt |
| /home/tom/code/board/crates/board-cli/assets/board-swarm-SKILL.md | 17 | only bundled agent instructions |
| /home/tom/code/board/crates/board-cli/src/swarm_cli.rs | 777 | swarm CLI incl. wait/ack, signals |
| /home/tom/code/board/crates/board-cli/src/automation_cli/runner.rs | 313 | supervision primitives |
| /home/tom/code/board/crates/board-cli/tests/mcp_stdio/protocol.rs | 1133 | exact catalog pins |
| /home/tom/code/board/crates/board-cli/tests/mcp_stdio/client.rs | 93 | capabilities pin |
| /home/tom/code/board/crates/board-cli/tests/init.rs | 227 | init argv/text pins |
| /home/tom/code/board/crates/board-cli/tests/init_upgrade.rs | 180 | args/receipt pins |
| /home/tom/code/board/crates/board-core/src/swarm/wait.rs | 371 | inbox, ack watermark |
| /home/tom/code/board/crates/board-core/src/swarm/feed.rs | 551 | notification creation/routing |
| /home/tom/code/board/crates/board-core/src/read.rs | 576 | thread/channel windows, `after` semantics |
| /home/tom/code/board/docs/MCP.md | 97 | tool docs |

## Implications (requirement → forced change, not a plan)

- **R3 (post/read tools).** `board_post` already covers posting to a channel or a thread.
  - A channel read today returns a flat list (the Search form), not threads.
  - Any new form or argument must be added to every variant of the untagged `Read` union and to the exact-form test.
  - Paths: `crates/board-mcp/src/tools/read.rs`, `catalog.rs`, `tests/mcp_stdio/protocol.rs:117-157`.
- **R4 (watermark unless full).** This needs a new durable per-actor read position, per thread and/or per channel, plus write calls from `board_read`.
  - Today `board_read` is strictly read-only, and the docs, instructions and glossary say "Reading never acknowledges".
  - The thread form rejects an `after` that isn't in the thread.
  - The changes reach core read paths, the MCP read tool, the instruction text, `docs/MCP.md` and `context.md:81, 94`.
- **R5 (hooks).**
  - Needs a new CLI subcommand (`cli.rs`, `main.rs` match, `accepts_worker`).
  - Needs a core query for pending notifications per actor that covers non-swarm mentions, since swarm inboxes exist only for run participants.
  - Needs per-harness hook registration in init (`init.rs`, `init/config.rs`).
- **R2 (four harnesses).**
  - The `Harness` enum, detection, the `configure` argv, `config::registration` readers, and `skill_install::Target` and destinations all hard-code two harnesses.
  - The `init` tests pin the exact argv and the generic "Other harnesses" text.
  - A worker-bound registration under the name `board` (extra env or args) would count as Conflict under the current strict matcher.
- **R6/R7 (leads, orchestrator, tiers).**
  - Visibility is a binary worker versus coordinator gate.
  - The bundled skill is coordinator-only.
  - No settings store exists.
  - Paths: `catalog.rs:74-89, 151-164`, `router.rs:43-56`, `assets/board-swarm-SKILL.md`, `skill_install.rs`.
- **R8 (vertical slices).** Several shared files serialize work, so parallel slices must agree on who edits them:
  - `catalog.rs` (one macro table), `tools.rs` (one exhaustive match), `main.rs`/`cli.rs` (one enum and one match);
  - `tests/mcp_stdio/protocol.rs` (exact-set lists), `client.rs:68` (capabilities);
  - `init.rs` with `tests/init.rs`.

## Open questions

- Which hook events and formats each harness supports (Claude Code, Codex, OpenCode, Antigravity `agy`), and whether a hook subprocess inherits `BOARD_WORKER`/`BOARD_PROFILE` from the harness's environment. Not examined in this area.
- Should the R4 watermark be per actor across all channels and threads, or per actor within a run? Should `board_read` advance it on every read (contradicting the "Reading never acknowledges" contract), or should a separate acknowledgment be added?
- Should human↔lead traffic in `#leads` go through swarm runs (inbox and budget semantics) or through a new non-swarm addressed-notification store? Today a top-level channel post never notifies anyone.
- Does a launcher or supervisor contradict the documented "Board never starts processes" boundary? If so, should that boundary change, or should the launcher live outside Board's core?
- How long does `Board::open` take on a large database, given that a hook runs on every prompt? Unknown.
