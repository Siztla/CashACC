import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def _clean(value: str) -> str:
    value = (value or "").strip().strip("\"'").strip()
    return "".join(ch for ch in value if ch.isprintable() and not ch.isspace())


def _path(value: str, default: str) -> str:
    raw = (value or default).strip() or default
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    return str(path)


BOT_TOKEN = _clean(os.getenv("BOT_TOKEN", ""))
ADMIN_IDS: set[int] = {
    int(part.strip())
    for part in os.getenv("ADMIN_IDS", "").split(",")
    if part.strip().isdigit()
}
DB_PATH = _path(os.getenv("DB_PATH", ""), "data/cash.db")
SHEET_ID = os.getenv("GOOGLE_SHEETS_ID", "").strip() or "13FcTX1GIxy8twENX_6Lpi70GkVtwK8IKSlkWKr3kmcE"
GOOGLE_SA_FILE = _path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", ""), "secrets/service-account.json")
SHEETS_WEBHOOK_URL = os.getenv("SHEETS_WEBHOOK_URL", "").strip() or (
    "https://script.google.com/macros/s/"
    "AKfycbx6WaKa25R_EySZAvuOZUx8EWn2kOrOle0Ew9mbn0fupvxlSRM2HeuNn0s1vRlMGnleGQ/exec"
)
SHEETS_WEBHOOK_SECRET = os.getenv("SHEETS_WEBHOOK_SECRET", "").strip()


def masked_token() -> str:
    if not BOT_TOKEN:
        return "<пусто>"
    bot_id, _, secret = BOT_TOKEN.partition(":")
    tail = secret[-4:] if len(secret) >= 4 else "?"
    return f"{bot_id}:…{tail} (длина {len(BOT_TOKEN)})"
