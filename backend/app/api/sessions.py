from fastapi import APIRouter, HTTPException

from backend.app.schemas import MessageItem, SessionCreateRequest, SessionItem
from backend.app.services.session_service import (
    add_message,
    create_session,
    list_messages,
    list_sessions,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("", response_model=list[SessionItem])
def get_sessions() -> list[SessionItem]:
    return list_sessions()


@router.post("", response_model=SessionItem)
def post_session(payload: SessionCreateRequest) -> SessionItem:
    return create_session(payload.title)


@router.get("/{session_id}/messages", response_model=list[MessageItem])
def get_session_messages(session_id: str) -> list[MessageItem]:
    try:
        return list_messages(session_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{session_id}/messages", response_model=MessageItem)
def post_session_message(session_id: str, payload: SessionCreateRequest) -> MessageItem:
    try:
        return add_message(session_id, "assistant", payload.title)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
