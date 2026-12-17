import html

from config import (
    ADMIN_USERNAME, BOOK_TITLE, CARD_NUMBER, CARD_OWNER,
    CHANNEL_USERNAME, OLD_PRICE, PRICE,
)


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
