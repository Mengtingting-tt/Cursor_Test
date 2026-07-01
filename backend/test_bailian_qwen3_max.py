import argparse
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from typing import Any

API_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
DEFAULT_MODEL = "qwen3-max"


def build_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def post_json(payload: dict[str, Any], api_key: str) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120, context=build_ssl_context()) as response:
        return response.read()


def stream_json(payload: dict[str, Any], api_key: str) -> list[dict[str, Any]]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
        method="POST",
    )

    chunks: list[dict[str, Any]] = []
    with urllib.request.urlopen(request, timeout=120, context=build_ssl_context()) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line:
                continue
            if not line.startswith("data:"):
                continue
            data_str = line.removeprefix("data:").strip()
            if data_str == "[DONE]":
                print("[stream] DONE")
                break
            try:
                item = json.loads(data_str)
            except json.JSONDecodeError:
                print("[stream] non-json line:", data_str)
                continue
            chunks.append(item)
            print(json.dumps(item, ensure_ascii=False, indent=2))
    return chunks


def build_messages() -> list[dict[str, Any]]:
    return [
        {
            "role": "system",
            "content": "你是一个用于测试阿里云百炼 OpenAI 兼容接口的助手。请尽量返回简洁、结构化的结果。",
        },
        {
            "role": "user",
            "content": "请告诉我今天的日期，并说明你是否支持函数调用。",
        },
    ]


def build_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "get_current_time",
                "description": "返回当前本地时间，用于测试函数调用字段。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "timezone": {
                            "type": "string",
                            "description": "时区名称，例如 Asia/Shanghai",
                        }
                    },
                    "required": ["timezone"],
                    "additionalProperties": False,
                },
            },
        }
    ]


def summarize_stream(chunks: list[dict[str, Any]]) -> None:
    print("\n=== stream summary ===")
    for idx, chunk in enumerate(chunks, start=1):
        choices = chunk.get("choices", [])
        if not choices:
            continue
        choice = choices[0]
        delta = choice.get("delta", {}) or {}
        finish_reason = choice.get("finish_reason")
        print(f"chunk #{idx} finish_reason={finish_reason}")
        if "content" in delta:
            print("  delta.content:", repr(delta.get("content")))
        if "tool_calls" in delta:
            print("  delta.tool_calls:", json.dumps(delta.get("tool_calls"), ensure_ascii=False, indent=2))
        if "role" in delta:
            print("  delta.role:", delta.get("role"))


def summarize_non_stream(response_bytes: bytes) -> None:
    data = json.loads(response_bytes.decode("utf-8"))
    print(json.dumps(data, ensure_ascii=False, indent=2))
    choices = data.get("choices", [])
    if choices:
        choice = choices[0]
        message = choice.get("message", {})
        print("\n=== non-stream summary ===")
        print("finish_reason:", choice.get("finish_reason"))
        print("message.role:", message.get("role"))
        print("message.content:", repr(message.get("content")))
        if "tool_calls" in message:
            print("message.tool_calls:", json.dumps(message.get("tool_calls"), ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--stream-only", action="store_true")
    args = parser.parse_args()

    api_key = os.environ.get("BAILIAN_API_KEY")
    if not api_key:
        print("Missing BAILIAN_API_KEY environment variable.", file=sys.stderr)
        return 2

    base_payload = {
        "model": args.model,
        "messages": build_messages(),
        "tools": build_tools(),
        "tool_choice": "auto",
        "temperature": 0.2,
    }

    print("=== non-stream request ===")
    try:
        response_bytes = post_json({**base_payload, "stream": False}, api_key)
        summarize_non_stream(response_bytes)
    except urllib.error.HTTPError as exc:
        print("HTTPError:", exc.code, exc.reason)
        print(exc.read().decode("utf-8", errors="ignore"))
        return 1
    except Exception as exc:
        print("Error during non-stream request:", repr(exc))
        return 1

    if args.stream_only:
        return 0

    print("\n=== stream request ===")
    try:
        chunks = stream_json({**base_payload, "stream": True}, api_key)
        summarize_stream(chunks)
    except urllib.error.HTTPError as exc:
        print("HTTPError:", exc.code, exc.reason)
        print(exc.read().decode("utf-8", errors="ignore"))
        return 1
    except Exception as exc:
        print("Error during stream request:", repr(exc))
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
