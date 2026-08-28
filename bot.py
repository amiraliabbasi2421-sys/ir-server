"""
ربات تلگرام Pengucloud

فلوی مشتری:
  /start → منوی اصلی: [سرورهای من] [خرید سرور جدید] [خرید ترافیک]
  سرورهای من → لیست سرورهای مچ‌شده با آیدی تلگرام کاربر (از دیتابیس)
  کلیک روی یک سرور → جزئیات کامل (IP، وضعیت، دیسک، پهنای باند، CPU، زمان باقی‌مونده)

فلوی ادمین (فقط برای آیدی‌های داخل ADMIN_IDS در .env):
  /admin → پنل ادمین: افزودن مشتری / حذف مشتری / لیست همه‌ی نگاشت‌ها / لیست سرورهای اکانت
  افزودن مشتری → ربات آیدی عددی تلگرام و شناسه‌ی سرویس (service_id) رو مرحله‌به‌مرحله می‌پرسه
"""
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import config
import database as db
from api import VirtualizorClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

vclient: VirtualizorClient | None = None


# ---------- منوهای اصلی ----------

def customer_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🖥 سرورهای من", callback_data="my_servers")],
            [InlineKeyboardButton("🛒 خرید سرور جدید", callback_data="buy_server")],
            [InlineKeyboardButton("📶 خرید ترافیک", callback_data="buy_traffic")],
        ]
    )


def admin_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("➕ افزودن سرور به مشتری", callback_data="admin_add")],
            [InlineKeyboardButton("➖ حذف سرور از مشتری", callback_data="admin_remove")],
            [InlineKeyboardButton("📋 لیست نگاشت‌های فعلی", callback_data="admin_list")],
            [InlineKeyboardButton("🗂 لیست همه‌ی سرورهای اکانت", callback_data="admin_all_servers")],
        ]
    )


# ---------- هندلرهای مشتری ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "سلام 👋 به ربات پنگوکلاد خوش اومدید.\nیکی از گزینه‌های زیر رو انتخاب کنید:",
        reply_markup=customer_main_menu(),
    )


async def show_my_servers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    telegram_id = query.from_user.id
    rows = db.get_customer_servers(telegram_id)

    if not rows:
        await query.edit_message_text(
            "هیچ سروری برای شما ثبت نشده. اگر سرور خریداری کردید و اینجا نمی‌بینیدش، "
            "با پشتیبانی تماس بگیرید.",
            reply_markup=customer_main_menu(),
        )
        return

    buttons = [
        [InlineKeyboardButton(f"{r['label'] or r['ip_address'] or r['service_id']}", callback_data=f"srv_{r['service_id']}")]
        for r in rows
    ]
    buttons.append([InlineKeyboardButton("⬅️ بازگشت", callback_data="back_main")])

    await query.edit_message_text(
        "سرورهای شما:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def show_server_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    telegram_id = query.from_user.id
    service_id = query.data.removeprefix("srv_")

    # چک امنیتی: این سرویس واقعاً متعلق به همین کاربره؟
    owner = db.get_owner_of_service(service_id)
    if owner != telegram_id:
        await query.answer("دسترسی غیرمجاز.", show_alert=True)
        return

    await query.answer("در حال دریافت اطلاعات...")

    try:
        d = await vclient.get_vps_details(service_id)
    except Exception:
        logger.exception("خطا در گرفتن جزئیات سرور %s", service_id)
        await query.edit_message_text(
            "متأسفانه در حال حاضر امکان دریافت اطلاعات سرور نیست. لطفاً کمی بعد دوباره تلاش کنید.",
            reply_markup=customer_main_menu(),
        )
        return

    text = (
        f"🖥 <b>{d.hostname or 'سرور'}</b>\n"
        f"آی‌پی: <code>{d.ip}</code>\n"
        f"وضعیت: {d.status_text}\n"
        f"رم: {d.ram_mb} MB | هسته: {d.cores}\n"
        f"دیسک: {d.disk_used_gb} / {d.disk_total_gb} GB ({d.disk_percent}%)\n"
        f"ترافیک: {d.bandwidth_used_gb} / {d.bandwidth_total_gb} GB ({d.bandwidth_percent}%)\n"
    )
    buttons = [[InlineKeyboardButton("⬅️ بازگشت به سرورها", callback_data="my_servers")]]
    await query.edit_message_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(buttons))


async def buy_placeholder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.edit_message_text(
        "این بخش به‌زودی اضافه می‌شود. 🙏",
        reply_markup=customer_main_menu(),
    )


async def back_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.edit_message_text(
        "منوی اصلی:",
        reply_markup=customer_main_menu(),
    )


# ---------- هندلرهای ادمین ----------

async def admin_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id
    if not db.is_admin(telegram_id):
        await update.effective_message.reply_text("شما دسترسی ادمین ندارید.")
        return
    await update.effective_message.reply_text("پنل ادمین:", reply_markup=admin_main_menu())


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    telegram_id = query.from_user.id
    if not db.is_admin(telegram_id):
        await query.answer("دسترسی غیرمجاز.", show_alert=True)
        return

    action = query.data

    if action == "admin_add":
        db.set_pending_action(telegram_id, "awaiting_customer_id_add")
        await query.edit_message_text("آیدی عددی تلگرام مشتری رو بفرستید:")

    elif action == "admin_remove":
        db.set_pending_action(telegram_id, "awaiting_customer_id_remove")
        await query.edit_message_text(
            "آیدی عددی تلگرام مشتری‌ای که می‌خواید سرورش حذف بشه رو بفرستید:"
        )

    elif action == "admin_list":
        rows = db.list_all_mappings()
        if not rows:
            text = "هیچ نگاشتی ثبت نشده."
        else:
            lines = [f"👤 {r['telegram_id']} → 🖥 {r['service_id']} ({r['ip_address']})" for r in rows]
            text = "\n".join(lines)
        await query.edit_message_text(text, reply_markup=admin_main_menu())

    elif action == "admin_all_servers":
        await query.edit_message_text("در حال دریافت لیست سرورها از سایت...")
        try:
            servers = await vclient.list_vps()
        except Exception:
            logger.exception("خطا در گرفتن لیست سرورها")
            await query.edit_message_text("خطا در دریافت لیست سرورها.", reply_markup=admin_main_menu())
            return

        if not servers:
            text = "سروری یافت نشد."
        else:
            lines = [
                f"🆔 {s.vpsid} | {s.hostname} | {s.space_gb}GB دیسک | "
                f"{s.used_bandwidth_gb}/{s.bandwidth_gb}GB ترافیک"
                for s in servers
            ]
            text = "\n".join(lines)
        await query.edit_message_text(text, reply_markup=admin_main_menu())


async def admin_text_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مرحله‌های متنی افزودن/حذف مشتری که با پیام معمولی (نه دکمه) پاسخ داده می‌شن."""
    telegram_id = update.effective_user.id
    if not db.is_admin(telegram_id):
        return

    pending = db.get_pending_action(telegram_id)
    if not pending:
        return  # این پیام ربطی به فلوی ادمین نداره

    text = update.effective_message.text.strip()
    action = pending["action"]

    if action == "awaiting_customer_id_add":
        if not text.isdigit():
            await update.effective_message.reply_text("آیدی عددی معتبر نیست. دوباره بفرستید:")
            return
        db.set_pending_action(telegram_id, "awaiting_service_id_add", data=text)
        await update.effective_message.reply_text(
            "شناسه‌ی سرویس (service_id) یا آی‌پی سروری که می‌خواید به این مشتری اضافه بشه رو بفرستید:"
        )

    elif action == "awaiting_service_id_add":
        customer_id = int(pending["data"])
        db.add_customer_server(customer_id, service_id=text, ip_address=text)
        db.clear_pending_action(telegram_id)
        await update.effective_message.reply_text(
            f"✅ سرور {text} به مشتری {customer_id} متصل شد.", reply_markup=admin_main_menu()
        )

    elif action == "awaiting_customer_id_remove":
        if not text.isdigit():
            await update.effective_message.reply_text("آیدی عددی معتبر نیست. دوباره بفرستید:")
            return
        db.set_pending_action(telegram_id, "awaiting_service_id_remove", data=text)
        await update.effective_message.reply_text("شناسه‌ی سرویسی که می‌خواید حذف بشه رو بفرستید:")

    elif action == "awaiting_service_id_remove":
        customer_id = int(pending["data"])
        removed = db.remove_customer_server(customer_id, service_id=text)
        db.clear_pending_action(telegram_id)
        msg = "✅ حذف شد." if removed else "چنین نگاشتی پیدا نشد."
        await update.effective_message.reply_text(msg, reply_markup=admin_main_menu())


# ---------- راه‌اندازی ----------

async def post_init(application: Application):
    global vclient
    vclient = VirtualizorClient()
    await vclient.start()
    logger.info("کلاینت Virtualizor آماده شد.")


async def post_shutdown(application: Application):
    if vclient:
        await vclient.close()


def main():
    db.init_db()

    application = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_entry))

    application.add_handler(CallbackQueryHandler(show_my_servers, pattern="^my_servers$"))
    application.add_handler(CallbackQueryHandler(show_server_details, pattern="^srv_"))
    application.add_handler(CallbackQueryHandler(buy_placeholder, pattern="^buy_(server|traffic)$"))
    application.add_handler(CallbackQueryHandler(back_main, pattern="^back_main$"))
    application.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin_"))

    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_text_flow))

    application.run_polling()


if __name__ == "__main__":
    main()
