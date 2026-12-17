# GymLife Kitob Sotuvchi Bot (@gymlifeuz_bot)

Telegram orqali PDF kitob sotadigan bot: kitob haqida, narx (eski va yangi), FAQ, namuna kanal,
karta orqali to'lov, chek screenshotini admin tasdiqlashi/rad etishi va kitobni avtomatik yuborish.

## Fayllar
| Fayl | Vazifasi |
|---|---|
| `bot.py` | Asosiy bot (mijoz + admin) |
| `texts.py` | Barcha matnlar, FAQ — shu yerda tahrirlang |
| `keyboards.py` | Tugmalar |
| `database.py` | SQLite baza (foydalanuvchi, buyurtma) |
| `config.py` | Sozlamalar (env o'zgaruvchilardan) |
| `book/GymLife_100_Mashq.pdf` | Sotiladigan kitob |

## 1. Oldindan tayyorlang
1. **BOT_TOKEN** — @BotFather → `/mybots` → @gymlifeuz_bot → API Token.
2. **ADMIN_IDS** — admin akkauntidan @userinfobot ga `/start` yozing, chiqqan raqam (Id) kerak.
   Admin ham botga kamida bir marta `/start` bosgan bo'lishi shart, aks holda bot unga xabar yubora olmaydi.

## 2. GitHub
```bash
git init
git add .
git commit -m "GymLife bot"
git branch -M main
git remote add origin https://github.com/USERNAME/gymlife-bot.git
git push -u origin main
```
⚠️ `.env` faylini va tokenni GitHub'ga yuklamang (`.gitignore` buni oldini oladi).
Kitob PDF (≈5.6 MB) repoda bo'lishi kerak, shuning uchun repo **Private** bo'lgani yaxshi.

## 3. Railway
1. railway.app → **New Project** → **Deploy from GitHub repo** → shu reponi tanlang.
2. **Variables** bo'limiga qo'shing:
   - `BOT_TOKEN` = (BotFather tokeni)
   - `ADMIN_IDS` = (admin ID, masalan `123456789`)
   - ixtiyoriy: `CARD_NUMBER`, `CARD_OWNER`, `PRICE`, `OLD_PRICE` (`.env.example` ga qarang)
3. **MUHIM — bazani saqlash:** Service → **Volumes** → New Volume → Mount path: `/data`.
   Keyin Variables'ga `DB_PATH` = `/data/gymlife.db` qo'shing.
   Volume bo'lmasa har deploydan keyin baza o'chadi (kim sotib olgani yo'qoladi).
4. Deploy tugagach Logs'da `Bot ishga tushdi: @gymlifeuz_bot` chiqishi kerak.

> Bot **polling** rejimida ishlaydi — domen, port yoki webhook kerak emas.
> Faqat **bitta** nusxa ishlasin (ikkita joyda bir xil token bilan ishga tushirmang).

## 4. Sinab ko'ring
1. Botga `/start` → «Sotib olish» → kartani ko'ring.
2. Istalgan rasm yuboring → adminga chek keladi (✅ Tasdiqlash / ❌ Rad etish).
3. Tasdiqlang → mijozga kitob keladi.

## Admin buyruqlari
- `/admin` — yordam
- `/stats` — foydalanuvchi, sotuv, tushum
- `/pending` — kutayotgan cheklar
- `/grant USER_ID` — to'lovni boshqa yo'l bilan olgan mijozga qo'lda kitob yuborish
- `/broadcast matn` — hamma foydalanuvchilarga xabar (yoki biror xabarga reply qilib `/broadcast`)

## Eslatma
- Narx/karta o'zgarsa — Railway Variables'dan o'zgartiring, kodni tahrirlash shart emas.
- Kitobni yangilasangiz, `book/` ichidagi PDF ni almashtiring va Railway Variables'ga yoki bazaga
  eski `book_file_id` qolmasligi uchun bazani tozalang (yoki fayl nomini o'zgartirmay, `/grant` bilan sinab ko'ring).
