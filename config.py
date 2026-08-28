"""
تنظیمات پروژه — همه‌ی مقادیر حساس از فایل .env خونده می‌شن.
یک فایل .env کنار .env.example بسازید و مقادیر واقعی رو داخلش بذارید.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# توکن ربات تلگرام (از @BotFather بگیرید)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# آیدی عددی تلگرام ادمین‌ها، با کاما جدا شده. مثال: "111111111,222222222"
ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

# آدرس پایه‌ی پنل Virtualizor (همون که با پورت 4083 باز می‌شه)، مثال:
# https://94.183.216.2:4083
VIRTUALIZOR_BASE_URL = os.getenv("VIRTUALIZOR_BASE_URL", "").rstrip("/")
VIRTUALIZOR_API_KEY = os.getenv("VIRTUALIZOR_API_KEY", "")
VIRTUALIZOR_API_PASS = os.getenv("VIRTUALIZOR_API_PASS", "")

# مسیر فایل دیتابیس sqlite
DB_PATH = os.getenv("DB_PATH", "pengu_bot.db")
