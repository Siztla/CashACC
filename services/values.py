import re
from datetime import datetime
from decimal import Decimal, InvalidOperation


def parse_money(raw: str) -> str | None:
    if raw is None:
        return None
    text = raw.strip().lower().replace("\u00a0", "").replace(" ", "")
    for token in ("₽", "руб.", "руб", "р."):
        text = text.replace(token, "")
    text = text.strip()
    if not text or not re.fullmatch(r"[\d\.,]+", text):
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    elif text.count(".") == 1:
        left, right = text.split(".")
        if len(right) == 3:
            text = left + right
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if value < 0 or value > Decimal("1000000000"):
        return None
    return format(value.quantize(Decimal("0.01")), "f")


def format_money(value: str) -> str:
    if not value:
        return "—"
    amount = Decimal(value)
    sign = "−" if amount < 0 else ""
    whole, frac = f"{abs(amount):.2f}".split(".")
    groups = []
    while whole:
        groups.append(whole[-3:])
        whole = whole[:-3]
    return f"{sign}{' '.join(reversed(groups))},{frac} ₽"


def parse_date(raw: str) -> str | None:
    match = re.fullmatch(r"(\d{1,2})[./](\d{1,2})[./](\d{2,4})", (raw or "").strip())
    if not match:
        return None
    day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if year < 100:
        year += 2000
    try:
        return datetime(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return None


def format_date(iso: str) -> str:
    if not iso:
        return "—"
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return iso


def closing_balance(opening: str, cash_in: str, collection: str, expenses: str) -> str:
    total = Decimal(opening) + Decimal(cash_in) - Decimal(collection) - Decimal(expenses)
    return format(total.quantize(Decimal("0.01")), "f")
