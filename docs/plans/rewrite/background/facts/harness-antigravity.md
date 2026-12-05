# Harness facts: Google Antigravity CLI (`agy`)

Checked 2026-12-04. Installed: `agy` **1.5.12** (`agy --version`), binary
`/nix/store/j1gknvbi4gfkjcf6glqqp8w7ams4azrn-antigravity-cli-1.5.12/bin/agy`.
Public docs describe **1.5.16** (released 2026-11-24, https://antigravity.google/docs/changelog), so some documented features are newer than the installed binary. Version gates are marked below.
This builds on `docs/ANTIGRAVITY-SWARM-RESEARCH.md` (native swarm files, tools and coexistence), which is not repeated here.
No model session was started. Commands run: `--help` for every subcommand, `agy models`, `agy agents` (empty output), `agy agentapi --help`, one `agy agentapi get-conversation-metadata 00000000-0000-0000-0000-000000000000` probe, and `strings` on the binary.
Confidence labels: **verified_locally** (installed binary or help output), **documented** (official docs), **inferred**, **unknown**.

## Version gates (installed 1.5.12 vs docs 1.5.16)

| Feature | Version | Effect on 1.5.12 |
|---|---|---|
| `-r` / `--resume` aliases | 1.5.16 | Use `--conversation <id>` |
| `~/.agents/skills` discovery | 1.5.16 | Board's Codex skill target (`crates/board-cli/src/skill_install.rs:107`) is **not** read by agy 1.5.12 |
| `agy conversations list/clean/compact` | after 1.5.12 | Missing from `agy --help`; zero hits in the binary strings |
| Fix that stops agents self-starting a native `/swarm` | 1.5.13 | 1.5.12 may start a native swarm without being asked (quota burn) |
| ACP fixes: cwd (1.5.13), turn ending early around background work (1.5.15), 60 s stall on subagent permission prompts (1.5.16) | 1.5.13 to 1.5.16 | ACP is usable on 1.5.12 but has these bugs. Require **≥ 1.5.16** for an ACP bridge |
| Hook `hookEventName`/`cwd`/`toolCall.id` (1.5.4); Stop `continuationActive` (1.5.6); plugin-hook `PLUGIN_ROOT`/`PLUGIN_DATA` (1.5.3) | ≤ 1.5.12 | Present |

## Matrix

### 1. mcp_registration (documented + verified_locally)
- **CLI:** `agy mcp add [-e KEY=v] [-H 'K: V'] [-t stdio|http] <name> <cmdOrUrl> [args...]`, plus `remove`, `list`, `enable` and `disable` (`agy mcp add --help`). Flags must come before `<name>`, and `--` precedes args that start with `-`. There is **no scope flag**. The docs pair the CLI and `/mcp` with the global file, so the target file is inferred to be global.
- **Files:**
  - global `~/.gemini/config/mcp_config.json`
  - workspace `<ws>/.agents/mcp_config.json`
  - plugin `<plugin>/mcp_config.json`

  Format: `{"mcpServers":{"board":{"command":"/abs/board","args":["mcp"],"env":{},"cwd":"/abs","disabled":false,"enabledTools":[],"disabledTools":[],"tools":{"board_post":{"eager":true}},"timeoutSeconds":180}}}`.
  If two files use the same name, "the server that is already running keeps it" (https://antigravity.google/docs/mcp, https://antigravity.google/docs/settings).
- **Local state:** `~/.gemini/config/mcp_config.json` is **0 bytes**, so there is no Board entry yet (`wc -c`). `board init` must handle an empty file.
- **Tool loading:** loading is lazy by default. The system prompt lists only tool names, the agent reads the schema file under `~/.gemini/antigravity-cli/mcp/<server>/`, and it calls the tool through `call_mcp_tool{ServerName,ToolName,Arguments}`. Setting `"eager": true` on a tool registers it as `mcp_<server>_<tool>` (https://antigravity.google/docs/mcp#tool-loading-lazy-vs-eager).
- **Approval:** MCP tools default to **Ask**. Rules take the form `mcp(board/*)`.
- **Notifications:** the only server notification honored is `notifications/tools/list_changed`. Sampling, elicitation and resource subscriptions are not documented.
- **`agy mcp add` overwrites:** the command is described as "Add or update". `board init` must read the file first so it keeps its rule of never replacing a differing entry (`crates/board-cli/src/init.rs:91-95`).
- **Per-launch identity:** `agy --help` has **no MCP-config flag**, and settings.json (and therefore `--settings`) has no MCP key. The options are:
  - (a) **Environment inheritance:** launch with `BOARD_WORKER=RUN/NAME agy …` and a global `board mcp` entry. Board reads that variable through clap's `env = "BOARD_WORKER"` (`crates/board-cli/src/cli.rs:21`), and `board mcp` passes `args.worker` (`crates/board-cli/src/main.rs:493-503`). That stdio servers inherit agy's environment appears only in embedded plugin-migration text ("drop it, and the server inherits X from the environment"; `strings agy`), so this is **inferred**. Each agy process gets one identity, and the native subagents and swarm workers inside it share the same MCP process.
  - (b) **ACP** `session/new {cwd, mcpServers:[{name,command,args,env}]}` sets the MCP servers per session (**documented**). ACP requires stdio support (https://agentclientprotocol.com/protocol/session-setup). The agy 1.5.9 changelog fixes "the ACP client passes an MCP server whose name contains spaces", and `--process-per-session` is "Required for HTTP MCP servers that your editor configures" (https://antigravity.google/docs/ide/extensions/acp).
    - Whether the "already running server keeps the name" rule also applies to a server passed through ACP is **unknown**. If it does, a per-session server named `board` would lose to a global `board` that has no worker identity.
    - To avoid the clash, give the per-session server a distinct name such as `board-w` with a matching `mcp(board-w/*)` rule, or also set `BOARD_WORKER` in the `agy acp` process environment.
  - (c) A **per-worktree `.agents/mcp_config.json`** using a unique name such as `board-<worker>`, never `board` if a global `board` exists. A workspace must be trusted: the binary has the string "Skipping customization %s because the workspace environment is untrusted", and the setting is `trustedWorkspaces`.
  - (d) A **custom agent** file whose frontmatter `mcpServers` gives a per-agent MCP server, selected with `--agent <name>`. This is documented for subagents. Whether it applies when the agent runs as the main agent is **unknown** (https://antigravity.google/docs/subagents).

### 2. context_injection_hooks (documented)
- **Files:**
  - workspace `.agents/hooks.json`
  - global `~/.gemini/config/hooks.json`
  - plugin `hooks.json`

  A `hooks` key in `settings.json` is kept but never loaded. The file is a map of named hooks to events, and each hook can set `"enabled": false`. Handlers take `{type:"command", command, timeout}` with a **default timeout of 30 s**. `PreToolUse` and `PostToolUse` use `[{matcher: regex, hooks:[…]}]`. The other events list handlers directly (https://antigravity.google/docs/hooks).
- **Events:** `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation` (before every model call), `PostInvocation`, `Stop`.
- **Events that inject:** **SessionStart, PreInvocation and PostInvocation** return `{"injectSteps":[…]}`. Each step is one of:
  - `{"systemMessage":{"systemMessage":"…","metadata":{…}}}`
  - `{"userMessage":"…"}`
  - `{"errorMessage":{"userMessage":"…"}}` (shown to the user, not sent to the model)
  - `ephemeralMessage` (deprecated)

  `PreInvocation` can also return `terminationBehavior:"terminate"`. `PostToolUse` returns `{}` and **cannot inject**. `PreToolUse` gives only `reason` and `overwrite`, where `overwrite` prepends a notice to the tool result.
- **Size and persistence:** no size limit is documented. "Injected steps stay in the conversation…inject a message only when its content changes."
- **Limits not documented:** the maximum timeout, and whether a hook that times out or fails lets the action through or blocks it, are **unknown**.
- **UserPromptSubmit:** there is **no documented UserPromptSubmit**. The binary contains `runUserPromptSubmitHooks` and "neither additional_context nor decision", but this is undocumented. Do not rely on it.

### 3. stop_continuation (documented)
- **Stop output:** `{"decision":"continue","reason":"…"}` keeps the agent running, and `reason` is injected as a system message. Any other decision lets it stop.
- **Stop input:** `executionNum`, `terminationReason` (`NO_TOOL_CALL`, `MAX_INVOCATIONS`, `MAX_FORCED_INVOCATIONS`, `MAX_TOKEN_BUDGET_EXCEEDED`, `ERROR`, `USER_CANCELED`, `TERMINAL_STEP_TYPE`, `TERMINAL_CUSTOM_HOOK`, `INJECTED_RESPONSE`), `error`, `fullyIdle` (false while background tasks run) and `continuationActive`.
- **Loop guard:** check `continuationActive`, which is true when `executionNum > 0`. The binary's protobuf JSON name is `continuationActive`, while the 1.5.6 changelog spells it `continuation_active`.
- **Other control:** `PostInvocation` can also return `terminationBehavior:"force_continue"`.
- **Native swarm precedent:** agy's own swarm has a similar check. The binary contains "MessageContinueCheck: undelivered messages found, continuing execution" and "[board] new messages call on you; read_board before ending your turn".

### 4. idle_wake: who owns the process decides what is possible
Hooks fire only inside a running loop, so `Stop` is the last hook chance before the agent goes idle.

| Who owns the process | Mechanism | Status |
|---|---|---|
| **Board-owned, stdin open** | `agy --input-format stream-json --output-format stream-json` (no `-p`). Board writes `{"event":"user","message":{"content":"…"}}` per line. Each turn ends with a `result` event, and the process stays alive until stdin closes. `control_request`/`control_response` or a CLI slash command ends the session with exit 2. | **documented**, real push (https://antigravity.google/docs/cli/headless#stream-prompts-from-stdin) |
| **Board-owned via ACP** | `agy acp` (JSON-RPC stdio, ACP v1). Board, acting as the client, sends `session/prompt` to an idle session. A prompt sent while a turn runs "steers that turn". The server supports load, resume, list and close. | **documented**, real push. Needs ≥ 1.5.16 for the fixes (https://antigravity.google/docs/ide/extensions/acp) |
| **Ended `-p` run** | `agy -p "<msg>" --conversation <id>` starts a new process with the saved context. What happens when the same conversation is open in another process (`~/.gemini/antigravity-cli/presence/<id>.lock`) is **unknown**. | **documented** |
| **User-owned interactive TUI** | No documented external API. Candidates follow this table. | — |

Candidates for a user-owned interactive session:
- (i) **Agent-armed background waiter.** The agent starts `board swarm wait --worker RUN/NAME --timeout 30m` (`crates/board-cli/src/swarm_cli.rs:179-190`) as a background `run_command` and ends its turn. When the command completes, the agent wakes. Evidence: embedded system-prompt text ("simply pause and end the turn to wait for the background task to complete"; "set a bounded wake-up: NotificationTimeoutSeconds…") and changelogs 1.5.8 ("background task completions, timers, and subagent replies" reach the agent through a queue) and 1.5.10 ("when a background task or subagent finishes and wakes the agent"). Status: **inferred from embedded text**.
  - It depends on the agent re-arming the waiter every time.
  - It needs sandbox access to Board's DB at `~/.local/share/…/board.sqlite3` (`crates/board-core/src/local.rs:34-83`), which is outside the workspace.
    - The grant that mounts the directory read-write inside the sandbox is `write_file(<board data dir>)` ("paths allowed under write_file are mounted read-write", https://antigravity.google/docs/sandbox).
    - A `command(board)` allow rule only removes the prompt "inside or outside the sandbox". It does not move the command outside the sandbox.
    - The docs scope the sandbox to agent terminal commands. That hooks and MCP servers run outside it is **inferred**.
  - Whether a finished background command wakes a fully idle interactive session, as opposed to one still inside a turn, has not been verified locally.
- (ii) **Timers.** `/schedule` or the `schedule` tool fires a timer or cron job and wakes the agent with a `Prompt`. `TimerCondition` can end the wait early when a given background task or subagent reports. This is polling (**documented**, https://antigravity.google/docs/commands/schedule).
- (iii) **`agy agentapi send-message [--title=…] <recipient_id> <content>`** is a hidden subcommand (verified with `agy agentapi --help`; a shim is at `~/.gemini/antigravity-cli/bin/agentapi`). It is documented only for **App** sidecars (https://antigravity.google/docs/sidecars). Run outside an agy process, the probe returned `{"error":"ANTIGRAVITY_LS_ADDRESS is not set"}`. It needs the running language server's address and CSRF token, which exist only in agy child-process environments. **It cannot reach a CLI session from Board's desktop process without capturing that private environment.** It is undocumented for the CLI.
- (iv) **Remote Control** (`--remote-control`, `agy remote-control start`) is a human-only Google web UI tunnel, not an API (https://antigravity.google/docs/remote-control).
- (v) **MCP push** cannot wake an idle agent: only `tools/list_changed` is honored.
- A native swarm member's mention-wake is internal to agy and has no external interface.

### 5. headless_launch (documented + verified --help)
```
agy -p "<prompt>" --output-format json|stream-json [--input-format stream-json] \
  --model <slug> --effort low|medium|high|xhigh|max --mode accept-edits|auto|plan \
  --agent <custom-agent> --add-dir <dir> --settings '<json or path>' \
  [--sandbox] [--dangerously-skip-permissions] [--json-schema <schema>] \
  --print-timeout 30m --disable-slash-commands --log-file <path>
```
- **cwd:** there is no `--cwd` flag. agy uses the process cwd, and conversations are scoped to it (https://antigravity.google/docs/cli/conversations).
- **System prompt:** there is no system-prompt or append flag. The options are:
  - `--agent <name>`, where the custom agent's Markdown body is its system prompt
  - workspace `AGENTS.md` / `GEMINI.md` / `.agents/rules`
  - a `SessionStart` hook returning `injectSteps`
- **MCP config:** there is no flag (see §1).
- **Session ID:** read `conversation_id` from the `json` envelope or from the first stream `init` event.
- **Exit codes:**
  - 0: success
  - 1: error, such as an unknown model
  - 2: unsupported stream input
  - 3: `--print-timeout` hit (changelog)
- **Status values:** `SUCCESS`, `ERROR`, `CANCELED`, `INTERRUPTED`, `INVALID`, `WAITING`, `RUNNING`.
- **Default mode:** since 1.5.7, `-p` runs in auto mode where available.
- **Soft-deny:** an action that needs approval it can't get "is soft-denied: the run continues, exits 0". This applies to Board's MCP tools unless `mcp(board/*)` is allowed.
- **Auth:** requires cached credentials. With no TTY and no credentials, it exits with an authentication error (https://antigravity.google/docs/cli/headless).

### 6. resume_with_new_input (documented)
- `agy -p "<new input>" --conversation <id> [--output-format json]`. The `-r` and `--resume` aliases need 1.5.16.
- Each resume is a new process. For many turns, keep one `--input-format stream-json` process open instead.
- ACP `session/load` replays history and `session/resume` does not.
- Whether resuming by ID must happen from the original cwd is **unknown**. The docs say only that `-c` is cwd-scoped.

### 7. auth_and_multi_account (documented; concurrency unknown)
- **Default sign-in:** Google OAuth, with tokens in the OS keyring (Linux secret-service over D-Bus, per https://antigravity.google/docs/cli/troubleshooting). The file-based fallback in the 1.5.16 changelog is described only for macOS (locked Keychain over SSH). A Linux fallback is unknown. "Signing in on one local surface shares your credentials across your local environment" (https://antigravity.google/docs/install). `/logout` purges the keyring entry.
- **Billing paths that can be set per process:**
  - `GEMINI_API_KEY` with settings `modelProvider:"gemini"`, which can be passed per launch through `--settings`
  - ADC: `AGY_ADC_AUTH=true` plus gcloud ADC and `GOOGLE_CLOUD_PROJECT` (pay as you go)
  - Gemini Enterprise
- **No profile mechanism for the main CLI:** `--gemini-dir`, `--app-data-dir` and `--cli_dir_name` appear only in `agy help acp`. Whether they isolate the keyring login is **unknown**.
- **`AGY_ACCOUNT`** selects an account for sandboxed third-party CLIs such as `gh` (embedded text), not agy's own login.
- **Two concurrent consumer Google subscriptions under one OS user:** **unknown, undocumented.** A separate OS user or container (separate HOME and keyring) is the inferred workaround.
- **Claude models:** an Antigravity subscription also exposes Claude Opus and Sonnet 5.5 (`agy models`).

### 8. permission_interception (documented)
- **PreToolUse hook:** synchronous. It returns a required `decision`:
  - `allow`: defer to the next hook or policy
  - `auto_approve`
  - `deny`
  - `ask`
  - `force_ask`
  - `deny_unless_prior_grant`

  It can also return `reason`, `overwrite` (args shallow-merge) and `permissionOverrides` (a string array such as `"command(npm test)"`).
- **Hook matcher:** a regex on the tool name, for example `run_command|write_file|edit_file|call_mcp_tool|mcp_.*`.
- **What the hook can't see:** it fires on every matching call and cannot tell whether policy would have prompted.
- **Admin review:** since 1.5.7, `auto_approve` does not bypass admin-enforced review.
- **ACP:** the agent calls `session/request_permission {sessionId, toolCall, options[{optionId,name,kind}]}`, and the client answers `{outcome:{outcome:"selected",optionId}}` or `{outcome:"cancelled"}`. The binary contains `allow_once`, `allow_always` and `reject_once`; `reject_always` had zero hits. Subagent prompts are forwarded to the client from 1.5.16 (they stalled for 60 s before).
- **Headless (`-p` / stream-json):** no protocol. Approvals are soft-denied, and `control_request` exits with code 2.
- **Static rules:** `permissions.allow/ask/deny` take `action(target)` with actions `read_file`, `write_file`, `read_url`, `execute_url`, `download_url`, `command`, `mcp`. Precedence is deny > ask > allow. Presets are `toolPermission` and `agentMode` (https://antigravity.google/docs/permissions).
- **Remote Control** approvals are human-only.

### 9. hook_payload_identity (documented)
- **Common input fields** on stdin, camelCase:
  - `conversationId`
  - `workspacePaths[]`
  - `transcriptPath`, which is `<app_data_dir>/brain/<conversationId>/.system_generated/logs/transcript.jsonl` with `~/.gemini/antigravity-cli` for the CLI
  - `artifactDirectoryPath`
  - `modelName`
  - `lastUserInput`
  - `hookEventName`
  - `cwd`, the agent's working directory
- **Per-event fields:** `toolCall{id,name,args}`, `stepIdx`, `invocationNum`, `initialNumSteps`, `executionNum`, `terminationReason`, `fullyIdle`, `continuationActive`.
- **Missing:** there is **no agent or subagent name and no parent conversation ID**.
- **Environment:** only `PLUGIN_ROOT` and `PLUGIN_DATA` are documented, and only for plugin hooks. Whether hooks inherit agy's environment (for example `BOARD_WORKER`) is **unknown**.
- **Mapping to a Board worker:**
  - Board records `conversation_id`→worker at launch, from the `init` event or the ACP session ID.
  - Otherwise, a `SessionStart` hook registers `conversationId` together with an inherited `BOARD_WORKER` (if inheritance holds) or the worktree `cwd`.

### 10. model_and_effort_selection (verified_locally)
- **`agy models` for this account:**
  - `gemini-4-neon-{low,medium,high,xhigh}`
  - `gemini-4-carbon-{low,medium,high}`
  - `gemini-4-hydrogen-{low,medium,high,xhigh}`
  - `gemini-pro-orchestrator`, `-neon`, `-argon`
  - `claude-opus-5-5-{low,medium,high}`
  - `claude-sonnet-5-5-{low,medium,high}`

  The list is server-driven. The docs also list Flash models.
- **Selecting:** `--model <slug>` and `--effort low|medium|high|xhigh|max`, depending on the model. Effort is fixed for Orchestrator. An unknown model in `-p` exits 1. ACP exposes Model and Thinking-level options (binary strings `session/set_model`, `session/set_config_option`) (https://antigravity.google/docs/cli/commands/effort).

### 11. skills_and_instructions (documented)
- **Skills:** `SKILL.md` with frontmatter `name` and `description`. A preloaded body is truncated at 24,000 bytes.
- **CLI skill locations:**
  - `<ws>/.agents/skills/<s>/`, plus parent folders up to the repo root
  - `~/.gemini/config/skills/<s>/` (global, shared with the App)
  - `~/.gemini/antigravity-cli/skills/`
  - `~/.gemini/skills/`
  - plugin `skills/`
  - `~/.agents/skills` (1.5.16+ only)

  Each skill becomes a `/slash` command (https://antigravity.google/docs/skills).
- **Rules:**
  - `AGENTS.md` / `GEMINI.md` in the workspace and its parents, and `.agents/{AGENTS,GEMINI}.md`
  - `.agents/rules/*.md`, which need frontmatter `trigger: always_on|model_decision|glob|manual`
  - global `~/.gemini/{AGENTS,GEMINI}.md`, `~/.gemini/config/{AGENTS,GEMINI}.md` and `~/.gemini/config/rules/*.md`

  (https://antigravity.google/docs/rules)
- **CLAUDE.md** is **not** loaded natively. A migration skill can import it into a plugin as `rules/claude.md`.
- **Custom agents:** `.agents/agents/<n>.md` and `~/.gemini/config/agents/`.
- **Plugins:** a plugin bundles skills, rules, agents, hooks and MCP servers. `agy plugin install <dir>` takes a local directory (verified: "install target must be a directory").

### 12. native_subagents_and_worktrees (documented)
- **Tools:**
  - `invoke_subagent`, whose Workspace is `inherit`, `branch` (an isolated git worktree) or `share`
  - `define_subagent`
  - `send_message{Recipient,Message}`, which wakes an idle subagent
  - `manage_subagents`

  Nesting is limited to 10 levels. Subagents inherit permissions, and their approvals bubble up to the parent.
- **Per-subagent MCP:** custom agent frontmatter supports `mcpServers`, which could give a subagent its own Board identity (documented, untested).
- **Worktrees:** they live under `~/.gemini/antigravity-cli/worktrees/` (seen locally). Since 1.5.5 they include staged, unstaged and untracked changes.
- **Native swarm:** `/swarm` has a coordinator, workers, a verifier, a monitor and its own board. In 1.5.12 the agent may start a swarm unprompted. `/teamwork` and `/boost` are paid features (https://antigravity.google/docs/subagents, https://antigravity.google/docs/swarm).
- **Coexistence with Board:** treat a native agy swarm as **one Board worker**, with its coordinator posting to Board. That its members share the parent's MCP process and identity is **inferred** (the 1.5.9 changelog fixes "duplicate MCP server processes" when several subagents start). Workers on Board should be told not to start a native `/swarm`. Board should not mirror `board.jsonl`.

## Recommendations
- **Notification delivery (R5), by process owner:**
  1. **Board-launched workers:** Board owns the process through `agy acp` or a stream-json stdin process. When a worker is idle (after its `result` event or prompt response), Board pushes a digest of unread addressed messages as a user message.
  2. **During any running turn:** a `PreInvocation` hook (`board hook antigravity`) looks up the worker from `conversationId` and returns `injectSteps:[{systemMessage:{systemMessage:"[board] …"}}]` only when its delivery watermark has advanced. `SessionStart` delivers the brief.
  3. **End of turn:** a `Stop` hook returns `decision:"continue"` with a digest while addressed messages are undelivered and `continuationActive` is false (or a bounded count), mirroring native `MessageContinueCheck`.
  4. **User-owned interactive sessions:** the skill tells the agent to arm a background `board swarm wait` before ending its turn, with `/schedule` as a fallback.

  Hooks must run fast (under the 30 s default), fail open by returning `{}`, and use the matcher `call_mcp_tool|mcp_.*` for MCP.
- **Worker launch (R2):**
  1. **Preferred, ≥ 1.5.16:** Board spawns `BOARD_WORKER=RUN/NAME agy acp` with cwd set to the worktree, then:
     - `session/new {cwd, mcpServers:[{name:"board-w",command:"/abs/board",args:["--worker","RUN/NAME","mcp"],env:[]}]}`. Use a distinct name because of the name-clash question in §1, and also set the environment variable as a belt-and-braces measure.
     - `session/set_model` and the session mode
     - `session/prompt` with the brief
  2. **Fallback, and the only path on the installed 1.5.12:** `BOARD_WORKER=RUN/NAME agy --input-format stream-json --output-format stream-json --model … --effort … --mode auto --settings '{"permissions":{"allow":["mcp(board/*)","write_file(<board data dir>)","command(cargo)", …]}}'`, run with cwd set to the worktree. Record `conversation_id` from the `init` event.
     - Don't use `accept-edits`: outside auto mode "shell commands default to Ask", and headless soft-denies Ask, so builds and tests would fail.
     - Auto mode needs the terminal sandbox to be available.
     - On 1.5.12 the worker's identity rests on **inferred** environment inheritance (§1a).
     - Whether `--settings` permissions merge with or replace the saved `permissions` key is **unknown**.
  3. **Lead in another harness:** a lead running in a different harness asks Board to launch the worker (a Board CLI or MCP launch tool), so Board keeps the process handle. It never runs `agy` itself.
- **Permission bridge to the "Needs you" inbox:**
  - **ACP:** each `session/request_permission` becomes an inbox item with buttons Allow once / Always / Deny, and Board replies with the matching `optionId`. Board keeps its own "always" rules and auto-answers from them.
  - **Non-ACP:** a `PreToolUse` hook on risky tools posts the request and blocks until it gets an answer or reaches its configured `timeout`. It returns `auto_approve` or `deny`, or `ask` on timeout. Headless runs would soft-deny an `ask`, so pre-grant Board's own operations.
- **What `board init` should configure** (a new `Harness::Antigravity` in `crates/board-cli/src/init.rs:14-31`, using binary `agy`):
  1. Check `agy --version` and warn below 1.5.16.
  2. MCP: `agy mcp add board -- /abs/board mcp`, or merge into `~/.gemini/config/mcp_config.json`. Handle a 0-byte file and keep other entries. Consider `eager` for the post and read tools. Verify with `agy mcp list`.
  3. Skill: install to `~/.gemini/config/skills/board-swarm/`, not `~/.agents/skills` (the latter needs 1.5.16+).
  4. Hooks: merge a named `"board"` entry (SessionStart, PreInvocation, Stop) into `~/.gemini/config/hooks.json`.
  5. Permissions: merge `mcp(board/*)` and `write_file(<board data dir>)` into `permissions.allow` in `~/.gemini/antigravity-cli/settings.json`. That file already has a `permissions` key and the CLI rewrites it at 0600, so merge rather than replace. Alternatively, pass `--settings` per worker launch.
  6. Alternative: package steps 2 to 5 as one plugin directory and run `agy plugin install <dir>`, which gives one-step uninstall and `PLUGIN_ROOT`/`PLUGIN_DATA`.
  7. Never touch the keyring or auth.

## Risks
1. **Version skew:** the docs describe 1.5.16 and 1.5.12 is installed. The ACP bugs, the swarm self-start and the skill path are listed in the version table above.
2. **No documented way to push into a user-owned interactive session.** `agentapi` needs a private language-server address and CSRF token, and the background-waiter path depends on the agent cooperating.
3. **MCP environment inheritance is inferred.** One agy process means one Board identity. That native subagents and swarm members share it, and so are indistinguishable to Board, is also inferred.
4. **Headless soft-denies Board tools** and still exits 0 unless `mcp(board/*)` is allowed. A worker launched in `accept-edits` or default mode also cannot run shell commands headless.
5. **The sandbox blocks agent-run `board` CLI calls** from reaching `~/.local/share` unless `write_file(<board data dir>)` is granted.
6. **Hook limits are unclear:** the maximum timeout and fail behavior are unknown, and injected steps stay in context permanently.
7. **Multi-account:** one Google login per OS user. Two concurrent subscriptions are unknown, and separate OS users or containers are the workaround.
8. **Untrusted workspaces skip workspace customizations,** which can silently drop per-worktree `.agents/*` config in headless runs.
9. **Undocumented internals can change without notice:** UserPromptSubmit, LS RPC, `agentapi` in the CLI, swarm files.
10. **Lazy MCP loading** routes calls through `call_mcp_tool`, so hook matchers and allow rules must cover it.
11. **Only a supervised live run can settle these.** No model session was run for this report, so each needs one on a disposable worker before any slice depends on it:
    - whether MCP servers and hooks inherit agy's environment
    - hook timeout behavior (the maximum, and whether a timeout lets the action through or blocks it)
    - whether a finished background command wakes a fully idle interactive session
    - the ACP versus global MCP name clash
    - whether `--settings` permissions merge with or replace the saved `permissions` key

## Sources
- https://antigravity.google/docs/hooks
- https://antigravity.google/docs/mcp
- https://antigravity.google/docs/cli/headless
- https://antigravity.google/docs/cli/reference
- https://antigravity.google/docs/cli/acp
- https://antigravity.google/docs/ide/extensions/acp
- https://antigravity.google/docs/remote-control
- https://antigravity.google/docs/cli/conversations
- https://antigravity.google/docs/settings
- https://antigravity.google/docs/permissions
- https://antigravity.google/docs/sandbox
- https://antigravity.google/docs/subagents?tab=cli
- https://antigravity.google/docs/swarm
- https://antigravity.google/docs/skills
- https://antigravity.google/docs/rules
- https://antigravity.google/docs/plugins
- https://antigravity.google/docs/sidecars
- https://antigravity.google/docs/commands/schedule
- https://antigravity.google/docs/models
- https://antigravity.google/docs/cli/commands/effort
- https://antigravity.google/docs/install
- https://antigravity.google/docs/cli/troubleshooting
- https://antigravity.google/docs/migration/claude-code
- https://antigravity.google/docs/sdk/lifecycle
- https://antigravity.google/docs/changelog
- https://agentclientprotocol.com/protocol/session-setup
- https://agentclientprotocol.com/protocol/tool-calls
- Commands:
  - `agy --help`
  - `agy help {mcp,plugin,acp,agent,models,remote-control,changelog,install,mic-serve}`
  - `agy mcp {add,remove,list,enable,disable} --help`
  - `agy remote-control {start,status,stop} --help`
  - `agy agentapi --help`
  - `agy agentapi get-conversation-metadata 00000000-0000-0000-0000-000000000000`
  - `agy models`
  - `agy agents`
  - `agy plugin install --help`
  - `strings -n 6 <agy binary>`
- Local files:
  - `~/.gemini/antigravity-cli/bin/agentapi` (shim)
  - `~/.gemini/config/mcp_config.json` (0 bytes)
  - `~/.gemini/antigravity-cli/settings.json` (keys only)
- Repo:
  - `docs/ANTIGRAVITY-SWARM-RESEARCH.md`
  - `crates/board-cli/src/cli.rs:21`
  - `crates/board-cli/src/main.rs:493-503`
  - `crates/board-cli/src/init.rs:14-31,84-121`
  - `crates/board-cli/src/skill_install.rs:104-108`
  - `crates/board-cli/src/swarm_cli.rs:179-190`
  - `crates/board-core/src/local.rs:34-83`
