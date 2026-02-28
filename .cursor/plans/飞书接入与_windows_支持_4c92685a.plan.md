---
name: 飞书接入与 Windows 支持
overview: 在现有 Telegram Bot 基础上增加飞书 Bot 接入渠道，并抽象共享的 OpenCode 会话与业务逻辑；同时为 Windows 提供启动脚本与文档支持。
todos: []
isProject: false
---

# 飞书 Bot 接入与 Windows 支持

## 目标

- 增加飞书（Feishu/Lark）Bot 作为第二种接入渠道，与现有 Telegram 并列，共用 OpenCode Server 能力。
- 支持在 Windows 上一键启动（脚本 + 文档）。

## 当前架构简要

- [bot.py](bot.py)：Telegram 入口，直接依赖 `python-telegram-bot`，内部维护 `user_sessions: Dict[int, UserSession]`，所有命令与消息处理均调用 [opencode_client.py](opencode_client.py) 与 OpenCode Server 交互。
- [opencode_client.py](opencode_client.py)：纯 HTTP 客户端，无渠道概念，可继续被多渠道复用。
- 会话以「用户」为单位；飞书需支持「按渠道隔离」：同一人在 Telegram 与飞书为两个独立会话（不同 `user_id` / `open_id`）。

## 架构方案

采用「共享核心 + 双渠道入口」：

- **共享核心**：会话存储与 OpenCode 调用逻辑抽到独立模块，按 `(channel_id, user_id)` 区分会话（Telegram 的 `user_id` 转为 str，飞书用 `open_id`）。
- **渠道层**：Telegram 与飞书各自一个入口模块，只负责「收消息 → 调核心 → 回消息」。
- **运行方式**：通过环境变量控制只启 Telegram、只启飞书、或两者同进程并发（推荐：单进程内 asyncio 同时跑 Telegram polling + 飞书长连接），避免两套进程与重复配置。

```mermaid
flowchart LR
  subgraph channels [接入渠道]
    TG[bot_telegram]
    FS[bot_feishu]
  end
  subgraph core [共享核心]
    Session[会话存储]
    OpenCode[OpenCode 调用]
  end
  subgraph external [外部]
    OC[OpenCode Server]
  end
  TG --> Session
  TG --> OpenCode
  FS --> Session
  FS --> OpenCode
  OpenCode --> OC
```



## 实现步骤

### 1. 抽象共享核心模块 `core/`（或单文件 `opencode_bot_core.py`）

- **会话存储**：`user_sessions: Dict[Tuple[str, str], UserSession]`，key 为 `(channel_id, user_id)`。`UserSession` 保持现有字段（`opencode_session_id`, `selected_model`, `last_activity` 等），`user_id` 改为 `str` 以兼容 Telegram 的 int 转 str 和飞书 `open_id`。
- **配置读取**：从环境变量读取 `OPENCODE_SERVER_URL`、`OPENCODE_USERNAME`、`OPENCODE_PASSWORD`、`MAX_MESSAGE_LENGTH`，与现有 [bot.py](bot.py) 一致。
- **对外接口**（供渠道层调用）：
  - `get_or_create_session(channel_id: str, user_id: str) -> UserSession`
  - `create_opencode_session(channel_id, user_id, title?)`：创建 OpenCode 会话并写回 UserSession。
  - `send_message_and_get_reply(channel_id, user_id, text)`：若当前无 OpenCode 会话则返回错误文案；否则调用 `OpenCodeClient.send_message` 并解析 parts 为纯文本（与现有 [bot.py](bot.py) 中 416–424 行逻辑一致），截断 `MAX_MESSAGE_LENGTH`，返回 (text, error_message)。
  - 同类方法：`list_sessions`、`switch_session`、`delete_session`、`health_check`、`execute_init_command`、`undo_last_message`、`set_model` / `get_current_model` 等，均基于 `(channel_id, user_id)` 从核心取会话并调 `OpenCodeClient`。
- **常量**：将 [bot.py](bot.py) 中 `AVAILABLE_MODELS` 及默认模型移到核心，供两渠道共用。
- 不依赖 `telegram` 或 `lark_oapi`，仅依赖 `opencode_client` 与标准库/已有 dotenv。

### 2. 重构 Telegram 入口（保持对外行为一致）

- 将 [bot.py](bot.py) 重命名为 `bot_telegram.py`（或保留 `bot.py` 作为默认入口并内部 import 新模块），所有会话与 OpenCode 调用改为调用核心的 `(channel_id="telegram", user_id=str(update.effective_user.id))`。
- 命令与消息处理逻辑不变：仅把 `get_or_create_user_session(user_id)` 改为 `get_or_create_session("telegram", str(user_id))`，以及用核心的 `send_message_and_get_reply` 等替代直接调 `OpenCodeClient`。
- 保留 ConversationHandler（/new 后输入标题）、所有 /start、/help、/sessions、/switch、/delete、/status、/init、/undo、/model 与普通消息处理。

### 3. 新增飞书 Bot 入口 `bot_feishu.py`

- **依赖**：`lark-oapi`（飞书官方 Python SDK），支持长连接接收事件，无需公网 IP。
- **配置**：环境变量 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`；可选 `FEISHU_ENABLED=1` 用于与 Telegram 二选一或同时开启。
- **事件**：使用 lark-oapi 长连接（`ws.Client` + `EventDispatcherHandler`），订阅 `P2ImMessageReceiveV1`（单聊消息）。从事件中取 `open_id`、`message_id`、`content`（解析 JSON 得到文本）。
- **命令与消息**：与 Telegram 对齐能力。
  - 文本为 `/start`、`/help`、`/new`、`/sessions`、`/switch`、`/delete`、`/status`、`/init`、`/undo`、`/model` 时走对应逻辑；其余走「发往 OpenCode 并回复」。
  - 飞书要求约 3 秒内响应：先立即回复「正在处理…」（或相同含义），再在后台 asyncio 调核心的 `send_message_and_get_reply`（或 execute_command 等），完成后用飞书「回复消息」API 再发一条结果消息（或先发一条“正在处理”再更新/回复，依 lark-oapi 能力而定）。
- **回复方式**：使用 lark-oapi 的 `im.v1` 回复接口（reply），将核心返回的文本发给用户；超长则按 `MAX_MESSAGE_LENGTH` 截断。
- **/new 流程**：飞书无 ConversationHandler，可用「发一条：请输入会话标题，回复 /skip 跳过」并在下一条消息中根据内容区分 /skip、/cancel 或标题，再调核心 `create_opencode_session`。

### 4. 统一入口与启动方式（可选但推荐）

- 新增 `run.py`（或 `main.py`）：读取环境变量决定启动项：
  - 若配置了 `TELEGRAM_BOT_TOKEN` 则启动 Telegram Bot（在 asyncio 中 `application.run_polling()`，或按库要求起 task）。
  - 若配置了 `FEISHU_APP_ID` + `FEISHU_APP_SECRET`（且可选 `FEISHU_ENABLED=1`）则启动飞书长连接（`ws.Client.start()` 通常为阻塞，需在单独线程或按 SDK 推荐方式与 asyncio 协同）。
- 两者可同时配置，则同进程内 Telegram + 飞书 一起跑；若都未配置则打印提示并退出。
- 保留原有 `python bot.py` 行为：仅启动 Telegram（向后兼容），内部可改为 `from bot_telegram import main; main()`。

### 5. Windows 支持

- **启动脚本**：新增 `start.bat`（或 `start.ps1`）：
  - 检查是否有 `python` 或 `py` 可用；若无则提示安装 Python 3.8+ 并退出。
  - 若当前目录无 `.env`，则从 `.env.example` 复制并提示用户编辑后再运行。
  - 可选：用 `curl` 或 PowerShell `Invoke-WebRequest` 请求 `OPENCODE_SERVER_URL/global/health`，失败时警告并询问是否继续。
  - 最后执行 `python run.py`（或 `python bot.py` + `python bot_feishu.py` 若采用双进程方案）。若采用单进程统一入口则只调 `python run.py`。
- **文档**：在 [README.md](README.md) 中增加「Windows 启动」小节：运行 `start.bat` 或 `.\start.ps1`，并说明需配置的飞书环境变量（`FEISHU_APP_ID`、`FEISHU_APP_SECRET`）。

### 6. 依赖与配置

- **requirements.txt**：增加 `lark-oapi`（版本按 PyPI 当前稳定版，如 `>=1.0.16`）。
- **.env.example**：增加飞书相关注释与示例：
  - `FEISHU_APP_ID=`
  - `FEISHU_APP_SECRET=`
  - `FEISHU_ENABLED=0`
- 文档中说明：飞书为企业自建应用，需在飞书开放平台创建应用并开通「接收消息」与「发送消息」权限，配置长连接/事件订阅（若平台要求）。

### 7. 文档与 AGENTS.md

- 更新 [README.md](README.md)：双渠道说明、飞书配置步骤、Windows 下 `start.bat`/`start.ps1` 使用方式。
- 更新 [AGENTS.md](AGENTS.md)：运行命令补充 `python run.py`、`python bot_feishu.py`（若独立可运行）、Windows 脚本路径；项目结构增加 `core`、`bot_telegram`、`bot_feishu`、`run.py`。

## 关键文件变更汇总


| 变更类型 | 文件                                                                           |
| ---- | ---------------------------------------------------------------------------- |
| 新增   | 核心模块（如 `opencode_bot_core.py` 或 `core/__init__.py` + `core/session.py`）      |
| 新增   | `bot_feishu.py`（飞书长连接 + 命令/消息分发 + 3 秒内先回复再异步回调）                              |
| 新增   | `run.py`（按 env 启动 Telegram/飞书或两者）                                            |
| 新增   | `start.bat` 或 `start.ps1`（Windows）                                           |
| 重构   | 原 `bot.py` → 改为调用核心并保留为 Telegram 入口（或拆为 `bot_telegram.py` + `bot.py` 兼容入口）   |
| 修改   | `requirements.txt`（+ lark-oapi）、`.env.example`（飞书变量）、`README.md`、`AGENTS.md` |


## 飞书 3 秒限制与长连接

- 飞书事件需在约 3 秒内返回，而 OpenCode 请求可能较久。处理方式：在事件回调里先**立即**回复一条「正在处理…」，再在后台任务中调用 OpenCode，得到结果后用「回复消息」接口发第二条消息给用户。
- 长连接模式无需公网 IP，适合本地/内网 + Windows 环境。

## 可选：仅启动单一渠道

- 若用户只配置了 `TELEGRAM_BOT_TOKEN`，则 `run.py` 只起 Telegram；只配置飞书则只起飞书；两者都配置则同时起。无需改代码即可支持「仅 Telegram」「仅飞书」「双渠道」三种部署方式。

