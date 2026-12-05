# Harness facts: OpenCode

**Installed:** `opencode v2.3.2` (`@opencode/cli` 2.3.2 under mise, binary `~/.local/share/mise/installs/opencode/latest/node_modules/.mise/@opencode+cli@2.3.2/node_modules/@opencode/cli/bin/opencode.exe`). The official repository is now `github.com/anomalyco/opencode` (package.json `repository`).

**Version skew:** `npm view @opencode/cli dist-tags` reports `latest: 2.4.5`. The public docs and `https://opencode.ai/docs/openapi.json` describe the current 2.4.x line. Confidence labels below:

- **verified_locally:** the fact is in `--help` output or the 2.3.2 binary strings.
- **documented:** the fact comes from the docs and so describes 2.4.x.
- **inferred:** reasoning, not a source.

OpenCode **V2 is a rewrite**. A shared background server (default `127.0.0.1:49374`) owns sessions, config, credentials, MCP connections, permissions and tool execution, and every CLI or TUI is a client of it (https://opencode.ai/docs/cli/ "Background service"). V1 docs, V1 plugin hooks and the V1 `opencode attach` flow no longer apply.

## Matrix

### 1. MCP registration (verified_locally + documented)

**Where servers are registered**

- Servers go under `mcp.servers.<name>`, for example `{type:"local", command:[...], environment:{K:V}, cwd, disabled, codemode, timeout:{startup,catalog,execution}, protocol:"auto"|"legacy"|"2026-07-28", pool}`. Sources: https://opencode.ai/docs/mcp-servers/ and the openapi `Mcp.LocalConfigEncoded` schema.
- Global config lives in `~/.config/opencode/opencode.json(c)`. Project config is `opencode.json(c)` or `.opencode/opencode.json(c)`, merged from the farthest ancestor to the closest, and `.opencode` wins. There is also a managed `/etc/opencode` (https://opencode.ai/docs/config/).
- CLI: `opencode mcp add <name> [--global] [--env K=V] -- <cmd...>` writes to project config unless `--global` is given (`opencode mcp add --help`). `opencode mcp list` shows status.
- `--help` lists no flags for `codemode` or `protocol`.

**Per-launch config**

- `opencode run` has no MCP or config flag (`opencode run --help`).
- The server process reads `OPENCODE_CONFIG` (file), `OPENCODE_CONFIG_CONTENT` (inline JSON) and `OPENCODE_CONFIG_DIR` (binary strings: `file:process.env.OPENCODE_CONFIG, content:process.env.OPENCODE_CONFIG_CONTENT`). None of the three is in the docs.
- A launcher's environment reaches only a private server. The CI docs say to "use standalone mode so the private server receives it" (https://opencode.ai/docs/cli/commands/).

**Process model, which decides per-worker identity**

- MCP processes belong to the server, with one connection per directory per server, not per session. `pool:true` shares a connection across directories (https://opencode.ai/docs/mcp-servers/ "Shared connections").
- Each tool call carries `params._meta["ai.opencode/sessionID"]` (docs "Context"; present in the 2.3.2 binary).
- Board binds identity once per MCP process (`crates/board-mcp/src/stdio.rs:22-29`) and never reads `_meta`.

**Ways to give each worker its own `board --worker RUN/NAME mcp`**

- (a) **One directory or worktree per worker.** Put `.opencode/opencode.jsonc` in it with `command:["board","--worker","RUN/NAME","mcp"]`. This works with the shared service today.
- (b) **One server per worker.** Run `opencode serve` or `--standalone` with `OPENCODE_CONFIG_CONTENT`. A `run --standalone` server exits with the run, which leaves nothing to wake later.
- (c) **One shared Board MCP that maps `_meta` sessionID to a worker.** This needs a Board change.

**Recommended server settings**

- Set `codemode:false`. Otherwise tools are reached only through the `execute` JS tool and are named `board_<tool>` (https://opencode.ai/docs/tools/).
- Set `protocol:"legacy"`. Board answers only `initialize` for 2025-11-25 and 2025-06-18 (`crates/board-mcp/src/router.rs:121-131`) and returns `-32002` for any method before `initialize`, which includes OpenCode's `server/discover` probe. Whether OpenCode's fallback accepts that error is unknown.

### 2. Context injection (documented; names verified in the binary)

V2 plugins are `export default Plugin.define({ id, setup(ctx) })` (https://opencode.ai/docs/build/plugins/server/). They load from `~/.config/opencode/plugins/` and `.opencode/plugins/`, or from config `plugins` (https://opencode.ai/docs/plugins/). The ways to inject text:

- **`ctx.session.hook("context", e => e.system.push({type:"text",text}))`**
  - Runs before every agent-loop model call, including continuations driven by tool calls.
  - It can also edit `messages`, `tools` and `options`.
  - Changes apply to that call only and are not persisted.
  - The `compaction`, `generate` and `title` hooks are separate.
- **`ctx.session.hook("prompt", draft => ...)`**
  - Runs at user-prompt admission and can mutate `prompt.text`, `files` and `skills`, plus `delivery` (`steer` or `queue`).
  - It does not run for synthetic messages.
- **`ctx.tool.hook("execute.after", e => e.result = ...)`** rewrites a tool result after each tool call.
- **Keyed instruction entries**
  - Plugin: `ctx.session.instructions.entry.put({sessionID,key,value})`. HTTP: `PUT /api/experimental/session/{id}/instructions/entries/{key}`.
  - They render as durable `<context key="...">` blocks.
  - Updates are "announced at the next step boundary without queuing a message turn".
- **Synthetic message**
  - Plugin: `ctx.session.synthetic`. HTTP: `POST /api/session/{id}/synthetic`. See idle_wake.
- **MCP server instructions** go into the system prompt as `<mcp_instructions>`. They are dropped if every tool is denied.

V1 hooks (`chat.message`, `experimental.chat.system.transform`, the `event` hook) do not run in V2 (https://opencode.ai/docs/build/plugins/migrate-v1/). There is no dedicated session-start hook; use `context`, instruction entries, or the `session.created` event. No size limit is documented (unknown).

### 3. Stop continuation (documented; the absence is inferred)

- No V2 hook can veto the end of a turn. The V1 `experimental.compaction.autocontinue` has "no direct V2 hook" (migrate-v1).
- Emulate it by subscribing to `session.execution.succeeded`, `session.idle` or `session.status` (plugin `ctx.event.subscribe` or `GET /api/event`), then sending `session.synthetic` or `prompt`. That starts a new run.
- Loop prevention is up to the caller:
  - An idempotent `id` on synthetic or prompt: "Sending the same ID again returns the original item" (openapi).
  - Agent `steps` caps model steps.
  - `interrupt({resume:false})` stops a run.

### 4. Idle wake, the key question (verified_locally + documented)

**Yes.** The server owns sessions, so any client can wake an idle session, with or without a TUI attached.

**Synthetic message: `POST /api/session/{id}/synthetic`**

- Body: `{text, description?, id?, metadata?, delivery?: "steer"|"queue", resume?: bool}`.
- Openapi: "Add a message the model reads as user input but the user didn't type, such as a notification. Starts the agent unless resume is false or the session has a staged revert."
- The route and payload are in the 2.3.2 binary.
- `steer` delivers "before the agent's next model call, even mid-work". `queue` waits for the current work to finish.
- `resume:false` parks the item in the session inbox until the next run.

**Other routes**

- `POST /api/session/{id}/prompt` does the same for a user message.
- `PATCH /api/session/{id}/inbox/{inboxID} {delivery:"steer"}` "wakes session execution".
- `POST /api/experimental/session/{id}/wait` waits until the session is idle. Events: `session.execution.started|succeeded|failed|interrupted`.
- Read replies with `GET /api/session/{id}/message`.

**Reaching the server**

- The `opencode api` CLI calls the running service and handles auth for you: `opencode api session.synthetic --param sessionID=ses_… --data '{"text":"…"}'` (`opencode api --help`, docs cli/commands).
- A dedicated `opencode serve` uses HTTP Basic auth as `opencode:$OPENCODE_PASSWORD` (https://opencode.ai/docs/cli/web/).
- Plugins call `ctx.session.synthetic` or `prompt` in-process.
- An attached TUI or desktop app shows the woken turn, since it is just a client.

**MCP Events push (secondary)**

- OpenCode speaks the `io.modelcontextprotocol/events` extension: `events/list` plus `events/stream` push, with `notifications/events/*`. It also has a `watch_mcp_event` tool ("Wake this session when an MCP server sends an event, such as a finished job or a new message") and event automations.
- In 2.3.2 this is gated by `experimental.mcp_events`, and automations by `experimental.automations` (binary: "Event automations require experimental.mcp_events"). It became default in 2.4.0 (changelog https://opencode.ai/changelog).
- It requires MCP revision 2026-07-28 (https://modelcontextprotocol.io/extensions/events/overview), and Board supports neither that revision nor the extension (`router.rs:122,130`).
- A watch must be created by the model from a tool call in a local session: "a session ID over HTTP is not a watch authorization" (openapi `experimental.automation.create`).

**Limits and unknowns**

- The session must live on a running server. A `run --standalone` private server exits with the run, although the session stays in the SQLite DB.
- It is unknown whether a wake reloads a location unloaded by `experimental.location_idle_timeout` (default 60 minutes; docs config).
- There is no documented way for a non-OpenCode client to read the shared service's password (`opencode service set password` sets it). Use `opencode api`, or run a Board-owned `serve` with `OPENCODE_PASSWORD`.
- `GET /api/event` is "volatile": no replay, and a slow consumer fails the stream.

### 5. Headless launch (verified_locally)

**Flags of `opencode run [message...]`**

| Flag | Purpose |
| --- | --- |
| `-s, --session ID` | "Session ID to continue, or to create if it does not exist" |
| `-c, --continue` | Continue the last session |
| `--fork` | Fork the session before continuing |
| `-w, --worktree [name]` | Start in a new git worktree |
| `-m, --model provider/model#variant` | Model, with an optional variant |
| `--agent` | Agent ID |
| `--format default\|json` | `json` is NDJSON; its event schema is unknown |
| `-f, --file` | Attach a file |
| `--title` | Session title |
| `--archived` | Keep the session out of lists |
| `--thinking` | Show thinking blocks |
| `--auto` | "Auto-approve permissions that are not explicitly denied"; hidden aliases `--yolo` and `--dangerously-skip-permissions` in the binary |
| `--standalone`, `--server URL` | Private server, or a specific server |
| `--log-level`, `--print-logs` | Logging |

**What has no flag**

- **cwd.** `run` has no directory argument; only top-level `opencode [directory]` does. Set the process cwd (inferred).
- **System prompt or appended instructions.** Use `--agent` with an agent whose body or `system` is the prompt, `AGENTS.md`, config `instructions`, `OPENCODE_CONFIG_CONTENT` (standalone only), or API instruction entries.
- **MCP config.** See row 1.
- **Effort.** Only through the model `#variant`.

**Getting the session ID**

- Pass a Board-minted ID with `--session` (schema `Session.ID` pattern `^ses`; caller-minted IDs untested).
- Or run `opencode session list --format json`.
- Or skip the CLI. `POST /api/session` takes `{id?, parentID?, title?, agent?, model:{providerID,id,variant?}, location:{directory}, metadata?, permissions?}`, and the ID is idempotent. Then call `POST …/prompt`, which returns once the message is queued.

**Other entry points**

- `opencode serve [--hostname --port --cors]` runs a foreground server.
- `opencode acp` runs an ACP server over stdio.

### 6. Resume with new input (verified_locally)

- `opencode run --session <id> "msg"`, with `--fork` to branch or `--continue` for the most recent session.
- `opencode mini --session <id> --prompt …`, or the top-level `opencode --session <id> --prompt …`.
- HTTP: `POST /api/session/{id}/prompt` or `/synthetic` (see row 4).

### 7. Auth and multiple accounts (documented; env names verified)

**Storage**

- Credentials live in the server's SQLite DB, `~/.local/share/opencode/opencode.db` (`opencode debug paths` output). `OPENCODE_DB` and `XDG_DATA_HOME` move it.
- A legacy `auth.json` is imported once (https://opencode.ai/docs/cli/providers/).

**Commands and accounts**

- Commands: `opencode auth login|list|logout|switch|export|import` (`opencode auth --help`).
- Each login is a saved account and the newest becomes active.
- `auth switch <integration> <label>` changes the active account for the whole server.

**Subscription sign-ins**

- ChatGPT Plus or Pro, through the OpenAI provider's "Sign in with ChatGPT".
- **Claude Agent**, which drives the local Claude Code login and its plan (Claude Code ≥2.1.248; `OPENCODE_CLAUDE_PATH`).
- GitHub Copilot device OAuth.
- OpenCode Go.

**API keys** go in through `auth login --method key`, or as an env var on the server process: `opencode service set env ANTHROPIC_API_KEY …` for the shared service, or on the launcher for `--standalone`.

**Running accounts concurrently**

- Different providers run side by side in one server, because each session picks its own model.
- **Two accounts of the same provider:**
  - Claude Agent `settings.configDir`, per model or provider (for example a model `sonnet-2` with `configDir ~/.claude-2`), or a list of folders for rotation. This is **2.4.0+ and not in 2.3.2** (https://opencode.ai/docs/claude-agent, changelog).
  - Otherwise use separate servers with separate DBs (`OPENCODE_DB` or `XDG_DATA_HOME` on a second `serve` or `--standalone`). This is inferred.
- `OPENCODE_CONFIG_DIR` moves config only, not credentials.

### 8. Permission interception (documented; routes and hook verified in the binary)

**Rules and defaults**

- Rules are ordered `{action, resource, effect: allow|ask|deny}` and the last match wins.
- The **default base policy allows everything** except `.env` reads (https://opencode.ai/docs/permissions/).
- Session-scoped rules are set through `session.create` or `update` `permissions`.

**In-process hook**

- `ctx.permission.hook("evaluate", e => { e.effect = "allow"|"ask"|"deny"; e.message = … })`.
- It runs for allow and ask outcomes, not for a configured deny.
- Event fields: `sessionID, agent?, action, resources[], metadata?, source?{type:"tool",messageID,id}`.

**External approver**

- Event `permission.asked` carries `{id, sessionID, action, resources, save?, metadata?, source?, message?}` (openapi schema), via `GET /api/event?types=permission.asked`.
- Pending requests are listed at `GET /api/permission/request` and `GET /api/session/{id}/permission`.
- Answer with `POST /api/session/{id}/permission/{requestID}/reply {decision:"once"|"always"|"reject", message?}`. Then `permission.replied` fires.
- `always` saves project-scoped allow patterns.
- `reject` also rejects the other pending requests from the same step (changelog 2.3.1).

**Agent questions**

- The `question` tool shows up as forms.
- Events `form.created`, `form.replied` and `form.cancelled`.
- Answer with `POST /api/session/{id}/form/{formID}/reply`.

**`--auto`**

- In the TUI, auto-accept is client-side: the client replies `decision:"once"` to pending requests (binary).
- Inferred: `--auto` approvals stop once that client detaches.

### 9. Identity in hook payloads (documented; shell env and `_meta` verified)

**What OpenCode exposes**

- Plugin `ctx.location` is `{directory, workspaceID?, project{id,directory,canonical}}`, which is the plugin's own location.
- Session hooks get `sessionID`, `agent` and `model`. Tool executors get `sessionID`, `messageID`, `agent` and `id`.
- Events carry `sessionID`; for example the `session.execution.succeeded` data is `{sessionID}` only.
- `Session.Info` has an opaque `metadata` that child sessions inherit, plus `parentID`, `agent`, `location` and `permissions`.
- MCP calls carry `_meta["ai.opencode/sessionID"]`.
- Shell commands run by the agent get `AGENT=1 OPENCODE=1 AI_AGENT=opencode OPENCODE_SESSION_ID=<id>` (binary).
- There is no transcript path; history lives in SQLite (`opencode session export`).
- Plugins run inside the shared server, so process env (such as `HERDR_PANE_ID`) is not per session.

**What Board can use**

- Stamp `metadata:{board_worker:"RUN/NAME"}` at `session.create`.
- Set per-session shell env with `PUT /api/session/{id}/environment {variables:{BOARD_WORKER:…}}` or `ctx.shell.hook("create.before")`.

### 10. Model and effort selection (verified + documented)

- `-m provider/model#variant`. Variants come from the model catalog; `low`, `high` and `max` are not universal, and an unknown variant is an error (https://opencode.ai/docs/models/).
- For Claude Agent, effort levels are variants, for example `claude-agent/opus#high`.
- Config: `model`, or agent `model` as a string or `{providerID, model, variant}`.
- API: `Model.Ref {providerID,id,variant}`, plus `POST /api/session/{id}/model` to switch.
- A plugin `context` hook can set `options.reasoningEffort` scoped to a `providerID`.
- `opencode models` lists the models.

### 11. Skills and instructions (documented)

**Instruction files**

- Global `~/.config/opencode/AGENTS.md`, plus each `AGENTS.md` from the workspace up toward home or the project root. Nested files load when the agent reads into that area.
- `CLAUDE.md` is the fallback in any directory without `AGENTS.md`, and `~/.claude/CLAUDE.md` is the fallback when there is no global `AGENTS.md` (2.3.1+). `OPENCODE_DISABLE_CLAUDE_CODE(_PROMPT)` turns this off.
- Config `instructions` adds files, globs or URLs.

**Skills**

- `SKILL.md` folders in `~/.config/opencode/skills`, `~/.claude/skills` and `~/.agents/skills` (global), and in `.opencode/skills`, `.claude/skills` and `.agents/skills` (project).
- Board already installs to `~/.claude/skills` and `~/.agents/skills` (`crates/board-cli/src/skill_install.rs:106-107`), so OpenCode should pick those up through its compatibility paths.

**Other**

- Agents load from `~/.config/opencode/agents/*.md` and `.opencode/agents/*.md`.
- GEMINI.md is not mentioned (unknown).

### 12. Native subagents and worktrees (verified + documented)

**Subagents**

- The `subagent` tool starts child sessions for agents with `mode: subagent|all`.
- Children **always run in the background**. The parent receives `<subagent>` / `<background-result kind="subagent">` and is woken when a child goes idle.
- Depth defaults to 1 (`experimental.subagent_depth`), and the `subagent` permission is checked per agent ID.
- Children share the server's per-directory MCP connection, so they have no per-child MCP config. Identity is available only through the child's `sessionID` or inherited metadata.
- There is no "team" construct.

**Worktrees**

- `opencode run -w [name]`.
- Tools `opencode.worktree_create`, `opencode.worktree_list` and `opencode.worktree_remove`, plus `session_move`.
- SDK and plugin `worktree.*` APIs.

## Integration recommendation

### Notifications (R5)

**Main path: synthetic messages**

- Board posts one synthetic message per Board message, to the worker's session:
  `opencode api session.synthetic --param sessionID=<ses> --data '{"id":"msg_board_<msgid>","text":"<one-line notice + 'board read <thread>'>","description":"Board: #chan","delivery":"queue"}'`
- Or post to a Board-owned `serve` with Basic auth.
- Use `delivery:"steer"` for urgent items. The deterministic `id` makes retries idempotent. Leave `resume` at the default so an idle session wakes.
- Board keeps the `worker → sessionID` map from launch.

**Ambient channel**

- A keyed instruction entry `board-unread` updated with unread counts. It never starts a turn.
- Or a Board V2 plugin `context` hook that adds an unread digest to each model call.

**MCP Events**

- Wait until Board's MCP speaks revision 2026-07-28 with the events extension. Even then the wake depends on the model choosing to create a watch.

### Launching workers (R2)

Do not use `--standalone`: the session must outlive the launch so it can be woken.

**Option 1: API**

- Use a long-lived server: the shared service, or a per-swarm `opencode serve --port N` with `OPENCODE_PASSWORD`.
- `POST /api/session {id:"ses_<board>", agent:"board-worker", model:{…}, location:{directory:<worktree>}, metadata:{board_worker:"RUN/NAME"}, permissions:[…]}`.
- `PUT …/environment {variables:{BOARD_WORKER:"RUN/NAME"}}`.
- `POST …/prompt {text:<brief>}`.

**Option 2: CLI**

`cd <worktree> && opencode run --session ses_<board> --agent board-worker -m <provider/model#variant> --title RUN/NAME --format json "<brief>"`

**MCP identity**

- Today: a per-worktree `.opencode/opencode.jsonc` with `board --worker RUN/NAME mcp`.
- Better: Board MCP resolves identity per call from `_meta["ai.opencode/sessionID"]`, which also covers subagents and shared directories.

### Permission bridge ("Needs you")

- Board keeps a `GET /api/event?types=permission.asked,permission.replied,form.created,form.replied,form.cancelled` stream open. Because the stream is volatile, it reconciles with `GET /api/permission/request` and the form lists on reconnect.
- It maps `sessionID` to a worker and posts a Needs-you item carrying the action, resources and message.
- The human's choice goes back as `POST /api/session/{sid}/permission/{rid}/reply {decision:"once"|"always"|"reject", message}`.
- `permission.replied` clears the item.
- Because OpenCode allows everything by default, Board must ship `ask` rules (agent `permissions`) for whatever it wants gated.
- Optionally, a Board V2 plugin's `permission.hook("evaluate")` can force `ask` or `deny` by worker role.

### `board init` for OpenCode

- Add `Harness::OpenCode` to `crates/board-cli/src/init.rs:14-31`. Detect `opencode` on PATH and require V2 (`opencode --version` ≥ 2.3).
- Register the server with `opencode mcp add board --global -- <board_bin> mcp`. Then make sure the global `opencode.jsonc` entry has `"codemode": false` and `"protocol": "legacy"`; the CLI has no flags for these. Verify with `opencode mcp list`.
- Skills: OpenCode reads the `~/.agents/skills` and `~/.claude/skills` installs; optionally also install to `~/.config/opencode/skills`.
- Optionally install:
  - A V2 plugin directory at `~/.config/opencode/plugins/board/`.
  - `board-lead`, `board-orchestrator` and `board-worker` agents in `~/.config/opencode/agents/`.
  - An allow rule for `board_*`.
- On 2.3.2 only, MCP Events also needs `experimental.mcp_events` and `experimental.automations`.
- Never touch credentials.

## Risks

1. **Version skew.**
   - Installed 2.3.2 against npm latest 2.4.5; the docs and openapi track 2.4.x.
   - Not in 2.3.2: Claude Agent `configDir` (2.4.0), default-on MCP Events and automations (2.4.0), and plugin `ctx.experimental.automation` (2.4.1).
   - Releases ship several times a week, and many endpoints are marked `experimental`.
2. **V1 plugins are inert in V2.** The installed herdr plugin (`~/.config/opencode/plugins/herdr-agent-state.js`) exports V1 `server()` hooks (`chat.message`, `event`) and an empty V2 `setup(){}`, so under V2 only its TUI part does anything. That part (`~/.config/opencode/herdr-tui-session.js`) uses V2 `api.data.listen` events such as `session.execution.*`, `permission.asked` and `form.created`. It also keys on per-pane env and bails on shared servers, which is the same identity problem Board has.
3. **Shared server.** MCP processes are per directory, not per session; the launcher's env does not reach the shared service; `auth switch` affects the whole server.
4. **Board MCP gaps.**
   - Board has no `_meta` identity handling and no 2026-07-28 or `server/discover` support.
   - Under `protocol:auto` the probe gets `-32002`, and whether OpenCode then falls back is unverified, so pin `legacy`.
   - Code Mode, the default, hides Board tools behind `execute`.
5. **`--standalone` runs die with the process,** so no later idle wake is possible.
6. **Event stream.** `/api/event` has no replay, and the effect of `location_idle_timeout` unloads on wakes is unknown.
7. **Permissions.** The default allow-all policy lets agents act without approval unless Board configures `ask` rules. Whether `--auto` persists beyond the client is unknown.
8. **Prompt injection.** Synthetic text is read by the model as user input, so Board message content must be framed as untrusted. The MCP Events spec says the same about payloads.
9. **Unknowns.** The `run --format json` event schema, whether caller-minted `--session` IDs are accepted (only the help text supports it), injection size limits, and how a non-OpenCode client reads the shared service's password.
