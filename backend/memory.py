"""Step 9 – Session-Based Conversational Memory backed by SQLite."""

from __future__ import annotations

import dataclasses
import json
import logging
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.agent_state import AgentState
from backend.config import settings

logger = logging.getLogger(__name__)


def _json_safe(value: Any) -> Any:
    """Recursively convert numpy/pandas scalars and NaN/Inf into JSON-safe Python primitives."""
    if value is None:
        return None
    if isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if hasattr(value, "item"):
        try:
            return _json_safe(value.item())
        except Exception:
            return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    return str(value)


class SessionMemoryManager:
    """Persists and restores advisory session state and conversation history."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or settings.sqlite_db_path)
        self._valid_fields = {f.name for f in dataclasses.fields(AgentState)}
        self._init_db()
        self._cache: Dict[str, AgentState] = {}

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS advisory_sessions (
                    session_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def create_session(self, session_id: Optional[str] = None) -> AgentState:
        sid = session_id or f"SES-{uuid.uuid4().hex[:10].upper()}"
        state = AgentState(session_id=sid, session_status="Ready")
        self.save_state(state)
        return state

    def get_session(self, session_id: str) -> Optional[AgentState]:
        if session_id in self._cache:
            return self._cache[session_id]
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT state_json FROM advisory_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if not row:
            return None
        try:
            raw_data = json.loads(row[0])
            filtered = {k: v for k, v in raw_data.items() if k in self._valid_fields}
            state = AgentState(**filtered)
        except Exception as exc:
            logger.warning("Failed to deserialize session %s (%s); recreating clean state.", session_id, exc)
            state = AgentState(session_id=session_id, session_status="Ready")
            self.save_state(state)
        self._cache[session_id] = state
        return state

    def get_or_create(self, session_id: Optional[str] = None) -> AgentState:
        if session_id:
            existing = self.get_session(session_id)
            if existing is not None:
                return existing
            return self.create_session(session_id=session_id)
        return self.create_session()

    def save_state(self, state: AgentState) -> None:
        self._cache[state.session_id] = state
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(_json_safe(state.to_dict()))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO advisory_sessions (session_id, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (state.session_id, payload, now),
            )
            conn.commit()

    def append_message(self, state: AgentState, role: str, content: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        state.messages.append(
            {
                "role": role,
                "content": content,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "metadata": _json_safe(metadata or {}),
            }
        )
        self.save_state(state)

    def reset_session(self, old_session_id: Optional[str] = None) -> AgentState:
        if old_session_id and old_session_id in self._cache:
            self._cache.pop(old_session_id, None)
        return self.create_session()

    def list_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT session_id, state_json, updated_at FROM advisory_sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        summaries: List[Dict[str, Any]] = []
        for sid, s_json, updated in rows:
            s = json.loads(s_json)
            summaries.append(
                {
                    "session_id": sid,
                    "employee_id": s.get("employee_id"),
                    "target_role": s.get("target_role"),
                    "session_status": s.get("session_status", "Ready"),
                    "route_taken": s.get("route_taken"),
                    "updated_at": updated,
                }
            )
        return summaries
