"""Gateway session listing."""


from __future__ import annotations
import math
import sqlite3
from typing import Any, Optional
from persistence.sqlite.conversation._store.portability import _compact_session_cols
from persistence.sqlite.conversation._store.sql_common import _sql_session_last_active
from persistence.sqlite._holder import StoreHolder
from persistence.sqlite.conversation._store.core import _session_row_dict


def _sqlite_desc_sort_key(value: Any) -> tuple[int, Any]:
    """Match SQLite ``ORDER BY ... DESC`` storage-class order: BLOB > TEXT > REAL/INT > NULL."""
    if value is None:
        return (0, 0)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return (0, 0) if math.isnan(value) else (1, value)
    if isinstance(value, str):
        return (2, value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return (3, bytes(value))
    return (1, float(value))


def _live_compact_session_cols(holder: StoreHolder) -> str:
    """Build a compact column list from the store's actual ``sessions`` table.

    Used as a read-only fallback when a legacy unmigrated ``state.db`` (opened
    via ``open_persistence_reader``, e.g. ``hermes status``) lacks columns added
    to the current ``SCHEMA_SQL`` such as ``runtime_generation`` or ``project_id``.
    """
    from persistence.sqlite.conversation._store.sessions import _SESSION_COMPACT_EXCLUDED

    table_rows = holder._read_all("PRAGMA table_info(sessions)", ())
    cols: list[str] = []
    for row in table_rows:
        name = str(row[1]) if len(row) > 1 and row[1] else ""
        if name and name not in _SESSION_COMPACT_EXCLUDED:
            escaped = name.replace('"', '""')
            cols.append(f's."{escaped}"')
    return ", ".join(cols) if cols else "s.*"


def _build_gateway_sessions_query(
    select_cols: str,
    *,
    compact_rows: bool,
    platform: Optional[str],
    active_only: bool,
) -> str:
    prompt_select = "" if compact_rows else ",\n                   COALESCE(sp.prompt, s.system_prompt) AS _system_prompt_resolved"
    prompt_join = "" if compact_rows else "\n            LEFT JOIN system_prompts sp\n              ON sp.hash = s.system_prompt_hash"
    query = f"""
            SELECT {select_cols}{prompt_select},
                   {_sql_session_last_active("s")} AS last_active
            FROM sessions s{prompt_join}
            WHERE s.session_key IS NOT NULL
              AND s.started_at = (
                  SELECT MAX(s2.started_at) FROM sessions s2
                  WHERE s2.session_key = s.session_key
              )
        """
    return query + (" AND LOWER(s.source) = LOWER(?)" if platform else "") + (
        " AND s.ended_at IS NULL" if active_only else ""
    )


def list_gateway_sessions(
    holder: StoreHolder,
    *,
    platform: Optional[str] = None,
    active_only: bool = True,
    compact_rows: bool = False,
) -> list[dict[str, Any]]:
    """List gateway sessions (rows with a session_key): newest row per key, one live
    mapping per routing key. ``platform`` filters on ``source``.

    ``compact_rows=True`` omits the ``system_prompt`` columns and skips the
    ``system_prompts`` join for callers that only need routing/metadata fields.
    Ordering by ``last_active DESC`` runs in Python because this query returns
    the full matching set without ``LIMIT``: avoiding SQLite's ``USE TEMP B-TREE
    FOR ORDER BY`` prevents spilling wide session/prompt rows to temporary sort
    files on disk.
    """
    # Full rows carry token/cost totals — drain queued async accounting deltas first.
    holder.flush_for_read()
    select_cols = _compact_session_cols(holder.db_path.parent) if compact_rows else "s.*"
    params: list = [platform] if platform else []
    query = _build_gateway_sessions_query(
        select_cols, compact_rows=compact_rows, platform=platform, active_only=active_only,
    )
    try:
        raw_rows = holder._read_all(query, params)
    except sqlite3.OperationalError as exc:
        if not compact_rows or "no such column" not in str(exc).lower():
            raise
        fallback_cols = _live_compact_session_cols(holder)
        fallback_query = _build_gateway_sessions_query(
            fallback_cols, compact_rows=True, platform=platform, active_only=active_only,
        )
        raw_rows = holder._read_all(fallback_query, params)
    rows = [_session_row_dict(r) for r in raw_rows]
    rows.sort(key=lambda row: _sqlite_desc_sort_key(row.get("last_active")), reverse=True)
    return rows
