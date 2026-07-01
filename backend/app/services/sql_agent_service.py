from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from backend.app.core.config import get_settings
from backend.app.core.database import get_connection
from backend.app.schemas import MessageItem, QueryResponse
from backend.app.services.schema_service import get_database_schema
from backend.app.services.session_service import add_message, list_messages, touch_session

DANGEROUS_SQL_PATTERN = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|replace|attach|detach|pragma|vacuum)\b",
    re.IGNORECASE,
)


@dataclass
class SQLAgentState:
    trace_id: str
    schema_summary: dict[str, Any] = field(default_factory=dict)
    selected_tables: list[str] = field(default_factory=list)
    generated_sql: str = ""
    validated_sql: str = ""
    rows: list[dict[str, Any]] = field(default_factory=list)
    answer_text: str = ""
    chart_type: str = "table"
    chart_payload: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None


@dataclass
class SQLAgentDependencies:
    settings: Any
    state: SQLAgentState


class SQLAgentUnavailableError(RuntimeError):
    pass


def _is_readonly_sql(sql_text: str) -> bool:
    normalized = sql_text.strip().rstrip(";")
    if not normalized.lower().startswith("select"):
        return False
    return DANGEROUS_SQL_PATTERN.search(normalized) is None


def _infer_chart_type(sql_text: str, rows: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    lower_sql = sql_text.lower()
    if not rows:
        return "table", {"columns": []}

    columns = list(rows[0].keys())
    if any(token in lower_sql for token in ["group by sale_date", "order by sale_date"]):
        x_field = "sale_date"
        y_field = next((col for col in columns if col != x_field), columns[-1])
        return "line", {"x_field": x_field, "y_field": y_field, "dataset": []}

    if any(token in lower_sql for token in ["group by region", "group by product"]):
        x_field = "region" if "region" in columns else "product"
        y_field = next((col for col in columns if col != x_field), columns[-1])
        return "bar", {"x_field": x_field, "y_field": y_field, "dataset": []}

    return "table", {"columns": columns}


def _build_system_prompt() -> str:
    return """
你是一个面向 SQLite3 的 SQL Agent。

必须严格遵守：
- 先查看表，再查看相关 schema，再生成 SQL。
- 只允许只读查询，禁止 INSERT/UPDATE/DELETE/DROP/ALTER/TRUNCATE/PRAGMA/VACUUM。
- 优先使用 SELECT，并且默认限制返回行数。
- 如果需要修正 SQL，先调用 query_checker 工具，再调用 query 工具。
- 返回时尽量给出简洁、结构化的自然语言总结。
- 如果结果适合图表，请在最终回答中暗示合适的图表类型。
""".strip()


def _load_recent_history(session_id: str, limit: int = 6) -> list[dict[str, str]]:
    messages = list_messages(session_id)
    recent = messages[-limit:]
    return [{"role": item.role, "content": item.content} for item in recent]


def _fallback_rule_plan(question: str) -> tuple[str, str, dict[str, Any], str]:
    lower_question = question.lower()
    has_product_dimension = any(keyword in lower_question for keyword in ["product", "产品", "商品", "类别", "产品类别"])
    has_trend_keyword = any(keyword in lower_question for keyword in ["trend", "趋势", "变化", "按天", "每天", "每日", "销售趋势"])
    has_region_keyword = any(keyword in lower_question for keyword in ["region", "区域", "地区", "分布"])

    if has_product_dimension and has_trend_keyword:
        sql_text = (
            "SELECT product, SUM(amount) AS total_amount "
            "FROM sample_sales GROUP BY product ORDER BY total_amount DESC LIMIT 10"
        )
        return sql_text, "bar", {"x_field": "product", "y_field": "total_amount", "dataset": []}, "我已按产品类别汇总销售额并按销量排序，适合用柱状图查看趋势和排行。"

    if has_trend_keyword:
        sql_text = (
            "SELECT sale_date, SUM(amount) AS total_amount "
            "FROM sample_sales GROUP BY sale_date ORDER BY sale_date"
        )
        return sql_text, "line", {"x_field": "sale_date", "y_field": "total_amount", "dataset": []}, "我已按日期聚合销售额，适合用折线图查看趋势。"

    if has_region_keyword:
        sql_text = (
            "SELECT region, SUM(amount) AS total_amount "
            "FROM sample_sales GROUP BY region ORDER BY total_amount DESC"
        )
        return sql_text, "bar", {"x_field": "region", "y_field": "total_amount", "dataset": []}, "我已按区域聚合销售额，适合用柱状图展示分布。"

    if has_product_dimension:
        sql_text = (
            "SELECT product, SUM(amount) AS total_amount "
            "FROM sample_sales GROUP BY product ORDER BY total_amount DESC LIMIT 10"
        )
        return sql_text, "bar", {"x_field": "product", "y_field": "total_amount", "dataset": []}, "我已按产品汇总销售额，适合查看 Top 排行。"

    return (
        "SELECT * FROM sample_sales ORDER BY sale_date DESC LIMIT 10",
        "table",
        {"columns": ["id", "sale_date", "region", "product", "amount", "quantity"]},
        "我已返回最近的销售明细，适合用表格查看。",
    )


def _run_sql(sql_text: str) -> list[dict[str, Any]]:
    connection = get_connection()
    cursor = connection.execute(sql_text)
    return [dict(row) for row in cursor.fetchall()]


def _build_model():
    try:
        from langchain_openai import ChatOpenAI
    except Exception as exc:  # pragma: no cover - import fallback
        raise SQLAgentUnavailableError(f"LangChain OpenAI integration unavailable: {exc}") from exc

    settings = get_settings()
    api_key = os.getenv(settings.qwen_api_key_env) or os.getenv("ALIYUN_BAILIAN_API_KEY")
    if not api_key:
        raise SQLAgentUnavailableError(
            f"Missing API key environment variable: {settings.qwen_api_key_env}"
        )

    return ChatOpenAI(
        model=settings.qwen_model,
        base_url=settings.qwen_base_url,
        api_key=api_key,
        temperature=settings.qwen_temperature,
    )


def _build_tools(deps: SQLAgentDependencies):
    try:
        from langchain.tools import tool
    except Exception as exc:  # pragma: no cover - import fallback
        raise SQLAgentUnavailableError(f"LangChain tools unavailable: {exc}") from exc

    @tool
    def sql_db_list_tables() -> str:
        """列出数据库中的所有可用表。"""
        connection = get_connection()
        cursor = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        )
        tables = [row[0] for row in cursor.fetchall()]
        deps.state.selected_tables = tables
        return ", ".join(tables)

    @tool
    def sql_db_schema(table_names: str) -> str:
        """返回指定表的 schema 与少量样例行。"""
        connection = get_connection()
        schema_chunks: list[str] = []
        requested = [item.strip() for item in table_names.split(",") if item.strip()]
        if not requested:
            return "Error: table_names is empty"
        for table_name in requested:
            cursor = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
            if cursor.fetchone() is None:
                schema_chunks.append(f"Error: table {table_name!r} not found")
                continue
            columns_cursor = connection.execute(f"PRAGMA table_info('{table_name}')")
            columns = columns_cursor.fetchall()
            column_lines = [
                f"{col[1]}\t{col[2]}\tnotnull={bool(col[3])}\tpk={bool(col[5])}"
                for col in columns
            ]
            schema_chunks.append(f"TABLE {table_name}\n" + "\n".join(column_lines))
            sample_cursor = connection.execute(f'SELECT * FROM "{table_name}" LIMIT 3')
            rows = sample_cursor.fetchall()
            if rows:
                headers = [description[0] for description in sample_cursor.description]
                row_lines = ["\t".join(headers)]
                row_lines.extend("\t".join(str(value) for value in row) for row in rows)
                schema_chunks.append("SAMPLE\n" + "\n".join(row_lines))
        deps.state.schema_summary = json.loads(get_database_schema().model_dump_json())
        return "\n\n".join(schema_chunks)

    @tool
    def sql_db_query_checker(query: str) -> str:
        """检查 SQL 是否只读且尽量正确。"""
        normalized = query.strip().rstrip(";")
        if not _is_readonly_sql(normalized):
            deps.state.error_message = "SQL validation failed: only SELECT statements are allowed."
            return deps.state.error_message
        deps.state.validated_sql = normalized
        return normalized

    @tool
    def sql_db_query(query: str) -> str:
        """执行最终 SQL 并返回结果。"""
        normalized = query.strip().rstrip(";")
        deps.state.generated_sql = normalized
        deps.state.validated_sql = normalized
        if not _is_readonly_sql(normalized):
            deps.state.error_message = "SQL validation failed: only SELECT statements are allowed."
            return deps.state.error_message
        try:
            rows = _run_sql(normalized)
        except Exception as exc:
            deps.state.error_message = str(exc)
            return f"Error: {exc}"
        deps.state.rows = rows
        deps.state.error_message = None
        return json.dumps(rows, ensure_ascii=False)

    return [sql_db_list_tables, sql_db_schema, sql_db_query_checker, sql_db_query]


def _extract_final_message(result: Any) -> str:
    if isinstance(result, dict):
        messages = result.get("messages") or []
        if messages:
            last = messages[-1]
            content = getattr(last, "content", None)
            if content is None and isinstance(last, dict):
                content = last.get("content")
            if isinstance(content, list):
                try:
                    return json.dumps(content, ensure_ascii=False)
                except Exception:
                    return str(content)
            if content is not None:
                return str(content)
    return ""


def execute_sql_agent(session_id: str, question: str) -> QueryResponse:
    settings = get_settings()
    trace_id = str(uuid.uuid4())
    normalized_question = question.strip()
    add_message(session_id, "user", normalized_question)

    deps = SQLAgentDependencies(settings=settings, state=SQLAgentState(trace_id=trace_id))
    history = _load_recent_history(session_id)
    schema = get_database_schema()
    schema_json = json.loads(schema.model_dump_json())
    deps.state.schema_summary = schema_json

    system_prompt = _build_system_prompt()
    system_prompt += "\n\n当前数据库 schema：\n" + json.dumps(schema_json, ensure_ascii=False, indent=2)

    final_answer_text = ""
    sql_text = ""
    rows: list[dict[str, Any]] = []
    chart_type = "table"
    chart_payload: dict[str, Any] = {"columns": []}
    error_message: str | None = None
    sql_valid = False

    try:
        model = _build_model()
        tools = _build_tools(deps)
        try:
            from langchain.agents import create_agent
        except Exception as exc:  # pragma: no cover - import fallback
            raise SQLAgentUnavailableError(f"LangChain agents unavailable: {exc}") from exc

        agent = create_agent(model, tools, system_prompt=system_prompt)
        input_messages = history + [{"role": "user", "content": normalized_question}]
        result = agent.invoke({"messages": input_messages})
        final_answer_text = _extract_final_message(result)
        sql_text = deps.state.validated_sql or deps.state.generated_sql
        rows = deps.state.rows
        error_message = deps.state.error_message
        sql_valid = bool(sql_text) and _is_readonly_sql(sql_text) and error_message is None
    except Exception as exc:
        error_message = str(exc)
        sql_text, chart_type, chart_payload, final_answer_text = _fallback_rule_plan(normalized_question)
        try:
            rows = _run_sql(sql_text)
            sql_valid = _is_readonly_sql(sql_text)
        except Exception as fallback_exc:
            rows = []
            sql_valid = False
            error_message = str(fallback_exc)

    if not sql_text:
        sql_text, chart_type, chart_payload, fallback_answer = _fallback_rule_plan(normalized_question)
        if not final_answer_text:
            final_answer_text = fallback_answer

    if not rows and sql_text:
        try:
            rows = _run_sql(sql_text)
            sql_valid = _is_readonly_sql(sql_text)
        except Exception as exc:
            error_message = str(exc)
            sql_valid = False

    if rows:
        if len(rows) > settings.max_rows:
            rows = rows[: settings.max_rows]
        chart_type, chart_payload = _infer_chart_type(sql_text, rows)
        if chart_type in {"line", "bar"} and rows:
            x_field = chart_payload.get("x_field")
            y_field = chart_payload.get("y_field")
            chart_payload["dataset"] = [
                {"name": row.get(x_field), "value": row.get(y_field)} for row in rows
            ]
        elif chart_type == "table":
            chart_payload = {"columns": list(rows[0].keys())}
        final_answer_text = final_answer_text or f"查询成功，共返回 {len(rows)} 条结果。"
    else:
        if not final_answer_text:
            final_answer_text = "查询未返回结果。"
        if error_message:
            final_answer_text = f"{final_answer_text} {error_message}".strip()

    add_message(session_id, "assistant", final_answer_text)
    touch_session(session_id)

    return QueryResponse(
        session_id=session_id,
        answer_text=final_answer_text,
        sql_text=sql_text,
        sql_valid=sql_valid,
        rows=rows,
        row_count=len(rows),
        chart_type=chart_type,
        chart_payload=chart_payload,
        trace_id=trace_id,
        error_message=error_message,
    )
