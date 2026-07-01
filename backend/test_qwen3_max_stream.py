import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

API_BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL",
    "https://dashscope.aliyuncs.com/compatible-mode/v1",
)
API_KEY = os.getenv("DASHSCOPE_API_KEY")
MODEL_NAME = os.getenv("DASHSCOPE_MODEL_NAME", "qwen3-max")
TIMEOUT = int(os.getenv("DASHSCOPE_TIMEOUT", "120"))


TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "get_current_time",
        "description": "Get the current time for a city.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "The city name to query.",
                }
            },
            "required": ["city"],
            "additionalProperties": False,
        },
    },
}


def make_request(payload: dict[str, Any]) -> dict[str, Any]:
    if not API_KEY:
        raise RuntimeError("DASHSCOPE_API_KEY is not set")

    url = f"{API_BASE_URL}/chat/completions"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw)


def print_keys(prefix: str, value: dict[str, Any]) -> None:
    print(f"\n--- {prefix} ---")
    print("top-level keys:", sorted(value.keys()))
    choices = value.get("choices", [])
    if choices:
        first_choice = choices[0]
        print("choice keys:", sorted(first_choice.keys()))
        message = first_choice.get("message")
        if isinstance(message, dict):
            print("message keys:", sorted(message.keys()))
            if "tool_calls" in message:
                print("tool_calls:", json.dumps(message["tool_calls"], ensure_ascii=False, indent=2))
            if "content" in message:
                print("content:", message["content"])
        if "delta" in first_choice and isinstance(first_choice["delta"], dict):
            print("delta keys:", sorted(first_choice["delta"].keys()))
            if "tool_calls" in first_choice["delta"]:
                print("delta.tool_calls:", json.dumps(first_choice["delta"]["tool_calls"], ensure_ascii=False, indent=2))
    print(json.dumps(value, ensure_ascii=False, indent=2))


def test_non_stream_tool_call() -> None:
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "user",
                "content": "请调用 get_current_time 工具，查询上海当前时间，然后返回结果。",
            }
        ],
        "tools": [TOOL_DEFINITION],
        "tool_choice": {"type": "function", "function": {"name": "get_current_time"}},
        "temperature": 0,
        "stream": False,
    }
    result = make_request(payload)
    print_keys("non-stream response", result)


def test_stream_tool_call() -> None:
    url = f"{API_BASE_URL}/chat/completions"
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "user",
                "content": "请调用 get_current_time 工具，查询北京当前时间，然后返回结果。",
            }
        ],
        "tools": [TOOL_DEFINITION],
        "tool_choice": {"type": "function", "function": {"name": "get_current_time"}},
        "temperature": 0,
        "stream": True,
    }

    if not API_KEY:
        raise RuntimeError("DASHSCOPE_API_KEY is not set")

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    print("\n--- stream response ---")
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if not line:
                continue
            print("stream line:", line)
            if line == "data: [DONE]":
                break
            if not line.startswith("data: "):
                continue
            payload_text = line[len("data: ") :]
            try:
                chunk = json.loads(payload_text)
            except json.JSONDecodeError:
                print("non-json chunk:", payload_text)
                continue

            print("chunk top-level keys:", sorted(chunk.keys()))
            choices = chunk.get("choices", [])
            if choices:
                first_choice = choices[0]
                print("chunk choice keys:", sorted(first_choice.keys()))
                delta = first_choice.get("delta", {})
                if isinstance(delta, dict):
                    print("chunk delta keys:", sorted(delta.keys()))
                    if "tool_calls" in delta:
                        print("chunk delta.tool_calls:", json.dumps(delta["tool_calls"], ensure_ascii=False, indent=2))
                    if "content" in delta:
                        print("chunk delta.content:", delta["content"])
                if "finish_reason" in first_choice:
                    print("chunk finish_reason:", first_choice["finish_reason"])


if __name__ == "__main__":
    try:
        test_non_stream_tool_call()
        test_stream_tool_call()
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        print(f"HTTPError: {exc.code} {exc.reason}")
        if error_body:
            print(error_body)
        sys.exit(1)
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)
