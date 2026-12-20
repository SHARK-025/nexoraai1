from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from backend.config import DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                workflow_name TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                status TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                missing_fields_json TEXT NOT NULL DEFAULT '[]',
                follow_up_question TEXT,
                extraction_mode TEXT NOT NULL DEFAULT 'fallback',
                delay_prediction_json TEXT,
                item TEXT,
                vendor TEXT,
                amount REAL,
                urgency TEXT,
                requester TEXT,
                department TEXT,
                justification TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0,
                is_historical INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS workflow_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                step_id TEXT NOT NULL,
                step_order INTEGER NOT NULL,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                approver TEXT NOT NULL,
                step_type TEXT NOT NULL,
                tool_name TEXT,
                sensitive INTEGER NOT NULL DEFAULT 0,
                requires_human INTEGER NOT NULL DEFAULT 0,
                sla_hours REAL NOT NULL,
                base_sla_hours REAL NOT NULL,
                escalation_path TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                sla_breached INTEGER NOT NULL DEFAULT 0,
                decision_by TEXT,
                decision_comment TEXT,
                policy_ids_json TEXT NOT NULL DEFAULT '[]',
                started_at TEXT,
                completed_at TEXT,
                duration_hours REAL,
                UNIQUE(request_id, step_id),
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS policy_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                decision_id TEXT NOT NULL,
                policy_id TEXT NOT NULL,
                policy_title TEXT NOT NULL,
                clause_id TEXT NOT NULL,
                clause_title TEXT NOT NULL,
                clause_text TEXT NOT NULL,
                matched_reason TEXT NOT NULL,
                resulting_action TEXT NOT NULL,
                severity TEXT NOT NULL,
                retrieval_score REAL NOT NULL,
                retrieval_method TEXT NOT NULL,
                step_ids_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                step_id TEXT,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                message TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                timestamp TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS tool_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                step_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                result_json TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS purchase_orders (
                po_number TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                item TEXT NOT NULL,
                vendor TEXT NOT NULL,
                department TEXT NOT NULL,
                requester TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL,
                approved_by_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS escalations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                step_id TEXT NOT NULL,
                department TEXT NOT NULL,
                primary_approver TEXT NOT NULL,
                backup_approver TEXT NOT NULL,
                waiting_hours REAL NOT NULL,
                sla_hours REAL NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'notified',
                created_at TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                recipient TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'info',
                created_at TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS embedding_cache (
                cache_key TEXT PRIMARY KEY,
                vector_json TEXT NOT NULL,
                model TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_steps_request ON workflow_steps(request_id);
            CREATE INDEX IF NOT EXISTS idx_steps_status ON workflow_steps(status);
            CREATE INDEX IF NOT EXISTS idx_events_request ON events(request_id);
            CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status);
            CREATE INDEX IF NOT EXISTS idx_requests_dept ON requests(department);
            """
        )


def log_event(
    conn: sqlite3.Connection,
    request_id: str,
    event_type: str,
    actor: str,
    message: str,
    step_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    timestamp: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO events (request_id, step_id, event_type, actor, message, metadata_json, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            request_id,
            step_id,
            event_type,
            actor,
            message,
            json.dumps(metadata or {}),
            timestamp or utc_now_iso(),
        ),
    )
