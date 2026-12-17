import os
import re
import html
from datetime import datetime, timezone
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

PRICE = int(os.getenv("PRICE", "29999"))
OLD_PRICE = int(os.getenv("OLD_PRICE", "49999"))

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
DISCOUNT = round((1 - PRICE / OLD_PRICE) * 100) if OLD_PRICE else 0


def welcome(name: str) -> str:
    return (
        f"Assalomu alaykum, <b>{h(name)}</b>! 👋\n\n"
        f"💪 <b>GymLife</b> — zalda va uyda mashq qiluvchilar uchun.\n\n"
        f"📘 <b>{h(BOOK_TITLE)}</b>\n"
        f"128 sahifa · PDF · texnika, xatolar, variantlar, tayyor dasturlar va ovqatlanish qo'llanmasi.\n\n"
        f"🔥 Chegirma: <s>{money(OLD_PRICE)}</s> → <b>{money(PRICE)}</b> (−{DISCOUNT}%)\n\n"
        f"Quyidagi tugmalardan birini tanlang 👇"
    )


def about() -> str:
    return (
        f"📘 <b>{h(BOOK_TITLE)}</b>\n\n"
        "<b>Ichida nimalar bor:</b>\n"
        "• 100 ta mashq — har birida mushak ko'rinishi (asosiy mushak to'q qizil, yordamchi mushak och qizil)\n"
        "• Texnika — 3 qadamda\n"
        "• Eng ko'p uchraydigan 2 ta xato\n"
        "• Variantlar: yengil, qiyin va uyda bajariladigan\n"
        "• Tavsiya: nechta yondashuv, takror va dam vaqti\n"
        "• Zaldagi mashqni almashtirish jadvali\n"
        "• Tayyor mashq dasturlari\n"
        "• Ovqatlanish qo'llanmasi\n"
        "• Progress jadvali\n"
        "• 7 daqiqalik razminka va asosiy tushunchalar\n\n"
        f"💰 Narxi: <s>{money(OLD_PRICE)}</s> → <b>{money(PRICE)}</b>\n\n"
        f"🎁 Avval ko'rib chiqing: @{CHANNEL_USERNAME}"
    )


FAQ = [
    (
        "📘 Kitobda nimalar bor?",
        "128 sahifali PDF kitob: 100 ta mashq (mushak ko'rinishi bilan), texnika, "
        "keng tarqalgan xatolar, yengil/qiyin/uyda variantlar, tayyor dasturlar, "
        "ovqatlanish qo'llanmasi va progress jadvali.",
    ),
    (
        "🏋️ Yangi boshlovchilarga mosmi?",
        "Ha. Kitobda asosiy tushunchalar (takror, yondashuv, dam, RIR va boshqalar), "
        "7 daqiqalik razminka va har bir mashqning texnikasi qadam-baqadam berilgan.",
    ),
    (
        "🏠 Uyda bajarsa bo'ladimi?",
        "Ha. Kitob zalda ham, uyda ham mashq qiluvchilar uchun. Har bir mashqda uyda "
        "bajariladigan variant bor, zaldagi mashqlarni almashtirish jadvali ham mavjud.",
    ),
    (
        "💳 Qanday to'layman?",
        f"«Sotib olish» tugmasini bosing. Bot karta ma'lumotlarini beradi. "
        f"<b>{money(PRICE)}</b> o'tkazing va to'lov chekining screenshotini shu botga yuboring.",
    ),
    (
        "⏱ Qancha vaqtda tasdiqlanadi?",
        "Chekni admin qo'lda tekshiradi. Tasdiqlangach kitob avtomatik shu chatga yuboriladi. "
        f"Kechiksa, @{ADMIN_USERNAME} ga yozing.",
    ),
    (
        "📄 Kitob qaysi formatda?",
        "PDF formatda. Telegramdan telefon yoki kompyuteringizga yuklab olib, internetsiz ham o'qiy olasiz.",
    ),
    (
        "❌ Chekim rad etildi, nima qilaman?",
        "Odatda sabab: summa noto'g'ri, chek aniq ko'rinmaydi yoki to'lov topilmadi. "
        "Botdagi «Qayta chek yuborish» tugmasini bosing va to'g'ri chekni yuboring. "
        f"Yechilmasa, @{ADMIN_USERNAME} ga yozing.",
    ),
    (
        "🔁 Kitobni yo'qotib qo'ysam?",
        "Botga qaytib «Sotib olish» tugmasini bosing. Sotib olgan bo'lsangiz, "
        "«Kitobni qayta yuborish» chiqadi — qayta to'lov kerak emas.",
    ),
    (
        "🩺 Sog'liq bo'yicha ogohlantirish",
        "Kitob umumiy ta'lim maqsadida tayyorlangan va shifokor maslahatini o'rnini bosmaydi. "
        "Yurak, bo'g'im, bel yoki qon bosimi bilan muammo bo'lsa, boshlashdan oldin shifokor bilan maslahatlashing.",
    ),
]


def faq_answer(i: int) -> str:
    q, a = FAQ[i]
    return f"<b>{q}</b>\n\n{a}"


FAQ_TITLE = "❓ <b>Ko'p so'raladigan savollar</b>\n\nSavolni tanlang 👇"


def payment() -> str:
    return (
        "💳 <b>To'lov ma'lumotlari</b>\n\n"
        f"📘 {h(BOOK_TITLE)}\n"
        f"💰 Narx: <s>{money(OLD_PRICE)}</s> → <b>{money(PRICE)}</b>\n\n"
        "Karta raqami (bosib nusxalang):\n"
        f"<code>{CARD_FMT}</code>\n"
        f"👤 Karta egasi: <b>{h(CARD_OWNER)}</b>\n"
        f"💵 To'lov summasi: <b>{money(PRICE)}</b>\n\n"
        "<b>Keyingi qadamlar:</b>\n"
        f"1️⃣ Kartaga aniq <b>{money(PRICE)}</b> o'tkazing\n"
        "2️⃣ To'lov chekining <b>screenshotini shu botga</b> rasm qilib yuboring\n"
        "3️⃣ Admin tekshiradi, tasdiqlansa kitob shu chatga keladi 📥\n\n"
        "👇 Endi chek screenshotini yuboring"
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

BOOK_CAPTION = (
    f"📘 <b>{h(BOOK_TITLE)}</b>\n\n"
    "Omad! Natijalaringizni progress jadvaliga yozib boring 💪\n"
    f"Savol bo'lsa: @{ADMIN_USERNAME}"
)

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
                       status: str = "pending", decided_by: int | None = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO orders(user_id, status, proof_file_id, proof_type, amount, created_at, decided_at, decided_by) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (user_id, status, file_id, proof_type, amount, now(),
             now() if status != "pending" else None, decided_by),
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
    b.button(text=f"🛒 Sotib olish — {money(PRICE)}", callback_data="buy")
    b.button(text="📖 Kitob haqida", callback_data="about")
    b.button(text="🎁 Bepul namuna kanali", url=f"https://t.me/{CHANNEL_USERNAME}")
    b.button(text="❓ Ko'p so'raladigan savollar", callback_data="faq")
    b.button(text="👨‍💻 Admin bilan bog'lanish", url=f"https://t.me/{ADMIN_USERNAME}")
    b.adjust(1)
    return b.as_markup()


def back_menu(buy: bool = True) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if buy:
        b.button(text=f"🛒 Sotib olish — {money(PRICE)}", callback_data="buy")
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
    b.button(text=f"🛒 Sotib olish — {money(PRICE)}", callback_data="buy")
    b.button(text="🏠 Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def payment_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="👨‍💻 Admin bilan bog'lanish", url=f"https://t.me/{ADMIN_USERNAME}")
    b.button(text="✖️ Bekor qilish", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def resend_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📥 Kitobni qayta yuborish", callback_data="resend")
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def retry_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔄 Qayta chek yuborish", callback_data="buy")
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

TZ = timezone(timedelta(hours=5))  # O'zbekiston vaqti (UTC+5)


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


async def deliver_book(bot: Bot, user_id: int) -> bool:
    """Kitobni mijozga file_id orqali yuboradi.
    Tartib: 1) BOOK_FILE_ID (Railway Variables)  2) bazadagi file_id (admin botga PDF tashlagan)
    3) zaxira: book/ papkadagi fayl (bo'lsa)."""
    file_id = BOOK_FILE_ID or await get_meta("book_file_id")
    try:
        if file_id:
            try:
                await bot.send_document(user_id, file_id, caption=BOOK_CAPTION,
                                        protect_content=PROTECT_CONTENT)
                return True
            except TelegramBadRequest:
                log.warning("file_id yaroqsiz (kitob boshqa botga yuklangan bo'lishi mumkin)")
        if os.path.exists(BOOK_PATH):
            msg = await bot.send_document(
                user_id, FSInputFile(BOOK_PATH, filename=BOOK_FILENAME),
                caption=BOOK_CAPTION, protect_content=PROTECT_CONTENT,
            )
            await set_meta("book_file_id", msg.document.file_id)
            return True
        log.error("Kitob topilmadi: admin botga PDF yuborishi yoki BOOK_FILE_ID qo'yilishi kerak")
        return False
    except TelegramForbiddenError:
        log.warning("Mijoz %s botni bloklagan", user_id)
        return False
    except Exception:
        log.exception("Kitobni yuborishda xatolik (user %s)", user_id)
        return False


def review_caption(o) -> str:
    uname = f"@{o['username']}" if o["username"] else "—"
    return (
        f"🧾 <b>To'lov #{o['id']}</b>\n"
        f"👤 {h(o['full_name'])} ({h(uname)})\n"
        f"🆔 <code>{o['user_id']}</code>\n"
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

@user_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    u = message.from_user
    await add_user(u.id, u.full_name, u.username)
    await message.answer(welcome(u.first_name or u.full_name), reply_markup=main_menu())


@user_router.callback_query(F.data == "menu")
async def cb_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await send_or_edit(call, welcome(call.from_user.first_name or call.from_user.full_name),
                       main_menu())


@user_router.message(Command("about"))
@user_router.callback_query(F.data == "about")
async def show_about(event):
    await send_or_edit(event, about(), back_menu())


@user_router.message(Command("faq"))
@user_router.callback_query(F.data == "faq")
async def show_faq(event):
    await send_or_edit(event, FAQ_TITLE, faq_menu())


@user_router.callback_query(F.data.startswith("faq:"))
async def show_faq_answer(call: CallbackQuery):
    try:
        i = int(call.data.split(":")[1])
        text = faq_answer(i)
    except (ValueError, IndexError):
        await call.answer()
        return
    await send_or_edit(call, text, faq_back())


@user_router.message(Command("buy"))
@user_router.callback_query(F.data == "buy")
async def start_buy(event, state: FSMContext):
    uid = event.from_user.id
    await add_user(uid, event.from_user.full_name, event.from_user.username)
    if await has_status(uid, "approved"):
        await state.clear()
        await send_or_edit(event, ALREADY_BOUGHT, resend_menu())
        return
    if await has_status(uid, "pending"):
        await state.clear()
        await send_or_edit(event, PENDING, back_menu(buy=False))
        return
    await state.set_state(Pay.waiting_proof)
    await send_or_edit(event, payment(), payment_menu())


@user_router.callback_query(F.data == "cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await send_or_edit(call, welcome(call.from_user.first_name or call.from_user.full_name),
                       main_menu())


@user_router.callback_query(F.data == "resend")
async def cb_resend(call: CallbackQuery):
    await call.answer()
    if not await has_status(call.from_user.id, "approved"):
        return
    if not await deliver_book(call.bot, call.from_user.id):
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

    order_id = await create_order(uid, file_id, ptype, PRICE)
    await state.clear()
    await message.answer(PROOF_RECEIVED, reply_markup=back_menu(buy=False))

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
    sent = await deliver_book(call.bot, order["user_id"])
    status = f"✅ <b>Tasdiqlandi</b> — {h(call.from_user.full_name)}"
    if not sent:
        status += f"\n⚠️ Kitob yuborilmadi! Keyin yuboring: <code>/grant {order['user_id']}</code>"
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
                                    reply_markup=retry_menu())
    except TelegramForbiddenError:
        pass
    await edit_review(call, f"❌ <b>Rad etildi</b> ({h(reason)}) — {h(call.from_user.full_name)}")


@admin_router.message(StateFilter(None), F.document.mime_type == "application/pdf")
async def admin_set_book(message: Message):
    """Admin botga kitob PDF'ini tashlasa, uning file_id si saqlanadi."""
    file_id = message.document.file_id
    await set_meta("book_file_id", file_id)
    await message.answer(
        "✅ <b>Kitob saqlandi!</b> Endi mijozlarga shu fayl yuboriladi.\n\n"
        f"📄 {h(message.document.file_name)}\n"
        f"🆔 file_id:\n<code>{file_id}</code>\n\n"
        "Doimiy bo'lishi uchun Railway → Variables ga qo'shing:\n"
        f"<code>BOOK_FILE_ID</code> = yuqoridagi file_id"
    )


ADMIN_HELP = (
    "🛠 <b>Admin buyruqlari</b>\n\n"
    "/stats — statistika\n"
    "/pending — kutayotgan cheklar\n"
    "/grant <code>USER_ID</code> — qo'lda tasdiqlab kitob yuborish\n"
    "/broadcast <code>matn</code> — hammaga xabar (yoki xabarga reply qilib /broadcast)\n\n"
    "📘 Kitobni almashtirish: yangi PDF ni shu botga yuboring."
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
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Foydalanish: <code>/grant USER_ID</code>")
        return
    uid = int(command.args.strip())
    if not await has_status(uid, "approved"):
        await create_order(uid, None, "manual", PRICE, status="approved",
                              decided_by=message.from_user.id)
    ok = await deliver_book(message.bot, uid)
    await message.answer("✅ Kitob yuborildi." if ok else
                         "⚠️ Yuborib bo'lmadi (mijoz botni ishga tushirmagan yoki bloklagan bo'lishi mumkin).")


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
    if not BOOK_FILE_ID and not await get_meta("book_file_id") and not os.path.exists(BOOK_PATH):
        log.warning("Kitob yo'q! Admin botga PDF yuborsin yoki BOOK_FILE_ID qo'ying.")
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(
        parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin_router)
    dp.include_router(user_router)

    await bot.set_my_commands([
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="buy", description="Kitobni sotib olish"),
        BotCommand(command="faq", description="Ko'p so'raladigan savollar"),
        BotCommand(command="about", description="Kitob haqida"),
    ])
    me = await bot.get_me()
    log.info("Bot ishga tushdi: @%s", me.username)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
