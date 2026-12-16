"""Regression tests for ``list_gateway_sessions`` external sort avoidance and compact projection.

``list_gateway_sessions`` used to emit ``ORDER BY last_active DESC`` over a wide
``SELECT sessions.*, COALESCE(sp.prompt, ...)`` projection. SQLite spilled the
temporary B-tree sorter (including multi-kilobyte ``system_prompts.prompt`` blobs)
to disk on every 5-minute ``channel_directory.json`` refresh.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager

from gateway.channel_directory import _build_from_sessions_db
from persistence.conversation.sessions import NewSession
from persistence.sqlite.conversation._store.gateway import (
    _sqlite_desc_sort_key,
    list_gateway_sessions,
)
from persistence_assembly import open_persistence, profile_scope
from tests.fixtures.storage_holder import raw_holder


def _deny_system_prompts_reads(action, table, column, database, trigger):
    if action == sqlite3.SQLITE_READ and table == "system_prompts":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


@contextmanager
def _forbid_system_prompts(db):
    """Install a SQLite authorizer refusing reads from ``system_prompts`` on ``db``."""
    orig_read_ctx = db._read_ctx

    @contextmanager
    def _denying_read_ctx(*args, **kwargs):
        with orig_read_ctx(*args, **kwargs) as conn:
            conn.set_authorizer(_deny_system_prompts_reads)
            try:
                yield conn
            finally:
                conn.set_authorizer(None)

    db._read_ctx = _denying_read_ctx
    db._conn.set_authorizer(_deny_system_prompts_reads)
    try:
        yield
    finally:
        db._read_ctx = orig_read_ctx
        db._conn.set_authorizer(None)


def test_list_gateway_sessions_query_plan_has_no_temp_btree_sort(tmp_path, monkeypatch):
    """Neither compact nor full gateway listing may use a SQLite temp B-tree sorter."""
    home = tmp_path / "home"
    home.mkdir()
    with open_persistence(profile_scope(home=home)) as store:
        for i in range(5):
            store.sessions.create(
                NewSession(
                    session_id=f"gw-{i}",
                    source="feishu",
                    session_key=f"agent:main:feishu:group:g{i}",
                    chat_id=f"oc_{i}",
                    chat_type="group",
                    display_name=f"Group {i}",
                    system_prompt=f"prompt-{i}-" + ("P" * 4096),
                )
            )
        db = raw_holder(store)
        captured: list[tuple[str, list]] = []
        orig_read_all = db._read_all

        def _spy_read_all(query, params=()):
            captured.append((query, list(params)))
            return orig_read_all(query, params)

        monkeypatch.setattr(db, "_read_all", _spy_read_all)

        for compact in (False, True):
            captured.clear()
            rows = list_gateway_sessions(db, platform="feishu", active_only=False, compact_rows=compact)
            assert len(rows) == 5
            assert len(captured) == 1
            sql, params = captured[0]
            plan = [dict(r)["detail"] for r in orig_read_all(f"EXPLAIN QUERY PLAN {sql}", params)]
            assert not any("TEMP B-TREE" in detail.upper() for detail in plan), (
                f"compact_rows={compact} triggered SQLite temp B-tree sort: {plan}"
            )
            if compact:
                assert not any("system_prompts" in detail for detail in plan), (
                    f"compact_rows=True must skip system_prompts join: {plan}"
                )


def test_list_gateway_sessions_compact_skips_system_prompts_while_full_hydrates(tmp_path):
    """``compact_rows=True`` never touches ``system_prompts``; default still hydrates it."""
    home = tmp_path / "home"
    home.mkdir()
    prompt_a = "Large prompt A\n" + ("policy line\n" * 200)
    prompt_b = "Large prompt B\n" + ("policy line\n" * 200)
    with open_persistence(profile_scope(home=home)) as store:
        store.sessions.create(
            NewSession(
                session_id="gw-older",
                source="feishu",
                session_key="agent:main:feishu:group:a",
                chat_id="oc_a",
                chat_type="group",
                display_name="Alpha",
                origin={"platform": "feishu", "chat_id": "oc_a", "chat_name": "Alpha"},
                system_prompt=prompt_a,
            )
        )
        store.sessions.create(
            NewSession(
                session_id="gw-newer",
                source="feishu",
                session_key="agent:main:feishu:group:b",
                chat_id="oc_b",
                chat_type="group",
                display_name="Beta",
                origin={"platform": "feishu", "chat_id": "oc_b", "chat_name": "Beta"},
                system_prompt=prompt_b,
            )
        )
        store.sessions.touch_activity("gw-older", 1_700_000_100.0)
        store.sessions.touch_activity("gw-newer", 1_700_000_200.0)

        db = raw_holder(store)
        with _forbid_system_prompts(db):
            compact_rows = list_gateway_sessions(db, platform="feishu", active_only=False, compact_rows=True)
            compact_entries = store.sessions.list_gateway_sessions(
                platform="feishu", active_only=False, compact_rows=True
            )

        assert [r["id"] for r in compact_rows] == ["gw-newer", "gw-older"]
        assert all("system_prompt" not in r and "system_prompt_hash" not in r for r in compact_rows)
        assert [e.session.session_id for e in compact_entries] == ["gw-newer", "gw-older"]
        assert [e.session.display_name for e in compact_entries] == ["Beta", "Alpha"]
        assert all(e.session.system_prompt is None for e in compact_entries)

        full_entries = store.sessions.list_gateway_sessions(platform="feishu", active_only=False)
        assert [e.session.session_id for e in full_entries] == ["gw-newer", "gw-older"]
        assert [e.session.system_prompt for e in full_entries] == [prompt_b, prompt_a]


def test_list_gateway_sessions_orders_null_and_numeric_last_active_like_sqlite_desc(tmp_path):
    """Python-side ordering matches SQLite ``ORDER BY last_active DESC`` including NULLs."""
    home = tmp_path / "home"
    home.mkdir()
    with open_persistence(profile_scope(home=home)) as store:
        for sid, key in (
            ("gw-null", "agent:main:telegram:dm:null"),
            ("gw-mid", "agent:main:telegram:dm:mid"),
            ("gw-top", "agent:main:telegram:dm:top"),
        ):
            store.sessions.create(
                NewSession(session_id=sid, source="telegram", session_key=key, chat_id=sid)
            )
        db = raw_holder(store)

        def _seed_stamps(conn):
            # Out-of-window started_at + NULL last_activity_at forces _sql_session_last_active -> NULL.
            conn.execute(
                "UPDATE sessions SET started_at = -1.0, last_activity_at = NULL WHERE id = 'gw-null'"
            )
            conn.execute(
                "UPDATE sessions SET started_at = 1700000100.0, last_activity_at = 1700000100.0 WHERE id = 'gw-mid'"
            )
            conn.execute(
                "UPDATE sessions SET started_at = 1700000200.0, last_activity_at = 1700000500.0 WHERE id = 'gw-top'"
            )

        db._execute_write(_seed_stamps)

        rows = list_gateway_sessions(db, platform="telegram", active_only=False)
        assert [r["id"] for r in rows] == ["gw-top", "gw-mid", "gw-null"]
        assert rows[-1]["last_active"] is None

    # Storage-class ordering matches SQLite DESC: BLOB > TEXT > REAL/INT > NULL/NaN.
    mixed = [None, -10, 0, 5.5, (1 << 60) + 1, (1 << 60) + 2, "alpha", "beta", b"\x01", b"\x02", float("nan")]
    ordered = sorted(mixed, key=_sqlite_desc_sort_key, reverse=True)
    assert ordered[:2] == [b"\x02", b"\x01"]
    assert ordered[2:4] == ["beta", "alpha"]
    assert ordered[4:9] == [(1 << 60) + 2, (1 << 60) + 1, 5.5, 0, -10]
    assert ordered[9] is None or (isinstance(ordered[9], float) and ordered[9] != ordered[9])


def test_channel_directory_build_from_sessions_db_skips_system_prompts_and_keeps_newest_origin(
    tmp_path, monkeypatch
):
    """``_build_from_sessions_db`` must read gateway sessions without touching ``system_prompts``."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))

    with open_persistence(profile_scope(home=home)) as store:
        # Two keys sharing the same chat_id: the fresher session's display name must win dedup.
        store.sessions.create(
            NewSession(
                session_id="feishu-old",
                source="feishu",
                session_key="agent:main:feishu:group:oc_shared:u1",
                chat_id="oc_shared",
                chat_type="group",
                display_name="Old Name",
                origin={"platform": "feishu", "chat_id": "oc_shared", "chat_name": "Old Name"},
                system_prompt="huge-prompt-1-" + ("A" * 16_384),
            )
        )
        store.sessions.create(
            NewSession(
                session_id="feishu-fresh",
                source="feishu",
                session_key="agent:main:feishu:group:oc_shared:u2",
                chat_id="oc_shared",
                chat_type="group",
                display_name="Fresh Name",
                origin={"platform": "feishu", "chat_id": "oc_shared", "chat_name": "Fresh Name"},
                system_prompt="huge-prompt-2-" + ("B" * 16_384),
            )
        )
        # No origin_json: falls back to chat_id / thread_id / display_name columns.
        store.sessions.create(
            NewSession(
                session_id="feishu-fallback",
                source="feishu",
                session_key="agent:main:feishu:group:oc_thread:t1",
                chat_id="oc_thread",
                thread_id="om_root",
                chat_type="group",
                display_name="Topic Chat",
                system_prompt="huge-prompt-3-" + ("C" * 16_384),
            )
        )
        store.sessions.touch_activity("feishu-old", 1_700_000_100.0)
        store.sessions.touch_activity("feishu-fresh", 1_700_000_900.0)
        store.sessions.touch_activity("feishu-fallback", 1_700_000_500.0)

    # Intercept open_persistence inside _build_from_sessions_db and forbid system_prompts reads.
    import persistence_assembly

    real_open = persistence_assembly.open_persistence

    @contextmanager
    def _guarded_open(*args, **kwargs):
        with real_open(*args, **kwargs) as store:
            with _forbid_system_prompts(raw_holder(store)):
                yield store

    monkeypatch.setattr(persistence_assembly, "open_persistence", _guarded_open)

    entries = _build_from_sessions_db("feishu")
    by_id = {entry["id"]: entry for entry in entries}
    assert set(by_id) == {"oc_shared", "oc_thread:om_root"}
    assert by_id["oc_shared"]["name"] == "Fresh Name"
    assert by_id["oc_shared"]["type"] == "group"
    assert by_id["oc_thread:om_root"]["name"] == "Topic Chat / topic om_root"
    assert by_id["oc_thread:om_root"]["thread_id"] == "om_root"


def test_legacy_readonly_state_db_missing_new_columns_lists_and_renders_status(
    tmp_path, monkeypatch, capsys
):
    """OCR-003: compact gateway listing must fall back to live table columns on legacy read-only DBs."""
    from types import SimpleNamespace
    from hermes_cli import status
    from persistence_assembly import open_persistence_reader

    home = tmp_path / "legacy-home"
    home.mkdir()
    db_path = home / "state.db"

    # Build a legacy state.db whose ``sessions`` table lacks newer SCHEMA_SQL columns
    # such as ``runtime_generation`` and ``project_id``.
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE schema_version (version INTEGER NOT NULL);
            INSERT INTO schema_version (version) VALUES (20);
            CREATE TABLE system_prompts (hash TEXT PRIMARY KEY, prompt TEXT NOT NULL);
            CREATE TABLE sessions (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                user_id TEXT,
                session_key TEXT,
                chat_id TEXT,
                chat_type TEXT,
                thread_id TEXT,
                display_name TEXT,
                origin_json TEXT,
                model TEXT,
                model_config TEXT,
                system_prompt TEXT,
                system_prompt_hash TEXT,
                parent_session_id TEXT,
                started_at REAL NOT NULL,
                ended_at REAL,
                end_reason TEXT,
                message_count INTEGER DEFAULT 0,
                tool_call_count INTEGER DEFAULT 0,
                input_tokens INTEGER DEFAULT 0,
                output_tokens INTEGER DEFAULT 0,
                title TEXT,
                last_activity_at REAL
            );
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT,
                timestamp REAL NOT NULL
            );
            CREATE INDEX idx_sessions_session_key ON sessions(session_key, started_at DESC);
            CREATE INDEX idx_messages_session ON messages(session_id, timestamp);
            """
        )
        conn.execute(
            """
            INSERT INTO sessions (
                id, source, session_key, chat_id, chat_type, display_name,
                started_at, ended_at, last_activity_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)
            """,
            ("legacy-gw-1", "feishu", "agent:main:feishu:dm:u1", "u1", "dm", "Alice", 1_700_000_000.0, 1_700_000_500.0),
        )
        conn.commit()
        cols_before = {row[1] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
    finally:
        conn.close()

    assert "runtime_generation" not in cols_before
    assert "project_id" not in cols_before

    # Direct read-only persistence reader must list the active session without migrating the DB.
    with open_persistence_reader(home) as store:
        entries = store.sessions.list_gateway_sessions(active_only=True, compact_rows=True)
    assert len(entries) == 1
    assert entries[0].session.session_id == "legacy-gw-1"
    assert entries[0].last_active == 1_700_000_500.0

    # End-to-end ``hermes status`` session section must report the active session and activity.
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(status, "get_hermes_home", lambda: home)
    status._render_sessions(SimpleNamespace(config={}))
    out = capsys.readouterr().out
    assert "1 session(s)" in out
    assert "Last activity:" in out

    # Verify the legacy database schema was never mutated by the read-only queries.
    verify_conn = sqlite3.connect(db_path)
    try:
        cols_after = {row[1] for row in verify_conn.execute("PRAGMA table_info(sessions)").fetchall()}
    finally:
        verify_conn.close()
    assert cols_after == cols_before
