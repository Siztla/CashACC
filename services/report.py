"""Разбор кассового отчёта: бланк, как его пишет персонал."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from services.values import format_money, parse_date, parse_money

_LABEL = re.compile(
    r"(?=(?:итого\s+наличные|итого\s+общее|отложенные\s+оплаты|представительские\s+столы|"
    r"расход\s+касса|расход\s+сейф|внесение(?:\s+размена(?:\s+в\s+кассу)?)?|прочий\s+приход|"
    r"приложение\s*\(\s*сбп\s*\)|комплименты|ответственный|"
    r"(?<!итого\s)наличные|терминал|(?<![а-яa-z])дата|(?<![а-яa-z])сбп)\s*:)",
    re.IGNORECASE,
)
_FIELD = re.compile(r"^\s*(.+?)\s*:\s*(.*)$")
_LABELS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("total_cash", re.compile(r"итого\s+наличные", re.IGNORECASE)),
    ("total_all", re.compile(r"итого\s+общее", re.IGNORECASE)),
    ("expense_cash", re.compile(r"расход\s+касса", re.IGNORECASE)),
    ("expense_safe", re.compile(r"расход\s+сейф", re.IGNORECASE)),
    ("deferred", re.compile(r"отложенные\s+оплаты", re.IGNORECASE)),
    ("tables", re.compile(r"представительские\s+столы", re.IGNORECASE)),
    ("compliments", re.compile(r"комплименты", re.IGNORECASE)),
    ("sbp", re.compile(r"приложение\s*\(\s*сбп\s*\)|(?<![а-яa-z])сбп", re.IGNORECASE)),
    ("terminal", re.compile(r"терминал", re.IGNORECASE)),
    ("cash", re.compile(r"наличные", re.IGNORECASE)),
    ("date", re.compile(r"дата", re.IGNORECASE)),
    ("other", re.compile(r"внесение(?:\s+размена(?:\s+в\s+кассу)?)?|прочий\s+приход", re.IGNORECASE)),
    ("responsible", re.compile(r"ответственный", re.IGNORECASE)),
)
_NUMBER = re.compile(r"-?\d[\d\s\u00a0]*(?:[.,]\d{1,2})?")


@dataclass(frozen=True)
class CashReport:
    entry_date: str
    cash: str | None
    terminal: str | None
    terminal_app: str | None
    sbp: str | None
    deferred: str | None
    tables: str | None
    compliments: str | None
    expense_cash: str | None
    expense_cash_note: str
    expense_safe: str | None
    expense_safe_note: str
    total_cash: str | None
    total_cash_note: str
    total_cash_typed: bool
    total_all: str | None
    total_all_typed: bool
    total_all_calc: str
    responsible: str
    other: str | None = None

    @property
    def total_mismatch(self) -> bool:
        return bool(self.total_all_typed and self.total_all != self.total_all_calc)


def report_template(day: date) -> str:
    """Бланк день в день как в группе «Кассовые отчеты»."""
    return (
        f"Дата: {day.strftime('%d.%m.%Y')}\n"
        "Наличные: \n"
        "Терминал: \n"
        "Приложение(СБП): \n"
        "Отложенные оплаты: \n"
        "\n"
        "Представительские столы: \n"
        "Комплименты: \n"
        "\n"
        "Расход Касса: \n"
        "Расход сейф: \n"
        "\n"
        "\n"
        "Итого наличные: \n"
        "Итого общее: \n"
        "\n"
        "Ответственный: "
    )


def _kind(title: str) -> str | None:
    for key, pattern in _LABELS:
        if pattern.fullmatch(title.strip()):
            return key
    return None


def _fields(text: str) -> dict[str, str]:
    source = _LABEL.sub("\n", (text or "").replace("ё", "е"))
    found: dict[str, str] = {}
    current: str | None = None
    for raw in source.splitlines():
        line = raw.strip()
        if not line:
            current = None
            continue
        matched = _FIELD.match(line)
        kind = _kind(matched.group(1)) if matched else None
        if kind:
            current = kind
            found[kind] = matched.group(2).strip()
            continue
        if current:
            found[current] = f"{found.get(current, '')} {line}".strip()
    return found


def _signed(chunk: str) -> tuple[str | None, str]:
    match = _NUMBER.search(chunk.replace("−", "-").replace("–", "-"))
    if match is None:
        return None, " ".join(chunk.split())
    raw = match.group(0).replace("\u00a0", "").replace(" ", "")
    negative = raw.startswith("-")
    value = parse_money(raw[1:] if negative else raw)
    if value is None:
        return None, " ".join(chunk.split())
    if negative:
        value = format(-Decimal(value), "f")
    note = f"{chunk[:match.start()]} {chunk[match.end():]}"
    note = " ".join(note.replace("/", " ").split())
    return value, note


def _sum_amounts(chunk: str) -> tuple[str | None, str]:
    total = Decimal("0")
    found = False
    source = chunk.replace("−", "-").replace("–", "-")
    pattern = re.compile(
        r"-?\d[\d\s\u00a0]*(?:[.,]\d{1,2})?(?:[кk](?![а-яa-z])|\s+[кk](?![а-яa-z]))?",
        re.IGNORECASE,
    )
    note = source
    for match in pattern.finditer(source):
        raw = match.group(0).replace(" ", "").replace("\u00a0", "")
        kilo = raw[-1:].lower() in {"к", "k"}
        if kilo:
            raw = raw[:-1]
        negative = raw.startswith("-")
        value = parse_money(raw[1:] if negative else raw)
        if value is None:
            continue
        amount = Decimal(value)
        if kilo:
            amount *= 1000
        if negative:
            amount = -amount
        total += amount
        found = True
        note = note.replace(match.group(0), " ", 1)
    if not found:
        return None, " ".join(chunk.split())
    return format(total.quantize(Decimal("0.01")), "f"), " ".join(note.split())


def _entry_date(raw: str) -> str | None:
    parsed = parse_date(raw)
    if parsed:
        return parsed
    short = re.fullmatch(r"(\d{1,2})[./](\d{1,2})", (raw or "").strip())
    if short is None:
        return None
    return parse_date(f"{short.group(1)}.{short.group(2)}.2026")


def _terminal(chunk: str) -> tuple[str | None, str | None]:
    numbers = []
    for match in _NUMBER.finditer(chunk.replace("−", "-")):
        raw = match.group(0).replace("\u00a0", "").replace(" ", "").lstrip("-")
        value = parse_money(raw)
        if value is not None:
            numbers.append(value)
    fact = numbers[0] if numbers else None
    app = numbers[1] if len(numbers) > 1 else None
    return fact, app


def _sum(parts: list[str | None]) -> str:
    total = sum((Decimal(part) for part in parts if part), Decimal("0"))
    return format(total.quantize(Decimal("0.01")), "f")


def parse_report(text: str) -> CashReport | None:
    found = _fields(text)
    entry_date = _entry_date(found.get("date", ""))
    if entry_date is None:
        return None
    cash, _cash_note = _signed(found.get("cash", ""))
    terminal, terminal_app = _terminal(found.get("terminal", ""))
    sbp, _sbp_note = _signed(found.get("sbp", ""))
    deferred, _deferred_note = _signed(found.get("deferred", ""))
    tables, _tables_note = _signed(found.get("tables", ""))
    compliments, _compliments_note = _signed(found.get("compliments", ""))
    expense_cash, expense_cash_note = _sum_amounts(found.get("expense_cash", ""))
    expense_safe, expense_safe_note = _sum_amounts(found.get("expense_safe", ""))
    other, _other_note = _signed(found.get("other", ""))
    typed_cash, total_cash_note = _signed(found.get("total_cash", ""))
    typed_all, _total_all_note = _signed(found.get("total_all", ""))
    amounts = (cash, terminal, sbp, deferred, tables, compliments, expense_cash, expense_safe)
    if all(item is None for item in amounts):
        return None
    # Общая выручка книги К/О: наличные + СБП + терминал (приложение) + прочий приход.
    # Отложенные и комплименты в эту сумму не входят.
    total_all_calc = _sum([cash, terminal_app or terminal, sbp])
    responsible = " ".join(found.get("responsible", "").split())
    return CashReport(
        entry_date=entry_date,
        cash=cash,
        terminal=terminal,
        terminal_app=terminal_app,
        sbp=sbp,
        deferred=deferred,
        tables=tables,
        compliments=compliments,
        expense_cash=expense_cash,
        expense_cash_note=expense_cash_note,
        expense_safe=expense_safe,
        expense_safe_note=expense_safe_note,
        total_cash=typed_cash if typed_cash is not None else cash,
        total_cash_note=total_cash_note,
        total_cash_typed=typed_cash is not None,
        total_all=typed_all if typed_all is not None else total_all_calc,
        total_all_typed=typed_all is not None,
        total_all_calc=total_all_calc,
        responsible=responsible,
        other=other,
    )


def calendar_changes(report, previous=None) -> list[tuple[str, str]]:
    """На сколько изменить календарь, чтобы в ячейках остались суммы последнего сообщения."""
    changes = []
    for key in ("cash", "sbp", "terminal"):
        current = Decimal(getattr(report, key) or "0")
        earlier = Decimal(getattr(previous, key) or "0") if previous is not None else Decimal("0")
        diff = (current - earlier).quantize(Decimal("0.01"))
        if diff != 0:
            changes.append((key, format(diff, "f")))
    return changes


def preview_lines(report: CashReport) -> list[str]:
    rows: list[str] = []

    def add(title: str, amount: str | None, note: str = "") -> None:
        if amount is None and not note:
            return
        shown = format_money(amount) if amount is not None else "не указано"
        if note:
            shown = f"{shown} — {note}"
        rows.append(f"{title}: {shown}")

    add("Наличные", report.cash)
    add("Терминал, факт", report.terminal)
    if report.terminal_app:
        add("Терминал, приложение", report.terminal_app)
    add("СБП", report.sbp)
    add("Отложенные оплаты", report.deferred)
    add("Представительские столы", report.tables)
    add("Комплименты", report.compliments)
    add("Расход касса", report.expense_cash, report.expense_cash_note)
    add("Расход сейф", report.expense_safe, report.expense_safe_note)
    cash_title = "Итого наличные" if report.total_cash_typed else "Итого наличные (из строки наличных)"
    add(cash_title, report.total_cash, report.total_cash_note)
    all_title = "Итого общее" if report.total_all_typed else "Итого общее (посчитано)"
    add(all_title, report.total_all)
    if report.total_mismatch:
        rows.append(f"По строкам итог общее: {format_money(report.total_all_calc)}")
    if report.responsible:
        rows.append(f"Ответственный: {report.responsible}")
    return rows
