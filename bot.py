"""
OpenCode Telegram Bot 入口（向后兼容）
实际逻辑在 bot_telegram 中，使用共享核心 opencode_bot_core。
"""

from bot_telegram import main

if __name__ == "__main__":
    main()
