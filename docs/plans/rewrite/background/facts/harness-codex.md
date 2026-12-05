# Harness facts: OpenAI Codex CLI

- **Installed:** `codex --version` reports `codex-cli 0.170.0`.
  - The mise wrapper is `/home/tom/.local/share/mise/command-wrappers/bin/codex`. The real binary is `~/.local/share/mise/installs/codex/0.170.0/bin/codex` (target `x86_64-unknown-linux-musl`, per `codex-package.json`).
  - Mise also has 0.171.0 installed as `latest`, and a second copy is at `~/.nix-profile/bin/codex`.
  - Upstream is at `rust-v0.174.0` (2026-12-04), with 0.176 alphas.
- **Source pinning:** facts marked "source" were read from the official repo at tag `rust-v0.170.0` (commit `72f97c3`) with `gh api repos/openai/codex/contents/...?ref=rust-v0.170.0`.
- **Docs:** `developers.openai.com/codex/*` now 308-redirects to `learn.chatgpt.com/docs/*`. Those pages track the latest release, not 0.170.0.
- **Confidence labels:**
  - `verified_locally`: I ran the command on this machine.
  - `documented`: official docs or official repo source.
  - `inferred`: my reading, not stated anywhere.
  - `unknown`: not found.

## What Board already has for Codex

- Only two harnesses exist: `enum Harness { Codex, Claude }` (crates/board-cli/src/init.rs:13-17). `board init` probes both (init.rs:162).
- **Registration:** init runs `codex mcp add board -- <abs board exe> mcp` (init.rs:106-108, 136). It verifies by reading `$CODEX_HOME/config.toml` `[mcp_servers.board]` (crates/board-cli/src/init/config.rs:31-66, 106).
  - Args must be exactly `["mcp"]` or `["mcp","--full"]` (config.rs:25-30).
  - Any non-empty `env` or `env_vars` counts as a **Conflict** (config.rs:49-60).
  - So persisting a per-worker identity or env forwarding would need this matcher changed.
- **Paths:**
  - Config dir follows `CODEX_HOME` (crates/board-cli/src/skill_install.rs:47-51).
  - The Codex skill installs to the shared `~/.agents/skills` (skill_install.rs:107), not into `CODEX_HOME`.
- **Worker identity:**
  - `board --worker RUN/NAME` or env `BOARD_WORKER` (crates/board-cli/src/cli.rs:20-22); `BOARD_DB` (cli.rs:12).
  - Registration returns `cli_args = ["--db", <path>, "--worker", "RUN/NAME"]` (crates/board-core/src/swarm.rs:538-541).
  - The MCP stdio server binds the worker from the selector (crates/board-mcp/src/stdio.rs:23-28) and also reads `BOARD_SWARM_RUN`.
- **This machine's user config:** `~/.codex/config.toml` has **no** `[mcp_servers.board]` (`codex mcp get board` → "No MCP server named 'board' found").
  - It sets `hooks=true`, `approval_policy="on-request"`, `sandbox_mode="workspace-write"`, `approvals_reviewer="auto_review"`, `model="gpt-6.1-sol"` and `model_reasoning_effort="high"`.
  - `~/.codex/hooks.json` already holds a user `SessionStart` hook (`herdr-agent-state.sh`). Board must **merge** hooks, never overwrite.

## Capability matrix

### 1. MCP registration — `documented` + `verified_locally`

- **Where servers live:**
  - User scope: `$CODEX_HOME/config.toml` (default `~/.codex`), table `[mcp_servers.<id>]`.
  - Project scope: `.codex/config.toml`, walked from the repo root to cwd. It loads only for trusted projects.
  - Source: learn.chatgpt.com/docs/extend/mcp?surface=cli; learn.chatgpt.com/docs/config-file/config-advanced.
- **Stdio keys** (learn.chatgpt.com/docs/config-file/config-reference): `command`, `args`, `env` (map), `env_vars` (names, or `{name, source="local"|"remote"}`), `cwd`, `enabled`, `required`, `startup_timeout_sec` (default 10), `tool_timeout_sec` (default 60), `enabled_tools`, `disabled_tools`.
- **CLI:** `codex mcp add <NAME> [--env K=V] -- <COMMAND>...`, plus `--url` for HTTP. `codex mcp list|get [--json]|remove` (`codex mcp add --help`).
- **Per-launch override (VERIFIED):** `-c` can define a whole stdio server, or deep-merge into an existing one, for a single invocation.
  - `codex -c 'mcp_servers.board_probe.command="/bin/true"' -c 'mcp_servers.board_probe.args=["--worker","r/n","mcp"]' -c 'mcp_servers.board_probe.env={BOARD_WORKER="r/n"}' mcp get board_probe --json` returned that exact stdio transport.
  - `-c 'mcp_servers.chrome-devtools.env={BOARD_WORKER="r/n"}'` kept the existing command and added the env.
  - So each worker can get its own `board --worker RUN/NAME mcp` identity without touching files.
- **Environment caveat (source):** stdio MCP children get only:
  - `DEFAULT_ENV_VARS` = HOME, LOGNAME, PATH, SHELL, USER, LANG, LC_ALL, TERM, TMPDIR, TZ;
  - plus names listed in `env_vars`;
  - plus the `env` table (codex-rs/rmcp-client/src/utils.rs:163-175, 19-58).
  - `BOARD_WORKER` set on the codex process does **not** reach `board mcp` unless it is listed in `env_vars` or passed via `env`/args.
- **Daemon caveat (inferred):** a daemon-hosted session spawns MCP servers from the daemon's own environment, not the launching shell's.
- **Codex as an MCP server:** `codex mcp-server` does **not** exist in 0.170.0. `codex mcp-server --help` printed the root help, and the subcommand list in cli/src/main.rs has none.

### 2. Context-injection hooks — `documented` (learn.chatgpt.com/docs/hooks; source codex-rs/hooks)

- **Config files** (all use the same schema):
  - `$CODEX_HOME/hooks.json`;
  - `/etc/codex/hooks.json`;
  - trusted-project `.codex/hooks.json`;
  - inline `[hooks]` in any config.toml layer;
  - plugin `hooks/hooks.json`;
  - managed `requirements.toml`.
- **Enablement:** feature `hooks` is stable and on by default. `codex features list` shows `hooks stable true`.
- **Events:**
  - Turn events: PreToolUse, PermissionRequest, PostToolUse, PreCompact, PostCompact, UserPromptSubmit, SubagentStop, Stop.
  - Model requests: PreModelRequest, PostModelRequest.
  - Lifecycle: Interrupt, SessionStart, SubagentStart, SessionEnd.
- **Events that can add model context:**
  - `SessionStart`, `SubagentStart`, `PreToolUse`, `PostToolUse` and `UserPromptSubmit` can return `hookSpecificOutput.additionalContext`.
  - Plain stdout also becomes developer context for SessionStart, SubagentStart and UserPromptSubmit.
- **SessionStart matcher sources:** `startup|resume|clear|compact|fork`.
- **Size limit:** about 2,500 tokens per model-visible hook message by default (`additionalContextLimit` per handler; `0` means unlimited). Oversized output spills to `<tmp>/hook_outputs/<session_id>/<uuid>.txt`, and the model sees head and tail plus the path.
- **Handlers:**
  - Types are `command` and `mcp_tool`; `prompt` and `agent` are parsed but skipped.
  - Fields: `command`, `timeout` (seconds; default 600, and 1 with a max of 3 for SessionEnd/Interrupt), `async`, `statusMessage`, `additionalContextLimit`.
  - `async:true` background hooks cannot block. Their output is "delivered at the next safe point".
- **Input:** one JSON object on stdin. Exit 2 with stderr blocks for PreToolUse, PostToolUse, UserPromptSubmit, Stop and SubagentStop.
- **Version caveat:** the output semantics above come from docs that track the latest release. At tag 0.170.0 I confirmed only the event set (hooks/schema/generated/*.json) and the Stop behaviour (§3).
- **Legacy `notify`** (learn.chatgpt.com/docs/config-file/config-advanced):
  - Shape: `notify = ["prog","arg"]`.
  - It fires **only** on `agent-turn-complete`.
  - The program gets one JSON argv with `type`, `thread-id`, `turn-id`, `cwd`, `input-messages` and `last-assistant-message`.
  - It is ignored in project config.
  - It **cannot inject context** or block. It is useful only as a "worker finished a turn" signal to Board.

### 3. Stop continuation — `documented` + source

- `Stop` (and `SubagentStop`) can return `{"decision":"block","reason":"<text>"}`. This does not reject the turn; it **creates a continuation prompt whose text is `reason`**.
- In core, the block records the hook prompt and `continue`s the same turn loop (codex-rs/core/src/session/turn.rs:824-842).
- **Loop prevention:** only the `stop_hook_active` input flag, which is `true` after a hook-driven continuation in that turn (turn.rs:527, 841).
  - No cap is enforced in code. The hook must dedupe with its own delivery cursor.
- **Precedence:** `continue:false` from any matching Stop hook overrides continuation decisions from the others.
- An empty reason is ignored with a warning (turn.rs:843-850).

### 4. Idle wake (KEY) — `documented` (source)

**What exists:** a durable per-thread **user-message queue** with idle dispatch, `codex queue` (`codex queue --help`). It is not a push channel from an MCP server.

- **CLI:** `codex queue --thread <UUID|name> --message <TEXT> [--resume] [--remote ws://|unix://] [-C dir]`. It rejects `--model`, images and positional prompts (cli/src/queue_cmd.rs).
- **Protocol:** it calls app-server `thread/queue/add`, which is marked `#[experimental]`. The family also has `thread/queue/list|update|delete|reorder|start` and notification `thread/queue/changed` (app-server-protocol/src/protocol/common.rs:666-701, 2070-2071).
- **Persistence:** queued items persist in SQLite under `CODEX_HOME` (`queue_1.sqlite` exists here).
- **Dispatch:** the queue extension's `on_thread_idle` hook starts the next queued item as a **new turn** when a loaded thread becomes idle (ext/queue/src/service.rs:588-605).
- **Cross-process pickup:** `watch_external_messages` polls SQLite `data_version` **every 10 s** to pick up rows written by another process, then wakes idle loaded threads (service.rs:90-247).
- **Proof in tests:** the e2e test `cli/tests/queue.rs` starts a thread on an app-server and runs `codex queue --resume --remote unix:// --thread <id> --message ...`. The thread runs a turn that completes, and the model request carries `x-codex-turn-metadata.turn_trigger="queue"`.
- **`--resume`:** if the thread is not loaded, this loads it on the **local daemon** (or `--remote`), which then runs the queued turn headless (tui/src/session_queue_commands.rs:153-191).
  - If another server owns the thread, queueing still succeeds and warns "thread already has an active writer" (queue.rs:148-160).
- **Limits** (source):
  - experimental API;
  - per `CODEX_HOME`;
  - the thread must be non-ephemeral and not archived;
  - multi_agent_v2 spawned subagents cannot be targeted;
  - an `Interrupted` thread is not auto-dispatched;
  - text is capped at `MAX_USER_INPUT_TEXT_CHARS` (value unknown);
  - `codex queue` refuses `--no-daemon`, and refuses an embedded server while a daemon runs ("remove configuration overrides or use --remote").
- **Daemon vs embedded server:**
  - The daemon socket is per `CODEX_HOME`.
  - An interactive `codex` launched with **any `-c` other than `features.*` bools, or with `-p`, `--strict-config` or `--dangerously-bypass-hook-trust`**, runs on an **embedded** app server, not the daemon (tui/src/daemon_startup.rs:89-125, session_archive_commands.rs:273-283).
  - In that case wake depends on the 10 s SQLite poll inside that embedded server (inferred from source, not run).
- **`daemon_auto_start`:** the source default is true (features/src/lib.rs:1141-1144), but `codex features list` shows `daemon_auto_start stable false` on this machine. Cause not determined.
- **Other mechanisms:**
  - App-server `turn/steer` adds input to an **in-flight** turn (it fails if none is active).
  - `thread/inject_items` appends raw Responses items to history **without starting a turn**, so it does not wake.
  - `turn/start` starts a turn on an idle loaded thread.
  - Feature `wake_on_agent_messages` ("agent messages wake idle root sessions") is under development and off, and applies only to native inter-agent mail.
  - An MCP server cannot push into the session (not documented).
- **Ended `codex exec`:** there is no idle process, so the only path is `codex exec resume <id> "<msg>"`.
- **Identity on wake (unknown, important):** nothing read shows a thread persisting per-launch `-c mcp_servers.board.*` overrides.
  - `codex exec resume` accepts `-c`, so Board must **repeat the same `-c` flags** on every resume.
  - `codex queue --resume` onto the daemon **cannot carry `-c`**: overrides force an embedded server, and queue refuses that while a daemon runs.
  - A daemon-resumed thread would then load MCP servers from user and project config only, giving the wrong Board identity or none.
  - Queue-wake is therefore safe only for threads **already loaded** in the process that was launched with the right identity, or when identity comes from config files (e.g. a trusted worktree `.codex/config.toml`).
- **SDK, IDE extension and desktop-app wake paths:** not examined (unknown).

### 5. Headless launch — `verified_locally` (`codex exec --help`) + `documented`

- **Command:** `codex exec [OPTIONS] [PROMPT|-]`. Stdin is read for `-`, and is appended as a `<stdin>` block if a prompt is also given.
- **Flags:**
  - `-C/--cd DIR`, `--add-dir`, `--skip-git-repo-check`, `--worktree`
  - `-m MODEL`, `-c key=value` (TOML)
  - `-p NAME` (layers `$CODEX_HOME/NAME.config.toml`)
  - `-s read-only|workspace-write|danger-full-access`
  - `--approve-for-me` (auto review), `--dangerously-bypass-approvals-and-sandbox`, `--dangerously-bypass-hook-trust`
  - `--json` (JSONL events), `-o/--output-last-message FILE`, `--output-schema FILE`
  - `--ephemeral`, `--ignore-user-config` (auth still uses CODEX_HOME), `--ignore-rules`, `--trust`, `-i` images, `--enable/--disable FEATURE`
- **No `-a`:** exec has no `-a` flag. Exec forces `approval_policy=Never` by default (exec/src/lib.rs:630-632) and **rejects** command and file-change approval requests (lib.rs:2252-2275).
- **Default sandbox:** read-only (docs).
- **Instructions:** there is no `--system-prompt` flag.
  - `-c developer_instructions="..."` adds developer instructions.
  - `-c model_instructions_file=PATH` replaces the built-in instructions.
  - AGENTS.md in the cwd chain is also loaded (config-reference).
- **Effort:** `-c model_reasoning_effort=high`.
- **MCP:** per-launch `-c mcp_servers.board.*` (§1).
- **Session id:** the first JSONL event is `{"type":"thread.started","thread_id":"<uuid>"}` (learn.chatgpt.com/docs/non-interactive-mode). Other events: `turn.started|completed|failed`, `item.*`, `error`; `turn.completed.usage` carries token counts.
- **App-server alternative:** `codex app-server` (stdio JSONL JSON-RPC, or `--listen unix://|ws://`), then `initialize`, `thread/start{model,cwd,approvalPolicy,sandbox}`, `turn/start{threadId,input,effort,...}` (learn.chatgpt.com/docs/app-server).

### 6. Resume with new input — `verified_locally` (`codex exec resume --help`) + `documented`

- **Command:** `codex exec resume [SESSION_ID|thread-name] [PROMPT|-]`, or `--last` (add `--all` to drop the cwd filter).
- **Resume flags:** `-c`, `-m`, `--json`, `-o`, `--output-schema`, `--ephemeral`, `--skip-git-repo-check`, `--worktree`, `--dangerously-bypass-*`.
- **cwd and sandbox:** a resumed session keeps its cwd, roots and sandbox. Put `-C` / `--sandbox` **before** `resume` to override them (docs).
- **Related:**
  - Interactive: `codex resume <id> [PROMPT]`.
  - Fork: `codex exec fork <id> [PROMPT]`.
  - To a live process: `codex queue` (§4).
- **Unconfirmed:** whether `thread.started.thread_id` equals the id `resume` accepts. Docs show it only for `thread.started`. Source and the CLI help call both "session id (UUID)" (inferred equal).
- **Identity is not remembered:** per-launch `-c` overrides (Board identity, developer_instructions, effort) are not known to persist with the thread, so resend them on every `exec resume` (persistence unknown).

### 7. Auth and multiple accounts — `documented` + `inferred`

- **Where credentials live:**
  - `$CODEX_HOME/auth.json`, or the OS keyring via `cli_auth_credentials_store = file|keyring|auto|ephemeral`.
  - Login: `codex login` (ChatGPT subscription), `--with-api-key` (usage billing), `--with-access-token`, `--device-auth`. `codex login status` shows the method.
  - Source: learn.chatgpt.com/docs/auth.
- **Per-invocation API key:** `CODEX_API_KEY=... codex exec` (non-interactive-mode docs).
- **Profiles:** `-p` layers config only, and auth still comes from `CODEX_HOME` (`--ignore-user-config` help text). Separate subscriptions therefore need **separate `CODEX_HOME` directories**.
- **Per-home state:** sessions, the queue DB, the daemon socket and `$CODEX_HOME/skills` are all per home (source: `find_codex_home`, `maybe_probe_default_daemon_socket(codex_home)`).
- **Unknown:**
  - Whether two homes run concurrently without interference is not documented (inferred yes, as separate processes and state).
  - How keyring entries are keyed per home.
- Board already honours `CODEX_HOME` (skill_install.rs:47-51).

### 8. Permission interception — `documented`

- **`PermissionRequest` hook:**
  - Input: `tool_name`, `tool_input` (with `description`), `session_id`, `turn_id`, `cwd`, `permission_mode`, `transcript_path`, `model`, and optionally `agent_id`/`agent_type` (hooks/schema/generated/permission-request.command.input.schema.json).
  - Output: `{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"|"deny","message":"..."}}}`.
  - **Any deny wins.** With no decision, the normal prompt appears.
  - `updatedInput`, `updatedPermissions` and `interrupt` are reserved and **fail closed**, so there is **no "always" through hooks**.
  - The default 600 s timeout allows a blocking wait on a human.
  - Fires only when policy would prompt (e.g. `on-request`). Not under exec's default `never` (inferred).
- **App-server clients** answer server requests:
  - `item/commandExecution/requestApproval` → `accept|acceptForSession|decline|cancel|{acceptWithExecpolicyAmendment:{execpolicy_amendment:[...]}}`
  - `item/fileChange/requestApproval` → `accept|acceptForSession|decline|cancel`
  - `item/permissions/requestApproval` → granted subset, `scope:"turn"|"session"`
  - `mcpServer/elicitation/request` → `action accept|decline|cancel`
  - These are followed by `serverRequest/resolved`.
- **Built-in alternatives:**
  - `approvals_reviewer = user|auto_review`, or `--approve-for-me`.
  - Granular `approval_policy = {granular={sandbox_approval,rules,mcp_elicitations,request_permissions,skill_approval}}`; `untrusted` is unsupported and `on-failure` is deprecated.
  - `PreToolUse` can deny or rewrite (`permissionDecision:"deny"|"allow"+updatedInput`), but `"ask"` is unsupported.

### 9. Hook payload identity — `documented` (schemas)

- **Common fields:** `session_id`, `transcript_path` (nullable), `cwd`, `hook_event_name`, `model`.
- **Event-specific fields:**
  - `turn_id` on turn events;
  - `permission_mode` on most events;
  - `source` on SessionStart;
  - `agent_id` and `agent_type` on Subagent* events, model-request events, and tool events inside subagents.
- **No Board identity is in the payload.**
- **`session_id` is the root thread id (source):**
  - Every hook payload sets `session_id: sess.session_id()` (core/src/hook_runtime.rs:160 and following).
  - `Session::session_id()` is "the identity shared by the root thread and all descendant threads" (core/src/session/session.rs:725-728).
  - `LocalAgentControl` notes "session_id is equal to the root thread's ID" (core/src/agent/control.rs:98).
  - So the hook `session_id` matches the `--thread` id that `codex queue` takes and the exec `thread_id`. Subagent hooks report the **root's** id, plus `agent_id`.
- **Where Board learns the id:** interactive sessions emit no `thread.started`, so a `SessionStart` hook is where Board first learns the id of an interactive worker.
- **Hook working directory:** session cwd (docs).
- **Hook environment:**
  - Codex clears the hook environment, then replays a "session snapshot" env plus handler env, minus non-inheritable names (hooks/src/engine/command_runner.rs:444-490).
  - Whether the launcher's `BOARD_WORKER` reaches hooks is **inferred** (snapshot origin not traced).
  - Plugin hooks also get `PLUGIN_ROOT`, `PLUGIN_DATA`, `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA`.
- **Mapping options:**
  - (a) `session_id` recorded at launch from `thread.started`;
  - (b) `cwd` mapped to the worker's `workspace_path`;
  - (c) env (inferred).
- **Hook trust:**
  - Trust is a hash of event, matcher and handler (hooks/src/engine/discovery.rs:981-993).
  - It is stored in `[hooks.state."<file>:<event>:<group>:<handler>"] trusted_hash=...` in config.toml.
  - Changed or new hooks are **skipped until trusted** via `/hooks`.
  - `--dangerously-bypass-hook-trust` skips the check per run.
  - App-server exposes `hooks/list` (with `current_hash`).
  - A per-worker hook command string would need separate trust, so use **one fixed command**.

### 10. Model and effort — `verified_locally` + `documented`

- **Setting the model:** `-m`, config `model`, `agents.default_subagent_model`, or app-server `turn/start.model`.
- **Listed models** (from `~/.codex/models_cache.json`, a catalog cache and not a credential): `gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`, `gpt-6-sol`, `gpt-6-luna`, `gpt-5.6-luna`.
- **Hidden models:** `gpt-5.6-sol/terra`, `gpt-reserve`, `codex-auto-review`.
- **Effort values:** `model_reasoning_effort` ∈ `low|medium|high|xhigh|max|ultra`, depending on the model. Luna models stop at `max`.
- **Other effort settings:** `plan_mode_reasoning_effort`, `agents.default_subagent_reasoning_effort`, and app-server `turn/start.effort`.
- **Catalog dump:** `codex debug models`.

### 11. Skills and instructions — `documented` + source

- **SKILL.md format:** frontmatter `name` and `description`, plus optional `agents/openai.yaml` (`policy.allow_implicit_invocation`).
- **Skill roots** (learn.chatgpt.com/docs/build-skills; exec-server/src/discoverV2/capability_locations.rs:66-82):
  - repo `.agents/skills` from cwd up to the repo root;
  - `$HOME/.agents/skills`;
  - `$CODEX_HOME/skills` (source: "codex-home-skills");
  - `/etc/codex/skills`;
  - bundled.
- **Invocation:** `$skill`, `/skills`, or implicit.
- **`skills.config`:** `[[skills.config]] path|name, enabled`.
- **AGENTS.md:**
  - Global `$CODEX_HOME/AGENTS.override.md` or `AGENTS.md` (first non-empty).
  - Then repo root → cwd, one file per directory (override, then AGENTS.md, then `project_doc_fallback_filenames`).
  - Default cap: 32 KiB (`project_doc_max_bytes`).
- **CLAUDE.md** is read only if added to the fallback list. **GEMINI.md** is not read.

### 12. Native subagents and worktrees — `documented` + `verified_locally`

- **Availability:** subagents are on by default.
  - Built-in roles: `default`, `worker`, `explorer`.
  - Custom roles are TOML files in `~/.codex/agents/` or `.codex/agents/`, with `name`, `description`, `developer_instructions`, and optional `model` and `model_reasoning_effort`.
  - Cap: `agents.max_concurrent_threads_per_session`.
  - Source: learn.chatgpt.com/docs/agent-configuration/subagents.
- **Shared MCP identity:** subagents **cannot have their own MCP servers** ("mcp_servers in a custom agent file doesn't override the parent"). They also inherit the sandbox, so they share the parent's Board identity.
- **Feature flags:** `multi_agent` (deprecated, on) and `multi_agent_v2` (stable, off).
- **Codex's own message board:** features `agent_message_board` and `agent_message_board_mcp` (a tree-scoped in-memory board) are under development and off.
- **Worktrees:**
  - `--worktree` on `codex`, `exec`, `exec resume` and `fork` creates a managed git worktree (`codex --help`).
  - Docs: managed worktrees live in `$CODEX_HOME/worktrees`, use detached HEAD, keep the 15 most recent, and honour `.worktreeinclude` (learn.chatgpt.com/docs/environments/git-worktrees, which describes the app).
  - Board can also pass its own worktree via `-C`.

## Recommendations for Board

- **Notifications (R5), in three layers keyed on Board's own per-worker delivery cursor:**
  1. **In-turn:** use `PostToolUse` (no matcher), `UserPromptSubmit`, and `SessionStart` (`startup|resume|compact`) command hooks running one fixed command, e.g. `"<abs board>" hook codex`.
     - The hook resolves the worker from `session_id`, then `cwd`, then env.
     - It returns `hookSpecificOutput.additionalContext` with unread items, kept under 2,500 tokens or sized with `additionalContextLimit`.
  2. **End of turn:** a `Stop` hook returns `{"decision":"block","reason":"<new board messages>"}` only when there is undelivered mail. Dedupe on Board's cursor, not just `stop_hook_active`.
  3. **Idle:** Board runs `CODEX_HOME=<that worker's home> codex queue --thread <session_id> --message "<notice>"` for workers whose process is still alive with the thread loaded.
     - Pickup takes up to about 10 s across processes.
     - Use `--resume` **only** when the worker's Board identity comes from config files, not `-c`; see the identity caveat in §4.
     - For a finished `codex exec` worker, use `codex exec resume <id> "<notice>"` with the **same `-c` flags** instead.
     - Track `CODEX_HOME`, `session_id` and the launch flags per worker.
- **Worker launch (R2):**
  - Command: `CODEX_HOME=<account home> codex exec --json -C <worktree> -m <model> -c model_reasoning_effort="<e>" -s workspace-write -c 'developer_instructions="<role prompt>"' -c 'mcp_servers.board.command="<abs board>"' -c 'mcp_servers.board.args=["--db","<db>","--worker","RUN/NAME","mcp"]' "<brief>"`.
  - Parse `thread.started.thread_id` and store it on the worker; continue with `exec resume`.
  - For a visible interactive worker, use the same flags on `codex` (embedded server, because of `-c`).
  - For daemon-friendly identity without `-c`, write a trusted-project `.codex/config.toml` in the worktree with `[mcp_servers.board]` args (inferred to work; needs project trust).
  - **Richest option:** Board speaks app-server JSON-RPC (`thread/start`, `turn/start`, `turn/steer`, `thread/queue/add`) and receives approvals. This uses the experimental API, so schema churn is a risk.
- **Permission bridge:**
  - **Interactive:** a `PermissionRequest` hook posts a "Needs you" item, blocks up to its `timeout` (raise above 600 if needed), and returns allow or deny.
  - Board can emulate "always" by storing its own rule and auto-allowing later matches.
  - Exit with no output to fall back to the TUI prompt.
  - **Headless exec** gets no prompts (policy `never`; approvals rejected). Either run workers sandboxed with `never`/`auto_review`, or drive them through app-server and answer `requestApproval` with `accept|acceptForSession|decline|cancel`.
- **What `board init` should configure (per `CODEX_HOME`):**
  - Keep `[mcp_servers.board]` and the skill in `~/.agents/skills`.
  - **Merge** Board hook entries into `$CODEX_HOME/hooks.json` (an existing user hook is present), or into inline `[hooks]`, for `SessionStart`, `UserPromptSubmit`, `PostToolUse` and `Stop`, plus optional `PermissionRequest`.
  - Confirm `features.hooks` is true.
  - Tell the user to trust the hooks via `/hooks`; do not silently write `hooks.state` trust.
  - Do not take over `notify`: it is a single array, and the user may already own it.
  - Update config.rs:49-60 if init ever persists `env`/`env_vars`.
  - Run once per `CODEX_HOME` for each subscription.

## Risks

1. **Experimental wake path.** `thread/queue/*` is experimental, and docs track 0.174+ while 0.170.0 is installed, so it may change. Pin a version check (`codex --version`) in `board init`.
2. **Hook trust.** Hooks are skipped until trusted, and any change to the hook command string un-trusts them. The bypass flag is dangerous and also forces the embedded server.
3. **Overrides disable daemon reuse.** Per-launch `-c` overrides force an embedded server. Wake then depends on the 10 s SQLite poll (inferred, not run), and `codex queue` refuses overrides while a daemon runs. A daemon `--resume` of a `-c`-identified worker would come up with no Board identity or the wrong one, since override persistence is unknown.
4. **MCP environment whitelist.** Identity must travel in args or `env`, not the parent environment.
5. **Exec cannot approve.** Exec rejects approvals, and `PermissionRequest` has no "always".
6. **Native subagents share identity.** They share the parent's MCP identity, so each Board worker must be its own Codex process or thread.
7. **Unsettled daemon default.** `daemon_auto_start` reads false on this machine but defaults to true in source.
8. **Version skew.** Multiple binaries are installed (mise 0.170 and 0.171, nix), so the binary Board finds may differ.
9. **Codex's own board.** Codex is building a native `agent_message_board`, which could overlap with or confuse Board's tools later.
10. **Unbounded Stop loops.** Stop continuation has no built-in cap, so Board must dedupe or it will loop.
