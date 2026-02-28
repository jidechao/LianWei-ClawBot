"""
OpenCode Telegram Bot
通过 Telegram 对接 OpenCode Server，使用共享核心 opencode_bot_core。
"""

import os
import logging
from dotenv import load_dotenv

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

import opencode_bot_core as core

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = "telegram"


def _uid(update: Update) -> str:
    return str(update.effective_user.id)


# ============ 命令处理 ============


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    welcome_text = f"""
👋 你好 {user.first_name}!

我是 OpenCode Telegram Bot，可以帮助你通过 Telegram 使用 OpenCode AI。

📋 可用命令：
/new - 创建新的 OpenCode 会话
/sessions - 查看当前会话列表
/status - 查看服务器状态
/help - 显示帮助信息

💬 使用方法：
1. 先使用 /new 创建会话
2. 直接发送消息与 OpenCode 对话
3. 支持自然语言提问、代码分析等功能

⚡ OpenCode Server: {core.OPENCODE_SERVER_URL}
    """
    await update.message.reply_text(welcome_text)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = f"""
📖 OpenCode Telegram Bot 使用指南

🚀 基础命令：
/start - 开始对话
/new - 创建新的 OpenCode 会话
/sessions - 查看会话列表
/switch <id> - 切换到指定会话
/delete - 删除当前会话
/status - 检查服务器状态
/model <name> - 切换模型 (如: /model qwen:7b)
/help - 显示此帮助

💻 代码操作：
直接发送消息即可与 OpenCode 对话

📝 示例问题：
• "帮我分析这个项目的代码结构"
• "如何优化这个函数的性能？"
• "解释一下 @src/main.py 的作用"
• "/init 初始化项目"

⚙️ OpenCode Server: {core.OPENCODE_SERVER_URL}
    """
    await update.message.reply_text(help_text)


async def new_session_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🆕 创建新的 OpenCode 会话...\n"
        "请输入会话标题（直接回复 /cancel 取消，或回复 /skip 跳过）："
    )
    return "WAITING_FOR_TITLE"


async def receive_session_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "/cancel":
        await update.message.reply_text("❌ 已取消创建会话")
        return ConversationHandler.END

    title = None if text == "/skip" else text
    ok, msg = await core.create_opencode_session(CHANNEL_ID, _uid(update), title)
    await update.message.reply_text(msg)
    return ConversationHandler.END


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ 操作已取消")
    return ConversationHandler.END


async def list_sessions_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, text = await core.list_sessions(CHANNEL_ID, _uid(update))
    await update.message.reply_text(text)


async def switch_session_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "🔄 请提供会话 ID\n例如: /switch abc123\n\n使用 /sessions 查看可用会话"
        )
        return
    ok, msg = await core.switch_session(CHANNEL_ID, _uid(update), context.args[0])
    await update.message.reply_text(msg)


async def delete_session_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, msg = await core.delete_session(CHANNEL_ID, _uid(update))
    await update.message.reply_text(msg)


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, text = await core.health_check()
    await update.message.reply_text(text)


async def init_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    processing_msg = await update.message.reply_text("🔄 正在初始化项目，请稍候...")
    ok, msg = await core.execute_init_command(CHANNEL_ID, _uid(update))
    if ok:
        if len(msg) > core.MAX_MESSAGE_LENGTH:
            msg = msg[: core.MAX_MESSAGE_LENGTH - 100] + "\n\n...(已截断)"
        await processing_msg.edit_text(msg)
    else:
        await processing_msg.edit_text(msg)


async def model_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        text = core.get_models_help_text(CHANNEL_ID, _uid(update))
        await update.message.reply_text(text)
        return
    raw = context.args[0]
    ok, msg = core.set_model(CHANNEL_ID, _uid(update), raw.lower(), raw_arg=raw)
    await update.message.reply_text(msg)


async def undo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, msg = await core.undo_last_message(CHANNEL_ID, _uid(update))
    await update.message.reply_text(msg)


# ============ 消息处理 ============


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    processing_msg = await update.message.reply_text("🤔 正在思考中...")
    ok, response_text = await core.send_message_and_get_reply(
        CHANNEL_ID, _uid(update), text
    )
    if ok:
        await processing_msg.edit_text(response_text)
    else:
        await processing_msg.edit_text(response_text)


# ============ 主程序 ============


def main():
    if not TELEGRAM_BOT_TOKEN:
        logger.error("错误: 未设置 TELEGRAM_BOT_TOKEN 环境变量")
        print("请在 .env 文件中设置 TELEGRAM_BOT_TOKEN")
        return

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    new_session_conv = ConversationHandler(
        entry_points=[CommandHandler("new", new_session_command)],
        states={
            "WAITING_FOR_TITLE": [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_session_title)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_command)],
    )

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(new_session_conv)
    application.add_handler(CommandHandler("sessions", list_sessions_command))
    application.add_handler(CommandHandler("switch", switch_session_command))
    application.add_handler(CommandHandler("delete", delete_session_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("init", init_command))
    application.add_handler(CommandHandler("undo", undo_command))
    application.add_handler(CommandHandler("model", model_command))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    logger.info("Starting OpenCode Telegram Bot...")
    logger.info("OpenCode Server: %s", core.OPENCODE_SERVER_URL)
    print("🤖 Bot 已启动！")
    print("🔗 OpenCode Server:", core.OPENCODE_SERVER_URL)
    print("💡 在 Telegram 中发送 /start 开始使用")

    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
