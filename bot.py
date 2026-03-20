# bot.py
import logging
import os
from datetime import datetime, time, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ================== 配置（从环境变量读取） ==================
TOKEN = os.getenv("TOKEN")                      # BotFather 给的 Token
GROUP_ID = int(os.getenv("GROUP_ID"))           # 群 ID，负数，例如 -1001234567890
CHECK_TIME = time(7, 0)                         # 每天7:00检查
LATE_THRESHOLD = timedelta(minutes=5)           # 超过5分钟提醒

# 数据存储（内存版，生产建议用 redis 或 sqlite）
signed_today = set()                            # 今天已签到的 user_id
status_start = {}                               # {user_id: (status_name, start_time)}
late_users = set()                              # 未签到成员（用于提醒）

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 菜单键盘
def get_keyboard():
    keyboard = [
        [InlineKeyboardButton("上班打卡", callback_data="sign_in")],
        [InlineKeyboardButton("下班打卡", callback_data="sign_out")],
        [
            InlineKeyboardButton("打电话", callback_data="call"),
            InlineKeyboardButton("去洗手间", callback_data="toilet"),
        ],
        [InlineKeyboardButton("离开座位", callback_data="leave_seat")],
    ]
    return InlineKeyboardMarkup(keyboard)

# /start 命令：发送菜单
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "打卡机器人启动成功！\n请使用下方按钮记录状态。",
        reply_markup=get_keyboard()
    )

# 处理所有按钮点击
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    user_id = user.id
    now = datetime.now()
    action = query.data

    if action == "sign_in":
        if user_id in signed_today:
            await query.edit_message_text("今天已签到过了～")
            return
        signed_today.add(user_id)
        await query.edit_message_text(f"✅ {user.full_name} 已准时签到！{now.strftime('%H:%M:%S')}")
        late_users.discard(user_id)  # 移除迟到标记

    elif action == "sign_out":
        await query.message.reply_text(f"{user.full_name} 已下班打卡 {now.strftime('%H:%M:%S')}")

    else:
        # 打电话/洗手间/离开座位
        status_name = {
            "call": "打电话",
            "toilet": "去洗手间",
            "leave_seat": "离开座位"
        }[action]
        status_start[user_id] = (status_name, now)
        await query.message.reply_text(f"{user.full_name} {status_name} 开始于 {now.strftime('%H:%M:%S')}")

# 每天7:00定时检查签到 + 提醒未签到且超时的人
async def daily_check_and_remind(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    if now.time() < CHECK_TIME:
        return

    # 清空昨天数据
    signed_today.clear()

    # 1. 发送签到提醒
    await context.bot.send_message(
        GROUP_ID,
        f"🌅 早上好！现在是 {now.strftime('%Y-%m-%d %H:%M')}，请点击下方按钮准时签到！",
        reply_markup=get_keyboard()
    )

    # 2. 检查并提醒超时未签到的人（每分钟检查一次更理想，但这里简化成每天检查）
    for user_id, (status, start_time) in list(status_start.items()):
        duration = now - start_time
        if duration > LATE_THRESHOLD and user_id not in signed_today:
            user = await context.bot.get_chat_member(GROUP_ID, user_id)
            username = user.user.username or user.user.full_name
            await context.bot.send_message(
                GROUP_ID,
                f"⚠️ @{username} 未签到且{status}已超过5分钟！请尽快回来签到～"
            )

def main():
    app = Application.builder().token(TOKEN).build()

    # 命令
    app.add_handler(CommandHandler("start", start))

    # 按钮回调
    app.add_handler(CallbackQueryHandler(button_handler))

    # 每天7:00运行检查
    app.job_queue.run_daily(daily_check_and_remind, CHECK_TIME, chat_id=GROUP_ID)

    # 启动
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()