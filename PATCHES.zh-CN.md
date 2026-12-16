[English](PATCHES.md) | 简体中文

# Fork 补丁说明

本 fork 等于 [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) 加一小段线性 overlay（叠加补丁）。
`main` = 上游 + 下列提交，每次同步上游时用 **rebase** 重新叠上。
`upstream-main` 指向当前 overlay 所基于的上游提交，每次同步时向前移动。每次同步打一个 `v<上游 tag>-adonis.<n>` 标签。
本文以英文版为准。

| # | 补丁 | 范围 | 能否提交上游 |
|---|------|------|--------------|
| 1 | [跨工具轮保持同一条编辑流](#1-跨工具轮保持同一条编辑流) | gateway 核心 | 也许 |
| 2 | [飞书安静回复、CardKit 流式卡片、插件发送命令](#2-飞书安静回复cardkit-流式卡片插件发送命令) | 已迁到飞书插件 | 部分可以 |
| 3 | [`/new` 自定义提示语和精简模型行](#3-new-自定义提示语和精简模型行) | gateway + CLI 配置 | 部分可以 |
| 4 | [设备码轮询遇到网络错误时重试](#4-设备码轮询遇到网络错误时重试) | CLI 认证 | 可以 |
| 5 | [失败轮提示跟随 `display.language`](#5-失败轮提示跟随-displaylanguage) | agent + gateway 文案 | 可以 |
| 6 | [飞书发送者显示名覆盖](#6-飞书发送者显示名覆盖) | 已迁到飞书插件 | 可以 |
| 7 | [飞书流式卡片标题栏可关闭](#7-飞书流式卡片标题栏可关闭) | 已迁到飞书插件 | 可以 |
| 8 | [飞书卡片按钮点击后有提示且确认能发到群里](#8-飞书卡片按钮点击后有提示且确认能发到群里) | gateway 核心（飞书那半在插件） | 可以 |
| 9 | [关机暂存记下真实发送人，删掉无主消息](#9-关机暂存记下真实发送人删掉无主消息) | gateway 核心 | 可以 |
| 10 | [网关会话列表避开 SQLite 外部排序写盘，轻量调用跳过 `system_prompts` 联表](#10-网关会话列表避开-sqlite-外部排序写盘轻量调用跳过-system_prompts-联表) | 持久层 + gateway | 可以 |

v0.23.6 起飞书不在核心里了（`cad3ea20c7`），改由官方 `feishu` 插件提供。叠层里飞书那一半放在插件 fork
[Adonis0123/hermes-official-plugins](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md)（分支 `adonis`，装在 `~/.hermes/plugins/feishu`）。补丁 2、6、7
整个在那边，补丁 8 一部分在那边；编号不变。已迁到飞书插件的叠层提交：`bf066520345fddfb2d82b02444cccc813f4ef528`、`905d3c0d4bb6633b503d8baf780bbe72076eecf3`、`07ebbd3824942c91f37f947d0e804a6310db581e`、`0c86563dbbfdc284d95f6a9fcb3ab380a27ea18a`、`1660ef513816e0b0eb5bcd0fb62a7649609c0955`、`790897c00378aa449092d3ad6f4d0a8d5407fb68`、`9439ff7d10a6d2bd5d511ec5e9fcfc431b074565`、`8110e0f7ca2d3999031bf4a52caa1d1b70435e60`。

## 1. 跨工具轮保持同一条编辑流

提交：[`7bbf757f09`](https://github.com/Adonis0123/hermes-agent/commit/7bbf757f090b017b54c790ce15402dd3ef8698d0)

**作用。** stream consumer（流式输出消费者）会调用适配器的可选方法
`stream_is_message_for_chat(chat_id, metadata)`。返回 `True` 时，工具分段不再封住当前编辑消息，
整轮回答算一条累积流。没有这个方法的适配器行为与上游完全一致。
补丁 2 的飞书 CardKit 卡片靠它让一次回答跨工具轮留在同一张卡片里。

**文件。** `gateway/stream_consumer.py`

**配置项。** 无。适配器不实现该方法时这段代码不生效。

**能否提交上游？** 也许。改动小，由适配器自愿开启。上游正把"流即消息"迁到 draft transport，
所以只能以适配器能力的形式提议，不能做成飞书特例。

## 2. 飞书安静回复、CardKit 流式卡片、插件发送命令

已迁到飞书插件 fork，见那边的 [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md)。核心里不再有它的内容。

## 3. `/new` 自定义提示语和精简模型行

提交：[`a24d61033e`](https://github.com/Adonis0123/hermes-agent/commit/a24d61033e12f6abcb10a06ed9747516db495cb4), [`42019ab4f6`](https://github.com/Adonis0123/hermes-agent/commit/42019ab4f60b7e6e626649fef59e69c6e209761e), [`973abc6380`](https://github.com/Adonis0123/hermes-agent/commit/973abc6380d7d8b0547f8766b7e2fbccf76a974f)

**作用。** `display.tips` 提供 gateway `/new` 和 `/reset` 末尾的那行提示。
列表非空时只从列表里随机抽一行，不带提示标签，同一个聊天不会连续抽到同一行。
重置通知只保留 Model 一行，provider 和上下文长度留给 `/status`。

**文件。** `gateway/run_turn.py`、`gateway/slash_commands_session.py`、
`hermes_cli/tips.py`、
`tests/gateway/test_reset_display_tips.py`、`tests/gateway/test_session_info.py`、`tests/hermes_cli/test_display_tips.py`

**配置项。** `display.tips`（字符串列表，默认 `[]` = 内置提示）。

**能否提交上游？** 部分可以。`display.tips` 是通用配置。精简重置通知是个人偏好，去掉了上游有意展示的信息。

## 4. 设备码轮询遇到网络错误时重试

提交：[`a24d61033e`](https://github.com/Adonis0123/hermes-agent/commit/a24d61033e12f6abcb10a06ed9747516db495cb4), [`5b5ab87295`](https://github.com/Adonis0123/hermes-agent/commit/5b5ab87295138a6bbd2af8a072a6c8897b2f3e7c)

**作用。** xAI Grok OAuth 和 Nous 登录共用一个 RFC 8628 轮询函数（`_poll_device_token_generic`）。
现在它遇到 `httpx.TransportError` 时按 `authorization_pending` 处理：等一个间隔再轮询，直到验证码过期。
以前只要一次 TLS 握手被断开（`SSL: UNEXPECTED_EOF_WHILE_READING`，连 `auth.x.ai` 时出现过），
用户还在授权，登录就结束了。

**文件。** `hermes_cli/auth_device_flow.py`、`tests/hermes_cli/test_auth_nous_provider.py`

**配置项。** 无。

**能否提交上游？** 可以。改动小，不针对某个 provider。

## 5. 失败轮提示跟随 `display.language`

提交：[`a24d61033e`](https://github.com/Adonis0123/hermes-agent/commit/a24d61033e12f6abcb10a06ed9747516db495cb4), [`5b5ab87295`](https://github.com/Adonis0123/hermes-agent/commit/5b5ab87295138a6bbd2af8a072a6c8897b2f3e7c)

**作用。** 失败轮结尾那条助手边界消息（"Your request was not processed…" / "This turn did not complete…"）
现在按 `agent.i18n.get_language()` 选语言（`HERMES_LANGUAGE` > `display.language` > `en`）。
中文（`zh`）有自己的文案，其他语言仍用英文。`untyped_failed_turn_display_kind` 能认出任一语言的提示，
旧消息照样按边界处理。英文常量和 `failed_turn_notice(turn_messages)` 保持兼容，新增可选参数 `lang=`。

**文件。** `agent/turn_failure_copy.py`、`gateway/run_turn_persistence.py`（v0.22.0 从 `gateway/run_turn.py` 拆出）、
`tests/agent/test_turn_failure_copy_language.py`

**配置项。** 无新增，读取 `display.language`。

**能否提交上游？** 可以。改动小，属于 i18n 扩展；上游可能希望把文案挪进 `locales/*.yaml`。

## 6. 飞书发送者显示名覆盖

已迁到飞书插件 fork，见那边的 [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md)。核心里不再有它的内容。

## 7. 飞书流式卡片标题栏可关闭

已迁到飞书插件 fork，见那边的 [PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md)。核心里不再有它的内容。

## 8. 飞书卡片按钮点击后有提示且确认能发到群里

适配器那一半（回复锚点、toast、合成事件 mixin 里的 `card_click` 快速通道）已迁到飞书插件 fork，见那边的
[PATCHES.md](https://github.com/Adonis0123/hermes-official-plugins/blob/adonis/PATCHES.md)。核心里留下的部分：

插件注册了卡片点击对应的命令时，插件适配器给事件打上 `_hermes_plugin_command_inline`。runner 的
`_handle_message` 在准入（鉴权、`pre_gateway_dispatch`、estop）之后、`_hm_pre_turn_intercepts` 之前认这个标记：
`_hm_dispatch_inline_plugin_command` 走空闲路径的斜杠命令权限和命令 hook，经
`_hm_dispatch_quick_and_plugin_commands` 跑插件，然后返回。它不排队、不打断、也不启动 agent 轮次，处理函数报错也一样。

**文件。** `gateway/run_inbound.py`

**配置项。** 无。

**能否上游？** 可以，要和插件那一半一起提。

## 9. 关机暂存记下真实发送人，删掉无主消息

提交：`7c91536f90`。

**作用。** 关机时 `_serialise_value` 把排队中的 `MessageEvent` 写进 `<home>/pending_messages/`。
它原先按一张固定属性表取值（`session_id`、`platform`、`sender_id`、`sender_name`、`reply_to`、
`media`、`raw_event`），不能转 JSON 的值一律 `str()`。`MessageEvent.sender_id` 是方法，所以文件里存的
是 `<bound method ...>` 加整个事件的 repr；表里其他名字也都不是 `MessageEvent` 的字段。现在会调用
`sender_id`，存它返回的 id；其余改取真实字段：`sender_name`（`user_name`）、`message_id`、
`message_type`（取 value）、`source` 上的 `platform` 和 `chat_id`、`reply_to_message_id`、`media_urls`。
`session_id` 照旧透传，给自带它的类事件对象用。不能转 JSON 的值直接不写，不再 `str()`。

启动时 `_recover_one_payload` 把文件里的 session key 解析成会话 id。解析器回答 `None` 表示没有会话
拥有这个 key，比如飞书卡片点击，key 形如 `agent:main:feishu:group:<chat>:<user>`，从没建过会话。
这种文件原先会一直留着，每次启动报一条 WARNING，可是以后哪次启动都恢复不了：恢复只会补一条 user 记录。
现在文件满 7 天后（`_UNOWNED_DISCARD_AFTER_S`；按 `ts` 算，没有就按文件 mtime），
`_discard_unowned_payload` 打一条 WARNING，带 session key 和正文前 200 个字符，然后删文件，不计入恢复数。
不满 7 天照旧保留文件并打原来的 WARNING，文案补了一句「仍无主的话 7 天后删除」。解析器抛错、回答
`(session_id, None)`、没传解析器、文件读不了或格式坏了，这些情况照旧保留文件。

为什么要等：上游 `resolve_session_id_for_key` 的文档写明 `None` 表示「保留暂存文件」。它在该 key 的
profile 存储打不开、路由查询出错（`_peer_row` 只打 DEBUG）、唯一的会话行晚于暂存时间时，也回答 `None`。
等 7 天是给这类暂时故障留恢复时间。已知限制：故障持续超过 7 天时，真实消息会被删除，日志里留正文前
200 个字符。

**文件。** `gateway/shutdown_flush.py`、`tests/gateway/test_shutdown_flush.py`

**配置项。** 无。

**能否提交上游？** 可以。序列化那一半是上游 bug。

**何时去掉。** 上游的 `_serialise_value` 对真实 `MessageEvent` 存下字符串 `sender_id` 后，去掉序列化
那一半；上游不再保留无主 key 的文件后，去掉恢复那一半。两半都去掉之前保留
`test_real_message_event_stores_sender_id_string` 和 `test_recover_deletes_payload_no_session_owns`，
之后删掉本条。

## 10. 网关会话列表避开 SQLite 外部排序写盘，轻量调用跳过 `system_prompts` 联表

**作用。** `persistence.sqlite.conversation._store.gateway.list_gateway_sessions` 原本在 SQLite 中对
`SELECT sessions.*, COALESCE(sp.prompt, sessions.system_prompt) ...` 执行 `ORDER BY last_active DESC`。
由于 `last_active` 是相关标量子查询且无 `LIMIT`，SQLite 会构造包含全部 `system_prompts.prompt`
大文本的临时 B-tree 排序器（`USE TEMP B-TREE FOR ORDER BY`），每 5 分钟刷新 `channel_directory.json`
时把数十 MB 数据写进临时排序文件。

现在 `list_gateway_sessions` 去掉 SQL 的 `ORDER BY`，改在 Python 侧用 `_sqlite_desc_sort_key` 按与
SQLite `ORDER BY ... DESC` 一致的存储类顺序（含 `NULL` 排末尾）排序，无论全量还是精简读取都不会再触发
SQLite 外部排序写盘。同时新增 `compact_rows: bool = False`（与 `list_sessions`、`summary` 对齐）：
设为 `True` 时使用 `_compact_session_cols` 并跳过 `LEFT JOIN system_prompts`；若以只读方式打开的旧版
未迁移 `state.db` 缺少新版 `SCHEMA_SQL` 列（`OperationalError: no such column`），则通过只读
`PRAGMA table_info(sessions)` 退回投影该库实际存在的非提示词列（不触发迁移）。`gateway/channel_directory.py`
的 `_build_from_sessions_db` 与 `hermes_cli/status.py` 的 `_render_sessions` 都不读 `system_prompt`，均改传
`compact_rows=True`。

**文件。** `persistence/sqlite/conversation/_store/gateway.py`、`persistence/conversation/sessions.py`、
`persistence/sqlite/conversation/sessions.py`、`gateway/channel_directory.py`、`hermes_cli/status.py`、
`tests/contracts/_reference/conversation/sessions_listing.py`、
`tests/persistence_sqlite/conversation/test_gateway_listing_no_temp_sort.py`

**配置项。** 无。

**能否提交上游？** 可以。纯性能与写盘优化，默认参数完全向后兼容。

**何时去掉。** 上游 `list_gateway_sessions` 不再出现 `USE TEMP B-TREE FOR ORDER BY` 且
`_build_from_sessions_db` 不再读取 `system_prompts` 后去掉本条，并核对
`tests/persistence_sqlite/conversation/test_gateway_listing_no_temp_sort.py` 全部通过。

## 同步流程

在 fork 的本地仓库里执行，`origin` = 本仓库，`upstream` = NousResearch（按你的 clone 调整 remote 名）。

```bash
git fetch upstream main
git switch main
old_base=$(git merge-base main upstream/main)   # overlay 当前所在的上游提交
git branch -f pre-sync main                   # 本地保险点
git branch -f upstream-main upstream/main
git rebase upstream-main                      # 重新叠加 overlay
git range-diff "$old_base"..pre-sync upstream-main..main   # 逐个核对 rebase 后的补丁
git log --oneline "$old_base"..pre-sync   # 每个叠层提交都要在 range-diff 里找到去向
scripts/run_tests.sh tests/gateway/test_reset_display_tips.py \
  tests/gateway/test_session_info.py tests/hermes_cli/test_display_tips.py \
  tests/agent/test_turn_failure_copy_language.py tests/hermes_cli/test_auth_nous_provider.py \
  tests/gateway/test_shutdown_flush.py tests/agent/test_i18n.py \
  tests/persistence_sqlite/conversation/test_gateway_listing_no_temp_sort.py -q
# 飞书那一半：把插件 fork 的 adonis 分支 rebase 到 plugin-catalog/feishu.yaml 里的 sha，再跑它的测试（见那边 PATCHES.md 的 Tests）
hermes feishu send --help >/dev/null   # 脚本靠这个插件 CLI 发消息
BASE=$(git describe --tags --abbrev=0 upstream-main)   # 例如 v2026.9.21
TAG="$BASE-adonis.<n>"; echo "$TAG"   # 同一上游 tag 下每次同步 n = 1, 2, ...
git tag "$TAG"
git push origin upstream-main
git push --force-with-lease origin main
git push origin "$TAG"
```

新上游里找不到的代码，可能是没重放的叠层：先对照上面 `git log` 列出的提交，再下「上游删了」的结论。
补丁冲突时，先重读上游新代码，保留补丁原意；补丁的文件或配置项变了，同步更新本文对应小节。

## 使用本 fork 时如何获取更新

clone 本 fork，让 `origin` 指向它。`hermes update` 快进到 `origin/main`；历史分叉时（每次 rebase 加强推同步后都会分叉）
直接重置到 `origin/main`。
因为 `main` 带着上游没有的提交，更新程序的上游检查（在你允许它添加 `upstream` remote 之后）会输出
"Skipping upstream sync to preserve your changes"，不会直接拉 NousResearch；上游改动随本 fork 的同步到达。
未提交的本地改动会在更新前后自动 stash。自己的提交请放在单独分支：在自定义分支上，更新程序会合并 `origin/main` 而不是重置。
