from backend.app.schemas import QueryResponse
from backend.app.services.sql_agent_service import execute_sql_agent


def execute_query(session_id: str, question: str) -> QueryResponse:
    return execute_sql_agent(session_id, question)
