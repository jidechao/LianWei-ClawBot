"""
统一入口：根据环境变量启动 Telegram Bot、飞书 Bot 或两者同时运行。
"""

import os
import sys
import threading

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
FEISHU_APP_ID = (os.getenv("FEISHU_APP_ID") or "").strip()
FEISHU_APP_SECRET = (os.getenv("FEISHU_APP_SECRET") or "").strip()
FEISHU_ENABLED = os.getenv("FEISHU_ENABLED", "0").strip() in ("1", "true", "True", "yes")


def run_telegram():
    from bot_telegram import main
    main()


def run_feishu():
    from bot_feishu import main
    main()


def main():
    run_telegram_ = bool(TELEGRAM_BOT_TOKEN)
    run_feishu_ = bool(FEISHU_APP_ID and FEISHU_APP_SECRET) and FEISHU_ENABLED

    if not run_telegram_ and not run_feishu_:
        print("未配置任何渠道。")
        print("  Telegram: 在 .env 中设置 TELEGRAM_BOT_TOKEN")
        print("  飞书: 在 .env 中设置 FEISHU_APP_ID、FEISHU_APP_SECRET 并设置 FEISHU_ENABLED=1")
        sys.exit(1)

    if run_telegram_ and run_feishu_:
        t = threading.Thread(target=run_telegram, daemon=True)
        t.start()
        print("Telegram Bot 已在后台启动。")
        run_feishu()
    elif run_telegram_:
        run_telegram()
    else:
        run_feishu()


if __name__ == "__main__":
    main()
