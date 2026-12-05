# Harness facts: Claude Code 2.1.329 (for Board R2/R5)

Installed: `claude` 2.1.329 via wrapper `/home/tom/.local/share/mise/command-wrappers/bin/claude`, real ELF at `/home/tom/.local/share/mise/installs/claude/2.1.329/claude`.
Confidence keys: verified_locally (installed binary, --help, repo file), documented (fetched official docs), inferred, unknown.

## Board's current Claude integration
- `/home/tom/code/board/crates/board-cli/src/init/config.rs:67-102` (`fn claude`): reads `mcpServers.board` from the Claude JSON and accepts only `command`, `args` (`["mcp"]` or `["mcp","--full"]`), `type` (stdio), `env` (must be empty). Anything else is a Conflict.
- `config.rs:104-115` (`registration`): config file is `$HOME/.claude.json`, or `$CLAUDE_CONFIG_DIR/.claude.json` when `CLAUDE_CONFIG_DIR` is set.
- Board writes only MCP registration for Claude. No hooks, no skill writes, and no per-worker identity exist in this file. Skill install lives in `crates/board-cli/src/skill_install.rs`, which I did not read.

## Matrix

### mcp_registration: documented + verified_locally
- Scopes: `local` (default, stored in `~/.claude.json` under the project path), `project` (checked-in `.mcp.json` at project root), `user` (`~/.claude.json`). Source: https://code.claude.com/docs/en/mcp.md
- Precedence when a name collides: local > project > user > plugin > claude.ai connectors. Whole entry wins, fields are not merged.
- CLI, verified with `claude mcp add --help`: `claude mcp add [-s local|user|project] [-t stdio|http|sse] [-e KEY=VAL] <name> -- <cmd> [args]`. Also `claude mcp add-json <name> <json>`, `list`, `get`, `remove`.
- `.mcp.json`: `{"mcpServers":{"name":{"command","args","env"}}}`. `${VAR}` and `${VAR:-default}` expand in command, args, env, url, headers.
- Per-launch config (the answer to the per-worker question): `--mcp-config <file-or-json-string...>` and `--strict-mcp-config` (verified in `claude --help`; docs at https://code.claude.com/docs/en/cli-reference.md). A worker can be launched with its own inline config, e.g. `--mcp-config '{"mcpServers":{"board":{"command":"board","args":["--worker","RUN/NAME","mcp"]}}}' --strict-mcp-config`. Unknown: how `--mcp-config` merges with same-named user/project entries when not strict.
- `claude -p` with `--mcp-config` waits up to `MCP_TIMEOUT` (30 s default) for servers to connect before the first turn.
- Subagent-scoped MCP servers are also possible: see native_subagents_and_worktrees.

### context_injection_hooks: documented
- 34 hook events: SessionStart, Setup, UserPromptSubmit, UserPromptExpansion, PreSkillShellCommand, PreToolUse, PermissionRequest, PermissionDenied, PostToolUse, PostToolUseFailure, PostToolBatch, Notification, MessageDisplay, SubagentStart, SubagentStop, TaskCreated, TaskCompleted, Stop, StopFailure, TeammateIdle, InstructionsLoaded, ConfigChange, CwdChanged, DirectoryAdded, FileChanged, WorktreeCreate, WorktreeRemove, PreCompact, PostCompact, PreModelSwitch, PostModelSwitch, Elicitation, ElicitationResult, SessionEnd. Source: https://code.claude.com/docs/en/hooks.md (hooks reference, page 1 and 2 fetched).
- Events that accept `additionalContext`: SessionStart, SubagentStart, UserPromptSubmit, UserPromptExpansion, PreToolUse, PostToolUse, PostToolUseFailure, PostToolBatch, Stop, SubagentStop, PostModelSwitch.
- Output shape: `{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"..."}}`. Plain-text stdout on exit 0 also becomes context for SessionStart. UserPromptSubmit `additionalContext` is injected as a system reminder with no transcript entry.
- Size: each string is capped at 10,000 characters. Longer output goes to a file, and Claude gets the path plus a 2,000-character preview. No setting raises the cap.
- Async hooks (`async`): output is delivered on the next turn (hooks.md "background" section, around line 1666 of the saved page).
- Docs advise factual wording over imperative "system" wording, because imperative text can trigger injection defenses.
- Persistence: on `--resume`/`--continue`, mid-session injected text is replayed from the transcript. SessionStart runs again with `source` set to `resume` or `fork`.
- Hook config lives in settings (`hooks: {Event: [{matcher, hooks:[{type:"command", command}]}]}`), plugin `hooks/hooks.json` (same shape), or skill frontmatter `hooks`. SessionStart supports only `command` and `mcp_tool` hook types. Setup supports only `command`. `http` and `prompt` and `agent` types exist for other events.
- Exit codes: 0 means success, with stdout parsed as JSON only if it is one object. 2 means blocking, with stderr as reason. Other codes are non-blocking unless `onFailure: "block"`.

### stop_continuation: documented
- Stop and SubagentStop: top-level `{"decision":"block","reason":"..."}` keeps Claude working. Stop also accepts `hookSpecificOutput.additionalContext` to continue with feedback.
- Loop guard: Stop input has `stop_hook_active` (boolean). It is true when Claude is already continuing because of a stop hook. Docs: "check this value ... to avoid blocking on a condition that will never resolve."
- Stop input also carries `last_assistant_message`, `background_tasks`, `session_crons`.
- Limit: Stop fires only at end of a turn. It cannot wake an idle session.

### idle_wake: THE KEY QUESTION. Three real mechanisms, each with limits.
(a) Cross-session inbox socket (built in, documented, the best fit for Board-launched Claude workers)
- Each session with messaging binds a Unix socket (named pipe on native Windows). Path is exported as `CLAUDE_CODE_MESSAGING_SOCKET` before any hook runs, including SessionStart, and to Bash commands. `CLAUDE_CODE_MESSAGING_TOKEN` is the per-session token. `/status` shows the path as `Peer address` with a `uds:` prefix. Source: https://code.claude.com/docs/en/cross-session-messaging.md
- Idle delivery is documented: "When the receiving session is idle, Claude Code starts a new turn with the message."
- Wire format, verified in the installed binary (`strings` on the ELF; one example string in its help text): first line `{"type":"auth","token":"<CLAUDE_CODE_MESSAGING_TOKEN>"}` (optional on macOS and Linux, required on native Windows). Then newline-delimited messages, e.g. `{"type":"user","message":{"role":"user","content":"hello"}}`. The connection closes if no complete line arrives within 30 s.
- Which sessions bind a socket: interactive sessions and `claude -p` sessions do. `--bare` sessions do not bind one, so they cannot receive messages and do not appear in the agent list.
- Inbound controls: setting `crossSessionInbound` = `accept` | `hold` | `refuse`. With no setting, the default depends on the two sessions' permission-mode classes. In `-p`, a held message waits for `dialogExpiry` (default 5 min, `"never"` keeps it). A `-p` worker that should take messages unattended needs `crossSessionInbound: "accept"` in its `--settings`.
- Own-child exception: a message from a script that is a child of the session (hook or Bash) is delivered by default. It is verified by process evidence on Linux, or by sending `CLAUDE_CODE_MESSAGING_TOKEN`. Board's daemon is not a child, so its messages go through normal peer rules (inferred).
- Peer-message rules: the receiver is told the message is from another session, not the user. It cannot approve permission prompts, and slash commands in it are not run as commands. The receiver's own permission prompts still apply.
- Limits: messages over about 1,000,000 characters are refused. Rapid bursts are refused at the sender. The receiver holds at most 100 messages and queues at most 50 accepted messages. Identical repeats within a short window are dropped. Messages count toward usage.
- Availability: macOS and Linux need Claude Code v2.1.224 or later. The installed 2.1.329 meets this.

(b) Channels (MCP push), research preview
- A server declares `capabilities.experimental['claude/channel']: {}` and emits `notifications/claude/channel` with params `{content, meta}`. Meta keys must be identifiers. Claude sees `<channel source="NAME" ...attrs>body</channel>`. Claude Code does not acknowledge. Events queue and are delivered together on the next turn. Source: https://code.claude.com/docs/en/channels-reference.md
- Opt-in per session with `--channels plugin:<name>@<marketplace>` (not in `claude --help`; it is hidden during preview, verified via grep of --help returning no match), or `--dangerously-load-development-channels server:<name>` for unlisted servers. The dev flag is ignored under `-p` and the SDK, and shows a confirmation prompt.
- Requires claude.ai or Console API-key auth. Not available on Bedrock, Vertex AI, or Foundry. Team/Enterprise orgs must enable `channelsEnabled`. Pro/Max users are allowed without org policy.
- Verdict: channels are for interactive sessions. Not usable for headless Board workers. Whether a channel event wakes an idle interactive session is not stated directly; the Telegram and fakechat examples imply yes (inferred).
- Security: an ungated channel is a prompt-injection vector. Gate on sender identity.

(c) Stream-json stdin, documented, best when Board owns the process
- `claude -p --input-format stream-json --output-format stream-json --verbose` keeps the process alive and reads user messages from stdin. Each user message is an SDKUserMessage: `{"type":"user","message":{"role":"user","content":...},"parent_tool_use_id":null}` (Agent SDK streaming docs). A message sent during tool calls reaches Claude after those calls finish. If the turn has ended, Claude starts a new turn. Source: https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode.md and cli-reference.md. Unknown: whether the CLI stdin envelope adds `session_id`. Closing both stdin and stdout stops background work ("Nothing reads the output any more").
- `--max-turns`: with stream-json, a queued message that hits the limit stays queued and starts a new turn with its own limit.

Other idle-capable facts: `claude --bg` starts a background session that returns an ID, and `claude attach|logs|stop|rm <id>` manage it. `claude agents --json` prints active sessions. `claude -p` rejects `--bg`. Resuming a running background session with `--resume` opens it and the prompt becomes its next turn (v2.1.285+).

Not usable for idle wake: Stop hooks (end-of-turn only), channels (interactive only), agent teams (interactive only).

### headless_launch: documented + verified_locally (--help)
- Command: `claude -p "<prompt>" [flags]`. cwd is the process cwd. There is no `--cwd` flag for `-p`, so set the process cwd, or use `-w/--worktree`.
- Flags (verified in `claude --help`, and in the CLI reference):
  - Model: `--model <alias|full-name>`. Aliases in help: `fable`, `opus`, `sonnet`. `haiku` also appears in the CLI reference.
  - Effort: `--effort low|medium|high|xhigh|max` (CLI reference also lists `ultracode`, v2.1.203+). Env `CLAUDE_CODE_EFFORT_LEVEL` overrides flags and settings.
  - System prompt: `--append-system-prompt <text>` / `--append-system-prompt-file <path>` (both can be combined, v2.1.283+). Replace: `--system-prompt` / `--system-prompt-file`. `--system-prompt-snapshot off` rebuilds the prompt each request.
  - MCP: `--mcp-config <file|json...>`, `--strict-mcp-config`.
  - Settings: `--settings <file|json>`, `--setting-sources user,project,local`.
  - Output: `--output-format text|json|stream-json`, `--json-schema`, `--include-hook-events`, `--include-partial-messages`, `--forward-subagent-text`, `--verbose`.
  - Input: `--input-format text|stream-json`, `--replay-user-messages`.
  - Permissions: `--permission-mode acceptEdits|auto|bypassPermissions|manual|dontAsk|plan`, `--allowedTools` / `--disallowedTools`, `--permission-prompts host|none`, `--permission-prompt-tool mcp__<server>__<tool>`.
  - Session: `--session-id <uuid>` (pre-assign the ID, so Board never has to parse it), `--name`, `--resume`, `--continue`, `--fork-session`, `--no-session-persistence`.
  - Limits: `--max-turns`, `--max-budget-usd`.
  - Isolation: `-w/--worktree [name]`, `--add-dir`, `--bare`, `--plugin-dir`, `--agent`, `--agents <json-or-file>`.
- Session ID: pre-assigned with `--session-id`, or read from `--output-format json` `.session_id`, or from stream-json events.
- Trust: `-p` skips the workspace trust dialog. Hooks and MCP servers in the project still run without a prompt, unless `--bare`.
- Default mode: from v2.1.302, `-p` starts in Manual mode if nothing sets a mode. Calls needing approval are denied unless a PermissionRequest hook or `--permission-prompt-tool` approves.
- Exit codes: 0 on success, non-zero on failure. SIGTERM exits 143 and leaves the turn unfinished. SIGINT or `interrupt()` ends the turn.
- Caution: `--bare` skips hooks, MCP autodiscovery, CLAUDE.md, and the inbox socket. Board workers must not use `--bare`.

### resume_with_new_input: documented
- `claude -p "<new prompt>" --resume <session-id>` resumes by ID. `--resume` also accepts a name or the absolute path of a `.jsonl` transcript. ID search covers the current project, its worktrees, then every project on the machine (v2.1.223+).
- `--continue` resumes the most recent session in the cwd.
- Cost totals include earlier runs. `--fork-session` creates a new ID.
- Worktree re-entry: if the session ended isolated in a worktree, resume returns it to that worktree (see native_subagents_and_worktrees).
- After SIGTERM, the next prompt drives the conversation. `CLAUDE_CODE_RESUME_INTERRUPTED_TURN=1` makes resume continue the interrupted turn.
- In-process agent-team teammates are not restored on resume.

### auth_and_multi_account: documented + verified via docs
- Credential storage: macOS Keychain (fallback `~/.claude/.credentials.json`, mode 0600). Linux `~/.claude/.credentials.json` (0600). Windows `%USERPROFILE%\.claude\.credentials.json`. With `CLAUDE_CONFIG_DIR`, the credentials file is under that directory, and the Keychain entry is keyed to that directory. Source: https://code.claude.com/docs/en/authentication.md
- Multiple accounts on one machine: one config dir per account (`CLAUDE_CONFIG_DIR=~/.claude-work claude`). Each dir has its own settings, session history, and login. The docs say this is for staying signed in to several accounts at once. Caveat: a keyless Console sign-in is stored outside the config dir (an Anthropic profile under `~/.config/anthropic`), so it is not separated.
- Subscription vs API key: a claude.ai login is the default for Pro, Max, Ultra, Team, and Enterprise. `ANTHROPIC_API_KEY` overrides the subscription, and in `-p` it is always used when present. Use `unset ANTHROPIC_API_KEY` or strip it from the worker env.
- Precedence: cloud-provider env vars > `ANTHROPIC_AUTH_TOKEN` > `ANTHROPIC_API_KEY` > `apiKeyHelper` > `CLAUDE_CODE_OAUTH_TOKEN` > Anthropic profile > `/login` subscription.
- `claude setup-token` makes a one-year `CLAUDE_CODE_OAUTH_TOKEN` for a subscription. It cannot establish Remote Control sessions or fetch claude.ai connectors. `--bare` does not read it.
- `--bare` accepts only `ANTHROPIC_API_KEY` or `apiKeyHelper`, never OAuth or Keychain. So a subscription worker cannot use `--bare`.
- Login commands: `claude auth` subcommand exists (help), with `login`, `logout`, `status --text`.
- Unknown: whether the subscription's terms or rate limits allow several workers on one account. Per-account config dirs partition credentials and session state, nothing more is documented.

### permission_interception: documented
- PermissionRequest hook: input has `tool_name`, `tool_input`, optional `permission_suggestions`, and `mcp_server` for MCP tools. No `tool_use_id`. Output: `{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"|"deny", "updatedInput"?, "updatedPermissions"?, "message"?, "interrupt"?}}}`. Exit 2 is not a decision here. Source: https://code.claude.com/docs/en/hooks.md
- PreToolUse: `hookSpecificOutput.permissionDecision` is `allow|deny|ask|defer` with `permissionDecisionReason`.
- `--permission-prompt-tool mcp__<server>__<tool>`: names an MCP tool the run loads. Claude Code waits for that server up to 30 s. Hooks and the tool run side by side, and whichever decides first applies. An `allow` for a tool that needs user interaction is converted to deny (v2.1.199+). The exact return JSON is UNKNOWN: the error-reference section "Permission prompt tool returned an invalid result" was not reachable in the fetched text.
- `--permission-prompts none`: anything that would prompt is denied unless a PermissionRequest hook allows it.
- Channels permission relay (interactive only): server declares `experimental['claude/channel/permission']: {}`. Claude Code sends `notifications/claude/channel/permission_request` with `request_id` (5 lowercase letters, no `l`), `tool_name`, `description`, `input_preview`. The verdict is `notifications/claude/channel/permission` with `{request_id, behavior: allow|deny}`. The local dialog stays open, and the first answer wins.
- Notification hook matchers for a "needs you" signal: `permission_prompt` (fires about 6 s after a prompt waits), `idle_prompt` (about 60 s after a finished response), `elicitation_dialog`. Background sessions also emit `agent_needs_input`.

### hook_payload_identity: documented
- Common stdin fields for every hook: `session_id`, `prompt_id`, `transcript_path` (may lag; use `last_assistant_message`), `cwd`, `scratchpad_dir` (v2.1.257+), `permission_mode`, `effort: {level}`, `hook_event_name`, `agent_id` (subagent or teammate, present only inside one), `agent_type` (e.g. `Explore`, when `--agent` or inside a subagent).
- Event fields: PreToolUse/PostToolUse `tool_name`, `tool_input`, `tool_use_id`; SubagentStart `agent_id`, `agent_type`; SubagentStop adds `agent_transcript_path`, `last_assistant_message`, `stop_hook_active`; Stop adds `background_tasks`, `session_crons`; UserPromptSubmit `prompt`, `session_title`; SessionStart `source` (`startup|resume|clear|compact|fork`), `model`, `agent_type`.
- Env visible to hooks: `CLAUDE_PROJECT_DIR`, `CLAUDE_CODE_MESSAGING_SOCKET`, `CLAUDE_CODE_MESSAGING_TOKEN`, `CLAUDECODE=1`, `CLAUDE_CODE_CHILD_SESSION=1`, `CLAUDE_EFFORT`, `CLAUDE_CODE_BRIDGE_SESSION_ID` (Remote Control), `CLAUDE_PLUGIN_ROOT`/`CLAUDE_PLUGIN_DATA` for plugins. Hook processes inherit the launching process's env. A `env` block in settings also applies to the session (agent-teams docs show `"env"` in settings.json).
- Mapping for Board: pre-assign `--session-id <uuid>` at launch, which gives Board the key with no parsing. Put `BOARD_WORKER=<RUN/NAME>` in the worker's `--settings` `env` or process env, then hooks can read it. CLAUDE_CONFIG_DIR picks the account.
- Note: docs do not say whether MCP servers receive the session ID. Use per-launch `--mcp-config` args (`--worker RUN/NAME`) for MCP identity, which is what Board already plans.

### model_and_effort_selection: documented + verified_locally
- Model: `--model` (alias such as `sonnet`, `opus`, `haiku`, `fable`, or a full name such as `claude-sonnet-5`). Precedence: `--model` > `ANTHROPIC_MODEL` env > `model` setting. Subagents: per-invocation model > frontmatter `model` (alias, full ID, or `inherit`) > `CLAUDE_CODE_SUBAGENT_MODEL` > parent model.
- Effort: `--effort low|medium|high|xhigh|max` (+`ultracode`). Setting keys `effortLevel` and `modelSettings`. Env `CLAUDE_CODE_EFFORT_LEVEL` overrides everything (`auto`/`unset` sends no effort). Subagent frontmatter `effort`.
- Unknown: which models a given subscription can use (not in this scope).

### skills_and_instructions: documented
- Instructions: CLAUDE.md. The memory page says Claude "can also read a repository's AGENTS.md files in place of CLAUDE.md". So AGENTS.md works, but CLAUDE.md is the native file. Source: https://code.claude.com/docs/en/memory.md. GEMINI.md: not documented (unknown). `.claude/rules/` supported. `--add-dir` directories also contribute CLAUDE.md. Bare mode skips CLAUDE.md auto-discovery.
- Append or replace the system prompt: `--append-system-prompt(-file)`, `--system-prompt(-file)`.
- Skills (SKILL.md): project `.claude/skills/<name>/SKILL.md`; personal `~/.claude/skills/<name>/SKILL.md`; plugin `<plugin>/skills/<name>/SKILL.md` invoked as `/<plugin>:<skill>`; managed enterprise dir. Precedence enterprise > personal > project. Frontmatter: `name`, `description`, `allowed-tools`, `context: fork`, `agent`, `hooks`, `disable-model-invocation`. Skills can declare hooks. Skills run from `-p` when the prompt starts with `/<skill-name>`. Bare mode still resolves `/skill-name`.
- Subagents: `.claude/agents/*.md`, `~/.claude/agents/`, `--agents <json>`, plugin `agents/`. Priority: managed > `--agents` > project > user > plugin.
- Plugins: `.claude-plugin/plugin.json`, `skills/`, `agents/`, `hooks/hooks.json`, `.mcp.json` (servers named `plugin:<plugin>:<server>`, tools `mcp__plugin_<plugin>_<server>__<tool>`), `bin/` (added to Bash PATH), `monitors/`, `channels` manifest key, output styles, themes. A root CLAUDE.md in a plugin is not loaded.

### native_subagents_and_worktrees: documented
- Subagents (Agent tool) run in the same session. Frontmatter: `name`, `description` (required), `tools`, `disallowedTools`, `model`, `effort`, `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `isolation: worktree`, `initialPrompt`, and others. Source: https://code.claude.com/docs/en/sub-agents.md
- Per-subagent MCP identity: YES. `mcpServers` can list inline full server configs (scoped to that subagent, started with it) or string references to existing servers. So a subagent can get its own `board --worker RUN/NAME-sub mcp`. Inline servers from project agent files need folder trust. `hooks` and `mcpServers` are ignored for plugin subagents.
- SubagentStart and SubagentStop hooks fire, configured in settings with an agent-type matcher. SubagentStart `additionalContext` goes into the subagent's start context.
- Nesting: subagents can spawn subagents up to 3 levels (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`).
- Resume a subagent by sending `SendMessage` to its name or ID. Transcripts: `~/.claude/projects/{project}/{sessionId}/subagents/agent-{agentId}.jsonl`.
- Agent teams (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, settable in settings `env`): experimental and off by default. Teammates exist only in interactive sessions (not `-p`). One team per session. No nested teams. In-process teammates are not restored on resume. Teammates have no per-teammate permission mode at spawn. Team state: `~/.claude/teams/{team}/inboxes/{agent}.json`. Tasks: `~/.claude/tasks/{team}/`. Verdict for Board: do not use teams for headless workers.
- Worktrees: `claude -w <name>` creates `<repo>/.claude/worktrees/<name>/` on branch `worktree-<name>`. Base is the default branch by default (`worktree.baseRef`: `fresh` or `head`). Works headless (`claude -p -w name`). `.worktreeinclude` copies gitignored files such as `.env`. `WorktreeCreate`/`WorktreeRemove` hooks replace git logic (hook must print the directory). Worktrees are locked for background and subagent runs. `-p` runs do not clean up: use `git worktree remove` (and `unlock` if needed). Isolated sessions block edits to the main checkout.
- Board can also use plain `git worktree add` and set the process cwd to the worktree (docs: "Manage worktrees manually").

## Recommendations for Board

notification_delivery (R5):
1. Per-worker hooks, passed through `--settings` (not user settings): `SessionStart`, `UserPromptSubmit`, `PostToolUse` (`matcher: ""`), `Stop` (`stop_hook_active` guard), and `SubagentStart`. Each runs `board hook drain --worker $BOARD_WORKER` and returns `hookSpecificOutput.additionalContext` with unread-message summaries. That is the "Slack notification during work" path: no read tool needed. Keep each string under 10,000 characters and state facts, not commands. Hooks only fire during activity, so they do not wake idle sessions.
2. Wake idle workers: (a) For Claude workers Board launches, keep the process alive with `--input-format stream-json` and write SDKUserMessage lines to stdin. (b) Or capture `CLAUDE_CODE_MESSAGING_SOCKET`/`TOKEN` in a SessionStart hook (own-child, verified) and post `auth` + `user` lines over the socket. This needs `crossSessionInbound: "accept"` and `dialogExpiry: "never"` in the worker's `--settings`. Do not use `--bare`.
3. Do not rely on channels for workers: they need interactive sessions, claude.ai or Console auth, and are a research preview.

worker_launch (R2, Claude side; other harnesses' leads can shell out to `board`):
`CLAUDE_CONFIG_DIR=<per-account dir> ANTHROPIC_API_KEY unset claude -p --input-format stream-json --output-format stream-json --verbose --session-id <uuid> --model <m> --effort <e> --append-system-prompt-file <role.md> --mcp-config '<inline board --worker RUN/NAME mcp>' --strict-mcp-config --settings '<json: hooks, env BOARD_WORKER, crossSessionInbound accept, dialogExpiry never>' --permission-mode dontAsk --permission-prompt-tool mcp__board__approve -w <name>` (or cwd set to a worktree). Do not use `--bare`. Session ID is pre-assigned, so no parsing.

permission_bridge ("Needs you" inbox): Use a PermissionRequest command hook in the worker's `--settings`. It writes a "Needs you" item to Board, waits for the human, and prints `hookSpecificOutput.decision.behavior`. Confirm the hook timeout before relying on a long wait (command-hook default not verified). Also available: `--permission-prompt-tool` pointing at a Board MCP tool (return schema unknown, verify with the error page). Use `Notification` with matcher `permission_prompt` as a nudge. Pre-approve safe read-only commands with `--allowedTools` to cut prompts.

setup_by_board_init:
- Keep the existing `mcpServers.board` registration in `config.rs` (user-scope for interactive use, per account via `CLAUDE_CONFIG_DIR`).
- Install skill files to `~/.claude/skills/board-*/SKILL.md` (or the account's config dir) for interactive sessions.
- Do not install global hooks that fire in every Claude session. If any are installed, gate each on `BOARD_WORKER` being set so the hook is a no-op otherwise.
- Launch-time settings (hooks, env, crossSessionInbound, dialogExpiry) belong in per-worker `--settings` written by Board, not in user settings.
- Refuse or warn when `ANTHROPIC_API_KEY` is in the worker env (it silently overrides the subscription under `-p`).

## Risks and unknowns
- Channels: research preview, flags hidden from `--help`, interactive only, claude.ai or Console auth, org-gated.
- Socket wire format: taken from a binary string, not from a published spec. May change.
- Socket messages from a non-child process are classified as peer messages. The exact default for an unnamed external poster is unverified.
- `--permission-prompt-tool` return schema: unknown (page not reachable).
- Default hook timeouts for command hooks other than UserPromptSubmit (30 s) are not verified.
- Whether `--channels` works under `-p`: unknown.
- CLI stdin stream-json envelope: documented for the SDK, inferred for the CLI.
- `--bare`, `CLAUDE_CONFIG_DIR` mismatches, and ANTHROPIC_API_KEY leakage are common footguns.
- Peer-message loops: two sessions answering each other slowly can run thousands of messages without a prompt. Board's lead/worker traffic needs its own loop and rate limits.
- Hook outputs are untrusted input to the model: frame Board messages as data, not instructions.
- Agent teams are experimental and not headless.
- Worktrees from `-p` runs are not cleaned up automatically.

## Sources
- https://code.claude.com/docs/en/hooks.md (pages 1-3 fetched; part of the page near offset 200000 not fully read)
- https://code.claude.com/docs/en/cross-session-messaging.md
- https://code.claude.com/docs/en/channels.md
- https://code.claude.com/docs/en/channels-reference.md
- https://code.claude.com/docs/en/headless.md
- https://code.claude.com/docs/en/cli-reference.md
- https://code.claude.com/docs/en/mcp.md
- https://code.claude.com/docs/en/authentication.md
- https://code.claude.com/docs/en/env-vars.md (partial)
- https://code.claude.com/docs/en/sub-agents.md
- https://code.claude.com/docs/en/agent-teams.md
- https://code.claude.com/docs/en/worktrees.md
- https://code.claude.com/docs/en/memory.md
- https://code.claude.com/docs/en/skills.md
- https://code.claude.com/docs/en/plugins/components.md
- https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode.md
- Local: `claude --version`, `claude --help`, `claude mcp --help`, `claude mcp add --help`, `claude agents --help`; `strings` on `/home/tom/.local/share/mise/installs/claude/2.1.329/claude`; `/home/tom/code/board/crates/board-cli/src/init/config.rs`.
