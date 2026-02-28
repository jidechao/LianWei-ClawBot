"""
OpenCode 飞书 Bot（长连接模式）
通过飞书企业自建应用对接 OpenCode Server，使用共享核心 opencode_bot_core。
采用 lark-oapi 长连接（WebSocket）接收事件，无需公网 IP；回复使用 lark-oapi 的 im.v1 回复接口。
3 秒内先回复「正在处理」再异步返回结果；/new 支持两步流程：先提示输入标题，下一条再区分 /skip、/cancel 或标题。
"""

import os
import json
import logging
import asyncio
import threading
from typing import Optional, Set, Union

from dotenv import load_dotenv

from lark_oapi import Client
from lark_oapi.api.im.v1.model.reply_message_request import ReplyMessageRequest
from lark_oapi.api.im.v1.model.reply_message_request_body import ReplyMessageRequestBody
from lark_oapi.event.dispatcher_handler import EventDispatcherHandler
from lark_oapi.api.im.v1.model.p2_im_message_receive_v1 import P2ImMessageReceiveV1
from lark_oapi.api.im.v1.model.p2_im_message_message_read_v1 import P2ImMessageMessageReadV1
from lark_oapi.core.enum import LogLevel
from lark_oapi.ws import Client as WsClient

import opencode_bot_core as core

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

CHANNEL_ID = "feishu"
FEISHU_APP_ID = os.getenv("FEISHU_APP_ID", "").strip()
FEISHU_APP_SECRET = os.getenv("FEISHU_APP_SECRET", "").strip()

# 使用 lark-oapi Client 回复消息（im.v1 回复接口），在 main() 中初始化
_feishu_client: Optional[Client] = None

# 飞书 /new 两步流程：等待用户输入会话标题的 open_id 集合
feishu_waiting_title_open_ids: Set[str] = set()


def _reply_message(message_id: str, content_text: str) -> bool:
    """使用 lark-oapi 的 im.v1 回复接口回复一条文本消息。"""
    global _feishu_client
    if _feishu_client is None:
        logger.error("飞书 Client 未初始化，无法回复")
        return False
    if len(content_text) > core.MAX_MESSAGE_LENGTH:
        content_text = content_text[: core.MAX_MESSAGE_LENGTH - 100] + "\n\n...(已截断)"
    content_json = json.dumps({"text": content_text})
    body = (
        ReplyMessageRequestBody.builder()
        .content(content_json)
        .msg_type("text")
        .build()
    )
    req = (
        ReplyMessageRequest.builder()
        .message_id(message_id)
        .request_body(body)
        .build()
    )
    try:
        resp = _feishu_client.im.v1.message.reply(req)
        if resp.code != 0:
            logger.error("回复消息 API 错误: %s", resp)
            return False
        return True
    except Exception as e:
        logger.exception("回复消息失败: %s", e)
        return False


def _extract_text_from_content(content: Union[str, dict]) -> str:
    """从飞书 message.content（JSON 字符串或已解析 dict）中取出文本。"""
    if content is None:
        return ""
    if isinstance(content, dict):
        return (content.get("text") or "").strip()
    try:
        obj = json.loads(content)
        return (obj.get("text") or "").strip()
    except Exception:
        return (content or "").strip()


def _handle_command(open_id: str, message_id: str, text: str) -> None:
    """处理命令或普通消息；含 /new 两步流程（先提示输入标题，下一条再区分 /skip、/cancel 或标题）。"""
    text = (text or "").strip()

    # 两步流程：若当前在等待会话标题，则下一条按 /skip、/cancel 或标题处理
    if open_id in feishu_waiting_title_open_ids:
        feishu_waiting_title_open_ids.discard(open_id)
        text_lower = text.lower()
        if text_lower == "/cancel":
            _reply_message(message_id, "❌ 已取消创建会话")
            return
        if text_lower == "/skip":
            title = None
        else:
            title = text or None
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            ok, msg = loop.run_until_complete(
                core.create_opencode_session(CHANNEL_ID, open_id, title)
            )
            _reply_message(message_id, msg)
        except Exception as e:
            logger.exception("创建会话失败")
            _reply_message(message_id, f"❌ 创建会话失败: {str(e)}")
        finally:
            loop.close()
        return

    if not text:
        _reply_message(message_id, "请输入内容或命令")
        return

    parts = text.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    async def run_core() -> str:
        if cmd == "/start":
            return (
                "👋 你好！我是 OpenCode 飞书 Bot（长连接模式）。\n\n"
                "📋 可用命令：/new、/sessions、/status、/help\n"
                "💬 先使用 /new 创建会话，然后直接发消息与 OpenCode 对话。\n\n"
                f"⚡ OpenCode Server: {core.OPENCODE_SERVER_URL}"
            )
        if cmd == "/help":
            return (
                "📖 使用指南\n\n"
                "🚀 命令：/start、/new、/sessions、/switch <id>、/delete、/status、/init、/undo、/model\n"
                "💻 直接发送消息即可与 OpenCode 对话。\n\n"
                f"⚙️ OpenCode Server: {core.OPENCODE_SERVER_URL}"
            )
        if cmd == "/new":
            # 两步流程：无参数时提示输入标题，下一条消息再处理
            if not arg or arg in ("/skip", "/cancel"):
                feishu_waiting_title_open_ids.add(open_id)
                return "🆕 创建新的 OpenCode 会话。\n请输入会话标题（回复 /skip 跳过，/cancel 取消）："
            title = arg
            ok, msg = await core.create_opencode_session(CHANNEL_ID, open_id, title)
            return msg
        if cmd == "/sessions":
            ok, msg = await core.list_sessions(CHANNEL_ID, open_id)
            return msg
        if cmd == "/switch":
            if not arg:
                return "🔄 请提供会话 ID，例如: /switch abc123\n使用 /sessions 查看列表"
            ok, msg = await core.switch_session(CHANNEL_ID, open_id, arg)
            return msg
        if cmd == "/delete":
            ok, msg = await core.delete_session(CHANNEL_ID, open_id)
            return msg
        if cmd == "/status":
            ok, msg = await core.health_check()
            return msg
        if cmd == "/init":
            ok, msg = await core.execute_init_command(CHANNEL_ID, open_id)
            return msg
        if cmd == "/undo":
            ok, msg = await core.undo_last_message(CHANNEL_ID, open_id)
            return msg
        if cmd == "/model":
            if not arg:
                return core.get_models_help_text(CHANNEL_ID, open_id)
            raw = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else arg
            ok, msg = core.set_model(CHANNEL_ID, open_id, arg.lower(), raw_arg=raw)
            return msg
        ok, msg = await core.send_message_and_get_reply(CHANNEL_ID, open_id, text)
        return msg

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        reply_text = loop.run_until_complete(run_core())
        _reply_message(message_id, reply_text)
    except Exception as e:
        logger.exception("处理消息失败")
        _reply_message(message_id, f"❌ 处理失败: {str(e)}")
    finally:
        loop.close()


def _on_message_read(_data: P2ImMessageMessageReadV1) -> None:
    """忽略「消息已读」事件，避免 SDK 报 processor not found。"""
    pass


def _on_message_receive(data: P2ImMessageReceiveV1) -> None:
    """长连接收到 im.message.receive_v1 时调用；先快速回复再后台处理。"""
    if not data.event or not data.event.sender or not data.event.message:
        logger.warning("事件数据不完整: %s", data)
        return
    sender = data.event.sender
    if getattr(sender, "sender_type", None) == "app":
        return
    open_id = None
    if sender.sender_id:
        open_id = getattr(sender.sender_id, "open_id", None) or getattr(
            sender.sender_id, "user_id", None
        )
    if not open_id:
        logger.warning("无法获取 open_id")
        return
    message_id = data.event.message.message_id
    content = data.event.message.content
    text = _extract_text_from_content(content)

    # 3 秒内先回复
    _reply_message(message_id, "🔄 正在处理…")
    # 后台执行 OpenCode 逻辑再回复
    def run():
        _handle_command(open_id, message_id, text)

    t = threading.Thread(target=run, daemon=True)
    t.start()


def main():
    global _feishu_client
    if not FEISHU_APP_ID or not FEISHU_APP_SECRET:
        logger.error("未设置 FEISHU_APP_ID 或 FEISHU_APP_SECRET")
        print("请在 .env 中配置 FEISHU_APP_ID 和 FEISHU_APP_SECRET")
        return

    # 初始化 lark-oapi Client，用于 im.v1 回复消息
    _feishu_client = (
        Client.builder()
        .app_id(FEISHU_APP_ID)
        .app_secret(FEISHU_APP_SECRET)
        .log_level(LogLevel.INFO)
        .build()
    )

    # 长连接无需 encrypt_key / verification_token，传空字符串即可
    event_handler = (
        EventDispatcherHandler.builder("", "", LogLevel.INFO)
        .register_p2_im_message_receive_v1(_on_message_receive)
        .register_p2_im_message_message_read_v1(_on_message_read)
        .build()
    )

    client = WsClient(
        FEISHU_APP_ID,
        FEISHU_APP_SECRET,
        log_level=LogLevel.INFO,
        event_handler=event_handler,
        auto_reconnect=True,
    )

    logger.info("飞书 Bot 长连接模式启动中…")
    print("飞书 Bot 已启动（长连接模式，无需公网 IP）")
    print("请在飞书开放平台为应用开通「接收消息」等权限并订阅 im.message.receive_v1 事件。")
    try:
        client.start()
    except KeyboardInterrupt:
        print("已停止")


if __name__ == "__main__":
    main()
