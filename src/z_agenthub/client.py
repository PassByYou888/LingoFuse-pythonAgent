"""Typed Python client for Z-AgentHub over LingoFuse JSON Call.

The client contains no model runtime, agent loop or provider gateway. Those
capabilities live in Z-AgentHub; this package is the official Python client
that talks to the shared ``ipc:z_agenthub`` / ``ZAgentHub`` contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
from typing import Any, Mapping, Optional, Protocol
import json

DefaultEndpoint = "ipc:z_agenthub"
DefaultAppName = "ZAgentHub"
DefaultTimeoutMs = 10_000


@dataclass(frozen=True)
class Options:
    """Connection options for a Z-AgentHub client."""

    endpoint: str = DefaultEndpoint
    app_name: str = DefaultAppName
    timeout_ms: int = DefaultTimeoutMs
    token: str = ""


def normalize_options(options: Optional[Options] = None) -> Options:
    """Return normalized options using protocol defaults."""

    opts = options or Options()
    endpoint = (opts.endpoint or "").strip() or DefaultEndpoint
    app_name = (opts.app_name or "").strip() or DefaultAppName
    timeout_ms = int(opts.timeout_ms or 0)
    if timeout_ms <= 0:
        timeout_ms = DefaultTimeoutMs
    token = (opts.token or "").strip()
    return Options(
        endpoint=endpoint,
        app_name=app_name,
        timeout_ms=timeout_ms,
        token=token,
    )


class APIError(Exception):
    """Raised for protocol, transport and service errors."""

    def __init__(
        self,
        message: str,
        *,
        api: str = "",
        code: str = "API_ERROR",
        status: int = 0,
        payload: Optional[Mapping[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.api = api
        self.code = code
        self.status = int(status or 0)
        self.message = message
        self.payload = dict(payload) if payload is not None else None

    def __str__(self) -> str:
        if self.status:
            return f"agenthub: {self.message} (API {self.api}, status {self.status})"
        if self.api:
            return f"agenthub: {self.message} (API {self.api})"
        return f"agenthub: {self.message}"


@dataclass
class Session:
    """A Z-AgentHub conversation session."""

    id: str = ""
    title: str = ""
    agent: str = ""
    created_at: str = ""
    updated_at: str = ""
    messages: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Session":
        messages = raw.get("messages")
        return cls(
            id=str(raw.get("id") or ""),
            title=str(raw.get("title") or ""),
            agent=str(raw.get("agent") or ""),
            created_at=str(raw.get("created_at") or ""),
            updated_at=str(raw.get("updated_at") or ""),
            messages=[dict(m) for m in messages if isinstance(m, Mapping)]
            if isinstance(messages, list)
            else [],
        )


@dataclass
class SessionList:
    """Response of ``list_sessions``."""

    sessions: list[Session] = field(default_factory=list)
    count: int = 0


@dataclass
class Task:
    """A Z-AgentHub task record."""

    id: str = ""
    status: str = ""
    result: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    answer: str = ""

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Task":
        result = raw.get("result")
        return cls(
            id=str(raw.get("id") or ""),
            status=str(raw.get("status") or ""),
            result=dict(result) if isinstance(result, Mapping) else {},
            error=str(raw.get("error") or ""),
            answer=str(raw.get("answer") or ""),
        )


@dataclass(frozen=True)
class ChatOptions:
    """Options for ``chat``. ``wait`` defaults to true matching the protocol."""

    session_id: str = ""
    agent: str = ""
    wait: Optional[bool] = None


@dataclass
class ChatResult:
    """Normalized result of a chat call."""

    session_id: str = ""
    task_id: str = ""
    task: Task = field(default_factory=Task)
    answer: str = ""


def extract_answer(task: Task) -> str:
    """Return ``task.result.answer`` or the top-level task answer."""

    answer = task.result.get("answer") if isinstance(task.result, dict) else None
    if isinstance(answer, str):
        return answer
    return task.answer or ""


class Transport(Protocol):
    """Transport boundary used by :class:`Client` and tests."""

    def call(
        self, api_name: str, payload: Mapping[str, Any], timeout_ms: int
    ) -> dict[str, Any]: ...

    def close(self) -> None: ...


class LingoFuseTransport:
    """Production transport backed by the vendored LingoFuse Python binding."""

    def __init__(self, options: Options) -> None:
        self.options = options
        try:
            from lingofuse import C4, set_option
        except Exception as exc:  # pragma: no cover - depends on native DLL
            raise APIError(
                f"cannot import vendored LingoFuse binding: {exc}",
                code="CONNECT_FAILED",
            ) from exc

        try:
            set_option("Quiet", "True")
            set_option("ConsoleOutput", "False")
            set_option("Wait_Connection_ReadyOk", "True")
            set_option("Overlap_Connection", "True")
            set_option("Wait_Connection_Timeout", str(options.timeout_ms))
            self._c4 = C4(options.app_name, options.endpoint, timeout=options.timeout_ms)
            self._target = self._c4.app(options.app_name)
        except Exception as exc:
            raise APIError(
                f"failed to connect to {options.endpoint}: {exc}",
                code="CONNECT_FAILED",
            ) from exc

    def call(
        self, api_name: str, payload: Mapping[str, Any], timeout_ms: int
    ) -> dict[str, Any]:
        try:
            from lingofuse import LingoFuseError
            from lingofuse.errors import TimeoutError as LFTimeoutError
        except Exception:  # pragma: no cover
            LingoFuseError = Exception  # type: ignore[assignment,misc]
            LFTimeoutError = TimeoutError  # type: ignore[assignment,misc]

        try:
            raw = self._target.call(api_name, dict(payload), timeout_ms=timeout_ms)
        except LFTimeoutError as exc:
            raise APIError(
                str(exc) or "API timed out or target unreachable",
                api=api_name,
                code="CALL_TIMEOUT",
            ) from exc
        except Exception as exc:
            raise APIError(
                str(exc), api=api_name, code="CALL_FAILED"
            ) from exc

        if raw is None:
            raise APIError(
                "API timed out or target unreachable",
                api=api_name,
                code="CALL_TIMEOUT",
            )
        if isinstance(raw, (bytes, bytearray)):
            try:
                raw = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                raise APIError(
                    f"invalid JSON response: {exc}",
                    api=api_name,
                    code="INVALID_RESPONSE",
                ) from exc
        if not isinstance(raw, dict):
            raise APIError(
                "API returned a non-object JSON value",
                api=api_name,
                code="INVALID_RESPONSE",
            )
        return raw

    def close(self) -> None:
        try:
            from lingofuse import C4

            C4.full_cleanup()
        except Exception:
            pass


class Client:
    """Z-AgentHub protocol client over LingoFuse JSON Call."""

    def __init__(
        self, options: Optional[Options] = None, transport: Optional[Transport] = None
    ) -> None:
        self._options = normalize_options(options)
        self._transport = transport
        self._lock = threading.Lock()

    @classmethod
    def default(cls) -> "Client":
        return cls()

    @property
    def options(self) -> Options:
        return self._options

    def connect(self) -> None:
        with self._lock:
            if self._transport is not None:
                return
            self._transport = LingoFuseTransport(self._options)

    def close(self) -> None:
        with self._lock:
            transport = self._transport
            self._transport = None
        if transport is not None:
            try:
                transport.close()
            except Exception:
                pass

    def _ensure_transport(self) -> Transport:
        with self._lock:
            if self._transport is not None:
                return self._transport
            self._transport = LingoFuseTransport(self._options)
            return self._transport

    def call_raw(
        self, api_name: str, payload: Optional[Mapping[str, Any]] = None
    ) -> dict[str, Any]:
        api = (api_name or "").strip()
        if not api:
            raise APIError(
                "api name must not be empty", code="INVALID_ARGUMENT"
            )
        transport = self._ensure_transport()
        request = dict(payload or {})
        if self._options.token and "token" not in request:
            request["token"] = self._options.token
        raw = transport.call(api, request, self._options.timeout_ms)
        if not isinstance(raw, dict):
            raise APIError(
                "API returned a non-object JSON value",
                api=api,
                code="INVALID_RESPONSE",
            )
        return raw

    def _request_data(
        self, api_name: str, payload: Optional[Mapping[str, Any]] = None
    ) -> dict[str, Any]:
        raw = self.call_raw(api_name, payload)
        if "ok" not in raw or not isinstance(raw.get("ok"), bool):
            raise APIError(
                "response is missing the ok field",
                api=api_name,
                code="INVALID_RESPONSE",
                payload=raw,
            )
        if not raw["ok"]:
            status = _as_int(raw.get("status"))
            message = str(raw.get("error") or "") or f"API {api_name} failed"
            raise APIError(
                message,
                api=api_name,
                code="API_ERROR",
                status=status,
                payload=raw,
            )
        data = raw.get("data")
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise APIError(
                "data field is not a JSON object",
                api=api_name,
                code="INVALID_RESPONSE",
                payload=raw,
            )
        return data

    def service_info(self) -> dict[str, Any]:
        raw = self.call_raw("service_info")
        if isinstance(raw.get("ok"), bool) and not raw["ok"]:
            raise APIError(
                str(raw.get("error") or "") or "service_info failed",
                api="service_info",
                code="API_ERROR",
                status=_as_int(raw.get("status")),
                payload=raw,
            )
        return raw

    def health(self) -> dict[str, Any]:
        return self._request_data("health")

    def manifest(self) -> dict[str, Any]:
        return self._request_data("manifest")

    def tools(self) -> dict[str, Any]:
        return self._request_data("tools")

    def create_session(self, title: str = "", agent: str = "default") -> Session:
        agent_name = (agent or "").strip() or "default"
        data = self._request_data(
            "create_session", {"title": title or "", "agent": agent_name}
        )
        session = _decode_session(data.get("session"), "create_session")
        if not session.id.strip():
            raise APIError(
                "session id is empty",
                api="create_session",
                code="INVALID_RESPONSE",
            )
        return session

    def list_sessions(self, limit: int = 0) -> SessionList:
        payload: dict[str, Any] = {}
        if limit and limit > 0:
            payload["limit"] = int(limit)
        data = self._request_data("list_sessions", payload)
        raw_sessions = data.get("sessions")
        sessions = [
            Session.from_mapping(item)
            for item in raw_sessions
            if isinstance(item, Mapping)
        ] if isinstance(raw_sessions, list) else []
        count = _as_int(data.get("count"))
        if count == 0:
            count = len(sessions)
        return SessionList(sessions=sessions, count=count)

    def get_session(self, session_id: str) -> Session:
        data = self._request_data("get_session", {"session_id": session_id})
        session = _decode_session(data.get("session"), "get_session")
        if not session.id.strip():
            raise APIError(
                "session id is empty",
                api="get_session",
                code="INVALID_RESPONSE",
            )
        return session

    def delete_session(self, session_id: str) -> None:
        self._request_data("delete_session", {"session_id": session_id})

    def chat(self, message: str, options: Optional[ChatOptions] = None) -> ChatResult:
        opts = options or ChatOptions()
        wait = True if opts.wait is None else bool(opts.wait)
        payload: dict[str, Any] = {"message": message, "wait": wait}
        if (opts.session_id or "").strip():
            payload["session_id"] = opts.session_id
        if (opts.agent or "").strip():
            payload["agent"] = opts.agent

        data = self._request_data("chat", payload)
        task = Task()
        raw_task = data.get("task")
        if isinstance(raw_task, Mapping):
            task = Task.from_mapping(raw_task)
        task_id = str(data.get("task_id") or task.id or "")
        if not task_id:
            raise APIError(
                "chat returned no task id",
                api="chat",
                code="INVALID_RESPONSE",
            )
        if not task.id:
            task.id = task_id
        return ChatResult(
            session_id=str(data.get("session_id") or ""),
            task_id=task_id,
            task=task,
            answer=extract_answer(task),
        )


def _decode_session(raw: Any, api_name: str) -> Session:
    if not isinstance(raw, Mapping):
        raise APIError(
            "response contains no session",
            api=api_name,
            code="INVALID_RESPONSE",
        )
    return Session.from_mapping(raw)


def _as_int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return 0
    return 0