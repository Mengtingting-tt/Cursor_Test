from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(default="ok")
    app_name: str
    version: str


class HealthCheckDetails(BaseModel):
    database: str
    version: str


class SessionCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


class SessionItem(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class MessageItem(BaseModel):
    id: int
    session_id: str
    role: str
    content: str
    created_at: str


class QueryRequest(BaseModel):
    session_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    stream: bool = Field(default=False)
    debug: bool = Field(default=False)


class QueryResponse(BaseModel):
    session_id: str
    answer_text: str
    sql_text: str
    sql_valid: bool
    rows: list[dict[str, Any]]
    row_count: int
    chart_type: str
    chart_payload: dict[str, Any]
    trace_id: str
    error_message: str | None = None
    debug: dict[str, Any] | None = None


class SchemaTableColumn(BaseModel):
    name: str
    type: str | None = None
    notnull: bool
    default_value: str | None = None
    primary_key: bool


class SchemaTableItem(BaseModel):
    name: str
    columns: list[SchemaTableColumn]


class SchemaResponse(BaseModel):
    tables: list[SchemaTableItem]
