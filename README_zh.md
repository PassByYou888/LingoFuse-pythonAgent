# LingoFuse-pythonAgent — Z-AgentHub 官方 Python 客户端

> **Z 系开源项目导航**：本项目属于 Z 系开源生态。项目入口 [github.com/PassByYou888/Z-AgentHub](https://github.com/PassByYou888/Z-AgentHub) · 能力与下载总览 [zpascal.net](https://zpascal.net/) · 桌面工作台 [Z-Studio](https://zpascal.net/zstudio.html) · 开源主页 [GitHub @PassByYou888](https://github.com/PassByYou888) · 问题反馈 [Issues](https://github.com/PassByYou888/LingoFuse-pythonAgent/issues)

> 中文版：[readme_zh.md](readme_zh.md) | English version: [readme.md](readme.md)

**Z-AgentHub 官方 Python 客户端。** 通过统一的 LingoFuse JSON 协议接入，不包含自建 LLM 或本地智能体服务。

模型调用、多模态输入、结构化输出、会话、任务编排、MCP 与鉴权全部由 Z-AgentHub 提供；本仓库只提供类型化 Python 客户端、可替换的 Transport 边界和互通探针。

---

<!-- z-agenthub-language-fit-start -->

## Python：别再把原型脚本直接当生产 Agent

Python 最容易把数据工作和内部工具变成 Agent，也最容易让一份 Notebook 脚本悄悄变成没鉴权、没队列、没审计的无人服务。这个客户端划了一条清楚的线：Python 提供工具和数据，Z-AgentHub 提供 Agent 运行时。

### 原型工具如何变成受治理的 Agent 动作

```mermaid
flowchart LR
    Script["现有 Python 脚本或 Notebook"] --> Tool["Python 工具提供者"]
    Tool -->|"LingoFuse JSON"| Hub["Z-AgentHub 运行时"]
    Hub --> Model["模型与 MCP 工具"]
    Hub --> Session["共享会话状态"]
    Session --> Client["任意受支持语言客户端"]
    Tool --> Data["数据与内部 API"]
```

### Python 原型为什么变脆

- 依赖漂移和环境差异会让同一份脚本在同事电脑或新容器里直接失败。
- 每个团队重造 Agent 循环、工具注册表和会话存储，到生产才发现还要鉴权、重试和审计。
- GIL 与长任务让并发调优变成另一个独立项目，偏离真正的自动化目标。

### 接入 Hub 契约后改变什么

- Python 继续做数据、脚本和原生工具函数，通过类型化客户端接入，而不是嵌进另一套 Agent 框架。
- 模型路由、会话、任务编排、MCP 和鉴权交给 Z-AgentHub，Python 工具保持小而可测试。
- Hub 可与 Python 服务同机运行，C++、Java、TypeScript、R 客户端也能加入同一批会话。

### 原型之痛：脚本与 Hub 托管服务

| 原型之痛 | 典型脚本 | 本客户端加 Hub |
| --- | --- | --- |
| 环境漂移 | 只在某台电脑能跑 | 统一协议边界 |
| 没有审计 | 只有打印日志 | 会话记录工具调用 |
| 再写框架 | 脚本里塞 Agent 循环 | Hub 接管循环 |

本仓库不包含模型运行时，只提供类型化 Python 客户端、可替换传输边界和探针。让 Python 继续最快地造工具，而不用再造平台。

---

## 架构

```mermaid
flowchart LR
    subgraph CLIENT["Python 侧（本仓库）"]
        APP["Python 应用"]
        SDK["z_agenthub.Client<br/>src/z_agenthub/client.py"]
        PROBE["互通探针<br/>python -m z_agenthub.probe"]
        BIND["内置 LingoFuse 绑定<br/>src/lingofuse"]
    end
    subgraph LF["LingoFuse"]
        EP["ipc:z_agenthub"]
        NAME["ZAgentHub"]
    end
    subgraph HUB["Z-AgentHub 服务端"]
        RT["HubRuntime"]
        CAP["模型 / 会话 / 编排 / MCP"]
    end
    APP --> SDK --> BIND --> EP --> NAME --> RT
    PROBE --> SDK
    RT --> CAP
```

| 层级 | 职责 |
| --- | --- |
| Z-AgentHub | 智能体循环、模型、会话、任务、MCP、鉴权 |
| LingoFuse | IPC 传输、JSON Call 与错误信封 |
| 内置绑定 | LingoFuse 原生库的 Python 绑定 |
| 本包 | Z-AgentHub 协议客户端与探针 |

---

## 统一协议

- 默认端点：`ipc:z_agenthub`
- 目标应用：`ZAgentHub`
- 传输方式：LingoFuse JSON Call
- 成功信封：`{"ok":true,"status":200,"data":{...}}`
- 错误信封：`{"ok":false,"status":<code>,"error":"...","data":{...}}`
- 鉴权：服务端启用鉴权时在载荷中携带 `token`
- 能力面：22 个 JSON API，覆盖发现、会话、任务与编排

`service_info` 直接返回服务信息，其余业务 API 使用统一信封。

### 客户端 API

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
    "总结当前任务",
    ChatOptions(session_id=session.id),
)
print(info.get("version"), reply.answer)
client.delete_session(session.id)
client.close()
```

方法：

- `connect()` / `close()`：管理 LingoFuse IPC 连接
- `call_raw(api, payload)`：通用原始调用，返回完整 JSON 对象
- `service_info()` / `health()` / `manifest()` / `tools()`：能力发现
- `create_session(title, agent)`：创建会话
- `list_sessions(limit)` / `get_session(id)` / `delete_session(id)`：会话管理
- `chat(message, options)`：发送消息，返回任务 ID、任务与答案

22 个 API 都可以通过 `call_raw` 调用；测试或自定义 IPC 层可向 `Client(..., transport=...)` 注入 `Transport` 实现。

---

## 快速开始

### 1. 启动 Z-AgentHub LingoFuse 服务端

按 [Z-AgentHub 客户端接入指南](https://github.com/PassByYou888/Z-AgentHub/blob/main/docs/CLIENT_INTEGRATION.md) 启动监听 `ipc:z_agenthub` 的服务端。

### 2. 环境要求

- Python 3.9 或更高版本
- `LingoFuse64.dll`、`z_ipc_64.dll`、`mimalloc64.dll` 位于 `PATH` 中（Windows x64）
- 客户端本身不需要第三方 Python 包

LingoFuse Python 绑定已内置在 `src/lingofuse`，不依赖本机 LingoFuse 源码目录。

### 3. 运行单元测试

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m unittest discover -s tests -v
```

9 项单元测试覆盖选项归一化、token 注入、错误信封、会话生命周期、chat 归一化与幂等关闭，测试不加载原生库。

### 4. 运行互通探针

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m z_agenthub.probe
python -m z_agenthub.probe --endpoint ipc:z_agenthub --app ZAgentHub --timeout 10000
```

`--session <id>` 加入已有会话，`--keep-session` 保留新建会话，`--delete-session` 退出前删除会话。环境变量：`Z_AGENTHUB_ENDPOINT`、`Z_AGENTHUB_APP`、`Z_AGENTHUB_TOKEN`、`Z_AGENTHUB_SESSION`。

探针最终输出一个 JSON 对象；LingoFuse 原生库可能在其前打印状态行。JSON 包含 `service`、`version`、`apis_count`、`health_ok`、`tools_count`、`session_ok`、`list_contains_session`、`roundtrip` 与 `session_deleted`。

---

## 仓库结构

| 路径 | 说明 |
| --- | --- |
| `src/z_agenthub/` | 协议客户端、类型与探针 |
| `src/lingofuse/` | 内置 LingoFuse Python 绑定 |
| `tests/test_client.py` | 使用假 Transport 的单元测试 |
| `pyproject.toml` | 包元数据与控制台脚本 |
| `README.md` | 英文文档 |

---

## 跨语言互通

Pascal、C++、C#、TypeScript、Go、Rust、Java、Python 与 Ruby 客户端共用同一端点、应用名与 JSON 契约：

- [LingoFuse-pasAgent](https://github.com/PassByYou888/LingoFuse-pasAgent)（Pascal v1）
- [LingoFuse-pasAgent-v3](https://github.com/PassByYou888/LingoFuse-pasAgent-v3)（Pascal v3）
- [LingoFuse-cppAgent](https://github.com/PassByYou888/LingoFuse-cppAgent)（C++）
- [LingoFuse-csharpAgent](https://github.com/PassByYou888/LingoFuse-csharpAgent)（C#）
- [LingoFuse-tsAgent](https://github.com/PassByYou888/LingoFuse-tsAgent)（TypeScript）
- [LingoFuse-goAgent](https://github.com/PassByYou888/LingoFuse-goAgent)（Go）
- [LingoFuse-rustAgent](https://github.com/PassByYou888/LingoFuse-rustAgent)（Rust）
- [LingoFuse-javaAgent](https://github.com/PassByYou888/LingoFuse-javaAgent)（Java）
- [LingoFuse-pythonAgent](https://github.com/PassByYou888/LingoFuse-pythonAgent)（Python，本仓库）
- [LingoFuse-rubyAgent](https://github.com/PassByYou888/LingoFuse-rubyAgent)（Ruby）

任一语言客户端创建的会话与任务都保存在同一个 Z-AgentHub 实例中，可被其他语言客户端读取或继续。

---

## 边界

- 本包不包含模型推理、智能体循环、Provider 网关、会话存储、任务编排或 MCP 服务端；这些都归 Z-AgentHub。
- 服务端能力以在线 `manifest` 返回为准。
- 内置 `lingofuse` 包是底层 LingoFuse 绑定；`z_agenthub` 在其上提供 Z-AgentHub 协议客户端。

## 许可证

MIT。见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
