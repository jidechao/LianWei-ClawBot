# OpenCode Bot（Telegram + 飞书）

通过 **Telegram** 或 **飞书** 对接 OpenCode Server 的机器人，双渠道共用同一套 OpenCode 会话与能力。

## 功能特性

- 💬 与 OpenCode AI 自然对话
- 🆕 创建和管理多个会话
- 📁 代码分析和文件操作
- 🔄 撤销/重做操作支持
- ⚡ 异步处理，响应迅速
- 📱 支持 Telegram 与飞书两种接入方式，可只开一种或同时开启

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

（Windows 建议使用项目虚拟环境：`.venv\Scripts\pip install -r requirements.txt`）

### 2. 配置环境变量

复制示例配置并编辑 `.env`：

```bash
# Linux/macOS
cp .env.example .env

# Windows (PowerShell)
Copy-Item .env.example .env
```

编辑 `.env`，至少配置一种渠道：

```env
# Telegram（从 @BotFather 获取）
TELEGRAM_BOT_TOKEN=你的机器人Token

# 飞书（企业自建应用，见下方「飞书接入」）
FEISHU_APP_ID=your_app_id
FEISHU_APP_SECRET=your_app_secret
FEISHU_ENABLED=1

# OpenCode Server
OPENCODE_SERVER_URL=http://127.0.0.1:4096
```

### 3. 启动 Bot

确保 OpenCode Server 已运行（如 `opencode serve --port 4096`），然后：

| 方式 | 命令 | 说明 |
|------|------|------|
| 仅 Telegram | `python bot.py` | 与旧版一致 |
| 仅飞书 | `python bot_feishu.py` | 仅飞书事件回调服务 |
| 按配置自动选择 | `python run.py` | 根据 .env 启动一种或两种渠道 |

**Windows 一键启动**：双击 `start.bat` 或在 PowerShell 中执行 `.\start.bat` 或 `.\start.ps1`，会检查 Python、`.env` 及可选 OpenCode Server 健康后执行 `python run.py`。

## 使用指南

### 基础命令

| 命令 | 说明 |
|------|------|
| `/start` | 开始对话 |
| `/new` | 创建新的 OpenCode 会话 |
| `/sessions` | 查看会话列表 |
| `/switch <id>` | 切换到指定会话 |
| `/delete` | 删除当前会话 |
| `/status` | 检查 OpenCode Server 状态 |
| `/init` | 初始化项目（创建 AGENTS.md） |
| `/undo` | 撤销上一步操作 |
| `/help` | 显示帮助信息 |

### 示例对话

创建会话后，直接发送消息即可：

```
用户: 帮我分析这个项目的代码结构

OpenCode: 我来分析一下项目结构...
```

```
用户: 如何优化 src/main.py 中的这个函数？

OpenCode: 建议如下优化...
```

```
用户: /init

OpenCode: 正在初始化项目...
```

## 飞书接入（长连接，无需公网 IP）

飞书 Bot 使用 **长连接（WebSocket）** 接收事件，本地/内网环境即可，无需公网 IP、域名或内网穿透。

1. **创建企业自建应用**  
   打开 [飞书开放平台](https://open.feishu.cn/)，创建企业自建应用，记下 **App ID**、**App Secret**。

2. **权限与事件**  
   - 在「权限管理」中开通：`im:message`（接收与发送消息）等。
   - 在「事件订阅」中选择 **「使用长连接接收事件」**，并订阅 **im.message.receive_v1**（无需填写请求 URL）。

3. **配置与启动**  
   在 `.env` 中设置 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_ENABLED=1`，然后运行 `python bot_feishu.py` 或 `python run.py`。用户向机器人发消息即可使用，命令与 Telegram 一致（/start、/new、/sessions 等）。

## 项目结构

```
├── bot.py                # Telegram 入口（兼容旧用法）
├── bot_telegram.py       # Telegram 渠道逻辑
├── bot_feishu.py         # 飞书渠道逻辑（事件回调）
├── run.py                # 统一入口（按 .env 启动一种或两种渠道）
├── opencode_bot_core.py  # 共享核心（会话、OpenCode 调用）
├── opencode_client.py    # OpenCode Server HTTP 客户端
├── requirements.txt
├── .env.example
├── start.sh              # Linux/macOS 启动脚本
├── start.bat              # Windows 启动脚本（CMD）
├── start.ps1              # Windows 启动脚本（PowerShell）
└── README.md
```

## 常见问题

### Q: 无法连接到 OpenCode Server？

确保 OpenCode Server 正在运行：

```bash
opencode serve --port 4096
```

检查地址是否正确（默认是 `http://127.0.0.1:4096`）

### Q: Telegram Bot 不响应？

1. 检查 Token 是否正确
2. 确保 Bot 没有被其他程序占用
3. 查看日志输出排查错误

### Q: 消息太长被截断？

Telegram 单条消息限制约 4000 字符。长回复会被自动截断，可以在 `.env` 中调整 `MAX_MESSAGE_LENGTH`。

## 安全提示

⚠️ **重要**：
- 不要分享你的 `TELEGRAM_BOT_TOKEN`
- 如果 Token 泄露，立即在 [@BotFather](https://t.me/BotFather) 中执行 `/revoke` 重新生成
- 如果启用了 OpenCode Server 认证，请使用强密码

## 技术栈

- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) - Telegram Bot API
- [aiohttp](https://docs.aiohttp.org/) - 异步 HTTP 客户端
- [lark-oapi](https://github.com/larksuite/oapi-sdk-python) - 飞书开放平台 SDK（长连接接收事件）
- [requests](https://requests.readthedocs.io/) - 飞书回复消息 API 调用
- [OpenCode Server](https://opencode.ai/docs/server/) - OpenCode HTTP API

## 许可证

MIT