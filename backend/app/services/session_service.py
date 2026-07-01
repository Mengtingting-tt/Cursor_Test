import uuid
from typing import List

from backend.app.core.database import get_connection
from backend.app.schemas import MessageItem, SessionItem


def create_session(title: str) -> SessionItem:
    session_id = str(uuid.uuid4())
    connection = get_connection()
    connection.execute(
        """
        INSERT INTO sessions (id, title)
        VALUES (?, ?)
        """,
        (session_id, title),
    )
    connection.commit()
    return get_session(session_id)


def get_session(session_id: str) -> SessionItem:
    connection = get_connection()
    cursor = connection.execute(
        """
        SELECT id, title, created_at, updated_at
        FROM sessions
        WHERE id = ?
        """,
        (session_id,),
    )
    row = cursor.fetchone()
    if row is None:
        raise ValueError(f"Session not found: {session_id}")
    return SessionItem(**dict(row))


def list_sessions() -> List[SessionItem]:
    connection = get_connection()
    cursor = connection.execute(
        """
        SELECT id, title, created_at, updated_at
        FROM sessions
        ORDER BY updated_at DESC, created_at DESC
        """
    )
    return [SessionItem(**dict(row)) for row in cursor.fetchall()]


def touch_session(session_id: str) -> None:
    connection = get_connection()
    connection.execute(
        """
        UPDATE sessions
        SET updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (session_id,),
    )
    connection.commit()


def add_message(session_id: str, role: str, content: str) -> MessageItem:
    connection = get_connection()
    cursor = connection.execute(
        """
        INSERT INTO messages (session_id, role, content)
        VALUES (?, ?, ?)
        """,
        (session_id, role, content),
    )
    connection.commit()
    touch_session(session_id)
    message_id = cursor.lastrowid
    row = connection.execute(
        """
        SELECT id, session_id, role, content, created_at
        FROM messages
        WHERE id = ?
        """,
        (message_id,),
    ).fetchone()
    assert row is not None
    return MessageItem(**dict(row))


def list_messages(session_id: str) -> list[MessageItem]:
    connection = get_connection()
    cursor = connection.execute(
        """
        SELECT id, session_id, role, content, created_at
        FROM messages
        WHERE session_id = ?
        ORDER BY id ASC
        """,
        (session_id,),
    )
    return [MessageItem(**dict(row)) for row in cursor.fetchall()]
