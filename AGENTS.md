# Agent 指南 (fakeclawbot / OpenCode Bot)

本仓库为 Python 项目，通过 **Telegram** 或 **飞书** 对接 OpenCode Server，双渠道共用共享核心。本文档供在此仓库中工作的自动化/Agent 使用。

## 构建与运行

- **安装依赖**
  ```bash
  pip install -r requirements.txt
  ```
- **配置环境**
  - 复制 `cp .env.example .env`（Windows: `Copy-Item .env.example .env`），编辑 `.env` 填写至少一种渠道：`TELEGRAM_BOT_TOKEN` 和/或 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_ENABLED=1`，以及 `OPENCODE_SERVER_URL` 等。
- **运行 Bot**
  ```bash
  python bot.py          # 仅 Telegram（兼容旧用法）
  python bot_feishu.py   # 仅飞书事件回调服务
  python run.py          # 按 .env 自动启动一种或两种渠道
  ```
- **启动脚本**
  - Linux/macOS: `./start.sh`（检查 Python、`.env`、OpenCode 连通性后启动）。
  - Windows: `start.bat` 或 `.\start.ps1`（检查 Python、`.env` 及可选 OpenCode 健康后执行 `python run.py`）。

前置条件：OpenCode Server 需已运行（例如 `opencode serve --port 4096`）。

## 测试与静态检查

- **测试**：当前仓库未配置测试框架。若后续引入 pytest，单测运行示例：
  ```bash
  pytest
  pytest path/to/test_module.py -v
  pytest path/to/test_module.py::test_func_name -v
  ```
- **Lint/Format**：未配置 ruff、black、mypy 等。修改代码时保持与现有风格一致；若引入 linter，建议在根目录配置 `pyproject.toml` 或 `ruff.toml` 并在此补充命令。

## 代码风格与约定

- **语言**：业务与用户-facing 文案使用简体中文；注释、文档字符串、日志可中英混用，以表意为准。
- **Import 顺序**
  1. 标准库（`os`, `logging`, `asyncio`, `typing`, `datetime` 等）
  2. 第三方（`dotenv`, `telegram`, `aiohttp` 等）
  3. 本地模块（`from opencode_client import ...`）
  各块之间空一行。
- **类型注解**：对函数参数和返回值使用 `typing`（如 `Optional`, `Dict`, `List`, `Any`）。类属性在 `__init__` 或类体中标注类型。
- **命名**
  - 文件名、模块：小写 + 下划线（`opencode_client.py`）。
  - 函数、变量、方法：`snake_case`。
  - 类：`PascalCase`。
  - 常量：全大写下划线（`TELEGRAM_BOT_TOKEN`, `MAX_MESSAGE_LENGTH`）。
- **异步**：与 OpenCode Server 的 I/O 均使用 `async/await`；入口为 `async def`，在 `Application` 中通过 handler 调用。客户端使用 `async with` 管理 `aiohttp.ClientSession` 生命周期。
- **错误处理**
  - 在 handler 或对外接口处用 `try/except` 捕获异常，记录 `logger.error(...)` 并向用户返回友好提示（如「❌ 创建会话失败」），避免向用户暴露堆栈。
  - 可恢复的错误用明确错误信息；不可恢复的可在日志中记录完整异常。
- **日志**：使用 `logging`，`logger = logging.getLogger(__name__)`。格式与级别在 `bot.py` 中通过 `logging.basicConfig` 统一配置。
- **文档字符串**：模块顶部简要说明用途；类/重要函数用 docstring 说明用途与参数（中英皆可）。公开 API（如 `OpenCodeClient` 的方法）建议写清参数与返回值含义。

## 项目结构

- `bot.py`：Telegram 入口（向后兼容，内部调用 bot_telegram）。
- `bot_telegram.py`：Telegram 渠道逻辑，使用 opencode_bot_core。
- `bot_feishu.py`：飞书渠道逻辑（HTTP 事件回调），使用 opencode_bot_core。
- `run.py`：统一入口，按环境变量启动 Telegram 和/或飞书。
- `opencode_bot_core.py`：共享核心（会话存储、OpenCode 调用、模型列表等）。
- `opencode_client.py`：OpenCode Server HTTP 客户端。
- `requirements.txt`：依赖（python-telegram-bot, aiohttp, python-dotenv, requests）。
- `.env.example`：环境变量示例；实际配置在 `.env`（已 gitignore）。
- `start.sh` / `start.bat` / `start.ps1`：Linux/macOS 与 Windows 启动脚本。

## 其他说明

- 无 Cursor 规则（`.cursor/rules/`）或 Copilot 说明（`.github/copilot-instructions.md`）时，以本 AGENTS.md 与现有代码风格为准。
- 新增功能时保持异步风格一致，并考虑在 handler 层做输入校验与错误提示，避免未捕获异常导致 Bot 崩溃。
