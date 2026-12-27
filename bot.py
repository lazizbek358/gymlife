"""GymLife: elektron kitoblar do'koni (Telegram bot, aiogram 3)."""
import asyncio
import html
import logging
import os
import re
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone

import aiosqlite
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError, TelegramRetryAfter
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (BotCommand, BotCommandScopeChat, CallbackQuery,
                           ErrorEvent, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup)

try:  # eski aiogram versiyalarida bu tugma yo'q
    from aiogram.types import CopyTextButton
except ImportError:
    CopyTextButton = None

# ══════════════════════════════ SOZLAMALAR ══════════════════════════════

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("gymlife")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
# Har qanday yozuvni qabul qiladi: 123,456 / "123" / [123] / 123 456
ADMIN_IDS = [int(x) for x in re.findall(r"\d{5,}", os.getenv("ADMIN_IDS") or os.getenv("ADMIN_ID") or "")]
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "gymlife_admin").lstrip("@")
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "gymlife_namuna").lstrip("@")
CARD_NUMBER = re.sub(r"\D", "", os.getenv("CARD_NUMBER", "4073420085980088"))
CARD_OWNER = os.getenv("CARD_OWNER", "Imomaliev Lazizbek")
DB_PATH = os.getenv("DB_PATH", "data/gymlife.db")
PROTECT_CONTENT = os.getenv("PROTECT_CONTENT", "false").strip().lower() in {"1", "true", "yes", "ha"}

TZ = timezone(timedelta(hours=5))
PROMO_END_DEFAULT = os.getenv("PROMO_END", "2027-01-01T23:59:59")
CHECKOUT_HOURS = 48
LINE = "━━━━━━━━━━━━━━━━"

# ══════════════════════════════ KATALOG ══════════════════════════════

BOOKS = ("b100", "h8", "diet")          # pullik kitoblar
CATALOG = {
    "b100": dict(
        icon="💪", short="100 ta mashq", title=os.getenv("BOOK_TITLE", "100 ta mashq: mushak ko'rinishi bilan"),
        price=29999, promo=19999, file="GymLife_100_Mashq.pdf",
        path=os.getenv("BOOK_PATH", "book/GymLife_100_Mashq.pdf"),
        points=["128 sahifa, 100 ta mashq", "Ishlaydigan mushaklar ko'rsatilgan", "Texnika va ko'p uchraydigan xatolar",
                "Tayyor dasturlar va ovqatlanish qo'llanmasi"],
    ),
    "h8": dict(
        icon="🏠", short="Uyda 8 hafta", title="Uyda zalsiz 8 hafta",
        price=34999, promo=19999, file="GymLife_Uyda_8_Hafta.pdf", path="book/GymLife_Uyda_8_Hafta.pdf",
        points=["35 sahifa, 24 ta mashg'ulot", "Daraja testi va 3 daraja", "8 ta mashq rasm bilan",
                "Haftalik natija kundaligi"],
    ),
    "diet": dict(
        icon="🍽", short="Dasturxonda forma", title="O'zbek dasturxonida forma",
        price=34999, promo=19999, file="GymLife_Dasturxonda_Forma.pdf", path="book/GymLife_Dasturxonda_Forma.pdf",
        points=["22 sahifa", "Porsiyani qo'l bilan o'lchash", "8 milliy taom va 6 retsept",
                "7 kunlik menyu va bozor ro'yxati"],
    ),
    "all": dict(
        icon="👑", short="3 kitob to'plami", title="Premium to'plam: 3 ta kitob",
        price=79999, promo=39999,
        points=["100 ta mashq", "Uyda zalsiz 8 hafta", "O'zbek dasturxonida forma"],
    ),
    "free": dict(
        icon="🎁", short="Bepul kitob", title="Uyda birinchi 7 kun",
        price=0, promo=0, file="GymLife_Uyda_7_Kun.pdf", path="book/GymLife_Uyda_7_Kun.pdf",
        points=["19 sahifa", "Boshlang'ich test va razminka", "8 ta mashq va 7 kunlik reja"],
    ),
}
PAID = BOOKS + ("all",)

BTN_BOOKS, BTN_FREE, BTN_MINE, BTN_HELP = "📚 Kitoblar", "🎁 Bepul kitob", "📂 Xaridlarim", "💬 Yordam"
BTN_ADMIN = "🛠 Admin panel"
MENU_TEXTS = {BTN_BOOKS, BTN_FREE, BTN_MINE, BTN_HELP, BTN_ADMIN}

REJECT_REASONS = {
    "sum": "To'lov summasi noto'g'ri",
    "img": "Chek aniq ko'rinmayapti",
    "nf": "To'lov topilmadi",
    "fake": "Chek yaroqsiz",
}


def h(value) -> str:
    return html.escape(str(value or ""), quote=False)


def money(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def local_time(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone(TZ).strftime("%d.%m %H:%M")
    except (TypeError, ValueError):
        return "—"


# ══════════════════════════════ BAZA ══════════════════════════════

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, full_name TEXT, username TEXT, joined_at TEXT);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    proof_file_id TEXT, proof_type TEXT, amount INTEGER NOT NULL, created_at TEXT, decided_at TEXT,
    decided_by INTEGER, reject_reason TEXT);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, status);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS waiting (user_id INTEGER, product TEXT, PRIMARY KEY(user_id, product));
CREATE TABLE IF NOT EXISTS checkout (user_id INTEGER PRIMARY KEY, product TEXT, amount INTEGER, created_at TEXT);
"""


@asynccontextmanager
async def connect():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        yield db


async def query(sql: str, *args) -> list:
    async with connect() as db:
        return list(await (await db.execute(sql, args)).fetchall())


async def execute(sql: str, *args) -> tuple[int, int]:
    """(lastrowid, rowcount)"""
    async with connect() as db:
        cur = await db.execute(sql, args)
        await db.commit()
        return cur.lastrowid, cur.rowcount


async def init_db() -> None:
    if os.path.dirname(DB_PATH):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with connect() as db:
        await db.executescript(SCHEMA)
        cols = [r["name"] for r in await (await db.execute("PRAGMA table_info(orders)")).fetchall()]
        if "product" not in cols:  # eski buyurtmalar 100 mashq kitobiga tegishli
            await db.execute("ALTER TABLE orders ADD COLUMN product TEXT NOT NULL DEFAULT 'b100'")
        await db.commit()


async def get_meta(key: str) -> str | None:
    rows = await query("SELECT value FROM meta WHERE key=?", key)
    return rows[0]["value"] if rows else None


async def set_meta(key: str, value: str) -> None:
    await execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  key, value)


async def add_user(user) -> None:
    await execute("INSERT INTO users(user_id,full_name,username,joined_at) VALUES(?,?,?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name, username=excluded.username",
                  user.id, user.full_name, user.username, now_iso())


async def owns(user_id: int, pid: str) -> bool:
    if pid == "all":
        return all([await owns(user_id, p) for p in BOOKS])
    return bool(await query("SELECT 1 FROM orders WHERE user_id=? AND status='approved' AND product IN (?, 'all')",
                            user_id, pid))


async def has_pending(user_id: int) -> bool:
    return bool(await query("SELECT 1 FROM orders WHERE user_id=? AND status='pending'", user_id))


async def create_order(user_id, file_id, proof_type, amount, product, status="pending", admin=None) -> int:
    rowid, _ = await execute(
        "INSERT INTO orders(user_id,status,proof_file_id,proof_type,amount,created_at,decided_at,decided_by,product) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        user_id, status, file_id, proof_type, amount, now_iso(),
        now_iso() if status != "pending" else None, admin, product)
    return rowid


ORDER_SQL = "SELECT o.*, u.full_name, u.username FROM orders o LEFT JOIN users u ON u.user_id=o.user_id "


async def get_order(order_id: int):
    rows = await query(ORDER_SQL + "WHERE o.id=?", order_id)
    return rows[0] if rows else None


async def decide(order_id: int, status: str, admin_id: int, reason: str | None = None) -> bool:
    """Faqat 'pending' buyurtmani o'zgartiradi, ikki marta bosilsa False."""
    _, count = await execute("UPDATE orders SET status=?, decided_by=?, decided_at=?, reject_reason=? "
                             "WHERE id=? AND status='pending'", status, admin_id, now_iso(), reason, order_id)
    return count == 1


# ══════════════════════════════ NARX VA AKSIYA ══════════════════════════════

async def promo_end() -> datetime:
    return datetime.fromisoformat(PROMO_END_DEFAULT).replace(tzinfo=TZ)


async def promo_on() -> bool:
    return await get_meta("promo_off") != "1" and datetime.now(TZ) <= await promo_end()


async def base_price(pid: str, kind: str) -> int:
    """kind: 'price' (oddiy) yoki 'promo'. Admin panel > Variables > standart."""
    saved = await get_meta(f"{kind}:{pid}")
    env = os.getenv(f"{'PRICE' if kind == 'price' else 'PROMO'}_{pid.upper()}")
    return int(saved or env or CATALOG[pid][kind])


async def price_of(pid: str) -> int:
    return await base_price(pid, "promo" if await promo_on() else "price")


async def price_html(pid: str) -> str:
    old, cur = await base_price(pid, "price"), await price_of(pid)
    return f"<s>{money(old)}</s>  <b>{money(cur)}</b>" if cur < old else f"<b>{money(cur)}</b>"


async def promo_banner() -> str:
    if not await promo_on():
        return ""
    end = await promo_end()
    return f"🎄 <b>YANGI YIL AKSIYASI</b>\n⏳ {end.day}-yanvar {end:%H:%M} gacha\n\n"


# ══════════════════════════════ FAYLLAR ══════════════════════════════

APP_DIR = os.path.dirname(os.path.abspath(__file__))
FILE_KEYS = {"b100": ("100mashq", "100tamashq"), "h8": ("8hafta",), "diet": ("dasturxon", "dieta"),
             "free": ("7kun",)}


def detect_book(filename: str) -> tuple[str, str] | None:
    """Fayl nomidan (pid, kind). Katta-kichik harf, bo'shliq, chiziqcha va (1) farq qilmaydi."""
    name = re.sub(r"\([^)]*\)|\.pdf", "", (filename or "").lower())
    name = re.sub(r"[^a-z0-9]", "", name)
    for pid, keys in FILE_KEYS.items():
        if any(k in name for k in keys):
            return pid, "sample" if "namuna" in name else "file"
    return None


def local_path(pid: str, kind: str) -> str:
    """Kitob faylini qayerga qo'yilgan bo'lsa ham topadi."""
    path = CATALOG[pid]["path"]
    path = path if kind == "file" else path.replace(".pdf", "_Namuna.pdf")
    path = path if os.path.isabs(path) else os.path.join(APP_DIR, path)
    if os.path.exists(path):
        return path
    for root, dirs, files in os.walk(APP_DIR):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("venv", "node_modules", "__pycache__")]
        for f in sorted(files):
            if f.lower().endswith(".pdf") and detect_book(f) == (pid, kind):
                return os.path.join(root, f)
    return path


async def saved_file_id(pid: str, kind: str) -> str | None:
    if kind == "file":
        env = os.getenv("BOOK_FILE_ID" if pid == "b100" else f"BOOK_FILE_ID_{pid.upper()}", "").strip()
        if env:
            return env
    value = await get_meta(f"{kind}:{pid}")
    if not value and pid == "b100" and kind == "file":
        value = await get_meta("book_file_id")  # eski bot saqlagan kitob
    return value


async def has_file(pid: str, kind: str = "file") -> bool:
    return bool(await saved_file_id(pid, kind)) or os.path.exists(local_path(pid, kind))


async def send_file(bot: Bot, chat_id: int, pid: str, kind: str = "file") -> bool:
    item = CATALOG[pid]
    caption = (f"{item['icon']} <b>{h(item['title'])}</b>\n\n" +
               ("Omad! Natijalaringiz bilan faxrlaning 💪" if kind == "file" else "👀 Bu kitobdan namuna."))
    protect = PROTECT_CONTENT and kind == "file" and pid != "free"
    for attempt in range(3):
        try:
            return await try_send(bot, chat_id, pid, kind, item, caption, protect)
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except TelegramNetworkError:
            await asyncio.sleep(2 * (attempt + 1))
        except TelegramForbiddenError:
            log.warning("Foydalanuvchi %s botni bloklagan", chat_id)
            break
        except Exception:
            log.exception("Fayl yuborilmadi: %s %s -> %s", pid, kind, chat_id)
            break
    return False


async def try_send(bot: Bot, chat_id: int, pid: str, kind: str, item: dict, caption: str, protect: bool) -> bool:
        file_id = await saved_file_id(pid, kind)
        if file_id:
            try:
                await bot.send_document(chat_id, file_id, caption=caption, protect_content=protect)
                return True
            except TelegramBadRequest:
                log.warning("file_id yaroqsiz: %s %s", pid, kind)
        path = local_path(pid, kind)
        if os.path.exists(path):
            name = os.path.basename(path) if kind == "sample" else item["file"]
            msg = await bot.send_document(chat_id, FSInputFile(path, filename=name), caption=caption,
                                          protect_content=protect)
            await set_meta(f"{kind}:{pid}", msg.document.file_id)
            return True
        log.error("Fayl topilmadi: %s %s", pid, kind)
        return False


async def missing_files() -> list[str]:
    return [p for p in (*BOOKS, "free") if not await has_file(p)]


async def queue_delivery(bot: Bot, user_id: int, pid: str) -> None:
    """Yuborilmagan kitobni eslab qoladi va adminlarga xabar beradi."""
    await execute("INSERT OR IGNORE INTO waiting(user_id,product) VALUES(?,?)", user_id, pid)
    for admin_id in ADMIN_IDS:
        with suppress(Exception):
            await bot.send_message(
                admin_id,
                f"❗️ <b>{h(CATALOG[pid]['title'])}</b> yuborilmadi (mijoz <code>{user_id}</code>).\n\n"
                f"Shu kitobning PDF faylini shu chatga tashlang (nomi: <code>{CATALOG[pid]['file']}</code>). "
                "Kutayotganlarga o'zim yuboraman.")


async def flush_waiting(bot: Bot) -> int:
    done = 0
    for row in await query("SELECT user_id, product FROM waiting"):
        if await has_file(row["product"]) and await send_file(bot, row["user_id"], row["product"]):
            await execute("DELETE FROM waiting WHERE user_id=? AND product=?", row["user_id"], row["product"])
            done += 1
    return done


async def deliver(bot: Bot, user_id: int, pid: str) -> bool:
    ok = True
    for p in (BOOKS if pid == "all" else (pid,)):
        if await send_file(bot, user_id, p):
            await execute("DELETE FROM waiting WHERE user_id=? AND product=?", user_id, p)
        else:
            ok = False
            await queue_delivery(bot, user_id, p)
    return ok


# ══════════════════════════════ KLAVIATURALAR ══════════════════════════════

def btn(text: str, data: str | None = None, url: str | None = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data, url=url)


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


def bottom_kb(user_id: int) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=BTN_BOOKS), KeyboardButton(text=BTN_FREE)],
            [KeyboardButton(text=BTN_MINE), KeyboardButton(text=BTN_HELP)]]
    if user_id in ADMIN_IDS:
        rows.append([KeyboardButton(text=BTN_ADMIN)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


# ══════════════════════════════ EKRANLAR ══════════════════════════════

async def show(event, text: str, markup=None, photo: str | None = None) -> None:
    """Bitta xabar ichida ekran almashtiradi (chat toza qoladi)."""
    if isinstance(event, Message):
        if photo:
            await event.answer_photo(FSInputFile(photo), caption=text, reply_markup=markup)
        else:
            await event.answer(text, reply_markup=markup)
        return
    with suppress(TelegramBadRequest):
        await event.answer()
    msg = event.message
    if not photo and getattr(msg, "text", None):
        try:
            await msg.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
    with suppress(TelegramBadRequest):
        await msg.delete()
    if photo:
        await event.bot.send_photo(event.from_user.id, FSInputFile(photo), caption=text, reply_markup=markup)
    else:
        await event.bot.send_message(event.from_user.id, text, reply_markup=markup)


async def catalog_screen(event) -> None:
    lines = [f"{CATALOG[p]['icon']} <b>{h(CATALOG[p]['title'])}</b>\n     {await price_html(p)}" for p in PAID]
    text = f"{await promo_banner()}📚 <b>GYMLIFE KUTUBXONASI</b>\n{LINE}\n\n" + "\n\n".join(lines) + "\n\nKitobni tanlang 👇"
    rows = [[btn(f"👑 3 ta kitob — {money(await price_of('all'))}", "p:all")]]
    for p in BOOKS:
        rows.append([btn(f"{CATALOG[p]['icon']} {CATALOG[p]['short']} — {money(await price_of(p))}", f"p:{p}")])
    rows.append([btn("🎁 Bepul kitob", "p:free"), btn("❓ Savollar", "faq")])
    await show(event, text, kb(*rows))


async def product_screen(event, pid: str) -> None:
    item = CATALOG[pid]
    owned = pid != "free" and await owns(event.from_user.id, pid)
    text = (f"{item['icon']} <b>{h(item['title']).upper()}</b>\n{LINE}\n\n" +
            "\n".join(f"✔️ {h(x)}" for x in item["points"]) + "\n\n")
    if pid == "free":
        text += "💚 <b>Mutlaqo bepul</b>"
        first = [btn("📥 Bepul yuklab olish", "get:free")]
    elif owned:
        text += "✅ <b>Sizda bor</b>"
        first = [btn("📥 Qayta yuklab olish", f"get:{pid}")]
    else:
        text += f"{await promo_banner()}💰 {await price_html(pid)}"
        first = [btn(f"🛒 Sotib olish — {money(await price_of(pid))}", f"buy:{pid}")]
    sample = [btn("👀 Namunani ko'rish", f"smp:{pid}")] if pid != "all" and await has_file(pid, "sample") else []
    cover = f"book/covers/{pid}.png"
    await show(event, text, kb(first, sample, [btn("⬅️ Kitoblar", "cat")]),
               cover if os.path.exists(cover) else None)


async def mine_screen(event) -> None:
    owned = [p for p in BOOKS if await owns(event.from_user.id, p)]
    rows = [[btn(f"📥 {CATALOG[p]['short']}", f"get:{p}")] for p in owned]
    rows.append([btn(f"🎁 {CATALOG['free']['title']}", "get:free")])
    rows.append([btn("📚 Kitoblar", "cat")])
    note = "Yuklab olish uchun tanlang 👇" if owned else "Hozircha pullik kitob yo'q."
    if await has_pending(event.from_user.id):
        note = "⏳ Chekingiz tekshirilmoqda.\n\n" + note
    await show(event, f"📂 <b>XARIDLARIM</b>\n{LINE}\n\n{note}", kb(*rows))


FAQ = [
    ("💳 Qanday to'layman?", "Kitobni tanlang → «Sotib olish» → summani kartaga o'tkazing → chek rasmini shu botga yuboring."),
    ("⏱ Qachon tasdiqlanadi?", "Chekni admin qo'lda tekshiradi. Tasdiqlangach kitob shu chatga keladi."),
    ("🔁 Kitobni yo'qotsam?", "«📂 Xaridlarim» bo'limidan istalgan vaqtda qayta yuklab olasiz."),
    ("📄 Qaysi formatda?", "PDF. Telefon yoki kompyuterda internetsiz o'qiladi."),
    ("🩺 Sog'liq", "Kitoblar umumiy ma'lumot beradi va shifokor maslahatining o'rnini bosmaydi."),
]


async def faq_screen(event) -> None:
    rows = [[btn(q, f"faq:{i}")] for i, (q, _) in enumerate(FAQ)]
    rows.append([btn("👨‍💻 Adminga yozish", url=f"https://t.me/{ADMIN_USERNAME}"),
                 btn("📣 Kanal", url=f"https://t.me/{CHANNEL_USERNAME}")])
    await show(event, f"💬 <b>YORDAM</b>\n{LINE}\n\nSavolni tanlang yoki adminga yozing 👇", kb(*rows))


# ══════════════════════════════ MIJOZ QISMI ══════════════════════════════

user_router = Router()
user_router.message.filter(F.chat.type == "private")


@user_router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    await add_user(message.from_user)
    await message.answer(
        f"Assalomu alaykum, <b>{h(message.from_user.first_name)}</b>! 👋\n\n"
        "<b>GYMLIFE</b> — mashq va ovqatlanish bo'yicha elektron kitoblar.",
        reply_markup=bottom_kb(message.from_user.id))
    if command.args == "free":
        await product_screen(message, "free")
    elif command.args in CATALOG:
        await product_screen(message, command.args)
    else:
        await catalog_screen(message)


@user_router.message(Command("id"))
async def cmd_id(message: Message):
    await message.answer(f"Sizning Telegram ID: <code>{message.from_user.id}</code>")


@user_router.message(Command("admin"))
async def cmd_admin_denied(message: Message):
    # Adminlar admin_router'da ushlanadi; bu yerga faqat admin bo'lmaganlar keladi
    await message.answer(
        "⛔️ Bu akkaunt admin sifatida ulanmagan.\n\n"
        f"Sizning ID: <code>{message.from_user.id}</code>\n"
        "Admin bo'lsangiz, shu raqamni Railway → Variables → <code>ADMIN_IDS</code> ga yozib, qayta deploy qiling.")


@user_router.message(F.text == BTN_BOOKS)
@user_router.message(Command("menu", "buy"))
async def m_books(message: Message, state: FSMContext):
    await state.clear()
    await catalog_screen(message)


@user_router.message(F.text == BTN_FREE)
async def m_free(message: Message, state: FSMContext):
    await state.clear()
    await add_user(message.from_user)
    await product_screen(message, "free")


@user_router.message(F.text == BTN_MINE)
async def m_mine(message: Message, state: FSMContext):
    await state.clear()
    await mine_screen(message)


@user_router.message(F.text == BTN_HELP)
@user_router.message(Command("help", "faq"))
async def m_help(message: Message, state: FSMContext):
    await state.clear()
    await faq_screen(message)


@user_router.callback_query(F.data.in_({"cat", "menu", "buy", "about"}))  # eski tugmalar ham ishlaydi
async def c_catalog(call: CallbackQuery):
    await catalog_screen(call)


@user_router.callback_query(F.data == "faq")
async def c_faq(call: CallbackQuery):
    await faq_screen(call)


@user_router.callback_query(F.data.startswith("faq:"))
async def c_faq_answer(call: CallbackQuery):
    i = call.data[4:]
    if not i.isdigit() or int(i) >= len(FAQ):
        return await faq_screen(call)
    q, a = FAQ[int(i)]
    await show(call, f"<b>{q}</b>\n\n{a}", kb([btn("⬅️ Orqaga", "faq")]))


@user_router.callback_query(F.data.startswith("p:"))
async def c_product(call: CallbackQuery):
    pid = call.data[2:]
    await (product_screen(call, pid) if pid in CATALOG else catalog_screen(call))


@user_router.callback_query(F.data.startswith("smp:"))
async def c_sample(call: CallbackQuery):
    pid = call.data[4:]
    await call.answer("Namuna yuborilmoqda…")
    if pid not in CATALOG or pid == "all" or not await send_file(call.bot, call.from_user.id, pid, "sample"):
        await call.bot.send_message(call.from_user.id, "Namuna hozircha mavjud emas.")


@user_router.callback_query(F.data.startswith("get:"))
async def c_get(call: CallbackQuery):
    pid = call.data[4:]
    if pid not in CATALOG or (pid != "free" and not await owns(call.from_user.id, pid)):
        return await call.answer("Bu kitob hali sotib olinmagan", show_alert=True)
    await call.answer("Yuborilmoqda…")
    await add_user(call.from_user)
    if not await deliver(call.bot, call.from_user.id, pid):
        await call.bot.send_message(call.from_user.id,
                                    "⏳ Kitobingiz tayyorlanmoqda. Tayyor bo'lishi bilan shu chatga "
                                    "avtomatik yuboriladi, hech narsa qilishingiz shart emas.")


@user_router.callback_query(F.data.startswith("buy:"))
async def c_buy(call: CallbackQuery):
    pid, uid = call.data[4:], call.from_user.id
    if pid not in PAID:
        return await catalog_screen(call)
    await add_user(call.from_user)
    if await owns(uid, pid):
        return await product_screen(call, pid)
    if await has_pending(uid):
        await show(call, "⏳ <b>Chekingiz tekshirilmoqda.</b>\nJavob kelgach yangi xarid qilishingiz mumkin.",
                   kb([btn("⬅️ Kitoblar", "cat")]))
        return
    amount = await price_of(pid)
    await execute("INSERT INTO checkout(user_id,product,amount,created_at) VALUES(?,?,?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET product=excluded.product, amount=excluded.amount, "
                  "created_at=excluded.created_at", uid, pid, amount, now_iso())
    card = " ".join(CARD_NUMBER[i:i + 4] for i in range(0, len(CARD_NUMBER), 4))
    warn = ""
    if pid == "all" and any([await owns(uid, p) for p in BOOKS]):
        warn = "\n\n⚠️ To'plamdagi ayrim kitoblar sizda bor. Alohida olish arzonroq bo'lishi mumkin."
    text = (f"💳 <b>TO'LOV</b>\n{LINE}\n\n{CATALOG[pid]['icon']} {h(CATALOG[pid]['title'])}\n"
            f"💰 Summa: <b>{money(amount)}</b>\n\n"
            f"Karta:\n<code>{card}</code>\n👤 {h(CARD_OWNER)}\n\n"
            "1️⃣ Aniq summani o'tkazing\n2️⃣ Chek rasmini <b>shu yerga</b> yuboring\n"
            f"3️⃣ Tasdiqlangach kitob avtomatik keladi{warn}")
    copy = [InlineKeyboardButton(text="📋 Karta raqamini nusxalash",
                                 copy_text=CopyTextButton(text=CARD_NUMBER))] if CopyTextButton else []
    await show(call, text, kb(copy, [btn("✖️ Bekor qilish", "cancel"),
                                     btn("👨‍💻 Admin", url=f"https://t.me/{ADMIN_USERNAME}")]))


@user_router.callback_query(F.data == "cancel")
async def c_cancel(call: CallbackQuery):
    await execute("DELETE FROM checkout WHERE user_id=?", call.from_user.id)
    await catalog_screen(call)


@user_router.message(F.photo | F.document)
async def got_proof(message: Message):
    uid = message.from_user.id
    rows = await query("SELECT * FROM checkout WHERE user_id=?", uid)
    fresh = rows and datetime.fromisoformat(rows[0]["created_at"]) > datetime.now(timezone.utc) - timedelta(hours=CHECKOUT_HOURS)
    if not fresh:
        text = "⏳ Chekingiz tekshirilmoqda." if await has_pending(uid) else \
            "Avval kitobni tanlab «Sotib olish»ni bosing, keyin chek yuboring."
        return await message.answer(text, reply_markup=kb([btn("📚 Kitoblar", "cat")]))
    if message.photo:
        file_id, ptype = message.photo[-1].file_id, "photo"
    else:
        mime = message.document.mime_type or ""
        if not (mime.startswith("image/") or mime == "application/pdf"):
            return await message.answer("⚠️ Chekni rasm yoki PDF ko'rinishida yuboring.")
        file_id, ptype = message.document.file_id, "document"
    checkout = rows[0]
    await execute("DELETE FROM checkout WHERE user_id=?", uid)
    order_id = await create_order(uid, file_id, ptype, checkout["amount"], checkout["product"])
    await message.answer(f"✅ <b>Chek qabul qilindi</b> (№{order_id})\n\nTasdiqlangach kitob shu yerga keladi 📥")
    order = await get_order(order_id)
    if not ADMIN_IDS:
        log.error("ADMIN_IDS bo'sh! Buyurtma #%s adminga bormadi", order_id)
    for admin_id in ADMIN_IDS:
        try:
            await send_review(message.bot, admin_id, order)
        except Exception:
            log.exception("Adminga (%s) chek yuborilmadi. Admin botga /start bosganmi?", admin_id)


@user_router.message()
async def fallback(message: Message):
    await message.answer("Kerakli bo'limni pastdagi tugmalardan tanlang 👇",
                         reply_markup=bottom_kb(message.from_user.id))


# ══════════════════════════════ ADMIN QISMI ══════════════════════════════

class IsAdmin(BaseFilter):
    async def __call__(self, event) -> bool:
        return bool(event.from_user and event.from_user.id in ADMIN_IDS)


class Adm(StatesGroup):
    grant_user = State()
    broadcast = State()
    price = State()
    upload = State()


admin_router = Router()
admin_router.message.filter(IsAdmin(), F.chat.type == "private")
admin_router.callback_query.filter(IsAdmin())

NOT_MENU = ~F.text.in_(MENU_TEXTS) & ~F.text.startswith("/")
BACK = [btn("⬅️ Admin panel", "a:home")]


async def admin_home(event) -> None:
    pending = (await query("SELECT COUNT(*) c FROM orders WHERE status='pending'"))[0]["c"]
    promo = "🟢 yoqilgan" if await promo_on() else "🔴 o'chiq"
    await show(event, f"🛠 <b>ADMIN PANEL</b>\n{LINE}\n\n🧾 Kutayotgan cheklar: <b>{pending}</b>\n🎄 Aksiya: {promo}", kb(
        [btn(f"🧾 Cheklar ({pending})", "a:pending"), btn("📊 Statistika", "a:stats")],
        [btn("🎁 Kitob berish", "a:grant"), btn("📢 Xabar yuborish", "a:bc")],
        [btn("💰 Narxlar", "a:prices"), btn("🎄 Aksiya yoq/o'chir", "a:promo")],
        [btn("📚 Fayllar", "a:files"), btn("🔄 Yangilash", "a:home")],
    ))


@admin_router.message(Command("admin"))
@admin_router.message(F.text == BTN_ADMIN)
async def m_admin(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Admin rejimi ✅", reply_markup=bottom_kb(message.from_user.id))
    await admin_home(message)


@admin_router.callback_query(F.data == "a:home")
async def c_admin_home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await admin_home(call)


@admin_router.callback_query(F.data == "a:stats")
async def c_stats(call: CallbackQuery):
    users = (await query("SELECT COUNT(*) c FROM users"))[0]["c"]
    today = datetime.now(TZ).replace(hour=0, minute=0, second=0).astimezone(timezone.utc).isoformat(timespec="seconds")
    total = (await query("SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM orders WHERE status='approved'"))[0]
    day = (await query("SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM orders "
                       "WHERE status='approved' AND decided_at>=?", today))[0]
    per = await query("SELECT product, COUNT(*) c, SUM(amount) s FROM orders WHERE status='approved' GROUP BY product")
    lines = "\n".join(f"{CATALOG[r['product']]['icon']} {CATALOG[r['product']]['short']}: <b>{r['c']}</b> · {money(r['s'])}"
                      for r in per if r["product"] in CATALOG) or "Hali sotuv yo'q"
    await show(call, f"📊 <b>STATISTIKA</b>\n{LINE}\n\n👥 Foydalanuvchilar: <b>{users}</b>\n\n"
                     f"📅 Bugun: <b>{day['c']}</b> ta · {money(day['s'])}\n"
                     f"💰 Jami: <b>{total['c']}</b> ta · <b>{money(total['s'])}</b>\n\n{lines}", kb(BACK))


def review_kb(order_id: int) -> InlineKeyboardMarkup:
    return kb([btn("✅ Tasdiqlash", f"ok:{order_id}"), btn("❌ Rad etish", f"no:{order_id}")])


async def send_review(bot: Bot, chat_id: int, o) -> None:
    item = CATALOG.get(o["product"], CATALOG["b100"])
    caption = (f"🧾 <b>Chek №{o['id']}</b>\n{LINE}\n👤 {h(o['full_name'])} "
               f"{'@' + h(o['username']) if o['username'] else ''}\n🆔 <code>{o['user_id']}</code>\n"
               f"{item['icon']} {h(item['short'])}\n💰 <b>{money(o['amount'])}</b>\n🕐 {local_time(o['created_at'])}")
    send = bot.send_photo if o["proof_type"] == "photo" else bot.send_document
    await send(chat_id, o["proof_file_id"], caption=caption, reply_markup=review_kb(o["id"]))


@admin_router.callback_query(F.data == "a:pending")
async def c_pending(call: CallbackQuery):
    rows = await query(ORDER_SQL + "WHERE o.status='pending' ORDER BY o.id LIMIT 10")
    if not rows:
        return await call.answer("Kutayotgan chek yo'q ✅", show_alert=True)
    await call.answer(f"{len(rows)} ta chek")
    for order in rows:
        try:
            await send_review(call.bot, call.from_user.id, order)
        except Exception:
            log.exception("Chek yuborilmadi #%s", order["id"])


async def close_review(call: CallbackQuery, line: str) -> None:
    with suppress(TelegramBadRequest):
        await call.message.edit_caption(caption=f"{call.message.html_text}\n\n{line}", reply_markup=None)


@admin_router.callback_query(F.data.startswith("ok:"))
async def c_approve(call: CallbackQuery):
    order = await get_order(int(call.data[3:]))
    if not order or not await decide(order["id"], "approved", call.from_user.id):
        return await call.answer("Bu chek allaqachon ko'rib chiqilgan", show_alert=True)
    await call.answer("Tasdiqlandi ✅")
    with suppress(TelegramForbiddenError, TelegramBadRequest):
        await call.bot.send_message(order["user_id"], "🎉 <b>To'lov tasdiqlandi!</b>\nXaridingiz uchun rahmat 👇")
    sent = await deliver(call.bot, order["user_id"], order["product"])
    note = f"✅ <b>Tasdiqlandi</b> — {h(call.from_user.first_name)}"
    if not sent:
        note += "\n⏳ Fayl hali yo'q: PDF'ni shu chatga tashlang, mijozga o'zi boradi."
    await close_review(call, note)


@admin_router.callback_query(F.data.startswith("no:"))
async def c_reject_menu(call: CallbackQuery):
    oid = call.data[3:]
    await call.answer()
    rows = [[btn(label, f"rs:{oid}:{code}")] for code, label in REJECT_REASONS.items()]
    with suppress(TelegramBadRequest):
        await call.message.edit_reply_markup(reply_markup=kb(*rows, [btn("⬅️ Orqaga", f"bk:{oid}")]))


@admin_router.callback_query(F.data.startswith("bk:"))
async def c_review_back(call: CallbackQuery):
    await call.answer()
    with suppress(TelegramBadRequest):
        await call.message.edit_reply_markup(reply_markup=review_kb(int(call.data[3:])))


@admin_router.callback_query(F.data.startswith("rs:"))
async def c_reject(call: CallbackQuery):
    _, oid, code = call.data.split(":")
    reason = REJECT_REASONS.get(code, "To'lov tasdiqlanmadi")
    order = await get_order(int(oid))
    if not order or not await decide(order["id"], "rejected", call.from_user.id, reason):
        return await call.answer("Bu chek allaqachon ko'rib chiqilgan", show_alert=True)
    await call.answer("Rad etildi")
    with suppress(TelegramForbiddenError, TelegramBadRequest):
        await call.bot.send_message(
            order["user_id"], f"❌ <b>To'lov tasdiqlanmadi</b>\nSabab: <i>{h(reason)}</i>",
            reply_markup=kb([btn("🔄 Qayta urinish", f"buy:{order['product']}")],
                            [btn("👨‍💻 Admin", url=f"https://t.me/{ADMIN_USERNAME}")]))
    await close_review(call, f"❌ <b>Rad etildi</b>: {h(reason)}")


# ── Kitob berish ──
@admin_router.callback_query(F.data == "a:grant")
async def c_grant(call: CallbackQuery, state: FSMContext):
    await state.set_state(Adm.grant_user)
    await show(call, "🎁 <b>Kitob berish</b>\n\nMijozning Telegram ID raqamini yuboring.\n(Mijoz botga /id yozsa ko'radi.)", kb(BACK))


@admin_router.message(Adm.grant_user, F.text, NOT_MENU)
async def m_grant_user(message: Message, state: FSMContext):
    if not message.text.strip().isdigit():
        return await message.answer("Faqat raqam yuboring.", reply_markup=kb(BACK))
    uid = message.text.strip()
    await state.clear()
    await message.answer(f"Qaysi kitob? (ID <code>{uid}</code>)",
                         reply_markup=kb(*[[btn(CATALOG[p]["short"], f"g:{uid}:{p}")] for p in PAID], BACK))


@admin_router.callback_query(F.data.startswith("g:"))
async def c_grant_do(call: CallbackQuery):
    _, uid, pid = call.data.split(":")
    if pid not in PAID:
        return await call.answer()
    await call.answer()
    if not await owns(int(uid), pid):
        await create_order(int(uid), None, "manual", 0, pid, status="approved", admin=call.from_user.id)
    ok = await deliver(call.bot, int(uid), pid)
    await show(call, "✅ Kitob yuborildi." if ok else
               "⏳ Huquq berildi, fayl navbatda (mijoz /start bosmagan yoki fayl yo'q).", kb(BACK))


# ── Xabar yuborish ──
@admin_router.callback_query(F.data == "a:bc")
async def c_broadcast(call: CallbackQuery, state: FSMContext):
    await state.set_state(Adm.broadcast)
    await show(call, "📢 <b>Xabar yuborish</b>\n\nMatn, rasm yoki video yuboring. Avval tasdiqlashni so'rayman.", kb(BACK))


@admin_router.message(Adm.broadcast, ~F.text | NOT_MENU)
async def m_broadcast_preview(message: Message, state: FSMContext):
    await state.update_data(msg=message.message_id)
    count = (await query("SELECT COUNT(*) c FROM users"))[0]["c"]
    await message.copy_to(message.chat.id)
    await message.answer(f"👆 Shu xabar <b>{count}</b> kishiga yuborilsinmi?",
                         reply_markup=kb([btn("✅ Yuborish", "a:bcgo"), btn("✖️ Bekor", "a:home")]))


@admin_router.callback_query(F.data == "a:bcgo")
async def c_broadcast_go(call: CallbackQuery, state: FSMContext):
    msg_id = (await state.get_data()).get("msg")
    await state.clear()
    if not msg_id:
        return await call.answer("Xabar topilmadi, qaytadan yuboring", show_alert=True)
    await show(call, "📢 Yuborilmoqda…")
    ok = fail = 0
    for row in await query("SELECT user_id FROM users"):
        for _ in range(2):
            try:
                await call.bot.copy_message(row["user_id"], call.from_user.id, msg_id)
                ok += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after)
            except Exception:
                fail += 1
                break
        else:
            fail += 1
        await asyncio.sleep(0.05)
    await call.bot.send_message(call.from_user.id, f"✅ Yuborildi: {ok}\n❌ Yuborilmadi: {fail}", reply_markup=kb(BACK))


# ── Narxlar va aksiya ──
@admin_router.callback_query(F.data == "a:prices")
async def c_prices(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lines, rows = [], []
    for p in PAID:
        lines.append(f"{CATALOG[p]['icon']} <b>{CATALOG[p]['short']}</b>\n     oddiy {money(await base_price(p, 'price'))}"
                     f" · aksiya {money(await base_price(p, 'promo'))}")
        rows.append([btn(f"{CATALOG[p]['icon']} oddiy", f"pr:price:{p}"), btn(f"{CATALOG[p]['icon']} aksiya", f"pr:promo:{p}")])
    await show(call, f"💰 <b>NARXLAR</b>\n{LINE}\n\n" + "\n".join(lines) + "\n\nQaysi narxni o'zgartirasiz?",
               kb(*rows, BACK))


@admin_router.callback_query(F.data.startswith("pr:"))
async def c_price_ask(call: CallbackQuery, state: FSMContext):
    _, kind, pid = call.data.split(":")
    await state.set_state(Adm.price)
    await state.update_data(kind=kind, pid=pid)
    await show(call, f"{CATALOG[pid]['short']}: yangi {'oddiy' if kind == 'price' else 'aksiya'} narxni yozing "
                     "(masalan 19999).", kb([btn("⬅️ Narxlar", "a:prices")]))


@admin_router.message(Adm.price, F.text, NOT_MENU)
async def m_price_save(message: Message, state: FSMContext):
    value = re.sub(r"[\s.,]", "", message.text)
    if not value.isdigit() or not 1000 <= int(value) <= 10_000_000:
        return await message.answer("1000 dan katta raqam yozing.", reply_markup=kb(BACK))
    data = await state.get_data()
    await set_meta(f"{data['kind']}:{data['pid']}", value)
    await state.clear()
    await message.answer(f"✅ Saqlandi: <b>{money(int(value))}</b>",
                         reply_markup=kb([btn("💰 Narxlar", "a:prices")], BACK))


@admin_router.callback_query(F.data == "a:promo")
async def c_promo(call: CallbackQuery):
    if datetime.now(TZ) > await promo_end():
        return await call.answer("Aksiya muddati tugagan. Variables'da PROMO_END ni yangilang.", show_alert=True)
    await set_meta("promo_off", "" if await get_meta("promo_off") == "1" else "1")
    await admin_home(call)


# ── Fayllar ──
@admin_router.callback_query(F.data == "a:files")
async def c_files(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lines, rows = [], []
    for p in (*BOOKS, "free"):
        full, smp = await has_file(p), await has_file(p, "sample")
        lines.append(f"{CATALOG[p]['icon']} {CATALOG[p]['short']}: kitob {'✅' if full else '❌'} · namuna {'✅' if smp else '—'}")
        rows.append([btn(f"⬆️ {CATALOG[p]['short']}", f"up:file:{p}"), btn("⬆️ namunasi", f"up:sample:{p}")])
    await show(call, f"📚 <b>FAYLLAR</b>\n{LINE}\n\n" + "\n".join(lines) + "\n\nAlmashtirish uchun tanlang.",
               kb(*rows, BACK))


@admin_router.callback_query(F.data.startswith("up:"))
async def c_upload_ask(call: CallbackQuery, state: FSMContext):
    _, kind, pid = call.data.split(":")
    await state.set_state(Adm.upload)
    await state.update_data(kind=kind, pid=pid)
    what = "kitob" if kind == "file" else "namuna"
    await show(call, f"{CATALOG[pid]['short']} — {what} PDF faylini yuboring.", kb([btn("⬅️ Fayllar", "a:files")]))


async def save_book(bot: Bot, chat_id: int, pid: str, kind: str, file_id: str) -> None:
    await set_meta(f"{kind}:{pid}", file_id)
    what = "kitob" if kind == "file" else "namuna"
    text = f"✅ Saqlandi: <b>{h(CATALOG[pid]['short'])}</b> ({what})."
    if kind == "file":
        var = "BOOK_FILE_ID" if pid == "b100" else f"BOOK_FILE_ID_{pid.upper()}"
        text += f"\n\nQayta deploy'da yo'qolmasligi uchun Variables'ga qo'shing:\n<code>{var}</code> = <code>{file_id}</code>"
    sent = await flush_waiting(bot)
    if sent:
        text += f"\n\n📤 Kutayotganlarga yuborildi: {sent} ta."
    left = await missing_files()
    text += "\n\n❌ Hali yo'q: " + ", ".join(CATALOG[p]["short"] for p in left) if left else "\n\n🎉 4 ta kitob ham tayyor."
    await bot.send_message(chat_id, text, reply_markup=kb([btn("📚 Fayllar", "a:files")], BACK))


@admin_router.message(Adm.upload, F.document)
async def m_upload(message: Message, state: FSMContext):
    if message.document.mime_type != "application/pdf":
        return await message.answer("PDF fayl yuboring.", reply_markup=kb(BACK))
    data = await state.get_data()
    await state.clear()
    await save_book(message.bot, message.chat.id, data["pid"], data["kind"], message.document.file_id)


async def is_book_pdf(message: Message) -> bool:
    doc = message.document
    if not doc or doc.mime_type != "application/pdf":
        return False
    if detect_book(doc.file_name):
        return True
    # Nomi tanilmadi: agar admin o'zi xarid qilayotgan bo'lsa, bu chek
    return not await query("SELECT 1 FROM checkout WHERE user_id=?", message.from_user.id)


@admin_router.message(StateFilter(None), is_book_pdf)
async def m_drop_pdf(message: Message, state: FSMContext):
    found = detect_book(message.document.file_name)
    if found:
        return await save_book(message.bot, message.chat.id, *found, message.document.file_id)
    await state.update_data(drop=message.document.file_id)
    await message.answer("Bu qaysi kitob?",
                         reply_markup=kb(*[[btn(CATALOG[p]["short"], f"drop:{p}")] for p in (*BOOKS, "free")]))


@admin_router.callback_query(F.data.startswith("drop:"))
async def c_drop(call: CallbackQuery, state: FSMContext):
    file_id = (await state.get_data()).get("drop")
    pid = call.data[5:]
    if not file_id or pid not in FILE_KEYS:
        return await call.answer("PDF'ni qaytadan yuboring", show_alert=True)
    await state.clear()
    await call.answer()
    await save_book(call.bot, call.from_user.id, pid, "file", file_id)


# ══════════════════════════════ ISHGA TUSHIRISH ══════════════════════════════

class Throttle(BaseMiddleware):
    """Bir tugmani ketma-ket bosishdan himoya."""

    def __init__(self):
        self.busy: set = set()

    async def __call__(self, handler, event: CallbackQuery, data):
        key = (event.from_user.id, event.data)
        if key in self.busy:
            return await event.answer("Bir soniya…")
        self.busy.add(key)
        try:
            return await handler(event, data)
        finally:
            self.busy.discard(key)


async def on_error(event: ErrorEvent):
    log.error("Kutilmagan xatolik", exc_info=event.exception)
    if event.update.callback_query:
        with suppress(Exception):
            await event.update.callback_query.answer("Xatolik yuz berdi, qayta urinib ko'ring", show_alert=True)


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.callback_query.middleware(Throttle())
    dp.errors.register(on_error)
    dp.include_router(admin_router)
    dp.include_router(user_router)
    return dp


async def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi (Railway → Variables).")
    await init_db()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    dp = build_dispatcher()
    commands = [BotCommand(command="start", description="Bosh sahifa"),
                BotCommand(command="menu", description="Kitoblar va narxlar"),
                BotCommand(command="help", description="Yordam"),
                BotCommand(command="id", description="Mening ID raqamim")]
    await bot.set_my_commands(commands)
    if not ADMIN_IDS:
        log.error("ADMIN_IDS bo'sh yoki noto'g'ri! Botga /id yozib, raqamni Variables'ga qo'shing.")
    for admin_id in ADMIN_IDS:
        try:
            await bot.set_my_commands(commands + [BotCommand(command="admin", description="Admin panel")],
                                      scope=BotCommandScopeChat(chat_id=admin_id))
            await bot.send_message(admin_id, "✅ Bot ishga tushdi. Admin panel: /admin",
                                   reply_markup=bottom_kb(admin_id))
        except Exception as e:
            log.error("Admin %s ga xabar bormadi (botga /start bosing): %s", admin_id, e)
    left = await missing_files()
    if left:
        names = "\n".join(f"• <code>{CATALOG[p]['file']}</code>" for p in left)
        log.error("Kitob fayllari yo'q: %s", left)
        for admin_id in ADMIN_IDS:
            with suppress(Exception):
                await bot.send_message(admin_id, f"❗️ Bu kitoblar fayli yo'q:\n{names}\n\n"
                                                 "PDF'larni shu chatga tashlang, o'zim taniyman.")
    await flush_waiting(bot)
    log.info("Bot ishga tushdi: @%s · adminlar: %s", (await bot.get_me()).username, ADMIN_IDS)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
