"""Interoperability probe for LingoFuse-pythonAgent."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from .client import (
    ChatOptions,
    Client,
    DefaultAppName,
    DefaultEndpoint,
    Options,
)


def _env_or(name: str, fallback: str) -> str:
    value = (os.environ.get(name) or "").strip()
    return value or fallback


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="z_agenthub_probe",
        description="Probe a Z-AgentHub server over the unified LingoFuse JSON protocol.",
    )
    parser.add_argument(
        "--endpoint", default=_env_or("Z_AGENTHUB_ENDPOINT", DefaultEndpoint)
    )
    parser.add_argument("--app", default=_env_or("Z_AGENTHUB_APP", DefaultAppName))
    parser.add_argument("--token", default=os.environ.get("Z_AGENTHUB_TOKEN", ""))
    parser.add_argument("--timeout", type=int, default=10000)
    parser.add_argument(
        "--session", default=os.environ.get("Z_AGENTHUB_SESSION", "")
    )
    parser.add_argument("--title", default="python-agent probe")
    parser.add_argument("--keep-session", action="store_true")
    parser.add_argument("--delete-session", action="store_true")
    parser.add_argument("--chat", default="")
    return parser.parse_args(argv)


def _slice_len(value: Any) -> int:
    return len(value) if isinstance(value, list) else 0


def _bool_value(value: Any) -> bool:
    return bool(value) if isinstance(value, bool) else False


def run(args: argparse.Namespace) -> dict[str, Any]:
    timeout_ms = args.timeout if args.timeout > 0 else 10000
    client = Client(
        Options(
            endpoint=args.endpoint,
            app_name=args.app,
            timeout_ms=timeout_ms,
            token=args.token,
        )
    )
    try:
        client.connect()
        info = client.service_info()
        health = client.health()
        manifest = client.manifest()
        tools = client.tools()

        created_here = False
        session_id = (args.session or "").strip()
        if not session_id:
            created = client.create_session(args.title, "default")
            session_id = created.id
            created_here = True

        session = client.get_session(session_id)
        listed = client.list_sessions(100)
        list_contains = any(item.id == session_id for item in listed.sessions)

        result: dict[str, Any] = {
            "language": "python",
            "client": "LingoFuse-pythonAgent",
            "endpoint": args.endpoint,
            "app": args.app,
            "service": info.get("name"),
            "version": info.get("version"),
            "app_name": info.get("app_name"),
            "apis_count": _slice_len(info.get("apis")),
            "health_ok": _bool_value(health.get("ok")),
            "manifest_kind": manifest.get("kind"),
            "tools_count": _slice_len(tools.get("tools")),
            "session_id": session.id,
            "session_title": session.title,
            "session_ok": session.id == session_id,
            "list_count": listed.count,
            "list_contains_session": list_contains,
            "roundtrip": True,
        }

        if (args.chat or "").strip():
            try:
                chat_result = client.chat(args.chat, ChatOptions(session_id=session_id))
                result["chat_ok"] = True
                result["chat_task_id"] = chat_result.task_id
                result["chat_answer"] = chat_result.answer
            except Exception as exc:
                result["chat_ok"] = False
                result["chat_error"] = str(exc)

        if (created_here and not args.keep_session) or args.delete_session:
            client.delete_session(session_id)
            result["session_deleted"] = True
        return result
    finally:
        client.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = run(args)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())