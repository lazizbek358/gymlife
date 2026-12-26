import os
import re
import html
import aiosqlite
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
import asyncio
import logging
from datetime import timedelta, timezone, datetime
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, CallbackQuery, FSInputFile, Message


# ==================== config.py ====================
def _ids(raw: str) -> list[int]:
    out = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            out.append(int(part))
    return out


def _bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "ha"}


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = _ids(os.getenv("ADMIN_IDS", ""))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "gymlife_admin").lstrip("@")
BOT_USERNAME = os.getenv("BOT_USERNAME", "gymlifeuz_bot").lstrip("@")
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "gymlife_namuna").lstrip("@")

BOOK_TITLE = os.getenv("BOOK_TITLE", "100 ta mashq: mushak ko'rinishi bilan")
BOOK_FILENAME = "GymLife_100_Mashq.pdf"
BOOK_PATH = os.getenv("BOOK_PATH", "book/GymLife_100_Mashq.pdf")
BOOK_FILE_ID = os.getenv("BOOK_FILE_ID", "").strip()

TZ = timezone(timedelta(hours=5))  # O'zbekiston vaqti (UTC+5)

# Yangi yil aksiyasi: shu vaqtgacha chegirma narx, keyin avtomatik oddiy narx
PROMO_END = datetime.fromisoformat(os.getenv("PROMO_END", "2027-01-01T23:59:59")).replace(tzinfo=TZ)

CARD_NUMBER = re.sub(r"\D", "", os.getenv("CARD_NUMBER", "4073420085980088"))
CARD_OWNER = os.getenv("CARD_OWNER", "Imomaliev Lazizbek")

DB_PATH = os.getenv("DB_PATH", "data/gymlife.db")
PROTECT_CONTENT = _bool(os.getenv("PROTECT_CONTENT", "false"))


# ==================== texts.py ====================
def money(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def h(s) -> str:
    return html.escape(str(s or ""), quote=False)


CARD_FMT = " ".join(CARD_NUMBER[i:i + 4] for i in range(0, len(CARD_NUMBER), 4))


def _price(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


PRODUCTS = {
    "b100": {
        "title": BOOK_TITLE, "short": "100 ta mashq", "file": BOOK_FILENAME, "path": BOOK_PATH,
        "price": _price("PRICE_B100", 29999), "promo": _price("PROMO_B100", 19999),
        "info": "128 sahifa. 100 ta mashq mushak ko'rinishi bilan, texnika, xatolar, variantlar, "
                "tayyor dasturlar, ovqatlanish qo'llanmasi va progress jadvali.",
    },
    "h8": {
        "title": "Uyda zalsiz 8 hafta", "short": "Uyda 8 hafta", "file": "GymLife_Uyda_8_Hafta.pdf",
        "path": "book/GymLife_Uyda_8_Hafta.pdf",
        "price": _price("PRICE_H8", 34999), "promo": _price("PROMO_H8", 19999),
        "info": "24 ta mashg'ulot, 3 daraja, 8 ta mashq texnikasi va haftalik kundalik.",
    },
    "diet": {
        "title": "O'zbek dasturxonida forma", "short": "Dasturxonda forma", "file": "GymLife_Dasturxonda_Forma.pdf",
        "path": "book/GymLife_Dasturxonda_Forma.pdf",
        "price": _price("PRICE_DIET", 34999), "promo": _price("PROMO_DIET", 19999),
        "info": "Porsiyani qo'l bilan o'lchash, 8 ta milliy taom, 6 retsept, 7 kunlik menyu, "
                "bozor ro'yxati va Ramazon bo'limi.",
    },
    "free": {
        "title": "Uyda birinchi 7 kun", "short": "Uyda birinchi 7 kun", "file": "GymLife_Uyda_7_Kun.pdf",
        "path": "book/GymLife_Uyda_7_Kun.pdf", "price": 0, "promo": 0,
        "info": "Zalsiz boshlash uchun 7 kunlik bepul qo'llanma.",
    },
}
BOOKS = ("b100", "h8", "diet")
BUNDLE = {
    "title": "3 ta kitob to'plami", "short": "3 kitob to'plami",
    "price": _price("PRICE_ALL", 79999), "promo": _price("PROMO_ALL", 39999),
    "info": "100 ta mashq + Uyda zalsiz 8 hafta + O'zbek dasturxonida forma.",
}
SELL = {**{k: PRODUCTS[k] for k in BOOKS}, "all": BUNDLE}


def promo_on() -> bool:
    return datetime.now(TZ) <= PROMO_END


def price_of(pid: str) -> int:
    p = SELL[pid]
    return p["promo"] if promo_on() else p["price"]


def price_line(pid: str) -> str:
    p = SELL[pid]
    if promo_on():
        return f"<s>{money(p['price'])}</s> → <b>{money(p['promo'])}</b>"
    return f"<b>{money(p['price'])}</b>"


def promo_note() -> str:
    if not promo_on():
        return ""
    return f"🎄 <b>Yangi yil aksiyasi!</b> {PROMO_END.day}-yanvar {PROMO_END:%H:%M} gacha.\n\n"


def welcome(name: str) -> str:
    rows = "\n".join(f"📘 {h(SELL[p]['title'])}: {price_line(p)}" for p in SELL)
    return (
        f"Assalomu alaykum, <b>{h(name)}</b>! 👋\n\n"
        "💪 <b>GymLife</b> — zalda va uyda mashq qiluvchilar uchun.\n\n"
        f"{promo_note()}{rows}\n\n"
        "🎁 «Uyda birinchi 7 kun» kitobi bepul.\n\nTanlang 👇"
    )


def about(pid: str) -> str:
    p = SELL[pid]
    return f"📘 <b>{h(p['title'])}</b>\n\n{h(p['info'])}\n\n{promo_note()}💰 {price_line(pid)}"


FAQ = [
    ("📘 Qanday kitoblar bor?",
     "3 ta pullik kitob: 100 ta mashq, Uyda zalsiz 8 hafta, O'zbek dasturxonida forma. "
     "«Uyda birinchi 7 kun» esa bepul."),
    ("💳 Qanday to'layman?",
     "Kitobni tanlang, «Sotib olish» tugmasini bosing, ko'rsatilgan summani kartaga o'tkazing "
     "va chek screenshotini shu botga yuboring."),
    ("⏱ Qancha vaqtda tasdiqlanadi?",
     "Chekni admin qo'lda tekshiradi. Tasdiqlangach kitob shu chatga yuboriladi. "
     f"Kechiksa, @{ADMIN_USERNAME} ga yozing."),
    ("📄 Kitoblar qaysi formatda?", "PDF. Yuklab olib, internetsiz ham o'qiy olasiz."),
    ("❌ Chekim rad etildi, nima qilaman?",
     f"«Qayta chek yuborish» tugmasini bosing. Yechilmasa, @{ADMIN_USERNAME} ga yozing."),
    ("🔁 Kitobni yo'qotib qo'ysam?",
     "Shu kitobni menyudan tanlab «Sotib olish»ni bosing. Sotib olgan bo'lsangiz, bepul qayta yuboriladi."),
    ("🩺 Sog'liq bo'yicha ogohlantirish",
     "Kitoblar umumiy ma'lumot beradi va shifokor maslahatini o'rnini bosmaydi. "
     "Sog'lig'ingizda muammo bo'lsa, avval shifokor bilan maslahatlashing."),
]


def faq_answer(i: int) -> str:
    q, a = FAQ[i]
    return f"<b>{q}</b>\n\n{a}"


FAQ_TITLE = "❓ <b>Ko'p so'raladigan savollar</b>\n\nSavolni tanlang 👇"


def payment(pid: str, amount: int) -> str:
    return (
        "💳 <b>To'lov ma'lumotlari</b>\n\n"
        f"📘 {h(SELL[pid]['title'])}\n\n"
        "Karta raqami (bosib nusxalang):\n"
        f"<code>{CARD_FMT}</code>\n"
        f"👤 Karta egasi: <b>{h(CARD_OWNER)}</b>\n"
        f"💵 To'lov summasi: <b>{money(amount)}</b>\n\n"
        f"1️⃣ Kartaga aniq <b>{money(amount)}</b> o'tkazing\n"
        "2️⃣ Chek <b>screenshotini shu botga</b> yuboring\n"
        "3️⃣ Admin tasdiqlasa, kitob shu chatga keladi 📥"
    )


ALREADY_BOUGHT = "✅ Siz bu kitobni allaqachon sotib olgansiz. Qayta yuborishni xohlaysizmi?"

PENDING = (
    "⏳ Sizning chekingiz admin tomonidan tekshirilmoqda.\n"
    "Tasdiqlangach kitob avtomatik yuboriladi. Iltimos, kuting."
)

PROOF_RECEIVED = (
    "✅ Chek qabul qilindi!\n\n"
    "Admin tekshirmoqda. Tasdiqlangach kitob shu yerga yuboriladi 📥"
)

PROOF_WRONG = "⚠️ Iltimos, to'lov chekining <b>screenshotini rasm</b> sifatida yuboring (yoki bekor qiling)."

APPROVED = (
    "🎉 <b>To'lovingiz tasdiqlandi!</b>\n\n"
    "Xaridingiz uchun rahmat. Kitob quyida 👇"
)

def caption(pid: str) -> str:
    return f"📘 <b>{h(PRODUCTS[pid]['title'])}</b>\n\nOmad! 💪\nSavol bo'lsa: @{ADMIN_USERNAME}"


SEND_FAILED_USER = f"⚠️ Kitobni yuborishda xatolik bo'ldi. @{ADMIN_USERNAME} ga yozing, darhol yuboriladi."

REJECT_REASONS = {
    "sum": "To'lov summasi noto'g'ri",
    "img": "Chek aniq ko'rinmayapti",
    "nf": "To'lov topilmadi",
    "fake": "Chek yaroqsiz",
}


def rejected(reason: str) -> str:
    return (
        "❌ <b>To'lovingiz tasdiqlanmadi.</b>\n\n"
        f"Sabab: <i>{h(reason)}</i>\n\n"
        f"To'g'ri chekni qayta yuborishingiz mumkin. Savol bo'lsa: @{ADMIN_USERNAME}"
    )


UNKNOWN = "Quyidagi menyudan foydalaning 👇"


# ==================== database.py ====================
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id   INTEGER PRIMARY KEY,
    full_name TEXT,
    username  TEXT,
    joined_at TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    proof_file_id TEXT,
    proof_type    TEXT,
    amount        INTEGER NOT NULL,
    created_at    TEXT,
    decided_at    TEXT,
    decided_by    INTEGER,
    reject_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, status);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def init() -> None:
    folder = os.path.dirname(DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        cols = [r[1] for r in await (await db.execute("PRAGMA table_info(orders)")).fetchall()]
        if "product" not in cols:  # eski buyurtmalar 100 mashq kitobiga tegishli
            await db.execute("ALTER TABLE orders ADD COLUMN product TEXT NOT NULL DEFAULT 'b100'")
        await db.commit()


async def add_user(user_id: int, full_name: str, username: str | None) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO users(user_id, full_name, username, joined_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name, username=excluded.username",
            (user_id, full_name, username, now()),
        )
        await db.commit()


async def all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id FROM users")
        return [r[0] for r in await cur.fetchall()]


async def create_order(user_id: int, file_id: str | None, proof_type: str, amount: int,
                       status: str = "pending", decided_by: int | None = None, product: str = "b100") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO orders(user_id, status, proof_file_id, proof_type, amount, created_at, decided_at, decided_by, product) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (user_id, status, file_id, proof_type, amount, now(),
             now() if status != "pending" else None, decided_by, product),
        )
        await db.commit()
        return cur.lastrowid


_ORDER_SELECT = (
    "SELECT o.*, u.full_name, u.username FROM orders o "
    "LEFT JOIN users u ON u.user_id = o.user_id "
)


async def get_order(order_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(_ORDER_SELECT + "WHERE o.id=?", (order_id,))
        return await cur.fetchone()


async def pending_orders(limit: int = 10):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            _ORDER_SELECT + "WHERE o.status='pending' ORDER BY o.id LIMIT ?", (limit,)
        )
        return await cur.fetchall()


async def has_status(user_id: int, status: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT 1 FROM orders WHERE user_id=? AND status=? LIMIT 1", (user_id, status)
        )
        return await cur.fetchone() is not None


async def owns(user_id: int, pid: str) -> bool:
    if pid == "all":
        return all([await owns(user_id, p) for p in BOOKS])
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT 1 FROM orders WHERE user_id=? AND status='approved' AND product IN (?, 'all') LIMIT 1",
            (user_id, pid))
        return await cur.fetchone() is not None


async def set_status(order_id: int, status: str, admin_id: int, reason: str | None = None) -> bool:
    """Faqat 'pending' holatdagi buyurtmani o'zgartiradi. Ikki marta bosilsa False qaytaradi."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE orders SET status=?, decided_by=?, decided_at=?, reject_reason=? "
            "WHERE id=? AND status='pending'",
            (status, admin_id, now(), reason, order_id),
        )
        await db.commit()
        return cur.rowcount == 1


async def stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        users = (await (await db.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
        res = {"users": users}
        for st in ("pending", "approved", "rejected"):
            res[st] = (await (await db.execute(
                "SELECT COUNT(*) FROM orders WHERE status=?", (st,))).fetchone())[0]
        res["revenue"] = (await (await db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM orders WHERE status='approved'")).fetchone())[0]
        return res


async def get_meta(key: str) -> str | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM meta WHERE key=?", (key,))
        row = await cur.fetchone()
        return row[0] if row else None


async def set_meta(key: str, value: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO meta(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        await db.commit()


# ==================== keyboards.py ====================
def main_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for pid, p in SELL.items():
        b.button(text=f"📘 {p['short']} — {money(price_of(pid))}", callback_data=f"about:{pid}")
    b.button(text="🎁 Bepul kitob", callback_data="free")
    b.button(text="📣 Bepul namuna kanali", url=f"https://t.me/{CHANNEL_USERNAME}")
    b.button(text="❓ Savollar", callback_data="faq")
    b.button(text="👨‍💻 Admin", url=f"https://t.me/{ADMIN_USERNAME}")
    b.adjust(1)
    return b.as_markup()


def back_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    return b.as_markup()


def product_menu(pid: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=f"🛒 Sotib olish — {money(price_of(pid))}", callback_data=f"buy:{pid}")
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def faq_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for i, (q, _) in enumerate(FAQ):
        b.button(text=q, callback_data=f"faq:{i}")
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def faq_back() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="⬅️ Savollar ro'yxati", callback_data="faq")
    b.button(text="🏠 Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def payment_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="👨‍💻 Admin bilan bog'lanish", url=f"https://t.me/{ADMIN_USERNAME}")
    b.button(text="✖️ Bekor qilish", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def resend_menu(pid: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📥 Qayta yuborish", callback_data=f"resend:{pid}")
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def retry_menu(pid: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔄 Qayta chek yuborish", callback_data=f"buy:{pid}")
    b.button(text="👨‍💻 Admin bilan bog'lanish", url=f"https://t.me/{ADMIN_USERNAME}")
    b.adjust(1)
    return b.as_markup()


def review_kb(order_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Tasdiqlash", callback_data=f"ok:{order_id}")
    b.button(text="❌ Rad etish", callback_data=f"no:{order_id}")
    b.adjust(2)
    return b.as_markup()


def reject_reasons_kb(order_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for code, label in REJECT_REASONS.items():
        b.button(text=label, callback_data=f"rs:{order_id}:{code}")
    b.button(text="⬅️ Orqaga", callback_data=f"bk:{order_id}")
    b.adjust(1)
    return b.as_markup()


# ==================== bot.py ====================
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("gymlife")

class Pay(StatesGroup):
    waiting_proof = State()


class IsAdmin(BaseFilter):
    async def __call__(self, event) -> bool:
        return bool(event.from_user and event.from_user.id in ADMIN_IDS)


user_router = Router()
admin_router = Router()
admin_router.message.filter(IsAdmin())
admin_router.callback_query.filter(IsAdmin())


# ───────────────────────── yordamchi funksiyalar ─────────────────────────

def local_time(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        return datetime.fromisoformat(iso).astimezone(TZ).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return iso


async def send_or_edit(event, text: str, markup=None) -> None:
    if isinstance(event, CallbackQuery):
        await event.answer()
        try:
            await event.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest:
            pass
        await event.message.answer(text, reply_markup=markup)
    else:
        await event.answer(text, reply_markup=markup)


async def send_one(bot: Bot, user_id: int, pid: str) -> bool:
    """Tartib: Variables dagi file_id, bazadagi file_id, book/ papkadagi fayl."""
    p = PRODUCTS[pid]
    env = BOOK_FILE_ID if pid == "b100" else os.getenv(f"BOOK_FILE_ID_{pid.upper()}", "").strip()
    file_id = env or await get_meta(f"file:{pid}")
    if not file_id and pid == "b100":
        file_id = await get_meta("book_file_id")  # eski bot saqlagan kitob
    try:
        if file_id:
            try:
                await bot.send_document(user_id, file_id, caption=caption(pid),
                                        protect_content=PROTECT_CONTENT)
                return True
            except TelegramBadRequest:
                log.warning("file_id yaroqsiz (%s)", pid)
        if os.path.exists(p["path"]):
            msg = await bot.send_document(
                user_id, FSInputFile(p["path"], filename=p["file"]),
                caption=caption(pid), protect_content=PROTECT_CONTENT)
            await set_meta(f"file:{pid}", msg.document.file_id)
            return True
        log.error("Kitob topilmadi (%s): admin botga PDF yuborsin", pid)
        return False
    except TelegramForbiddenError:
        log.warning("Mijoz %s botni bloklagan", user_id)
        return False
    except Exception:
        log.exception("Kitobni yuborishda xatolik (user %s)", user_id)
        return False


async def deliver_book(bot: Bot, user_id: int, pid: str) -> bool:
    results = [await send_one(bot, user_id, p) for p in (BOOKS if pid == "all" else (pid,))]
    return all(results)


def review_caption(o) -> str:
    uname = f"@{o['username']}" if o["username"] else "—"
    return (
        f"🧾 <b>To'lov #{o['id']}</b>\n"
        f"👤 {h(o['full_name'])} ({h(uname)})\n"
        f"🆔 <code>{o['user_id']}</code>\n"
        f"📘 {h(SELL[o['product']]['title'])}\n"
        f"💰 {money(o['amount'])}\n"
        f"🕐 {local_time(o['created_at'])}"
    )


async def send_review(bot: Bot, chat_id: int, o) -> None:
    caption = review_caption(o)
    markup = review_kb(o["id"])
    if o["proof_type"] == "photo":
        await bot.send_photo(chat_id, o["proof_file_id"], caption=caption, reply_markup=markup)
    else:
        await bot.send_document(chat_id, o["proof_file_id"], caption=caption, reply_markup=markup)


async def edit_review(call: CallbackQuery, status_line: str) -> None:
    try:
        await call.message.edit_caption(
            caption=f"{call.message.html_text}\n\n{status_line}", reply_markup=None
        )
    except TelegramBadRequest:
        pass


# ───────────────────────── foydalanuvchi qismi ─────────────────────────

async def give_free(event) -> None:
    u = event.from_user
    if isinstance(event, CallbackQuery):
        await event.answer()
    if not await send_one(event.bot, u.id, "free"):
        await event.bot.send_message(u.id, SEND_FAILED_USER)
        return
    await event.bot.send_message(u.id, "Davomini ko'ring 👇", reply_markup=main_menu())


@user_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, command: CommandObject):
    await state.clear()
    u = message.from_user
    await add_user(u.id, u.full_name, u.username)
    if command.args == "free":
        await give_free(message)
    elif command.args in SELL:
        await message.answer(about(command.args), reply_markup=product_menu(command.args))
    else:
        await message.answer(welcome(u.first_name or u.full_name), reply_markup=main_menu())


@user_router.callback_query(F.data == "free")
async def cb_free(call: CallbackQuery):
    await add_user(call.from_user.id, call.from_user.full_name, call.from_user.username)
    await give_free(call)


@user_router.message(Command("buy", "about"))
@user_router.callback_query(F.data.in_({"menu", "cancel", "buy", "about"}))
async def show_menu(event, state: FSMContext):
    await state.clear()
    await send_or_edit(event, welcome(event.from_user.first_name or event.from_user.full_name), main_menu())


@user_router.callback_query(F.data.startswith("about:"))
async def show_about(call: CallbackQuery, state: FSMContext):
    await state.clear()
    pid = call.data.split(":")[1]
    if pid not in SELL:
        await call.answer()
        return
    await send_or_edit(call, about(pid), product_menu(pid))


@user_router.message(Command("faq"))
@user_router.callback_query(F.data == "faq")
async def show_faq(event):
    await send_or_edit(event, FAQ_TITLE, faq_menu())


@user_router.callback_query(F.data.startswith("faq:"))
async def show_faq_answer(call: CallbackQuery):
    try:
        text = faq_answer(int(call.data.split(":")[1]))
    except (ValueError, IndexError):
        await call.answer()
        return
    await send_or_edit(call, text, faq_back())


@user_router.callback_query(F.data.startswith("buy:"))
async def start_buy(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    pid = call.data.split(":")[1]
    if pid not in SELL:
        await call.answer()
        return
    await add_user(uid, call.from_user.full_name, call.from_user.username)
    if await owns(uid, pid):
        await state.clear()
        await send_or_edit(call, ALREADY_BOUGHT, resend_menu(pid))
        return
    if await has_status(uid, "pending"):
        await state.clear()
        await send_or_edit(call, PENDING, back_menu())
        return
    amount = price_of(pid)
    await state.set_state(Pay.waiting_proof)
    await state.update_data(product=pid, amount=amount)
    text = payment(pid, amount)
    if pid == "all" and any([await owns(uid, p) for p in BOOKS]):
        text += "\n\n⚠️ To'plamdagi kitoblardan ba'zisi sizda bor. Alohida olish arzonroq bo'lishi mumkin."
    await send_or_edit(call, text, payment_menu())


@user_router.callback_query(F.data.startswith("resend:"))
async def cb_resend(call: CallbackQuery):
    await call.answer()
    pid = call.data.split(":")[1]
    if pid not in SELL or not await owns(call.from_user.id, pid):
        return
    if not await deliver_book(call.bot, call.from_user.id, pid):
        await call.message.answer(SEND_FAILED_USER)


@user_router.message(Pay.waiting_proof, F.photo | F.document)
async def got_proof(message: Message, state: FSMContext):
    uid = message.from_user.id
    if message.photo:
        file_id, ptype = message.photo[-1].file_id, "photo"
    else:
        mime = (message.document.mime_type or "")
        if not (mime.startswith("image/") or mime == "application/pdf"):
            await message.answer(PROOF_WRONG, reply_markup=payment_menu())
            return
        file_id, ptype = message.document.file_id, "document"

    if await has_status(uid, "pending"):
        await state.clear()
        await message.answer(PENDING)
        return

    data = await state.get_data()
    order_id = await create_order(uid, file_id, ptype, data["amount"], product=data["product"])
    await state.clear()
    await message.answer(PROOF_RECEIVED, reply_markup=back_menu())

    order = await get_order(order_id)
    if not ADMIN_IDS:
        log.error("ADMIN_IDS bo'sh! Chek adminga yuborilmadi (#%s)", order_id)
        return
    for admin_id in ADMIN_IDS:
        try:
            await send_review(message.bot, admin_id, order)
        except Exception:
            log.exception("Adminga (%s) chek yuborilmadi", admin_id)


@user_router.message(Pay.waiting_proof)
async def waiting_other(message: Message):
    await message.answer(PROOF_WRONG, reply_markup=payment_menu())


@user_router.message()
async def fallback(message: Message):
    await message.answer(UNKNOWN, reply_markup=main_menu())


# ───────────────────────── admin qismi ─────────────────────────

@admin_router.callback_query(F.data.startswith("ok:"))
async def admin_approve(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    order = await get_order(order_id)
    if not order:
        await call.answer("Buyurtma topilmadi", show_alert=True)
        return
    if not await set_status(order_id, "approved", call.from_user.id):
        await call.answer("Bu to'lov allaqachon ko'rib chiqilgan", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
        return
    await call.answer("Tasdiqlandi ✅")

    try:
        await call.bot.send_message(order["user_id"], APPROVED)
    except TelegramForbiddenError:
        pass
    sent = await deliver_book(call.bot, order["user_id"], order["product"])
    status = f"✅ <b>Tasdiqlandi</b> — {h(call.from_user.full_name)}"
    if not sent:
        status += f"\n⚠️ Kitob yuborilmadi! Keyin yuboring: <code>/grant {order['user_id']} {order['product']}</code>"
        try:
            await call.bot.send_message(order["user_id"], SEND_FAILED_USER)
        except Exception:
            pass
    await edit_review(call, status)


@admin_router.callback_query(F.data.startswith("no:"))
async def admin_reject_menu(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    await call.answer()
    try:
        await call.message.edit_reply_markup(reply_markup=reject_reasons_kb(order_id))
    except TelegramBadRequest:
        pass


@admin_router.callback_query(F.data.startswith("bk:"))
async def admin_back(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    await call.answer()
    try:
        await call.message.edit_reply_markup(reply_markup=review_kb(order_id))
    except TelegramBadRequest:
        pass


@admin_router.callback_query(F.data.startswith("rs:"))
async def admin_reject(call: CallbackQuery):
    _, oid, code = call.data.split(":")
    order_id = int(oid)
    reason = REJECT_REASONS.get(code, "To'lov tasdiqlanmadi")
    order = await get_order(order_id)
    if not order:
        await call.answer("Buyurtma topilmadi", show_alert=True)
        return
    if not await set_status(order_id, "rejected", call.from_user.id, reason):
        await call.answer("Bu to'lov allaqachon ko'rib chiqilgan", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
        return
    await call.answer("Rad etildi ❌")
    try:
        await call.bot.send_message(order["user_id"], rejected(reason),
                                    reply_markup=retry_menu(order["product"]))
    except TelegramForbiddenError:
        pass
    await edit_review(call, f"❌ <b>Rad etildi</b> ({h(reason)}) — {h(call.from_user.full_name)}")


@admin_router.message(StateFilter(None), F.document.mime_type == "application/pdf")
async def admin_set_book(message: Message):
    """Admin PDF tashlasa, qaysi kitob ekanini tugma bilan tanlaydi."""
    await set_meta(f"upload:{message.from_user.id}", message.document.file_id)
    b = InlineKeyboardBuilder()
    for pid, p in PRODUCTS.items():
        b.button(text=p["short"], callback_data=f"set:{pid}")
    b.adjust(1)
    await message.answer(f"📄 {h(message.document.file_name)}\nBu qaysi kitob?", reply_markup=b.as_markup())


@admin_router.callback_query(F.data.startswith("set:"))
async def admin_save_book(call: CallbackQuery):
    pid = call.data.split(":")[1]
    file_id = await get_meta(f"upload:{call.from_user.id}")
    if pid not in PRODUCTS or not file_id:
        await call.answer("PDF ni qayta yuboring", show_alert=True)
        return
    await set_meta(f"file:{pid}", file_id)
    await set_meta(f"upload:{call.from_user.id}", "")
    await call.answer("Saqlandi ✅")
    var = "BOOK_FILE_ID" if pid == "b100" else f"BOOK_FILE_ID_{pid.upper()}"
    await call.message.edit_text(
        f"✅ <b>{h(PRODUCTS[pid]['title'])}</b> saqlandi.\n\n"
        f"Doimiy bo'lishi uchun Railway → Variables:\n<code>{var}</code> =\n<code>{file_id}</code>")


ADMIN_HELP = (
    "🛠 <b>Admin buyruqlari</b>\n\n"
    "/stats — statistika\n"
    "/pending — kutayotgan cheklar\n"
    "/grant <code>USER_ID KOD</code> — qo'lda kitob berish (b100, h8, diet, all)\n"
    "/broadcast <code>matn</code> — hammaga xabar (yoki xabarga reply qilib /broadcast)\n\n"
    "📘 Kitob yuklash: PDF ni yuboring va qaysi kitobligini tanlang."
)


@admin_router.message(Command("admin"))
async def cmd_admin(message: Message):
    await message.answer(ADMIN_HELP)


@admin_router.message(Command("stats"))
async def cmd_stats(message: Message):
    s = await stats()
    await message.answer(
        "📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{s['users']}</b>\n"
        f"✅ Sotilgan: <b>{s['approved']}</b>\n"
        f"⏳ Kutayotgan: <b>{s['pending']}</b>\n"
        f"❌ Rad etilgan: <b>{s['rejected']}</b>\n"
        f"💰 Tushum: <b>{money(s['revenue'])}</b>"
    )


@admin_router.message(Command("pending"))
async def cmd_pending(message: Message):
    rows = await pending_orders(10)
    if not rows:
        await message.answer("✅ Kutayotgan cheklar yo'q.")
        return
    await message.answer(f"⏳ Kutayotgan cheklar: {len(rows)} ta (eng ko'pi 10 ta ko'rsatiladi)")
    for o in rows:
        try:
            await send_review(message.bot, message.chat.id, o)
        except Exception:
            log.exception("Pending chek yuborilmadi #%s", o["id"])


@admin_router.message(Command("grant"))
async def cmd_grant(message: Message, command: CommandObject):
    args = (command.args or "").split()
    if len(args) != 2 or not args[0].isdigit() or args[1] not in SELL:
        await message.answer("Foydalanish: <code>/grant USER_ID KOD</code> (b100, h8, diet, all)")
        return
    uid, pid = int(args[0]), args[1]
    if not await owns(uid, pid):
        await create_order(uid, None, "manual", price_of(pid), status="approved",
                           decided_by=message.from_user.id, product=pid)
    ok = await deliver_book(message.bot, uid, pid)
    await message.answer("✅ Kitob yuborildi." if ok else
                         "⚠️ Yuborib bo'lmadi (fayl yuklanmagan yoki mijoz botni bloklagan).")


@admin_router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, command: CommandObject):
    reply = message.reply_to_message
    if not reply and not command.args:
        await message.answer("Matn yozing: <code>/broadcast matn</code> yoki xabarga reply qilib /broadcast")
        return
    users = await all_user_ids()
    await message.answer(f"📢 Yuborish boshlandi: {len(users)} ta foydalanuvchi...")
    ok = fail = 0
    for uid in users:
        try:
            if reply:
                await message.bot.copy_message(uid, reply.chat.id, reply.message_id)
            else:
                await message.bot.send_message(uid, command.args)
            ok += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                if reply:
                    await message.bot.copy_message(uid, reply.chat.id, reply.message_id)
                else:
                    await message.bot.send_message(uid, command.args)
                ok += 1
            except Exception:
                fail += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await message.answer(f"✅ Yuborildi: {ok}\n❌ Yuborilmadi: {fail}")


# ───────────────────────── ishga tushirish ─────────────────────────

async def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. Railway → Variables bo'limiga qo'shing.")
    if not ADMIN_IDS:
        log.warning("ADMIN_IDS bo'sh! Cheklar adminga bormaydi. Variables'ga ADMIN_IDS qo'shing.")
    await init()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(
        parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin_router)
    dp.include_router(user_router)

    await bot.set_my_commands([
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="buy", description="Kitoblar va narxlar"),
        BotCommand(command="faq", description="Ko'p so'raladigan savollar"),
    ])
    me = await bot.get_me()
    log.info("Bot ishga tushdi: @%s", me.username)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
