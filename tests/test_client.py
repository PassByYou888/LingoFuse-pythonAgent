"""Unit tests for the Z-AgentHub Python client (no native library needed)."""

from __future__ import annotations

import unittest
from typing import Any, Mapping

from z_agenthub import (
    APIError,
    ChatOptions,
    Client,
    DefaultAppName,
    DefaultEndpoint,
    Options,
    Session,
    Task,
    extract_answer,
    normalize_options,
)


class FakeTransport:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[tuple[str, dict[str, Any], int]] = []
        self.closed = 0

    def call(
        self, api_name: str, payload: Mapping[str, Any], timeout_ms: int
    ) -> dict[str, Any]:
        self.calls.append((api_name, dict(payload), timeout_ms))
        return self.handler(api_name, dict(payload), timeout_ms)

    def close(self) -> None:
        self.closed += 1


def ok(data: Any = None) -> dict[str, Any]:
    return {"ok": True, "status": 200, "data": {} if data is None else data}


class PythonClientTests(unittest.TestCase):
    def test_normalize_options(self) -> None:
        opts = normalize_options(Options(endpoint="  ", app_name=" ", timeout_ms=0, token=" t "))
        self.assertEqual(opts.endpoint, DefaultEndpoint)
        self.assertEqual(opts.app_name, DefaultAppName)
        self.assertEqual(opts.timeout_ms, 10_000)
        self.assertEqual(opts.token, "t")
        self.assertEqual(normalize_options().endpoint, DefaultEndpoint)

    def test_service_info_returns_direct_object(self) -> None:
        info = {"name": "z-agenthub", "version": "1.1.1", "apis": ["health"]}

        def handler(api, payload, timeout):
            self.assertEqual(api, "service_info")
            self.assertEqual(payload, {})
            return info

        transport = FakeTransport(handler)
        client = Client(transport=transport)
        self.assertEqual(client.service_info(), info)
        self.assertIsNone(transport.closed or None)

    def test_token_injection_and_caller_token_precedence(self) -> None:
        transport = FakeTransport(lambda api, payload, timeout: ok({"ok": True}))
        client = Client(
            Options(token="client-token", timeout_ms=1234), transport=transport
        )
        self.assertEqual(client.health(), {"ok": True})
        client.call_raw("health", {"token": "caller-token"})
        self.assertEqual(transport.calls[0][1]["token"], "client-token")
        self.assertEqual(transport.calls[0][2], 1234)
        self.assertEqual(transport.calls[1][1]["token"], "caller-token")

    def test_error_envelope_maps_to_api_error(self) -> None:
        transport = FakeTransport(
            lambda api, payload, timeout: {
                "ok": False,
                "status": 401,
                "error": "invalid token",
                "data": {"detail": "bad"},
            }
        )
        client = Client(transport=transport)
        with self.assertRaises(APIError) as ctx:
            client.manifest()
        err = ctx.exception
        self.assertEqual(err.api, "manifest")
        self.assertEqual(err.code, "API_ERROR")
        self.assertEqual(err.status, 401)
        self.assertEqual(err.message, "invalid token")
        self.assertEqual(err.payload["data"], {"detail": "bad"})

    def test_invalid_envelope_errors(self) -> None:
        client = Client(transport=FakeTransport(lambda *_: {"status": 200}))
        with self.assertRaises(APIError) as ctx:
            client.health()
        self.assertEqual(ctx.exception.code, "INVALID_RESPONSE")
        client = Client(transport=FakeTransport(lambda *_: ok(["not", "object"])))
        with self.assertRaises(APIError) as ctx2:
            client.tools()
        self.assertEqual(ctx2.exception.code, "INVALID_RESPONSE")
        with self.assertRaises(APIError) as ctx3:
            Client(transport=FakeTransport(lambda *_: {})).call_raw(" ")
        self.assertEqual(ctx3.exception.code, "INVALID_ARGUMENT")

    def test_session_lifecycle(self) -> None:
        sessions: dict[str, dict[str, Any]] = {}

        def handler(api, payload, timeout):
            if api == "create_session":
                sid = "sess_py_test"
                sessions[sid] = {
                    "id": sid,
                    "title": payload.get("title", ""),
                    "agent": payload.get("agent", ""),
                }
                return ok({"session": sessions[sid]})
            if api == "list_sessions":
                items = list(sessions.values())
                return ok({"sessions": items, "count": len(items)})
            if api == "get_session":
                return ok({"session": sessions[payload["session_id"]]})
            if api == "delete_session":
                sessions.pop(payload["session_id"], None)
                return ok({"deleted": True})
            return ok({})

        transport = FakeTransport(handler)
        client = Client(transport=transport)
        created = client.create_session("py demo")
        self.assertIsInstance(created, Session)
        self.assertEqual(created.id, "sess_py_test")
        self.assertEqual(created.agent, "default")
        listed = client.list_sessions(50)
        self.assertEqual(listed.count, 1)
        self.assertEqual(listed.sessions[0].id, created.id)
        self.assertEqual(client.get_session(created.id).title, "py demo")
        client.delete_session(created.id)
        self.assertEqual(client.list_sessions().count, 0)

    def test_chat_normalization_and_answer_extraction(self) -> None:
        def handler(api, payload, timeout):
            self.assertEqual(api, "chat")
            self.assertEqual(payload["message"], "hello")
            self.assertIs(payload["wait"], True)
            self.assertEqual(payload["session_id"], "s1")
            self.assertEqual(payload["agent"], "default")
            return ok(
                {
                    "session_id": "s1",
                    "task_id": "task_1",
                    "task": {
                        "id": "task_1",
                        "status": "done",
                        "result": {"answer": "hi"},
                    },
                }
            )

        client = Client(transport=FakeTransport(handler))
        result = client.chat("hello", ChatOptions(session_id="s1", agent="default"))
        self.assertEqual(result.session_id, "s1")
        self.assertEqual(result.task_id, "task_1")
        self.assertEqual(result.task.status, "done")
        self.assertEqual(result.answer, "hi")
        self.assertEqual(
            extract_answer(Task(id="x", answer="top")),
            "top",
        )

    def test_chat_without_wait_and_missing_task_id(self) -> None:
        captured = {}

        def handler(api, payload, timeout):
            captured.update(payload)
            return ok({"session_id": "s1", "task": {"id": "t", "answer": "a"}})

        client = Client(transport=FakeTransport(handler))
        result = client.chat("x", ChatOptions(session_id="s1", wait=False))
        self.assertIs(captured["wait"], False)
        self.assertEqual(result.task_id, "t")
        self.assertEqual(result.answer, "a")

        empty = Client(
            transport=FakeTransport(lambda *_: ok({"session_id": "s1", "task": {}}))
        )
        with self.assertRaises(APIError) as ctx:
            empty.chat("x")
        self.assertEqual(ctx.exception.code, "INVALID_RESPONSE")

    def test_close_is_idempotent(self) -> None:
        transport = FakeTransport(lambda *_: ok({}))
        client = Client(transport=transport)
        client.close()
        client.close()
        self.assertEqual(transport.closed, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)