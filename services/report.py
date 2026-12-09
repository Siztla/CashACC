"""Разбор кассового отчёта из группы «Кассовые отчеты»."""

from __future__ import annotations

import re
from dataclasses import dataclass

from services.values import parse_date, parse_money

_DATE = re.compile(r"дата\s*:\s*(\d{1,2}[./]\d{1,2}[./]\d{2,4})", re.IGNORECASE)
_CASH = re.compile(
    r"(?<!итого )наличные\s*:\s*(\d[\d\s\u00a0]*(?:[.,]\d{1,2})?)",
    re.IGNORECASE,
)
_TERMINAL = re.compile(
    r"терминал\s*:\s*(\d[\d\s\u00a0]*(?:[.,]\d{1,2})?)",
    re.IGNORECASE,
)
_SBP = re.compile(
    r"(?:приложение\s*\(\s*сбп\s*\)|сбп)\s*:\s*(\d[\d\s\u00a0]*(?:[.,]\d{1,2})?)",
    re.IGNORECASE,
)
_PERSON = re.compile(r"ответственный\s*:\s*([A-Za-zА-Яа-яЁё \-]+)", re.IGNORECASE)


@dataclass(frozen=True)
class CashReport:
    entry_date: str
    cash: str | None
    sbp: str | None
    terminal: str | None
    responsible: str


def _money(match: re.Match[str] | None) -> str | None:
    if match is None:
        return None
    return parse_money(match.group(1))


def parse_report(text: str) -> CashReport | None:
    source = (text or "").replace("ё", "е")
    found = _DATE.search(source)
    if found is None:
        return None
    entry_date = parse_date(found.group(1))
    if entry_date is None:
        return None
    cash = _money(_CASH.search(source))
    sbp = _money(_SBP.search(source))
    terminal = _money(_TERMINAL.search(source))
    if cash is None and sbp is None and terminal is None:
        return None
    person = _PERSON.search(source)
    responsible = " ".join(person.group(1).split()) if person else ""
    return CashReport(entry_date, cash, sbp, terminal, responsible)
