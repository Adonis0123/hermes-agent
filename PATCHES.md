English | [简体中文](PATCHES.zh-CN.md)

# Fork patches

This fork is [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) plus a short, linear overlay.
`main` = upstream + the commits below, re-applied by **rebase** on every upstream sync.
`upstream-main` is the upstream commit the current overlay is based on; it moves forward at each sync. Each sync is tagged `v<upstream-tag>-adonis.<n>`.

Since v0.23.6 Feishu is not in core (`cad3ea20c7`): it ships as the official `feishu` plugin, and the Feishu
half of this overlay lives in the plugin fork [Adonis0123/hermes-official-plugins](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md) (branch `adonis`,
installed as `~/.hermes/plugins/feishu`). Patches 2, 6 and 7 are there in full and patch 8 in part; their
numbers stay so both files tell one story. The overlay commits that moved there (moved to the Feishu plugin,
已迁到飞书插件): `bf066520345fddfb2d82b02444cccc813f4ef528`, `905d3c0d4bb6633b503d8baf780bbe72076eecf3`, `07ebbd3824942c91f37f947d0e804a6310db581e`, `0c86563dbbfdc284d95f6a9fcb3ab380a27ea18a`, `1660ef513816e0b0eb5bcd0fb62a7649609c0955`, `790897c00378aa449092d3ad6f4d0a8d5407fb68`, `9439ff7d10a6d2bd5d511ec5e9fcfc431b074565`, `8110e0f7ca2d3999031bf4a52caa1d1b70435e60`.

| # | Patch | Area | Upstream-able? |
|---|-------|------|----------------|
| 1 | [Keep one edit stream across tool rounds](#1-keep-one-edit-stream-across-tool-rounds) | gateway core | Maybe |
| 2 | [Quiet Feishu replies, CardKit stream card, plugin send](#2-quiet-feishu-replies-cardkit-stream-card-plugin-send) | moved to the Feishu plugin | Partly |
| 3 | [Owner tips and a short model line on `/new`](#3-owner-tips-and-a-short-model-line-on-new) | gateway + CLI config | Partly |
| 4 | [Retry device-code polls on transport errors](#4-retry-device-code-polls-on-transport-errors) | CLI auth | Yes |
| 5 | [Failed-turn notices follow `display.language`](#5-failed-turn-notices-follow-displaylanguage) | agent + gateway copy | Yes |
| 6 | [Feishu sender display-name overrides](#6-feishu-sender-display-name-overrides) | moved to the Feishu plugin | Yes |
| 7 | [Optional Feishu stream card header](#7-optional-feishu-stream-card-header) | moved to the Feishu plugin | Yes |
| 8 | [Feishu card clicks get a toast and a delivered confirmation](#8-feishu-card-clicks-get-a-toast-and-a-delivered-confirmation) | gateway core (Feishu half in the plugin) | Yes |
| 9 | [Shutdown flush keeps a real sender id and drops unowned messages](#9-shutdown-flush-keeps-a-real-sender-id-and-drops-unowned-messages) | gateway core | Yes |
| 10 | [Gateway session listing avoids SQLite temp-sort disk spills and skips `system_prompts` for compact callers](#10-gateway-session-listing-avoids-sqlite-temp-sort-disk-spills-and-skips-system_prompts-for-compact-callers) | persistence + gateway | Yes |

## 1. Keep one edit stream across tool rounds

Commits: [`7bbf757f09`](https://github.com/Adonis0123/hermes-agent/commit/7bbf757f090b017b54c790ce15402dd3ef8698d0)

**What it does.** The stream consumer asks the adapter an optional question,
`stream_is_message_for_chat(chat_id, metadata)`. When the adapter answers `True`, a tool
segment break no longer finalizes the edit-transport message, and the whole turn is one
cumulative stream. Adapters without the method behave exactly as upstream.
The Feishu CardKit card (patch 2) uses it so one answer stays in one card across tool rounds.

**Files.** `gateway/stream_consumer.py`

**Config keys.** None. The hook is dormant unless an adapter implements it.

**Upstream-able?** Maybe. It is a small, opt-in adapter capability. Upstream is moving
stream-as-message delivery to its draft transport, so it would need to be proposed as an
adapter capability rather than a Feishu special case.

## 2. Quiet Feishu replies, CardKit stream card, plugin send

Moved to the Feishu plugin fork (moved to the Feishu plugin): see its [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md).
Nothing of it is left in core.

## 3. Owner tips and a short model line on `/new`

Commits: [`a24d61033e`](https://github.com/Adonis0123/hermes-agent/commit/a24d61033e12f6abcb10a06ed9747516db495cb4), [`42019ab4f6`](https://github.com/Adonis0123/hermes-agent/commit/42019ab4f60b7e6e626649fef59e69c6e209761e), [`973abc6380`](https://github.com/Adonis0123/hermes-agent/commit/973abc6380d7d8b0547f8766b7e2fbccf76a974f)

**What it does.** `display.tips` supplies the line appended to gateway `/new` and `/reset`.
A non-empty list is the whole pool: one line is drawn at random, printed without the tip label,
and the same chat does not get the same line twice in a row. The reset notice shows only the
Model line; provider and context length stay on `/status`.

**Files.** `gateway/run_turn.py`, `gateway/slash_commands_session.py`,
`hermes_cli/tips.py`,
`tests/gateway/test_reset_display_tips.py`, `tests/gateway/test_session_info.py`, `tests/hermes_cli/test_display_tips.py`

**Config keys.** `display.tips` (list of strings, default `[]` = built-in tips).

**Upstream-able?** Partly. `display.tips` is a generic setting. The shorter reset notice is a
preference and removes information upstream shows on purpose.

## 4. Retry device-code polls on transport errors

Commits: [`a24d61033e`](https://github.com/Adonis0123/hermes-agent/commit/a24d61033e12f6abcb10a06ed9747516db495cb4), [`5b5ab87295`](https://github.com/Adonis0123/hermes-agent/commit/5b5ab87295138a6bbd2af8a072a6c8897b2f3e7c)

**What it does.** The shared RFC 8628 poller (`_poll_device_token_generic`, used by the xAI Grok
OAuth and Nous logins) treats an `httpx.TransportError` like `authorization_pending`: it sleeps one
interval and polls again until the code expires. Before, one dropped TLS handshake
(`SSL: UNEXPECTED_EOF_WHILE_READING`, seen against `auth.x.ai`) ended the login while the user was
still approving the code.

**Files.** `hermes_cli/auth_device_flow.py`, `tests/hermes_cli/test_auth_nous_provider.py`

**Config keys.** None.

**Upstream-able?** Yes. It is a small, provider-neutral robustness fix.

## 5. Failed-turn notices follow `display.language`

Commits: [`a24d61033e`](https://github.com/Adonis0123/hermes-agent/commit/a24d61033e12f6abcb10a06ed9747516db495cb4), [`5b5ab87295`](https://github.com/Adonis0123/hermes-agent/commit/5b5ab87295138a6bbd2af8a072a6c8897b2f3e7c)

**What it does.** The assistant boundary row that closes a failed turn ("Your request was not
processed…" / "This turn did not complete…") is chosen in the active language through
`agent.i18n.get_language()` (`HERMES_LANGUAGE` > `display.language` > `en`). Chinese (`zh`) has its
own copy; every other language keeps the English text. `untyped_failed_turn_display_kind` recognizes
the notice in any shipped language, so legacy rows still read back as boundaries. The English
constants and `failed_turn_notice(turn_messages)` stay compatible; it takes an optional `lang=`.

**Files.** `agent/turn_failure_copy.py`, `gateway/run_turn_persistence.py` (moved out of `gateway/run_turn.py` in v0.22.0),
`tests/agent/test_turn_failure_copy_language.py`

**Config keys.** None new; reads `display.language`.

**Upstream-able?** Yes. It is a small i18n extension; upstream would likely want the copy moved into
`locales/*.yaml`.

## 6. Feishu sender display-name overrides

Moved to the Feishu plugin fork (moved to the Feishu plugin): see its [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md).
Nothing of it is left in core.

## 7. Optional Feishu stream card header

Moved to the Feishu plugin fork (moved to the Feishu plugin): see its [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md).
Nothing of it is left in core.

## 8. Feishu card clicks get a toast and a delivered confirmation

The adapter half (reply anchor, toast, the `card_click` fast lane in the synthetic-event mixin) moved to the
Feishu plugin fork, see its [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md). The core half stays here:

When a plugin registered a card click's command, the plugin's adapter marks the event
`_hermes_plugin_command_inline`. The runner's `_handle_message` honours the mark right after admission
(authorization, `pre_gateway_dispatch`, estop) and before `_hm_pre_turn_intercepts`:
`_hm_dispatch_inline_plugin_command` applies the idle path's slash access gate and command hooks, runs the
plugin through `_hm_dispatch_quick_and_plugin_commands`, and returns. It never queues behind, interrupts or
starts an agent turn, even when the handler raised. Concurrent clicks each run.

**Files.** `gateway/run_inbound.py`

**Config keys.** None.

**Upstream-able?** Yes, together with the plugin half.

## 9. Shutdown flush keeps a real sender id and drops unowned messages

Commits: `7c91536f90`.

**What it does.** At shutdown `_serialise_value` writes each queued `MessageEvent` to
`<home>/pending_messages/`. It used to read a fixed list of attributes (`session_id`, `platform`,
`sender_id`, `sender_name`, `reply_to`, `media`, `raw_event`) and `str()` any value that was not
JSON-safe. `MessageEvent.sender_id` is a method, so the file held `<bound method ...>` followed by the
repr of the whole event; the other names are not `MessageEvent` fields at all. Now `sender_id` is
called and stored as the id it returns, and the payload takes real fields: `sender_name`
(`user_name`), `message_id`, `message_type` (its value), `platform` and `chat_id` from `source`,
`reply_to_message_id`, `media_urls`. `session_id` stays a passthrough for look-alike events that
carry one. A value that is not JSON-safe is left out, never `str()`-ed.

At startup `_recover_one_payload` resolves the file's session key to a session id. When the resolver
answers `None` (no session owns the key, e.g. a Feishu card click whose key
`agent:main:feishu:group:<chat>:<user>` never opened a session), the file used to be kept with a
WARNING on every start, although no later start can recover it: replay only appends a user row.
Once the payload is 7 days old (`_UNOWNED_DISCARD_AFTER_S`; its `ts`, else the file's mtime),
`_discard_unowned_payload` logs one WARNING with the session key and the first 200 characters of the
text, deletes the file, and the payload is not counted as recovered. Until then the file is kept with
the old WARNING, which now says it will be discarded after 7 days if still unowned. A resolver that
raised, a `(session_id, None)` answer, a call without a resolver, unreadable or malformed files keep
the file as before.

Why wait: upstream's `resolve_session_id_for_key` documents `None` as "preserve the flush file", and it
also answers `None` when the key's profile store cannot be opened, when the routing lookup fails
(`_peer_row` logs that at DEBUG), and when the only row started after the flush. The grace period
lets such a transient failure clear. Known limit: if one lasts over 7 days, a real message is deleted,
with its first 200 characters in the log.

**Files.** `gateway/shutdown_flush.py`, `tests/gateway/test_shutdown_flush.py`

**Config keys.** None.

**Upstream-able?** Yes. The serialiser half is an upstream bug.

**Dropping it.** When upstream's `_serialise_value` stores a string `sender_id` for a real
`MessageEvent`, drop the serialiser half. When upstream stops keeping files whose key no session owns,
drop the recovery half. Keep `test_real_message_event_stores_sender_id_string` and
`test_recover_deletes_payload_no_session_owns` until both are gone, then remove this entry.

## 10. Gateway session listing avoids SQLite temp-sort disk spills and skips `system_prompts` for compact callers

**What it does.** `persistence.sqlite.conversation._store.gateway.list_gateway_sessions` used to run
`ORDER BY last_active DESC` in SQLite over `SELECT sessions.*, COALESCE(sp.prompt, sessions.system_prompt) ...`.
Because `last_active` is a correlated scalar expression with no `LIMIT`, SQLite materialized a
temporary B-tree sorter (`USE TEMP B-TREE FOR ORDER BY`) containing every matched row's wide
`system_prompts.prompt` text, spilling tens of megabytes to temporary sort files on every 5-minute
`channel_directory.json` refresh.

Now `list_gateway_sessions` drops SQL `ORDER BY` and sorts the returned rows in Python with
`_sqlite_desc_sort_key` (matching SQLite's `ORDER BY ... DESC` storage-class order including `NULL`s),
so neither full nor compact reads trigger a SQLite external sort. It also adds `compact_rows: bool = False`
(matching `list_sessions` and `summary`): when `True`, it projects `_compact_session_cols` and skips
the `LEFT JOIN system_prompts`. If an unmigrated legacy `state.db` opened read-only lacks newer
`SCHEMA_SQL` columns (`OperationalError: no such column`), it falls back to `PRAGMA table_info(sessions)`
(read-only, no migration) to project the table's live non-prompt columns. Both
`gateway/channel_directory.py::_build_from_sessions_db` and `hermes_cli/status.py::_render_sessions` pass
`compact_rows=True` since neither reads `system_prompt`.

**Files.** `persistence/sqlite/conversation/_store/gateway.py`, `persistence/conversation/sessions.py`,
`persistence/sqlite/conversation/sessions.py`, `gateway/channel_directory.py`, `hermes_cli/status.py`,
`tests/contracts/_reference/conversation/sessions_listing.py`,
`tests/persistence_sqlite/conversation/test_gateway_listing_no_temp_sort.py`

**Config keys.** None.

**Upstream-able?** Yes. Pure performance and disk-write fix with full backward compatibility.

**Dropping it.** When upstream's `list_gateway_sessions` no longer uses `USE TEMP B-TREE FOR ORDER BY`
and `_build_from_sessions_db` skips reading `system_prompts`, drop this patch and keep
`tests/persistence_sqlite/conversation/test_gateway_listing_no_temp_sort.py` only until verified upstream.

## Sync procedure

Run in the fork checkout, with `origin` = this repo and `upstream` = NousResearch
(adjust remote names to your clone).

```bash
git fetch upstream main
git switch main
old_base=$(git merge-base main upstream/main)   # upstream commit the overlay sits on now
git branch -f pre-sync main                   # local safety anchor
git branch -f upstream-main upstream/main
git rebase upstream-main                      # re-apply the overlay
git range-diff "$old_base"..pre-sync upstream-main..main   # review each patch after the rebase
git log --oneline "$old_base"..pre-sync   # every overlay commit must show up in the range-diff
scripts/run_tests.sh tests/gateway/test_reset_display_tips.py \
  tests/gateway/test_session_info.py tests/hermes_cli/test_display_tips.py \
  tests/agent/test_turn_failure_copy_language.py tests/hermes_cli/test_auth_nous_provider.py \
  tests/gateway/test_shutdown_flush.py tests/agent/test_i18n.py \
  tests/persistence_sqlite/conversation/test_gateway_listing_no_temp_sort.py -q
# Feishu half: rebase the plugin fork's `adonis` onto the sha in plugin-catalog/feishu.yaml, then run its
# suite (see that repo's PATCHES.md, "Tests").
hermes feishu send --help >/dev/null   # plugin CLI that scripts post through
BASE=$(git describe --tags --abbrev=0 upstream-main)   # e.g. v2026.9.21
TAG="$BASE-adonis.<n>"; echo "$TAG"   # n = 1, 2, ... per sync on the same upstream tag
git tag "$TAG"
git push origin upstream-main
git push --force-with-lease origin main
git push origin "$TAG"
```

Code you cannot find in the new upstream may be overlay that was not replayed: check the
`git log` list above before calling it removed upstream.
If a patch conflicts, re-read the new upstream code first and keep the patch's intent;
update the patch's section here when its files or keys change.

## Getting updates as a user of this fork

Clone this fork so that `origin` points to it. `hermes update` fast-forwards to `origin/main` and
resets to it when history diverged (which happens after each rebase-and-force-push sync).
Because `main` carries commits that upstream does not have, the updater's upstream check
(once you let it add an `upstream` remote) prints
"Skipping upstream sync to preserve your changes" and does not pull NousResearch directly;
you receive upstream changes when this fork syncs.
Uncommitted local changes are stashed around the update. Keep your own commits on a separate
branch: on a custom branch the updater merges `origin/main` instead of resetting.
