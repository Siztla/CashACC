"""Строки листа «Платежный календарь месяц», которые заполняет человек.

Итоги, остаток на начало и остаток на конец в таблице уже формулы.
Расход в ячейку пишется со знаком минус: формула дня складывает все группы.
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


LINES: tuple[Line, ...] = (
    Line(7, "Нал", "Выручка", True),
    Line(8, "Безнал", "Выручка", True),
    Line(13, "Зарплаты", "Постоянные расходы", False),
    Line(14, "Аренда", "Постоянные расходы", False),
    Line(15, "Налоги УСН", "Постоянные расходы", False),
    Line(16, "Налоги ФОТ", "Постоянные расходы", False),
    Line(17, "Авторские права", "Постоянные расходы", False),
    Line(20, "Свет", "Коммуналка", False),
    Line(21, "Вода", "Коммуналка", False),
    Line(24, "Собственник", "Поставщики бар ИП", False),
    Line(25, "Комплекс бар (сиропы)", "Поставщики бар ИП", False),
    Line(26, "Пивник", "Поставщики бар ИП", False),
    Line(27, "Вина", "Поставщики бар ИП", False),
    Line(28, "Чай и кофе", "Поставщики бар ИП", False),
    Line(31, "Алкоголь 1", "Поставщики бар ООО", False),
    Line(32, "Алкоголь 2", "Поставщики бар ООО", False),
    Line(33, "Алкоголь 3", "Поставщики бар ООО", False),
    Line(36, "Мясо", "Поставщики кухня", False),
    Line(37, "Мясо 2", "Поставщики кухня", False),
    Line(38, "Овощи", "Поставщики кухня", False),
    Line(39, "Овощи 2", "Поставщики кухня", False),
    Line(40, "Хлеб", "Поставщики кухня", False),
    Line(41, "Ещё поставщик", "Поставщики кухня", False),
    Line(42, "И ещё один", "Поставщики кухня", False),
    Line(43, "И на всякий ещё один", "Поставщики кухня", False),
    Line(46, "Прочий расход ИП 1", "Прочие расходы ИП", False),
    Line(47, "Прочий расход ИП 2", "Прочие расходы ИП", False),
    Line(49, "Прочий расход ООО", "Прочие расходы ООО", False),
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
