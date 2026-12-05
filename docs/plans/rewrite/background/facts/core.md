# board-core facts: storage, read state, delivery, swarm, tasks, settings

Scope: `crates/board-core`, the Rust crate `board-local` (`crates/board-core/Cargo.toml:2`). Each claim cites `path:line`. Claims marked **(inferred)** are my reading of the code, not something it states. Line counts appear under Hotspots.

## 1. Storage and versioning

- **Where the schema lives.** The schema is spread across module `init` functions. All of them run once, inside the fresh-database transaction at `core.rs:340-356`:
  - `core.rs:9-31` (`SCHEMA` string): channels, messages, private_messages, mentions, labels, reactions, events, schemas, client_posts, client_batches.
  - `automation.rs:19-45`: tasks, task_needs, task_claim_keys, task_receipts, task_holds, blind_tasks, claim_namespace, watchers.
  - `automation/watchers.rs:59-91`: watcher_scan, watcher_queue, watcher_registry, watcher_callback_runs, watcher_outputs, watcher_verbose, watcher_filter_hits.
  - `access.rs:19-33`: access_grants, access_members, access_credentials, blind_posts, activity_seen, channel_seen.
  - `actors.rs:11-18`: actor_profiles, actor_avatars, exact_mentions, composer_drafts. `drafts.rs:51-63` adds composer_settings, composer_files and their triggers.
  - `files.rs:21-28`: file_assets, message_files, pending_uploads, upload_parts.
  - `sources/mod.rs:216-299`: the sync_* tables, message_links, and `automirror.sql`.
  - `roles.rs:103-114` runs `roles.sql` (agent_roles, skill_bundles, skill_bundle_files, role_skills) and seeds the presets.
  - `swarm.rs:23-28` runs `swarm/schema.sql`, `swarm/threads.sql` and `swarm/orchestration.sql`.
  - `presence.rs:7-10`: typing_presence.
  - `projections.rs:6-32`: channel_activity, thread_activity and their triggers.
- **Format check, no migration.**
  - `APPLICATION_ID=0x424f4152` and `DB_VERSION=25` are set at `core.rs:244-245`.
  - `from_conn` reads `application_id` and `user_version`. It rejects a file whose application ID differs ("not a Board database"), and any version other than 25 ("unsupported Board database version … use a new database") (`core.rs:326-337`).
  - The schema runs only when the file is empty (`core.rs:340-358`). `CREATE … IF NOT EXISTS` never runs against an existing board.
  - The docs state the policy: `README.md:42` and `docs/INSTALL.md:98`.
  - Test: `tests/channel_marks.rs:8-25` checks that versions 24, 999 and 0/0 are rejected without the file being rewritten.
- **Touch list for a new table or column.**
  - Put the DDL in its module's `init` or `.sql` file. A new module also needs a call in `core.rs:344-353`.
  - Bump `DB_VERSION` at `core.rs:245`. The bump makes every existing board unopenable.
  - Fix every positional insert into that table (see Hotspots) and every index-based row reader.
  - **(inferred)** `DB_VERSION` is a single line. Any two schema-changing slices collide on it.
- **Duplicate index name.** `core.rs:17` creates `messages_by_thread ON messages(re,id)`. `swarm/threads.sql:2` declares `messages_by_thread ON messages(coalesce(re,id),id)` with `IF NOT EXISTS`, so the second statement is silently skipped. Verified with `sqlite3 :memory:`: after both statements only `ON messages(re,id)` remains.

## 2. Channels, messages, threads

- **Channels.** The `channels` table has a single column, `name` (`core.rs:10`). It has no topic, creator, kind, archive flag or settings.
  - Names are lowercase `[a-z0-9_-]` segments joined by `/`, at most 2048 bytes (`core.rs:163-176`). `#leads` must be stored as `leads`.
- **Messages.**
  - Columns are `id`, `channel`, `actor`, `text`, `re` (thread root), `reply_to` (parent reply), `created_at`, `revision`, `deleted` and `blocks` (`core.rs:11-16`).
  - A message's id is the cursor of its `message.posted` event (`core.rs:774-779`), so message IDs and event cursors share one monotonic space.
  - An edit keeps the id and sets `revision` to the edit's event cursor (`core.rs:851-855`).
  - A thread is a root plus every message with `re=root`. Replying to a reply stores `re=root` and `reply_to=parent` (`core.rs:688-706`, `core.rs:720-721`).
  - Text is limited to 10,000 UTF-16 units (`core.rs:189-200`).
- **Post and reply API.**
  - Entry points are `Board::post`, `reply`, `post_with_outcome`, `reply_with_outcome`, `post_with_targets` (sync targets) and the composer variants (`core.rs:504-642`).
  - All of them go through `publish_public_on` (`swarm/feed.rs:231-355`). That function checks Post access, resolves mentions, routes swarm notifications and records coordination blocks.
  - `swarm_post_to_thread` posts into a run's goal thread or a linked thread (`swarm/feed.rs:190-209`).
  - A client key gives idempotency through `client_posts` (`core.rs:716-744`).
  - `opts.after` guards a reply against a newer message in the thread (`newer_message`, `core.rs:747-770`).
- **Channel creation.**
  - `create_channel_as` requires Read and Post and emits `channel.created` (`core.rs:390-404`).
  - Posting to an unknown channel creates it implicitly (`INSERT OR IGNORE INTO channels`, `core.rs:772`) after the Post check (`swarm/feed.rs:253`). That path emits no `channel.created` event. The only emitters are `core.rs:400` and `access/private_channels.rs:43`.
  - `create_private_channel` needs Manage at `*` (`list_grants`) and Manage at the name, then writes an allow grant and an everyone-lock grant (`access/private_channels.rs:7-46`).
  - A credential-bound agent can therefore create any channel its grants allow Post on (plus Read for `create_channel_as`). Grants match the exact actor, the person and `*` (`access/policy.rs:9-25`), so a grant for `tom` covers every `tom/*` profile.

## 3. Read state today: every cursor, mark and ack

The glossary says outright that these streams are not interchangeable (`context.md:94`).

| Concept | Table and key | Value | Advanced by | API |
|---|---|---|---|---|
| Board event cursor | `events.cursor` AUTOINCREMENT (`core.rs:26`) | not stored per reader | the caller passes `after` | `event_feed`/`event_page`/`tail_feed` (`feed.rs:110-216`) |
| Activity checkpoint | `activity_seen(actor PK)` (`access.rs:29`), key = `private_key(actor)` | event cursor, `max()` only | UI `mark_seen` (`ui/src/state/workspace.rs:490-498`) | `activity_seen`, `mark_activity_seen`, `activity_unread` (`feed.rs:285-335`) |
| Channel read mark | `channel_seen(actor,channel)` (`access.rs:30-31`), key = `private_key(actor)` | message id, `max()` only; must be a message in that channel | UI refresh: on first sight it marks the channel's head, and it auto-marks the head of the channel being viewed (`ui/src/state.rs:299-317`) | `channel_read_marks`, `mark_channels_read` (`directory.rs:31-76`) |
| Run public-feed mark | `swarm_public_seen(run_id,viewer)` (`swarm/orchestration.sql:5-8`), viewer = `private_key` | message id in the run threads | UI `mark_swarm_seen` (`ui/src/state/swarms.rs:145-152`) | `swarm_public_seen`, `swarm_mark_public_seen` (`swarm/observe.rs:197-227`) |
| Swarm inbox ack (worker) | `swarm_workers.last_read_cursor` (`swarm/schema.sql:20`), one per run+worker | notification `event_cursor` | explicit `ack` on the next `swarm_wait` only (`swarm/wait.rs:21-22,134-140,298-324`). Registration seeds it with the brief's message id (`swarm.rs:554-555`) | `swarm_wait`, `swarm_inbox_wait`, `swarm_poll_wait` |
| Swarm inbox ack (coordinator) | `swarm_runs.coordinator_cursor` (`swarm/schema.sql:9`), one per run | notification `event_cursor` | same as above (`swarm/wait.rs:316-321`) | same |
| Watcher | `watchers.cursor` (`automation.rs:40-41`), `watcher_scan.scanned`, `watcher_queue(name,cursor)` with lane = thread root (`watchers.rs:61-72,626-629`) | per-event state: pending, acked, skipped or failed (`watchers.rs:649,674,928-957`); lease plus receipt | `ack_delivery`/`settle_delivery` (`watchers.rs:818-881`); at most 5 attempts (`watchers.rs:53`) | `next_event`, `lease_event`, `lease_matches`, `ack_*` |
| Task lease | `tasks.holder/epoch/lease_until` (`automation.rs:22-25`) | fencing epoch | claim/renew/settle | `automation::claim`, `change_task` |

- **`private_key` (`access.rs:254-264`).** An owner (trusted) session keys marks by the bare actor. A credential session keys them by `actor\ncredential-id\nsha256(caps)`. Rotating or re-scoping a token therefore starts the marks over **(inferred)**.
- **Nothing advances a mark on read.** `board_read` maps to `conversation_window` and `messages_window` (`board-mcp/src/tools/read.rs:130-131`). Neither writes a mark.
- **No per-thread mark exists anywhere.** `conversation_window` already accepts `filter.after`, but rejects any `after` that is not in the thread (`read.rs:319-381`). `messages_window` with `channel` and `after` gives "channel messages after X" (`read.rs:390-433`, predicate `read.rs:205-208`).
- **R4 assessment.**
  - **Read-channel.** `channel_seen` has the right shape: per actor and channel, a message-id watermark, monotonic, with a validated write. The UI advances it implicitly, though: a baseline at first sight and the head while viewing. An agent sharing the UI's actor key, for example after the UI's `switch_profile` to the agent's profile (`ui/src/state/workspace.rs:500`), would lose messages it never read **(inferred)**. Reusing it is safe only if agents never share a key with the UI. Otherwise add a separate table or a `consumer` column.
  - **Read-thread.** A new table is required, for example `(key, root) -> message`.
  - **Edits.** An id watermark never resurfaces edited messages. `Message.version`/`revision` (`core.rs:90-92`) could detect edits.

## 4. Addressing and notifications

- **Mentions.** Every `@token` is stored as a term in `mentions(message_id,handle)` (`core.rs:21,1042-1058`).
  - `settle` rewrites a handle that resolves uniquely in the directory to `@[actor]` (`actors.rs:389-486`). That rewrite fills `exact_mentions(message_id,actor)`, indexed `(actor,message_id)` (`actors.rs:14-15`).
  - Inside a run, `resolve` maps `@worker-name` and `@coordinator` to `@[actor]` (`swarm/feed.rs:109-179`).
  - **Outside a run, a short name does not resolve.**
    - The token grammar allows `@person/profile` (`prose.rs:140-146`).
    - A profile's default handle is its full id, for example `tom/lead-1`, unless a handle was set (`actors.rs:104-126`).
    - `settle` accepts only a unique exact handle match. A short-name hit becomes a candidate, not a rewrite (`actors.rs:427-455`).
    - So in an ordinary channel `@lead-1` is not rewritten and writes no `exact_mentions` row; only the `mentions` term "lead-1" is stored. `@tom/lead-1` does resolve.
  - **The directory only knows actors that appear somewhere.** It lists actors seen in `events`, `actor_profiles` or `sync_profiles`, or the bound actor itself (`actors.rs:213-216`). An agent that has never written anything and has no profile row is not resolvable **(inferred)**.
- **Swarm notifications** are rows in `swarm_notifications(run_id,target_worker,source_kind mention|dm|system,…,event_cursor)` (`swarm/schema.sql:32-38`). They are keyed by worker **name**, or the literal `coordinator`, not by actor.
  - They are written only when the post belongs to an active run: an explicit run, or a reply in a thread linked to exactly one readable active run (`swarm/feed.rs:256-279`).
  - A top-level channel post never belongs to a run, so an ordinary @mention outside a run produces no notification row, only `exact_mentions`.
  - Handoff and decision-request `to` fields also become targets (`swarm/feed.rs:312-317`, `swarm/coordination.rs:258-357`).
- **Budget.**
  - `max_notifications` defaults to 200, allowed range 0..100000 (`swarm.rs:446`, `swarm.rs:593-602`).
  - Peer wakes spend budget. Wakes aimed at the coordinator, or authored by a controller, do not (`swarm/feed.rs:91-107`).
  - When the budget is exhausted the board emits `swarm.notification_suppressed` (`swarm/feed.rs:94-101`). Hitting the limit sends a `system` notification to the coordinator (`swarm/feed.rs:64-75`).
  - DMs need budget too (`swarm/feed.rs:368-375`).
- **Inbox delivery.**
  - `poll_inbox` returns up to 256 notifications with `event_cursor > after`, filtered to readable channels, together with their messages and DMs (`swarm/wait.rs:240-297`).
  - `swarm_poll_wait` (`swarm/wait.rs:230-238`) is a pure read that needs no Post.
  - An ack must be the exact cursor of a notification in the caller's own inbox (`swarm/wait.rs:298-310`).
- **Broadest existing "addressed to me" predicate.** It is in `swarm_entries` (`swarm/feed.rs:483-493`): an exact mention, a notification row, a decision request `to` me, a handoff `to` my worker, or evidence replying to my record.
- **R5 push query.** No query today returns everything that should reach actor X. **(inferred)** One could be built as the union of:
  - (a) for each run where X is a worker, `swarm_notifications` with `event_cursor > swarm_workers.last_read_cursor`;
  - (b) for runs X coordinates, the `coordinator` rows past `coordinator_cursor`;
  - (c) `exact_mentions` where `actor = X` and `message_id > W`, for a new per-actor watermark `W`.

  All three live in the single events cursor space (message ids, `swarm_notifications.event_cursor` and `swarm_dms.event_cursor` are all event cursors), so one per-actor delivered cursor could acknowledge the union. A watcher with `filter.mentions="@[X]"` registered under X's credential already gives a durable, leased, ackable queue for (c) (`watchers.rs:271-383`, `watchers.rs:716-881`). Watchers always start at the head (`watchers.rs:298`).

## 5. Attention and decisions

- **Decision records.**
  - `decision-request@1` is `{to, summary, handoff?}`, closed with `additionalProperties:false` (`swarm/coordination.rs:192-196`). The serde type uses `deny_unknown_fields` (`swarm/coordination.rs:121-127`).
  - A run is required ("coordination records require a readable swarm", `swarm/coordination.rs:251-254`). The author must be a participant or operator (`swarm/coordination.rs:309-318`).
  - A resolution is free-text `{request, summary}`. Only the addressed actor or its person may write it, and only once (`swarm/coordination.rs:326-342`).
  - There is no options or choice field, so allow once / always allow / deny would need a v2 schema or a new kind, added to the `record_on` match (`swarm/coordination.rs:234-240,258-345`) and to `current_run_actions.sql`.
  - A permission request from an agent outside any run cannot be stored as evidence today.
- **`attention(actor)`** (`swarm/coordination.rs:597-644`) merges two sources:
  - Run actions from `current_run_actions.sql`: `decision` (unresolved), `verification` (only when a check did not pass), and `launch_failed`. `awaiting_verification` is excluded (`swarm/coordination.rs:610`, `current_run_actions.sql:10-31`).
  - Tasks in `blocked`/`failed`.

  `action_required` is set for decisions whose `to` equals the caller, and for launch failures the caller can control (`swarm/coordination.rs:618-619`).
- **Review cards.** A passing verification drops out of `current_run_actions` (`current_run_actions.sql:24-25`), so no "ready for review and merge" item exists. A new action kind would be needed.

## 6. Swarm runs, roles, workers, coordinator

- **`swarm_runs`** columns (`swarm/schema.sql:1-11`): `slug`, `goal`, `channel`, `root_id`, `repo_root`, `coordinator_actor`, `status` (active|completed|stopped), `max_notifications`, `notifications_sent`, `coordinator_cursor`, `stop_cursor` and `start_fingerprint`.
  - Nothing ever sets `completed`. Stop writes `stopped` (`swarm.rs:561-569`).
  - The only mutable setting is `max_notifications` (`swarm.rs:570-591`).
  - There is no parent-run or tier field.
- **Coordinator identity.**
  - `coordinator_actor` is the actor that called `swarm_start` (`swarm.rs:481-482`). No API transfers it; `grep "UPDATE swarm_runs SET"` finds only status, limit, notifications_sent and coordinator_cursor.
  - `operator` is `owned_by(coordinator, actor)`, which covers the coordinator profile and its person (`swarm.rs:80-82`, `core.rs:1030-1035`).
  - `may_control` requires Post plus `owned_by`, or a trusted unprofiled owner (`swarm.rs:83-87`).
  - **Consequences.**
    - The human `tom` and the lead `tom/lead-1` share one coordinator inbox and one `coordinator_cursor` (`swarm/wait.rs:33-35,207-216,316-321`). An ack by either one acks for both.
    - Escalating a decision-request with `to:"tom"` to the human behaves differently depending on who writes it. `attention("tom")` marks it action-required in both cases (`swarm/coordination.rs:618`).
      - **A worker writes it.** The target resolves to `coordinator` (`swarm/coordination.rs:322-324`). It lands in the shared coordinator inbox, so the lead agent is woken, not a separate human inbox.
      - **The lead writes it.** The target is again `coordinator`, but it is dropped because it equals the author's own inbox name (`swarm/coordination.rs:357`). No notification row is written.
    - A plain `@tom` inside a run thread notifies no one when the coordinator is `tom/lead-1`. `resolve` matches only the `coordinator` keyword, the exact coordinator actor, or worker names (`swarm/feed.rs:148-168`), and `name_for("tom")` is `None` (`swarm/feed.rs:319-327`, `swarm.rs:105-114`).
    - `owned_by` works in one direction only (`core.rs:1030-1035`). If bare `tom` starts a run, `tom/lead-1` is neither its operator nor a controller.
    - A worker such as `tom/orch` cannot register workers in the lead's run (`control` at `swarm.rs:88-97`). It can only start its own run.
    - The lead `tom/lead-1` cannot control a run coordinated by `tom/orch` (`owned_by` fails). Only the person `tom` can.
- **`swarm_workers`** columns (`swarm/schema.sql:12-24`): `name`, `actor`, `role_slug`, `pinned_role_version`, `pinned_system_prompt`, `pinned_skills_json`, `brief`, `workspace_path`, `branch_name`, `thread_id`, `status` (registered|working|done|stopped|launch_failed), `model`, `workspace_mode`, `session_ref`, `last_read_cursor`, `checked_in_at`, `last_activity_at` and `launch_error`. Each `(run,name)` and `(run,actor)` is unique.
  - The worker actor is forced to `{coordinator's person}/{name}` (`swarm.rs:530-531`), so every agent in a run, whatever its harness or subscription, is a profile of one person.
  - The name grammar is `valid_slug(24)`: `[a-z0-9_-]`, leading alnum (`swarm.rs:247-253`).
  - `model`, `workspace_mode` and `session_ref` are self-reported at check-in, max 128/64/1024 characters (`swarm/coordination.rs:454-540`). There is no harness, effort or subscription field. A grep for `harness|effort|model` finds only these.
  - Registering with a role requires the trusted owner (`swarm.rs:533-536`). Up to 128 workers are allowed (`swarm.rs:548`).
- **Roles.**
  - Tables `agent_roles(slug,name,description,is_builtin,system_prompt,default_system_prompt,version)` and `role_skills` to `skill_bundles` (`roles.sql:1-16`).
  - Built-in presets: implementer, verifier, reviewer, architect, documenter, designer (`roles.rs:25-68`). There is no lead, orchestrator or tester.
  - Every role-library read or write requires the owner (`roles.rs:214-231`).
  - The worker protocol text is `SWARM_WORKER_PROTOCOL` (`roles.rs:10-16`). A worker receives a pinned copy of its role (`swarm/assignment.rs:51-93`).

## 7. Tasks

- **States.** waiting, ready, claimed, blocked, failed, completed and canceled. `expired` is derived only in views (`automation/tasks.rs:153`, `observation_threads.sql`). Open means not completed, failed or canceled (`tasks.rs:785`).
- **Task identity.** `tasks.id` is the thread root's message id (`automation.rs:22-23`). That gives one thread per task and no per-channel numbering such as T-1.
- **Assignee.** `assignee` must be a profile of the owner's person, matching `[a-z][a-z0-9-]{0,31}` (`tasks.rs:390-409`). That grammar is narrower than worker names, which allow `_` and a leading digit.
- **Lease.** 30..3600 s (`tasks.rs:966-970`, `1189-1191`).
  - Expiry is lazy, on claim or change (`expire_one`, `tasks.rs:299-310`). `expire_leases` covers it in bulk but is owner-only (`tasks.rs:273-297`).
  - A claim needs `state=ready` and an assignee that is empty or equal to the claimer (`tasks.rs:1071-1099`).
- **Holds.** `blocked` can carry a `task_holds.kind` of 1..64 `[a-z0-9._-]` characters; `edited` is reserved (`tasks.rs:1211-1228`).
- **Missing concepts.** There is no in-review state, wanted-role field or branch field on tasks; `branch_name` exists only on `swarm_workers`. The nearest thing to review is the handoff/verification evidence.
- **Prerequisites.**
  - They are stored in `task_needs(task,need)` (`automation.rs:27-30`).
  - A task has at most 20 direct prerequisites (`tasks.rs:312-320`).
  - A prerequisite must exist and must not be canceled (`tasks.rs:321-338`). The checks also reject cycles and more than 500 transitive prerequisites (`tasks.rs:349-375`).
  - A waiting task becomes ready once all its prerequisites complete. Completing a task promotes its waiting dependents in the same transaction (`tasks.rs:1300-1312`).
- **Creating a task.** A new root needs Post (`tasks.rs:553-558`). Adopting an existing thread needs Task (`tasks.rs:560`). A claim at creation also needs Read and Task (`tasks.rs:562-565`).
- **Plans.** `PlanItem{key,text|thread_id,needs,for(assignee),attachment_ids,no_sync}` (`tasks.rs:711-730`). `create_plan_for_run` links tasks to a run through `swarm_plan_tasks` (`tasks.rs:761-778`).

## 8. Settings

- **No board-level settings table exists.**
  - Precedents: the singleton `claim_namespace(id CHECK(id=1))` (`automation.rs:38-39`), per-source `sync_settings` (`sources/mod.rs:256`), per-draft `composer_settings` (`drafts.rs:52-54`), and the per-run `swarm_runs.max_notifications`.
  - Nothing holds a tier toggle, allowed directories or a silence timeout.
- **UI settings file.** The UI persists only `Layout{sidebar,thread,collapsed,zoom_percent}` in `<database_path()>.ui.json` (`ui/src/state/layout.rs:5-33`).
  - It loads at most 1024 bytes (`layout.rs:39`).
  - Its path comes from `BOARD_DB`/`BOARD_NAME` env, not from the open database (`local.rs:74-84`).
  - Only the UI reads it, so a toggle stored there is invisible to MCP or CLI agents **(inferred)**.

## 9. Actors and credentials

- **No actor registry exists.** There is no actors table and no creation step. The directory is derived from `events`, `actor_profiles` and `sync_profiles` (`actors.rs:213-216`).
- **Actor names.** An actor is `person` or `person/profile` (`core.rs:178-188`).
  - Default identity comes from env: `BOARD_USER`, `USER` or `USERNAME`, plus `BOARD_PROFILE` (`local.rs:86-98`).
  - The profile grammar is `[A-Za-z][A-Za-z0-9-]{0,31}`, lowercased (`local.rs:100-111`). `agent_profile_name` also accepts the swarm slug grammar (`local.rs:113-121`).
- **Credentials.**
  - Table `access_credentials(id,digest,actor,scope,expires,revoked)` (`access.rs:26-27`).
  - `issue_credential` is owner-only and returns a `bd1_…` token stored as SHA-256 (`access/registry.rs:468-491`).
  - `bind_token`/`bind_env(BOARD_TOKEN)` bind a connection permanently (`access.rs:613-631`). `with_profile_request` serves per-request identities (`access.rs:648-703`).
- **Owner sessions.** A session with no token is the trusted owner and may act as any actor; `Access::actor` passes when unbound (`access.rs:232-253`). The code says it outright: "Programs trusted with the database file itself are still its administrators" (`access/private_channels.rs:6`).
- **Profile presentation.** `actor_profiles(id,handle,name,verified)` is set by `set_actor_profile`. `verified=1` is stored when the profile was set through a credential (`actors.rs:251-296`).
- **Worker binding.** `RUN/NAME` (`swarm.rs:147-178,309-328`).

## 10. Presence and silence

- **Typing indicator.** `typing_presence(root,actor,status,expires)` lasts at most 120 s and is not an event (`presence.rs:1-33`).
- **Worker activity.** `swarm_workers.checked_in_at` and `last_activity_at` are written by:
  - check-in (`swarm/coordination.rs:463-477`);
  - a public post in the run (`swarm/feed.rs:87-90`);
  - a DM (`swarm/feed.rs:374`);
  - done (`swarm/wait.rs:353-356`).

  Waits, after first contact, do not write them; neither do reads or task renewals.
- **Last activity per actor.** `events(actor)` is indexed (`projections.rs:15`), so the latest activity of any actor is queryable through `events.created_at`.
- **No timer.** Core has no background sweeper. Task lease expiry is the only time-based reopen, and it is lazy.

## Hotspots (line counts)

- **Schema and setup:**
  - `core.rs` (1058 lines): `SCHEMA` at 9-31, `DB_VERSION` at 245, init chain at 340-356, `Message` struct at 56-97, `get_on` at 445-503.
  - `lib.rs` (32 lines): module and export list.
  - `errors.rs` (63 lines): `Kind` enum. Error codes are string literals at call sites, so new errors rarely touch this file.
- **Swarm:**
  - `swarm/schema.sql` (45 lines).
  - `swarm.rs` (602 lines): `WORKER_SELECT` and positional `worker()` at 267-294, insert at 554.
  - `swarm/feed.rs` (551 lines): the `publish_public_on` choke point for every post.
  - `swarm/coordination.rs` (645 lines): schemas, `record_on`, `attention`.
  - `current_run_actions.sql` (31 lines): shared by `attention` and `observe`.
  - `swarm/wait.rs` (371 lines).
- **Other modules:**
  - `access.rs` (707 lines).
  - `automation/tasks.rs` (1343 lines).
  - `automation/watchers.rs` (1021 lines).
  - `read.rs` (576 lines).
  - `feed.rs` (415 lines).
  - `directory.rs` (148 lines).
- **Positional `INSERT … VALUES` with no column list** (break on any new column):
  - `core.rs:398,772` (channels);
  - `swarm/coordination.rs:347` (swarm_evidence);
  - `feed.rs:299` (activity_seen);
  - `actors.rs:286` (actor_profiles);
  - `core.rs:1010,1047,1052` (reactions, mentions, exact_mentions);
  - `presence.rs:32`;
  - `tasks.rs:1227,1339` (task_holds).

## Implications (facts mapped to requirements)

- **R8, schema changes.** Any new table or column bumps `DB_VERSION` (`core.rs:245`). The bump makes every existing board unopenable, and the constant is a single collision line.
  - **(inferred)** Give the schema to one owner, or have each slice add its own module `init` and `.sql` file and reconcile the version once at merge.
  - Avoid positional inserts in new code.
- **R4, read-thread and read-channel.** Add per-actor marks keyed by `private_key(actor)`.
  - **Thread:** a new table, for example `thread_seen(key, root, message)`.
  - **Channel:** reuse `channel_seen` only if the UI can never share the key. Otherwise use a separate `agent_channel_seen` or add a consumer column.
  - **Reads:** use `conversation_window` and `messages_window` with `filter.after`. `full=true` bypasses the mark.
  - **Advance:** move the mark only to the highest message actually returned, never to the head.
- **R5, hook delivery.** Add a per-actor delivery cursor in the events cursor space, plus one query (or core method) over:
  - worker inboxes past `last_read_cursor`;
  - coordinator inboxes past `coordinator_cursor`;
  - `exact_mentions(actor = X) > cursor`;
  - optionally, open decision requests `to` X.

  Requests addressed to the human currently land in the lead's coordinator inbox. A human-facing inbox needs its own target.
- **R5 and R6, mention resolution.** Agents should call `set_actor_profile` at setup (unique handle, directory presence) so that `@handle` resolves to `exact_mentions`. Short names such as `@lead-1` do not resolve today.
- **R6, leads.** A lead posting to a new channel creates it implicitly (needs Post), but emits no `channel.created` event; `create_channel_as` does emit one.
  - Registering a worker with a role requires the trusted owner, so a credential-bound lead cannot assign roles (`swarm.rs:533-536`).
  - Lead, orchestrator and tester roles do not exist. They must be added to `PRESETS` (`roles.rs:25-68`) or created as custom roles.
- **R7, two-tier.** No settings table exists. **(inferred)** A board-level singleton, after the `claim_namespace` pattern, or a per-run column is needed. The `.ui.json` file is invisible to agents.
  - **Two runs, one tier each.** An orchestrator worker cannot add workers to the lead's run (`control`), but it can start its own run as coordinator. The lead cannot then control that run; only the person can.
  - **Asking upward.** Worker decision-requests to the coordinator already route to the coordinator's inbox, which covers the orchestrator-to-lead path inside one run.
- **R2, mixed harnesses.**
  - Every worker in a run is `{coordinator person}/{name}`, so the principal is shared.
  - Harness identity can only be self-reported today, through `model`/`session_ref` at check-in. No harness or subscription column exists.
  - An owner session (DB file access, no `BOARD_TOKEN`) can act as any actor.
  - Worker names allow `_` and a leading digit; task assignees do not.
- **R1 and R7, attention UI cards.** Permission prompts and "ready for review and merge" have no model today.
  - A decision-request has no options field and requires a run.
  - A passing verification leaves `attention`.
  - New evidence kinds would touch `swarm/coordination.rs` (schemas, `record_on`, `attention`) and `current_run_actions.sql`.
- **R7 silence timeout.** Core has no sweeper.
  - `last_activity_at` ignores waits and reads, and is set only for run workers.
  - `events(actor)` can supply last activity. Reopening a task needs a caller-driven sweep, like the owner-only `expire_leases`.

## Open questions

- Should agent marks share the UI's `private_key`, which is bare actor for an owner session? The UI auto-advances `channel_seen` at first sight and while viewing.
- Should the human get an inbox separate from the lead's coordinator inbox? Today `operator` merges the person with the coordinator profile.
- Should `full` contents reset the watermark, or leave it unchanged?
- Should edited messages count as unread? Ids do not move on edit, but `revision`/`version` do.
- Is breaking existing boards with a `DB_VERSION` bump acceptable, given that the docs already say older formats are not migrated? Or should an additive migration path be built first?
- Where does the one-tier/two-tier toggle live: a board singleton or a per-run column? Who may change it: owner only, or the lead too?
- How should hooks identify the agent: `BOARD_TOKEN` credential, `BOARD_PROFILE` env, or a `--worker RUN/NAME` binding? This decides which `private_key` the watermarks use.
