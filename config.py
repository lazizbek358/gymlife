import os
import re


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

PRICE = int(os.getenv("PRICE", "29999"))
OLD_PRICE = int(os.getenv("OLD_PRICE", "49999"))

CARD_NUMBER = re.sub(r"\D", "", os.getenv("CARD_NUMBER", "4073420085980088"))
CARD_OWNER = os.getenv("CARD_OWNER", "Imomaliev Lazizbek")

DB_PATH = os.getenv("DB_PATH", "data/gymlife.db")
PROTECT_CONTENT = _bool(os.getenv("PROTECT_CONTENT", "false"))
