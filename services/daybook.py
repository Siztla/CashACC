"""Строки выручки листа «Платежный календарь месяц».

Накладные и постоянные траты вносит DNBot. Итог выручки в таблице уже формула.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

SHEET_NAME = "Платежный календарь месяц"

_MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}


@dataclass(frozen=True)
class Line:
    row: int
    title: str
    section: str
    income: bool
    key: str


LINES: tuple[Line, ...] = (
    Line(8, "Наличные", "Выручка", True, "cash"),
    Line(9, "СБП", "Выручка", True, "sbp"),
    Line(10, "Терминал", "Выручка", True, "terminal"),
)


def sheet_amount(line: Line, amount: str) -> float:
    value = Decimal(amount)
    if not line.income:
        value = -value
    return float(value.quantize(Decimal("0.01")))


def header_date(value, year_hint: int | None = None) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip().lower().replace("ё", "е")
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    match = re.match(r"(\d{1,2})\s+([а-я]+)", text)
    if not match or match.group(2) not in _MONTHS:
        return None
    year = year_hint or date.today().year
    return date(year, _MONTHS[match.group(2)], int(match.group(1)))


def column_for(header: list, day: date) -> int | None:
    for index, value in enumerate(header, start=1):
        parsed = header_date(value, day.year)
        if parsed == day:
            return index
    for index, value in enumerate(header, start=1):
        parsed = header_date(value, day.year)
        if parsed and parsed.day == day.day and parsed.month == day.month:
            return index
    return None
