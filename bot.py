import asyncio
import logging
import os
from datetime import timedelta, timezone, datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, CallbackQuery, FSInputFile, Message

import database as db
import keyboards as kb
import texts
from config import (
    ADMIN_IDS, BOOK_FILENAME, BOOK_PATH, BOT_TOKEN, PRICE, PROTECT_CONTENT,
)
from texts import h, money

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
    """Kitobni mijozga yuboradi. Birinchi yuborilgandan keyin file_id saqlanadi (tezroq)."""
    file_id = await db.get_meta("book_file_id")
    try:
        if file_id:
            try:
                await bot.send_document(user_id, file_id, caption=texts.BOOK_CAPTION,
                                        protect_content=PROTECT_CONTENT)
                return True
            except TelegramBadRequest:
                log.warning("Saqlangan file_id yaroqsiz, fayldan qayta yuklanmoqda")
        if not os.path.exists(BOOK_PATH):
            log.error("Kitob fayli topilmadi: %s", BOOK_PATH)
            return False
        msg = await bot.send_document(
            user_id, FSInputFile(BOOK_PATH, filename=BOOK_FILENAME),
            caption=texts.BOOK_CAPTION, protect_content=PROTECT_CONTENT,
        )
        await db.set_meta("book_file_id", msg.document.file_id)
        return True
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
    markup = kb.review_kb(o["id"])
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
    await db.add_user(u.id, u.full_name, u.username)
    await message.answer(texts.welcome(u.first_name or u.full_name), reply_markup=kb.main_menu())


@user_router.callback_query(F.data == "menu")
async def cb_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await send_or_edit(call, texts.welcome(call.from_user.first_name or call.from_user.full_name),
                       kb.main_menu())


@user_router.message(Command("about"))
@user_router.callback_query(F.data == "about")
async def show_about(event):
    await send_or_edit(event, texts.about(), kb.back_menu())


@user_router.message(Command("faq"))
@user_router.callback_query(F.data == "faq")
async def show_faq(event):
    await send_or_edit(event, texts.FAQ_TITLE, kb.faq_menu())


@user_router.callback_query(F.data.startswith("faq:"))
async def show_faq_answer(call: CallbackQuery):
    try:
        i = int(call.data.split(":")[1])
        text = texts.faq_answer(i)
    except (ValueError, IndexError):
        await call.answer()
        return
    await send_or_edit(call, text, kb.faq_back())


@user_router.message(Command("buy"))
@user_router.callback_query(F.data == "buy")
async def start_buy(event, state: FSMContext):
    uid = event.from_user.id
    await db.add_user(uid, event.from_user.full_name, event.from_user.username)
    if await db.has_status(uid, "approved"):
        await state.clear()
        await send_or_edit(event, texts.ALREADY_BOUGHT, kb.resend_menu())
        return
    if await db.has_status(uid, "pending"):
        await state.clear()
        await send_or_edit(event, texts.PENDING, kb.back_menu(buy=False))
        return
    await state.set_state(Pay.waiting_proof)
    await send_or_edit(event, texts.payment(), kb.payment_menu())


@user_router.callback_query(F.data == "cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await send_or_edit(call, texts.welcome(call.from_user.first_name or call.from_user.full_name),
                       kb.main_menu())


@user_router.callback_query(F.data == "resend")
async def cb_resend(call: CallbackQuery):
    await call.answer()
    if not await db.has_status(call.from_user.id, "approved"):
        return
    if not await deliver_book(call.bot, call.from_user.id):
        await call.message.answer(texts.SEND_FAILED_USER)


@user_router.message(Pay.waiting_proof, F.photo | F.document)
async def got_proof(message: Message, state: FSMContext):
    uid = message.from_user.id
    if message.photo:
        file_id, ptype = message.photo[-1].file_id, "photo"
    else:
        mime = (message.document.mime_type or "")
        if not (mime.startswith("image/") or mime == "application/pdf"):
            await message.answer(texts.PROOF_WRONG, reply_markup=kb.payment_menu())
            return
        file_id, ptype = message.document.file_id, "document"

    if await db.has_status(uid, "pending"):
        await state.clear()
        await message.answer(texts.PENDING)
        return

    order_id = await db.create_order(uid, file_id, ptype, PRICE)
    await state.clear()
    await message.answer(texts.PROOF_RECEIVED, reply_markup=kb.back_menu(buy=False))

    order = await db.get_order(order_id)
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
    await message.answer(texts.PROOF_WRONG, reply_markup=kb.payment_menu())


@user_router.message()
async def fallback(message: Message):
    await message.answer(texts.UNKNOWN, reply_markup=kb.main_menu())


# ───────────────────────── admin qismi ─────────────────────────

@admin_router.callback_query(F.data.startswith("ok:"))
async def admin_approve(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    order = await db.get_order(order_id)
    if not order:
        await call.answer("Buyurtma topilmadi", show_alert=True)
        return
    if not await db.set_status(order_id, "approved", call.from_user.id):
        await call.answer("Bu to'lov allaqachon ko'rib chiqilgan", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
        return
    await call.answer("Tasdiqlandi ✅")

    try:
        await call.bot.send_message(order["user_id"], texts.APPROVED)
    except TelegramForbiddenError:
        pass
    sent = await deliver_book(call.bot, order["user_id"])
    status = f"✅ <b>Tasdiqlandi</b> — {h(call.from_user.full_name)}"
    if not sent:
        status += f"\n⚠️ Kitob yuborilmadi! Keyin yuboring: <code>/grant {order['user_id']}</code>"
        try:
            await call.bot.send_message(order["user_id"], texts.SEND_FAILED_USER)
        except Exception:
            pass
    await edit_review(call, status)


@admin_router.callback_query(F.data.startswith("no:"))
async def admin_reject_menu(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    await call.answer()
    try:
        await call.message.edit_reply_markup(reply_markup=kb.reject_reasons_kb(order_id))
    except TelegramBadRequest:
        pass


@admin_router.callback_query(F.data.startswith("bk:"))
async def admin_back(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    await call.answer()
    try:
        await call.message.edit_reply_markup(reply_markup=kb.review_kb(order_id))
    except TelegramBadRequest:
        pass


@admin_router.callback_query(F.data.startswith("rs:"))
async def admin_reject(call: CallbackQuery):
    _, oid, code = call.data.split(":")
    order_id = int(oid)
    reason = texts.REJECT_REASONS.get(code, "To'lov tasdiqlanmadi")
    order = await db.get_order(order_id)
    if not order:
        await call.answer("Buyurtma topilmadi", show_alert=True)
        return
    if not await db.set_status(order_id, "rejected", call.from_user.id, reason):
        await call.answer("Bu to'lov allaqachon ko'rib chiqilgan", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
        return
    await call.answer("Rad etildi ❌")
    try:
        await call.bot.send_message(order["user_id"], texts.rejected(reason),
                                    reply_markup=kb.retry_menu())
    except TelegramForbiddenError:
        pass
    await edit_review(call, f"❌ <b>Rad etildi</b> ({h(reason)}) — {h(call.from_user.full_name)}")


ADMIN_HELP = (
    "🛠 <b>Admin buyruqlari</b>\n\n"
    "/stats — statistika\n"
    "/pending — kutayotgan cheklar\n"
    "/grant <code>USER_ID</code> — qo'lda tasdiqlab kitob yuborish\n"
    "/broadcast <code>matn</code> — hammaga xabar (yoki xabarga reply qilib /broadcast)"
)


@admin_router.message(Command("admin"))
async def cmd_admin(message: Message):
    await message.answer(ADMIN_HELP)


@admin_router.message(Command("stats"))
async def cmd_stats(message: Message):
    s = await db.stats()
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
    rows = await db.pending_orders(10)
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
    if not await db.has_status(uid, "approved"):
        await db.create_order(uid, None, "manual", PRICE, status="approved",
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
    users = await db.all_user_ids()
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
    if not os.path.exists(BOOK_PATH):
        log.warning("Kitob fayli topilmadi: %s", BOOK_PATH)

    await db.init()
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
