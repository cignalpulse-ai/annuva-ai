import json
import logging
import os
from typing import Any
import psycopg
from psycopg.rows import dict_row
from app.models import Advisor, CallRecord, SessionMessage
from app import store

logger = logging.getLogger("uvicorn.error")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS voice_sessions (
    id TEXT PRIMARY KEY,
    caller_name TEXT NOT NULL DEFAULT 'Website Visitor',
    caller_phone TEXT NOT NULL DEFAULT '',
    service_address TEXT NOT NULL DEFAULT 'Lekki, Lagos',
    issue_summary TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'General',
    urgency TEXT NOT NULL DEFAULT 'routine',
    status TEXT NOT NULL DEFAULT 'new',
    transcript TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    handler TEXT NOT NULL DEFAULT 'ai',
    assigned_advisor_json JSONB,
    handoff_started_at TEXT,
    last_human_activity_at TEXT
);

CREATE TABLE IF NOT EXISTS voice_messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES voice_sessions(id) ON DELETE CASCADE,
    sender_type TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    image_url TEXT
);

CREATE INDEX IF NOT EXISTS idx_voice_messages_session_id
    ON voice_messages(session_id);
"""


def _get_db_url() -> str:
    return (os.getenv("DATABASE_URL") or os.getenv("NEON_DATABASE_URL") or "").strip()


def is_db_configured() -> bool:
    return bool(_get_db_url())


def _connect():
    dsn = _get_db_url()
    if not dsn:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(dsn, row_factory=dict_row)


def init_db() -> bool:
    """Create tables if needed and hydrate store.CALLS from Neon PostgreSQL."""
    if not is_db_configured():
        logger.warning("DATABASE_URL not set; running with in-memory store only")
        return False

    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_SQL)
            conn.commit()
        load_sessions_into_store()
        logger.info("Connected to Neon PostgreSQL and initialized voice tables")
        return True
    except Exception as exc:
        logger.error("Failed to initialize Neon PostgreSQL: %s", exc)
        return False


def _row_to_call_record(
    row: dict[str, Any], messages_by_session: dict[str, list[SessionMessage]]
) -> CallRecord:
    advisor_obj: Advisor | None = None
    raw_advisor = row.get("assigned_advisor_json")
    if raw_advisor:
        if isinstance(raw_advisor, str):
            raw_advisor = json.loads(raw_advisor)
        if isinstance(raw_advisor, dict):
            advisor_obj = Advisor(**raw_advisor)

    return CallRecord(
        id=row["id"],
        caller_name=row["caller_name"],
        caller_phone=row["caller_phone"] or "",
        service_address=row["service_address"],
        issue_summary=row["issue_summary"] or "",
        category=row["category"],
        urgency=row["urgency"],
        status=row["status"],
        transcript=row["transcript"] or "",
        created_at=row["created_at"],
        handler=row["handler"] or "ai",
        assigned_advisor=advisor_obj,
        handoff_started_at=row.get("handoff_started_at"),
        last_human_activity_at=row.get("last_human_activity_at"),
        messages=messages_by_session.get(row["id"], []),
    )


def load_sessions_into_store(limit: int = 200) -> list[CallRecord]:
    """Load persisted sessions and messages from Neon into store.CALLS."""
    if not is_db_configured():
        return store.CALLS

    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM voice_sessions
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                session_rows = cur.fetchall()

                if not session_rows:
                    return store.CALLS

                session_ids = [r["id"] for r in session_rows]
                cur.execute(
                    """
                    SELECT id, session_id, sender_type, sender_name, content, timestamp, image_url
                    FROM voice_messages
                    WHERE session_id = ANY(%s)
                    ORDER BY timestamp ASC, id ASC
                    """,
                    (session_ids,),
                )
                msg_rows = cur.fetchall()

        messages_by_session: dict[str, list[SessionMessage]] = {
            sid: [] for sid in session_ids
        }
        for m in msg_rows:
            messages_by_session.setdefault(m["session_id"], []).append(
                SessionMessage(
                    id=m["id"],
                    sender_type=m["sender_type"],
                    sender_name=m["sender_name"],
                    content=m["content"],
                    timestamp=m["timestamp"],
                    image_url=m.get("image_url"),
                )
            )

        records = [
            _row_to_call_record(row, messages_by_session) for row in session_rows
        ]
        store.CALLS[:] = records
        return records
    except Exception as exc:
        logger.error("Failed loading sessions from Neon: %s", exc)
        return store.CALLS


def get_session_from_db(call_id: str) -> CallRecord | None:
    """Fetch a single session (and its messages) directly from Neon."""
    if not is_db_configured():
        return next((c for c in store.CALLS if c.id == call_id), None)

    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM voice_sessions WHERE id = %s", (call_id,))
                row = cur.fetchone()
                if not row:
                    return None

                cur.execute(
                    """
                    SELECT id, session_id, sender_type, sender_name, content, timestamp, image_url
                    FROM voice_messages
                    WHERE session_id = %s
                    ORDER BY timestamp ASC, id ASC
                    """,
                    (call_id,),
                )
                msg_rows = cur.fetchall()

        msgs = [
            SessionMessage(
                id=m["id"],
                sender_type=m["sender_type"],
                sender_name=m["sender_name"],
                content=m["content"],
                timestamp=m["timestamp"],
                image_url=m.get("image_url"),
            )
            for m in msg_rows
        ]
        return _row_to_call_record(row, {call_id: msgs})
    except Exception as exc:
        logger.error("Failed fetching session %s from Neon: %s", call_id, exc)
        return next((c for c in store.CALLS if c.id == call_id), None)


def save_session_and_messages(call: CallRecord) -> None:
    """Upsert a CallRecord and sync its messages in Neon PostgreSQL."""
    if not is_db_configured():
        return

    advisor_json = (
        call.assigned_advisor.model_dump_json() if call.assigned_advisor else None
    )

    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO voice_sessions (
                        id, caller_name, caller_phone, service_address, issue_summary,
                        category, urgency, status, transcript, created_at,
                        handler, assigned_advisor_json, handoff_started_at, last_human_activity_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s::jsonb, %s, %s
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        caller_name = EXCLUDED.caller_name,
                        caller_phone = EXCLUDED.caller_phone,
                        service_address = EXCLUDED.service_address,
                        issue_summary = EXCLUDED.issue_summary,
                        category = EXCLUDED.category,
                        urgency = EXCLUDED.urgency,
                        status = EXCLUDED.status,
                        transcript = EXCLUDED.transcript,
                        handler = EXCLUDED.handler,
                        assigned_advisor_json = EXCLUDED.assigned_advisor_json,
                        handoff_started_at = EXCLUDED.handoff_started_at,
                        last_human_activity_at = EXCLUDED.last_human_activity_at
                    """,
                    (
                        call.id,
                        call.caller_name,
                        call.caller_phone or "",
                        call.service_address,
                        call.issue_summary or "",
                        call.category,
                        call.urgency,
                        call.status,
                        call.transcript or "",
                        call.created_at,
                        call.handler or "ai",
                        advisor_json,
                        call.handoff_started_at,
                        call.last_human_activity_at,
                    ),
                )

                for msg in call.messages:
                    cur.execute(
                        """
                        INSERT INTO voice_messages (
                            id, session_id, sender_type, sender_name, content, timestamp, image_url
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            content = EXCLUDED.content,
                            image_url = EXCLUDED.image_url
                        """,
                        (
                            msg.id,
                            call.id,
                            msg.sender_type,
                            msg.sender_name,
                            msg.content,
                            msg.timestamp,
                            msg.image_url,
                        ),
                    )
            conn.commit()
    except Exception as exc:
        logger.error("Failed persisting session %s to Neon: %s", call.id, exc)


def close_session_in_db(call_id: str) -> None:
    """Mark a session as closed so returning visitors start fresh unless resuming an active thread."""
    if not is_db_configured():
        return

    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE voice_sessions
                    SET status = 'resolved'
                    WHERE id = %s
                    """,
                    (call_id,),
                )
            conn.commit()
    except Exception as exc:
        logger.error("Failed closing session %s in Neon: %s", call_id, exc)