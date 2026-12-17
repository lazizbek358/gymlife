from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

import texts
from config import ADMIN_USERNAME, CHANNEL_USERNAME, PRICE


def main_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=f"🛒 Sotib olish — {texts.money(PRICE)}", callback_data="buy")
    b.button(text="📖 Kitob haqida", callback_data="about")
    b.button(text="🎁 Bepul namuna kanali", url=f"https://t.me/{CHANNEL_USERNAME}")
    b.button(text="❓ Ko'p so'raladigan savollar", callback_data="faq")
    b.button(text="👨‍💻 Admin bilan bog'lanish", url=f"https://t.me/{ADMIN_USERNAME}")
    b.adjust(1)
    return b.as_markup()


def back_menu(buy: bool = True) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if buy:
        b.button(text=f"🛒 Sotib olish — {texts.money(PRICE)}", callback_data="buy")
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def faq_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for i, (q, _) in enumerate(texts.FAQ):
        b.button(text=q, callback_data=f"faq:{i}")
    b.button(text="⬅️ Asosiy menyu", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def faq_back() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="⬅️ Savollar ro'yxati", callback_data="faq")
    b.button(text=f"🛒 Sotib olish — {texts.money(PRICE)}", callback_data="buy")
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
    for code, label in texts.REJECT_REASONS.items():
        b.button(text=label, callback_data=f"rs:{order_id}:{code}")
    b.button(text="⬅️ Orqaga", callback_data=f"bk:{order_id}")
    b.adjust(1)
    return b.as_markup()
