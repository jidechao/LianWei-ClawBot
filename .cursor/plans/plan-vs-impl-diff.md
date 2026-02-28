# 计划 vs 实现差异对照（飞书接入与 Windows 支持）

基于 [飞书接入与_windows_支持_4c92685a.plan.md](飞书接入与_windows_支持_4c92685a.plan.md) 与当前代码的逐项对照。

---

## 一、已按计划实现的部分

| 计划项 | 实现情况 |
|--------|----------|
| 共享核心单文件 `opencode_bot_core.py` | ✅ 已实现，会话 key 为 `(channel_id, user_id)`，提供 `get_or_create_session`、`create_opencode_session`、`send_message_and_get_reply`、`list_sessions`、`switch_session`、`delete_session`、`health_check`、`execute_init_command`、`undo_last_message`、`set_model`/`get_current_model`、模型常量等 |
| 配置从环境变量读取 | ✅ OPENCODE_SERVER_URL、OPENCODE_USERNAME、OPENCODE_PASSWORD、MAX_MESSAGE_LENGTH 在 core 中读取 |
| Telegram 重构为调用核心 | ✅ `bot_telegram.py` 使用 `(channel_id="telegram", user_id=str(update.effective_user.id))`，保留 ConversationHandler（/new 两步）、/start、/help、/sessions、/switch、/delete、/status、/init、/undo、/model 与普通消息 |
| `bot.py` 保留为兼容入口 | ✅ `bot.py` 仅 `from bot_telegram import main`，行为为「仅 Telegram」 |
| 飞书入口 `bot_feishu.py` | ✅ lark-oapi 长连接、P2ImMessageReceiveV1、open_id、先 3 秒内回复「正在处理…」再后台处理、im.v1 回复、/new 两步（/skip、/cancel、标题） |
| 统一入口 `run.py` | ✅ 按 TELEGRAM_BOT_TOKEN / FEISHU_APP_ID+FEISHU_APP_SECRET+FEISHU_ENABLED 决定启动 Telegram、飞书或两者 |
| Windows 启动脚本 | ✅ `start.bat`、`start.ps1`：检查 python/py、无 .env 则从 .env.example 复制并提示、可选健康检查、最后执行 `python run.py` |
| 依赖与配置 | ✅ requirements.txt 含 `lark-oapi>=1.0.16`；.env.example 含 FEISHU_APP_ID、FEISHU_APP_SECRET、FEISHU_ENABLED=0 |
| 文档 | ✅ README 含双渠道说明、飞书配置、Windows start.bat/start.ps1；AGENTS 含 run.py、bot_feishu、项目结构、Windows 脚本 |

---

## 二、与计划的差异

### 1. 飞书启用条件（FEISHU_ENABLED）

- **计划**：若配置了 `FEISHU_APP_ID` + `FEISHU_APP_SECRET`（且**可选** `FEISHU_ENABLED=1`）则启动飞书。
- **实现**：`run_feishu_ = bool(FEISHU_APP_ID and FEISHU_APP_SECRET) and FEISHU_ENABLED`，即**必须**在 .env 中设置 `FEISHU_ENABLED=1`（或 true/True/yes）才会启动飞书。
- **影响**：只填 App ID/Secret 而不设 `FEISHU_ENABLED=1` 时，`run.py` 不会起飞书；需在文档中明确说明「启用飞书须设置 FEISHU_ENABLED=1」。
- **建议**：若希望与计划完全一致，可改为「仅配置了 ID+Secret 即起飞书，FEISHU_ENABLED 仅用于显式关闭」；当前实现更保守，避免误开。

---

### 2. 并发方式：asyncio vs 线程

- **计划**：单进程内 **asyncio 同时跑** Telegram polling + 飞书长连接（并注明 ws.Client.start() 通常为阻塞，需在单独线程或按 SDK 推荐与 asyncio 协同）。
- **实现**：Telegram 在**后台线程**中 `run_telegram()`，主线程运行 `run_feishu()`（飞书 `client.start()` 阻塞主线程）。
- **影响**：实现用「线程」协同而非「asyncio 同时跑」，与计划表述不完全一致；因 lark-oapi 的 `WsClient.start()` 为阻塞，用线程是合理取舍。
- **建议**：在 README 或注释中说明「因飞书长连接阻塞主线程，Telegram 在单独线程中运行」即可，无需改实现。

---

### 3. Windows 健康检查未使用 OPENCODE_SERVER_URL

- **计划**：用 `curl` 或 PowerShell 请求 **OPENCODE_SERVER_URL/global/health**（即从 .env 读取地址）。
- **实现**：`start.bat` 与 `start.ps1` 中健康检查 URL **写死**为 `http://127.0.0.1:4096/global/health`。
- **影响**：用户将 OpenCode 改为其他地址或端口时，健康检查仍请求默认 4096，可能误报「无法连接」或误放行。
- **建议**：在脚本中读取 .env 中的 `OPENCODE_SERVER_URL`（若未设置则用 `http://127.0.0.1:4096`），再请求 `{OPENCODE_SERVER_URL}/global/health`。

---

### 4. AGENTS.md 中飞书描述用词

- **计划 / README**：飞书为「长连接」接收事件。
- **实现**：`bot_feishu.py` 使用 lark-oapi 长连接（WebSocket）。
- **AGENTS.md**：写的是「飞书渠道逻辑（**HTTP 事件回调**）」。
- **影响**：易误解为 HTTP 回调；实际是长连接。
- **建议**：将 AGENTS.md 改为「飞书渠道逻辑（长连接事件回调）」或「飞书渠道逻辑（WebSocket 长连接）」。

---

## 三、可选 / 文档层面的小点

- **仅启动单一渠道**：计划要求「只配置 Telegram 则只起 TG；只配置飞书则只起飞书」。实现满足「只 TG」和「只飞书（且 FEISHU_ENABLED=1）」；若只配飞书但未设 FEISHU_ENABLED=1，当前会报「未配置任何渠道」，需在 README/AGENTS 中说明飞书须设 `FEISHU_ENABLED=1`。
- **start.sh**：README/AGENTS 提到 Linux/macOS 用 `./start.sh`，且计划中 Windows 部分只要求 start.bat/start.ps1；若仓库内暂无 `start.sh`，建议补上或从文档中移除/标注为可选。

---

## 四、建议修改清单（若要对齐计划）

1. **必做**：AGENTS.md 将「HTTP 事件回调」改为「长连接（WebSocket）事件回调」或类似表述。
2. **推荐**：Windows 脚本（start.bat / start.ps1）从 .env 读取 `OPENCODE_SERVER_URL` 再请求 `{OPENCODE_SERVER_URL}/global/health`。
3. **可选**：run.py 飞书启用逻辑改为「仅配置 FEISHU_APP_ID + FEISHU_APP_SECRET 即起飞书，FEISHU_ENABLED=0 时显式关闭」；或保持现状并在文档中明确「启用飞书须 FEISHU_ENABLED=1」。
4. **可选**：在 README 或 run.py 注释中说明「因飞书长连接阻塞主线程，Telegram 在单独线程运行」。

以上为计划与实现的差异及最小改动建议。
