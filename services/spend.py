"""Траты из группы «Траты наличные»: это расход сейфа, не касса."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from services.report import _sum_amounts

_DATE = re.compile(r"^\s*(\d{1,2})[.](\d{1,2})(?:[.](\d{2,4}))?")


def is_spend_chat(title: str | None) -> bool:
    folded = (title or "").casefold().replace("ё", "е")
    return "траты наличные" in folded


def parse_spend(text: str, sent_on: date) -> tuple[str, str, str] | None:
    """Дата ISO, сумма и комментарий. Дата в начале сообщения важнее дня отправки."""
    raw = (text or "").strip()
    if not raw:
        return None
    entry = sent_on
    body = raw
    match = _DATE.match(raw)
    if match:
        day = int(match.group(1))
        month = int(match.group(2))
        year_raw = match.group(3)
        rest = raw[match.end():]
        year = sent_on.year
        if year_raw and len(year_raw) >= 2 and int(year_raw) >= 2000:
            year = int(year_raw) if len(year_raw) == 4 else 2000 + int(year_raw)
        elif year_raw:
            rest = f"{year_raw}{rest}"
        try:
            entry = date(year, month, day)
        except ValueError:
            entry = sent_on
            rest = raw
        body = rest
    amount, note = _sum_amounts(body)
    if amount is None:
        return None
    total = abs(Decimal(amount))
    if total == 0:
        return None
    return entry.isoformat(), format(total, "f"), note
