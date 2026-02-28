"""
OpenCode Bot 共享核心
会话存储与 OpenCode 调用逻辑，供 Telegram / 飞书等渠道复用。
"""

import os
import logging
from typing import Dict, Optional, Tuple, List, Any
from datetime import datetime

from dotenv import load_dotenv
from opencode_client import OpenCodeClient

load_dotenv()

logger = logging.getLogger(__name__)

# 配置（从环境变量读取）
OPENCODE_SERVER_URL = os.getenv("OPENCODE_SERVER_URL", "http://127.0.0.1:4096")
OPENCODE_USERNAME = os.getenv("OPENCODE_USERNAME")
OPENCODE_PASSWORD = os.getenv("OPENCODE_PASSWORD")
MAX_MESSAGE_LENGTH = int(os.getenv("MAX_MESSAGE_LENGTH", "4000"))

DEFAULT_MODEL = "opencode/minimax-m2.5-free"

AVAILABLE_MODELS: Dict[str, str] = {
    "claude-opus-4-6-thinking": "quotio/claude-opus-4-6-thinking",
    "claude-sonnet-4-6": "quotio/claude-sonnet-4-6",
    "gemini-2.5-flash": "quotio/gemini-2.5-flash",
    "gemini-2.5-flash-lite": "quotio/gemini-2.5-flash-lite",
    "gemini-2.5-pro": "quotio/gemini-2.5-pro",
    "gemini-3-flash-preview": "quotio/gemini-3-flash-preview",
    "gemini-3-pro-preview": "quotio/gemini-3-pro-preview",
    "gemini-3.1-flash-image": "quotio/gemini-3.1-flash-image",
    "gemini-3.1-pro-high": "quotio/gemini-3.1-pro-high",
    "gemini-3.1-pro-low": "quotio/gemini-3.1-pro-low",
    "gpt-oss-120b-medium": "quotio/gpt-oss-120b-medium",
    "tab_flash_lite_preview": "quotio/tab_flash_lite_preview",
    "tab_jump_flash_lite_preview": "quotio/tab_jump_flash_lite_preview",
    "glm-5": "ollama/glm-5:cloud",
    "kimi-k2.5": "ollama/kimi-k2.5:cloud",
    "minimax-m2.5": "ollama/minimax-m2.5:cloud",
    "minimax-m2.5-free": "opencode/minimax-m2.5-free",
    "minimax-m2.1-free": "opencode/minimax-m2.1-free",
    "kimi-k2.5-free": "opencode/kimi-k2.5-free",
    "glm-5-free": "opencode/glm-5-free",
    "big-pickle": "opencode/big-pickle",
    "trinity-large-preview-free": "opencode/trinity-large-preview-free",
    "siliconflow-m2.5": "siliconflow/Pro/MiniMaxAI/MiniMax-M2.5",
    "siliconflow-glm5": "siliconflow/Pro/zai-org/GLM-5",
    "siliconflow-kimi2.5": "siliconflow/Pro/moonshotai/Kimi-K2.5",
}

MODEL_NUMBER_MAP: Dict[str, str] = {
    "1": "claude-opus-4-6-thinking",
    "2": "claude-sonnet-4-6",
    "3": "gemini-2.5-flash",
    "4": "gemini-2.5-flash-lite",
    "5": "gemini-2.5-pro",
    "6": "gemini-3-flash-preview",
    "7": "gemini-3-pro-preview",
    "8": "gemini-3.1-flash-image",
    "9": "gemini-3.1-pro-high",
    "10": "gemini-3.1-pro-low",
    "11": "gpt-oss-120b-medium",
    "12": "tab_flash_lite_preview",
    "13": "tab_jump_flash_lite_preview",
    "14": "glm-5",
    "15": "kimi-k2.5",
    "16": "minimax-m2.5",
    "17": "minimax-m2.5-free",
    "18": "minimax-m2.1-free",
    "19": "kimi-k2.5-free",
    "20": "glm-5-free",
    "21": "big-pickle",
    "22": "trinity-large-preview-free",
    "23": "siliconflow-m2.5",
    "24": "siliconflow-glm5",
    "25": "siliconflow-kimi2.5",
}


class UserSession:
    def __init__(self, channel_id: str, user_id: str):
        self.channel_id = channel_id
        self.user_id = user_id
        self.opencode_session_id: Optional[str] = None
        self.created_at = datetime.now()
        self.last_activity = datetime.now()
        self.message_count = 0
        self.selected_model: Optional[str] = None

    def update_activity(self) -> None:
        self.last_activity = datetime.now()
        self.message_count += 1


# 全局会话存储 key=(channel_id, user_id)
user_sessions: Dict[Tuple[str, str], UserSession] = {}


async def get_opencode_client() -> OpenCodeClient:
    return OpenCodeClient(
        base_url=OPENCODE_SERVER_URL,
        username=OPENCODE_USERNAME,
        password=OPENCODE_PASSWORD,
    )


def get_or_create_session(channel_id: str, user_id: str) -> UserSession:
    key = (channel_id, user_id)
    if key not in user_sessions:
        user_sessions[key] = UserSession(channel_id, user_id)
        logger.info("为 channel=%s user_id=%s 创建了新会话", channel_id, user_id)
    return user_sessions[key]


def _parse_reply_from_result(result: Optional[Dict[str, Any]]) -> Tuple[str, Optional[str]]:
    """从 OpenCode 返回的 result 解析文本与错误。返回 (response_text, error_message)。"""
    if result is None:
        return "（OpenCode 返回为空，请稍后重试）", None
    parts = result.get("parts") or []
    info = result.get("info") or {}
    error = info.get("error")

    response_text = ""
    for part in parts:
        if part.get("type") == "text":
            response_text += part.get("content") or part.get("text") or ""

    if not response_text.strip() and error:
        error_msg = (
            error.get("data", {}).get("message")
            or error.get("message")
            or str(error)
        )
        return f"❌ OpenCode Server 错误:\n{error_msg}", None

    if len(response_text) > MAX_MESSAGE_LENGTH:
        response_text = (
            response_text[: MAX_MESSAGE_LENGTH - 100] + "\n\n...(消息过长，已截断)"
        )
    return response_text, None


async def create_opencode_session(
    channel_id: str, user_id: str, title: Optional[str] = None
) -> Tuple[bool, str]:
    """
    创建 OpenCode 会话并写回 UserSession。
    返回 (success, message)。
    """
    try:
        async with await get_opencode_client() as client:
            session = await client.create_session(title=title)
            session_id = session.get("id")
            user_session = get_or_create_session(channel_id, user_id)
            user_session.opencode_session_id = session_id
            user_session.update_activity()
            display_title = title or "未命名会话"
            return True, (
                f"✅ 会话创建成功！\n"
                f"📝 标题: {display_title}\n"
                f"🆔 ID: {session_id}\n\n"
                f"现在可以直接发送消息与 OpenCode 对话了！"
            )
    except Exception as e:
        logger.error("创建会话失败: %s", e)
        return False, f"❌ 创建会话失败: {str(e)}"


async def send_message_and_get_reply(
    channel_id: str, user_id: str, text: str
) -> Tuple[bool, str]:
    """
    向 OpenCode 发送消息并返回解析后的回复。
    返回 (success, message)。若无会话则 success=False。
    """
    user_session = get_or_create_session(channel_id, user_id)
    if not user_session.opencode_session_id:
        return False, "⚠️ 还没有创建会话\n\n请使用 /new 创建新的 OpenCode 会话"

    try:
        async with await get_opencode_client() as client:
            model = user_session.selected_model or DEFAULT_MODEL
            result = await client.send_message(
                session_id=user_session.opencode_session_id,
                content=text,
                model=model,
            )
            response_text, _ = _parse_reply_from_result(result)
            if not response_text.strip():
                response_text = "（OpenCode 返回了空回复）"
            user_session.update_activity()
            return True, response_text
    except Exception as e:
        logger.error("发送消息失败: %s", e)
        return False, f"❌ 处理消息时出错: {str(e)}"


async def list_sessions(channel_id: str, user_id: str) -> Tuple[bool, str]:
    try:
        async with await get_opencode_client() as client:
            sessions = await client.list_sessions()
            if not sessions:
                return True, "📭 当前没有任何会话\n使用 /new 创建新会话"

            user_session = get_or_create_session(channel_id, user_id)
            current_id = user_session.opencode_session_id

            lines = ["📋 会话列表:\n"]
            for idx, session in enumerate(sessions[:10], 1):
                sid = session.get("id", "unknown")[:8] + "..."
                title = session.get("title") or "未命名"
                marker = " ⭐" if session.get("id") == current_id else ""
                lines.append(f"{idx}. {title}{marker}\n   ID: {sid}\n\n")
            if len(sessions) > 10:
                lines.append(f"... 还有 {len(sessions) - 10} 个会话\n")
            lines.append("\n💡 使用 /switch <id> 切换会话")
            return True, "".join(lines)
    except Exception as e:
        logger.error("获取会话列表失败: %s", e)
        return False, f"❌ 获取会话列表失败: {str(e)}"


async def switch_session(
    channel_id: str, user_id: str, session_id: str
) -> Tuple[bool, str]:
    try:
        async with await get_opencode_client() as client:
            session = await client.get_session(session_id)
            user_session = get_or_create_session(channel_id, user_id)
            user_session.opencode_session_id = session_id
            user_session.update_activity()
            title = session.get("title") or "未命名"
            return True, f"✅ 已切换到会话: {title}\n🆔 ID: {session_id}"
    except Exception as e:
        logger.error("切换会话失败: %s", e)
        return False, f"❌ 切换会话失败: {str(e)}"


async def delete_session(channel_id: str, user_id: str) -> Tuple[bool, str]:
    user_session = get_or_create_session(channel_id, user_id)
    if not user_session.opencode_session_id:
        return False, "❌ 当前没有活跃的会话"

    try:
        async with await get_opencode_client() as client:
            session_id = user_session.opencode_session_id
            await client.delete_session(session_id)
            user_session.opencode_session_id = None
            return True, "✅ 会话已删除"
    except Exception as e:
        logger.error("删除会话失败: %s", e)
        return False, f"❌ 删除会话失败: {str(e)}"


async def health_check() -> Tuple[bool, str]:
    try:
        async with await get_opencode_client() as client:
            health = await client.health_check()
            return True, (
                f"✅ OpenCode Server 运行正常\n"
                f"🌐 地址: {OPENCODE_SERVER_URL}\n"
                f"📦 版本: {health.get('version', 'unknown')}\n"
                f"❤️ 状态: 健康\n\n💡 使用 /new 开始新的对话"
            )
    except Exception as e:
        logger.error("检查服务器状态失败: %s", e)
        return False, (
            f"❌ 无法连接到 OpenCode Server\n"
            f"地址: {OPENCODE_SERVER_URL}\n"
            f"错误: {str(e)}\n\n"
            f"请确保 OpenCode Server 已启动: opencode serve"
        )


async def execute_init_command(channel_id: str, user_id: str) -> Tuple[bool, str]:
    user_session = get_or_create_session(channel_id, user_id)
    if not user_session.opencode_session_id:
        return False, "❌ 请先使用 /new 创建会话"

    try:
        async with await get_opencode_client() as client:
            model = user_session.selected_model or DEFAULT_MODEL
            result = await client.execute_command(
                session_id=user_session.opencode_session_id,
                command="init",
                model=model,
            )
            response_text, _ = _parse_reply_from_result(result)
            if len(response_text) > MAX_MESSAGE_LENGTH:
                response_text = (
                    response_text[: MAX_MESSAGE_LENGTH - 100]
                    + "\n\n...(消息已截断)"
                )
            user_session.update_activity()
            return True, f"✅ 项目初始化完成！\n\n{response_text or '已创建 AGENTS.md'}"
    except Exception as e:
        logger.error("初始化项目失败: %s", e)
        return False, f"❌ 初始化失败: {str(e)}"


async def undo_last_message(channel_id: str, user_id: str) -> Tuple[bool, str]:
    user_session = get_or_create_session(channel_id, user_id)
    if not user_session.opencode_session_id:
        return False, "❌ 请先使用 /new 创建会话"

    try:
        async with await get_opencode_client() as client:
            messages = await client.list_messages(
                session_id=user_session.opencode_session_id, limit=5
            )
            if not messages:
                return False, "❌ 没有找到可撤销的消息"
            for msg in reversed(messages):
                if msg.get("info", {}).get("role") == "assistant":
                    message_id = msg.get("info", {}).get("id")
                    await client.revert_message(
                        session_id=user_session.opencode_session_id,
                        message_id=message_id,
                    )
                    return True, "✅ 已撤销上一步操作"
            return False, "❌ 没有找到可撤销的助手回复"
    except Exception as e:
        logger.error("撤销操作失败: %s", e)
        return False, f"❌ 撤销失败: {str(e)}"


def get_current_model(channel_id: str, user_id: str) -> str:
    user_session = get_or_create_session(channel_id, user_id)
    return user_session.selected_model or DEFAULT_MODEL


def set_model(
    channel_id: str,
    user_id: str,
    model_arg: str,
    raw_arg: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    设置模型。model_arg 可以是别名、数字 1-25、或 'clear'；raw_arg 为原始输入（用于完整模型名）。
    返回 (success, message)。
    """
    user_session = get_or_create_session(channel_id, user_id)
    original = (raw_arg or model_arg).strip()
    model_arg = original.lower()

    if model_arg == "clear":
        user_session.selected_model = None
        return True, f"✅ 已恢复默认模型 ({DEFAULT_MODEL})"

    if model_arg.isdigit():
        model_arg = MODEL_NUMBER_MAP.get(model_arg, model_arg)

    if model_arg in AVAILABLE_MODELS:
        full = AVAILABLE_MODELS[model_arg]
        user_session.selected_model = full
        return True, f"✅ 已切换到模型: {model_arg}\n完整名称: {full}"
    # 允许用户直接传完整模型名（保留原始大小写）
    user_session.selected_model = original
    return True, f"✅ 已切换到模型: {original}"


def get_models_help_text(channel_id: str, user_id: str) -> str:
    """返回 /model 无参数时的可用模型列表文案。"""
    current = get_current_model(channel_id, user_id)
    if current == DEFAULT_MODEL:
        current_display = f"{DEFAULT_MODEL} (默认)"
    else:
        current_display = current
    lines = [
        "🤖 可用模型列表:\n\n",
        "【Claude 系列 - quotio】\n  1. claude-opus-4-6-thinking\n  2. claude-sonnet-4-6\n\n",
        "【Gemini 系列 - quotio】\n  3. gemini-2.5-flash\n  4. gemini-2.5-flash-lite\n  5. gemini-2.5-pro\n  6. gemini-3-flash-preview\n  7. gemini-3-pro-preview\n  8. gemini-3.1-flash-image\n  9. gemini-3.1-pro-high\n  10. gemini-3.1-pro-low\n\n",
        "【GPT 系列 - quotio】\n  11. gpt-oss-120b-medium\n\n",
        "【Tab 系列 - quotio】\n  12. tab_flash_lite_preview\n  13. tab_jump_flash_lite_preview\n\n",
        "【Ollama 模型】\n  14. glm-5\n  15. kimi-k2.5\n  16. minimax-m2.5\n\n",
        "【Zen 免费模型 ✨】\n  17. minimax-m2.5-free\n  18. minimax-m2.1-free\n  19. kimi-k2.5-free\n  20. glm-5-free\n  21. big-pickle\n  22. trinity-large-preview-free\n\n",
        "【SiliconFlow 模型⚡】\n  23. siliconflow-m2.5\n  24. siliconflow-glm5\n  25. siliconflow-kimi2.5\n\n",
        f"📌 当前模型: {current_display}\n\n",
        "💡 使用方法:\n  • /model gemini-3.1-pro-high\n  • /model 1 (使用数字快速选择)\n  • /model clear (恢复默认)",
    ]
    return "".join(lines)
