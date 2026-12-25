# LingoFuse-pythonAgent — Python Client for Z-AgentHub

> **Z-series open-source navigation**: this project is part of the Z-series open-source ecosystem. Project entry [github.com/PassByYou888/Z-AgentHub](https://github.com/PassByYou888/Z-AgentHub) · Capability and download overview [zpascal.net](https://zpascal.net/) · Desktop workbench [Z-Studio](https://zpascal.net/zstudio.html) · GitHub [@PassByYou888](https://github.com/PassByYou888) · Feedback [Issues](https://github.com/PassByYou888/LingoFuse-pythonAgent/issues)

> Chinese version: [readme_zh.md](readme_zh.md) | English version: [readme.md](readme.md)

**Official Python client for [Z-AgentHub](https://github.com/PassByYou888/Z-AgentHub).** It connects to the unified LingoFuse JSON protocol and contains no self-hosted LLM or agent service.

All agent capabilities — models, multimodal input, structured output, sessions, task orchestration, MCP and authentication — belong to Z-AgentHub. This repository supplies the typed Python client, a mockable transport boundary and an interoperability probe.

---

<!-- z-agenthub-language-fit-start -->

## Python: stop promoting prototype scripts into production Agents

Python is where data work and internal tools become Agents fastest. It is also where a notebook script quietly turns into an unowned service with no auth, queue or audit. This client draws a clean line: Python brings the tools and data; Z-AgentHub brings the Agent runtime.

### A prototype tool becoming a governed Agent action

```mermaid
flowchart LR
    Script["Existing Python script or notebook"] --> Tool["Python tool provider"]
    Tool -->|"LingoFuse JSON"| Hub["Z-AgentHub runtime"]
    Hub --> Model["Models and MCP tools"]
    Hub --> Session["Shared session state"]
    Session --> Client["Any supported language client"]
    Tool --> Data["Data and internal APIs"]
```

### Why Python prototypes become fragile

- Dependency drift and environment differences break the same script on a teammate's machine or a fresh container.
- Each team rebuilds its own Agent loop, tool registry and session store, then discovers production needs auth, retries and audit later.
- The GIL and long-running jobs make concurrency tuning a separate project from the actual automation.

### What changes with the Hub contract

- Keep Python for data, scripts and native tool functions; connect them through the typed client instead of embedding another Agent framework.
- Let Z-AgentHub own model routing, sessions, task orchestration, MCP and authentication while Python tools stay small and testable.
- Run the Hub on the same host as a Python service and let C++, Java, TypeScript or R clients join the same sessions.

### Prototype pain: script vs. Hub-backed service

| Prototype pain | Typical script | With this client and Hub |
| --- | --- | --- |
| Environment drift | Works on one laptop | One protocol boundary |
| No audit trail | Print statements only | Session records tool calls |
| Second framework | Agent loop inside script | Hub owns the loop |

This repository does not contain a model runtime. It is the typed Python client, transport boundary and probe that let Python stay the fastest way to build tools without rebuilding the platform around it.

---

## Architecture

```mermaid
flowchart LR
    subgraph CLIENT["Python side (this repository)"]
        APP["Python application"]
        SDK["z_agenthub.Client<br/>src/z_agenthub/client.py"]
        PROBE["Interoperability probe<br/>python -m z_agenthub.probe"]
        BIND["Vendored LingoFuse binding<br/>src/lingofuse"]
    end
    subgraph LF["LingoFuse"]
        EP["ipc:z_agenthub"]
        NAME["ZAgentHub"]
    end
    subgraph HUB["Z-AgentHub server"]
        RT["HubRuntime"]
        CAP["Models / sessions / orchestration / MCP"]
    end
    APP --> SDK --> BIND --> EP --> NAME --> RT
    PROBE --> SDK
    RT --> CAP
```

| Layer | Responsibility |
| --- | --- |
| Z-AgentHub | Agent loop, models, sessions, tasks, MCP, auth |
| LingoFuse | IPC transport, JSON Call and error envelope |
| Vendored binding | Python binding over LingoFuse native library |
| This package | Z-AgentHub protocol client and probe |

---

## Unified protocol

- Default endpoint: `ipc:z_agenthub`
- Target application: `ZAgentHub`
- Transport: LingoFuse JSON Call
- Success envelope: `{"ok":true,"status":200,"data":{...}}`
- Error envelope: `{"ok":false,"status":<code>,"error":"...","data":{...}}`
- Authentication: add a `token` field when the server enables auth
- Capabilities: 22 JSON APIs for discovery, sessions, tasks and orchestration

`service_info` returns service information directly; every other business API uses the envelope.

### Client API

```python
from z_agenthub import ChatOptions, Client, Options

client = Client(Options(
    endpoint="ipc:z_agenthub",
    app_name="ZAgentHub",
    timeout_ms=10_000,
    token="",
))
client.connect()

info = client.service_info()
session = client.create_session("python-demo", "default")
reply = client.chat(
    "Summarize the current task",
    ChatOptions(session_id=session.id),
)
print(info.get("version"), reply.answer)
client.delete_session(session.id)
client.close()
```

Methods:

- `connect()` / `close()`: manage the LingoFuse IPC connection
- `call_raw(api, payload)`: generic raw call returning the full JSON object
- `service_info()` / `health()` / `manifest()` / `tools()`: discovery
- `create_session(title, agent)`: create a session
- `list_sessions(limit)` / `get_session(id)` / `delete_session(id)`: sessions
- `chat(message, options)`: send a message, return task id, task and answer

Any of the 22 APIs can be called through `call_raw`. Pass a `Transport` implementation to `Client(..., transport=...)` for tests or custom IPC layers.

---

## Quick start

### 1. Start the Z-AgentHub LingoFuse server

Follow the [Z-AgentHub client integration guide](https://github.com/PassByYou888/Z-AgentHub/blob/main/docs/CLIENT_INTEGRATION.md) and start the server on `ipc:z_agenthub`.

### 2. Requirements

- Python 3.9 or later
- `LingoFuse64.dll`, `z_ipc_64.dll` and `mimalloc64.dll` on `PATH` (Windows x64)
- No third-party Python packages for the client itself

The LingoFuse Python binding is vendored under `src/lingofuse`, so this repository does not depend on a local LingoFuse checkout.

### 3. Test

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m unittest discover -s tests -v
```

Nine unit tests cover option normalization, token injection, error envelopes, session lifecycle, chat normalization and cleanup without loading the native library.

### 4. Run the interoperability probe

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m z_agenthub.probe
python -m z_agenthub.probe --endpoint ipc:z_agenthub --app ZAgentHub --timeout 10000
```

Use `--session <id>` to join an existing session, `--keep-session` to keep a created session, and `--delete-session` to delete the target session before exit. Environment variables: `Z_AGENTHUB_ENDPOINT`, `Z_AGENTHUB_APP`, `Z_AGENTHUB_TOKEN`, `Z_AGENTHUB_SESSION`.

The probe prints one JSON object; the native LingoFuse library may print informational lines before it. The JSON includes `service`, `version`, `apis_count`, `health_ok`, `tools_count`, `session_ok`, `list_contains_session`, `roundtrip` and `session_deleted`.

---

## Repository layout

| Path | Description |
| --- | --- |
| `src/z_agenthub/` | Protocol client, types and probe |
| `src/lingofuse/` | Vendored LingoFuse Python binding |
| `tests/test_client.py` | Unit tests with fake transport |
| `pyproject.toml` | Package metadata and console script |
| `README_zh.md` | Chinese documentation |

---

## Cross-language interoperability

The Pascal, C++, C#, TypeScript, Go, Rust, Java, Python and Ruby clients share the same endpoint, application name and JSON contract:

- [LingoFuse-pasAgent](https://github.com/PassByYou888/LingoFuse-pasAgent) (Pascal v1)
- [LingoFuse-pasAgent-v3](https://github.com/PassByYou888/LingoFuse-pasAgent-v3) (Pascal v3)
- [LingoFuse-cppAgent](https://github.com/PassByYou888/LingoFuse-cppAgent) (C++)
- [LingoFuse-csharpAgent](https://github.com/PassByYou888/LingoFuse-csharpAgent) (C#)
- [LingoFuse-tsAgent](https://github.com/PassByYou888/LingoFuse-tsAgent) (TypeScript)
- [LingoFuse-goAgent](https://github.com/PassByYou888/LingoFuse-goAgent) (Go)
- [LingoFuse-rustAgent](https://github.com/PassByYou888/LingoFuse-rustAgent) (Rust)
- [LingoFuse-javaAgent](https://github.com/PassByYou888/LingoFuse-javaAgent) (Java)
- [LingoFuse-pythonAgent](https://github.com/PassByYou888/LingoFuse-pythonAgent) (Python, this repository)
- [LingoFuse-rubyAgent](https://github.com/PassByYou888/LingoFuse-rubyAgent) (Ruby)

Sessions and tasks created by one language client are stored in the same Z-AgentHub instance and can be inspected or continued by any other client.

---

## Boundaries

- This package does not contain model inference, the agent loop, provider gateway, session storage, task orchestration or an MCP server. Those belong to Z-AgentHub.
- Server capabilities are defined by the live `manifest` response.
- The vendored `lingofuse` package is the low-level LingoFuse binding; `z_agenthub` adds the Z-AgentHub protocol client on top of it.

## License

MIT. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Licensing and legal risk self-assessment checklist

> This checklist is an engineering self-assessment. It is not legal advice and does not warrant clean title; read the root `LICENSE`, `THIRD_PARTY_NOTICES.md` and `LICENSES/` before use or distribution.

- **Root license**: MIT (see the root `LICENSE`); third-party components (if any) retain their own licenses.
- **Source redistribution**: keep the root `LICENSE`, copyright notices, source-file headers and third-party license notices; when modifying third-party files, keep the original notices and state the changes.
- **Binary and model distribution**: ship this repository's license and third-party notices with the package; if Release assets contain third-party libraries or models, attach their full license texts and attribution as required upstream.
- **Commercial / closed-source distribution**: you may use the original parts after retaining the copyright and license notices; if GPL/LGPL/proprietary third-party files are included, check their obligations item by item and replace them or obtain a license first.
- **Patents and standards**: where codecs, algorithms, models or industry standards are involved, the repository license grants no patent license; perform your own FTO / patent assessment before commercial distribution.
- **No warranty**: the software is provided "as is", without warranties of merchantability, fitness for a particular purpose or non-infringement; use at your own risk.
- **Conclusion**: if you cannot accept any residual risk above, replace the relevant components, obtain a license, or stop using or distributing the project.
