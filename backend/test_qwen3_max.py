from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Iterable
from typing import Any

BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
API_KEY = os.getenv("DASHSCOPE_API_KEY") or os.getenv("ALIYUN_BAILIAN_API_KEY")
MODEL = os.getenv("DASHSCOPE_MODEL", "qwen3-max")
DEFAULT_TEMPERATURE = float(os.getenv("DASHSCOPE_TEMPERATURE", "0"))
DEFAULT_TIMEOUT = int(os.getenv("DASHSCOPE_TIMEOUT", "120"))


TOOL_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "get_server_time",
            "description": "Get the current server time in ISO format.",
            "parameters": {
                "type": "object",
                "properties": {
                    "timezone": {
                        "type": "string",
                        "description": "Optional timezone name, such as Asia/Shanghai.",
                    }
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    }
]


SYSTEM_PROMPT = (
    "You are a helpful assistant for API debugging. "
    "When appropriate, call the available tool first and then answer. "
    "Keep your final answer concise and structured."
)

USER_PROMPT = (
    "Please call the tool first, then answer with the current server time. "
    "Also explain which response fields contain tool calls and streamed deltas."
)


def _require_api_key() -> str:
    if not API_KEY:
        print(
            "Missing API key. Set DASHSCOPE_API_KEY or ALIYUN_BAILIAN_API_KEY first.",
            file=sys.stderr,
        )
        sys.exit(2)
    return API_KEY


def _post_json(path: str, payload: dict[str, Any], *, stream: bool = False):
    url = f"{BASE_URL.rstrip('/')}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Authorization", f"Bearer {_require_api_key()}")
    request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "text/event-stream" if stream else "application/json")
    return urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT)


def _pretty(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _print_section(title: str) -> None:
    print(f"\n{'=' * 12} {title} {'=' * 12}")


def _build_base_messages() -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_PROMPT},
    ]


def _build_payload(messages: list[dict[str, Any]], *, stream: bool) -> dict[str, Any]:
    return {
        "model": MODEL,
        "messages": messages,
        "tools": TOOL_SPEC,
        "tool_choice": "auto",
        "stream": stream,
        "temperature": DEFAULT_TEMPERATURE,
    }


def _tool_get_server_time(arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    timezone = (arguments or {}).get("timezone") or "local"
    now = dt.datetime.now(dt.timezone.utc).astimezone()
    return {
        "timezone": timezone,
        "server_time": now.isoformat(),
    }


def _execute_tool(tool_name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    if tool_name == "get_server_time":
        return _tool_get_server_time(arguments)
    return {
        "error": f"Unknown tool: {tool_name}",
        "arguments": arguments or {},
    }


def _normalize_tool_calls(tool_calls: Any) -> list[dict[str, Any]]:
    if not tool_calls:
        return []

    normalized: list[dict[str, Any]] = []
    for item in tool_calls:
        if isinstance(item, dict):
            function = item.get("function") or {}
            normalized.append(
                {
                    "id": item.get("id"),
                    "type": item.get("type"),
                    "name": function.get("name"),
                    "arguments": function.get("arguments"),
                }
            )
    return normalized


def _parse_arguments(arguments_text: str | None) -> dict[str, Any]:
    if not arguments_text:
        return {}
    try:
        return json.loads(arguments_text)
    except json.JSONDecodeError:
        return {"_raw": arguments_text}


def run_non_stream(messages: list[dict[str, Any]]) -> dict[str, Any]:
    payload = _build_payload(messages, stream=False)
    _print_section("NON-STREAM REQUEST")
    print(_pretty(payload))

    try:
        with _post_json("/chat/completions", payload, stream=False) as response:
            raw = response.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"HTTPError {exc.code}: {body}", file=sys.stderr)
        raise

    _print_section("NON-STREAM RESPONSE")
    print(_pretty(data))

    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    tool_calls = _normalize_tool_calls(message.get("tool_calls"))

    print("\nObserved fields:")
    print(f"- choices[0].message.role = {message.get('role')}")
    print(f"- choices[0].message.content = {message.get('content')}")
    print(f"- choices[0].message.tool_calls = {_pretty(tool_calls)}")
    print(f"- choices[0].finish_reason = {choice.get('finish_reason')}")
    print(f"- usage = {_pretty(data.get('usage'))}")

    return data


def run_stream(messages: list[dict[str, Any]]) -> dict[str, Any]:
    payload = _build_payload(messages, stream=True)
    _print_section("STREAM REQUEST")
    print(_pretty(payload))

    assembled_content: list[str] = []
    assembled_tool_calls: dict[int, dict[str, Any]] = {}
    final_finish_reason: str | None = None
    final_chunk: dict[str, Any] | None = None

    try:
        with _post_json("/chat/completions", payload, stream=True) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                if not line.startswith("data:"):
                    print(f"[non-data] {line}")
                    continue

                data_text = line[len("data:"):].strip()
                if data_text == "[DONE]":
                    print("[DONE]")
                    break

                try:
                    chunk = json.loads(data_text)
                except json.JSONDecodeError:
                    print(f"[unparsed] {data_text}")
                    continue

                final_chunk = chunk
                choice = (chunk.get("choices") or [{}])[0]
                delta = choice.get("delta") or {}
                finish_reason = choice.get("finish_reason")
                if finish_reason is not None:
                    final_finish_reason = finish_reason

                content_delta = delta.get("content")
                if content_delta:
                    assembled_content.append(content_delta)

                for tool_call in delta.get("tool_calls") or []:
                    index = tool_call.get("index", 0)
                    stored = assembled_tool_calls.setdefault(
                        index,
                        {
                            "id": tool_call.get("id"),
                            "type": tool_call.get("type"),
                            "function": {"name": None, "arguments": ""},
                        },
                    )
                    if tool_call.get("id"):
                        stored["id"] = tool_call.get("id")
                    if tool_call.get("type"):
                        stored["type"] = tool_call.get("type")
                    function = tool_call.get("function") or {}
                    if function.get("name"):
                        stored.setdefault("function", {})["name"] = function.get("name")
                    if function.get("arguments"):
                        stored.setdefault("function", {})["arguments"] += function.get("arguments")

                print("chunk =>", json.dumps(chunk, ensure_ascii=False))
                print("  observed chunk fields:")
                print(f"  - id = {chunk.get('id')}")
                print(f"  - object = {chunk.get('object')}")
                print(f"  - created = {chunk.get('created')}")
                print(f"  - model = {chunk.get('model')}")
                print(f"  - choices[0].index = {choice.get('index')}")
                print(f"  - choices[0].delta.role = {delta.get('role')}")
                print(f"  - choices[0].delta.content = {delta.get('content')}")
                print(f"  - choices[0].delta.tool_calls = {delta.get('tool_calls')}")
                print(f"  - choices[0].finish_reason = {finish_reason}")
                if 'usage' in chunk:
                    print(f"  - usage = {chunk.get('usage')}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"HTTPError {exc.code}: {body}", file=sys.stderr)
        raise

    assembled_message = "".join(assembled_content).strip()
    normalized_tool_calls = []
    for index in sorted(assembled_tool_calls):
        item = assembled_tool_calls[index]
        function = item.get("function") or {}
        normalized_tool_calls.append(
            {
                "id": item.get("id"),
                "type": item.get("type"),
                "name": function.get("name"),
                "arguments": function.get("arguments"),
                "parsed_arguments": _parse_arguments(function.get("arguments")),
            }
        )

    summary = {
        "content": assembled_message,
        "tool_calls": normalized_tool_calls,
        "finish_reason": final_finish_reason,
        "last_chunk": final_chunk,
    }

    _print_section("STREAM SUMMARY")
    print(_pretty(summary))

    return summary


def run_tool_round_trip(messages: list[dict[str, Any]], stream: bool) -> None:
    _print_section("TOOL ROUND TRIP")
    first = run_stream(messages) if stream else run_non_stream(messages)

    tool_calls = first.get("tool_calls") or []
    if not tool_calls:
        print("No tool calls were returned, so skipping tool round trip.")
        return

    follow_up_messages = messages.copy()
    if first.get("content"):
        follow_up_messages.append({"role": "assistant", "content": first.get("content")})

    for tool_call in tool_calls:
        tool_name = tool_call.get("name")
        tool_args = tool_call.get("parsed_arguments") or {}
        tool_result = _execute_tool(tool_name, tool_args)
        follow_up_messages.append(
            {
                "role": "tool",
                "tool_call_id": tool_call.get("id"),
                "name": tool_name,
                "content": json.dumps(tool_result, ensure_ascii=False),
            }
        )
        print(f"Executed tool {tool_name}: {_pretty(tool_result)}")

    _print_section("FOLLOW-UP REQUEST")
    print(_pretty(_build_payload(follow_up_messages, stream=False)))

    with _post_json("/chat/completions", _build_payload(follow_up_messages, stream=False), stream=False) as response:
        raw = response.read().decode("utf-8")
        data = json.loads(raw)

    _print_section("FOLLOW-UP RESPONSE")
    print(_pretty(data))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Debug Qwen3-Max streaming and tool calling.")
    parser.add_argument(
        "--mode",
        choices=("stream", "non-stream", "both", "round-trip"),
        default="both",
        help="Which test mode to run.",
    )
    parser.add_argument(
        "--timezone",
        default=os.getenv("TEST_TIMEZONE", "Asia/Shanghai"),
        help="Optional timezone argument passed to the tool.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    _require_api_key()

    messages = _build_base_messages()
    if args.timezone:
        messages[1] = {
            "role": "user",
            "content": f"{USER_PROMPT} Tool argument timezone: {args.timezone}",
        }

    print(f"Base URL: {BASE_URL}")
    print(f"Model: {MODEL}")
    print(f"Mode: {args.mode}")
    print(f"Timezone: {args.timezone}")

    if args.mode == "non-stream":
        run_non_stream(messages)
    elif args.mode == "stream":
        run_stream(messages)
    elif args.mode == "both":
        run_non_stream(messages)
        run_stream(messages)
    elif args.mode == "round-trip":
        run_tool_round_trip(messages, stream=True)


if __name__ == "__main__":
    main()
