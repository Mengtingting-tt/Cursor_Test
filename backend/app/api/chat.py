import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from backend.app.schemas import QueryRequest, QueryResponse
from backend.app.services.query_service import execute_query

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/query", response_model=QueryResponse)
def post_query(payload: QueryRequest) -> QueryResponse:
    try:
        response = execute_query(payload.session_id, payload.question)
        if payload.debug:
            response.debug = {
                "stream": payload.stream,
                "question": payload.question,
            }
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/query/stream")
def post_query_stream(payload: QueryRequest):
    def event_stream():
        try:
            result = execute_query(payload.session_id, payload.question)
            if payload.debug:
                result.debug = {
                    "stream": payload.stream,
                    "question": payload.question,
                }
            yield f"data: {result.model_dump_json(ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:
            error_payload = {"error": str(exc)}
            yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
