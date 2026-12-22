"""Отчёт К/О за период: колонки и формулы листа «К_О»."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from services.values import format_date, format_money, parse_date

_ZERO = Decimal("0.00")
HEADERS = (
    "Дата",
    "Наличные",
    "СБП",
    "Терминал",
    "Неплательщики",
    "Комплимент",
    "Прочий приход",
    "Общая выручка",
    "Расходы Касса",
    "Чистая выручка",
    "Сдано нал",
)


def _money(value: str | None) -> Decimal:
    if not value:
        return _ZERO
    return Decimal(value).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class KoDay:
    day: date
    cash: Decimal
    sbp: Decimal
    terminal: Decimal
    debtors: Decimal
    compliment: Decimal
    other: Decimal
    expense: Decimal
    safe: Decimal = _ZERO
    handed_amount: Decimal | None = None

    @property
    def gross(self) -> Decimal:
        """Общая выручка = наличные + СБП + терминал + прочий приход."""
        return self.cash + self.sbp + self.terminal + self.other

    @property
    def net(self) -> Decimal:
        """Чистая выручка = общая выручка − расходы кассы."""
        return self.gross - self.expense

    @property
    def handed(self) -> Decimal:
        """Сдано нал: число из «Итого наличные», иначе наличные − расходы кассы."""
        if self.handed_amount is not None:
            return self.handed_amount
        return self.cash - self.expense


def day_from_report(entry_date: str, report) -> KoDay:
    terminal = _money(getattr(report, "terminal", None))
    typed = getattr(report, "total_cash_typed", None)
    handed_amount = None
    if typed in (1, True, "1") and getattr(report, "total_cash", None) is not None:
        handed_amount = Decimal(str(report.total_cash)).quantize(Decimal("0.01"))
    return KoDay(
        day=date.fromisoformat(entry_date),
        cash=_money(getattr(report, "cash", None)),
        sbp=_money(getattr(report, "sbp", None)),
        terminal=terminal,
        debtors=_money(getattr(report, "deferred", None)),
        compliment=_money(getattr(report, "compliments", None)),
        other=_money(
            getattr(report, "other", None)
            if getattr(report, "other", None) is not None
            else getattr(report, "other_income", None)
        ),
        expense=abs(_money(getattr(report, "expense_cash", None))),
        safe=abs(_money(getattr(report, "expense_safe", None))),
        handed_amount=handed_amount,
    )


def period_total(days: list[KoDay]) -> KoDay:
    anchor = days[0].day if days else date.today()
    return KoDay(
        day=anchor,
        cash=sum((item.cash for item in days), _ZERO),
        sbp=sum((item.sbp for item in days), _ZERO),
        terminal=sum((item.terminal for item in days), _ZERO),
        debtors=sum((item.debtors for item in days), _ZERO),
        compliment=sum((item.compliment for item in days), _ZERO),
        other=sum((item.other for item in days), _ZERO),
        expense=sum((item.expense for item in days), _ZERO),
        safe=sum((item.safe for item in days), _ZERO),
        handed_amount=sum((item.handed for item in days), _ZERO),
    )


def this_month(today: date) -> tuple[date, date]:
    return date(today.year, today.month, 1), today


def previous_month(today: date) -> tuple[date, date]:
    first = date(today.year, today.month, 1)
    last_prev = first - timedelta(days=1)
    return date(last_prev.year, last_prev.month, 1), last_prev


def this_week(today: date) -> tuple[date, date]:
    return today - timedelta(days=today.weekday()), today


def parse_period(text: str) -> tuple[date, date] | None:
    found = re.findall(r"\d{1,2}[./]\d{1,2}[./]\d{2,4}", text or "")
    parsed = [parse_date(item) for item in found[:2]]
    if not parsed or parsed[0] is None:
        return None
    start = date.fromisoformat(parsed[0])
    if len(parsed) == 1 or parsed[1] is None:
        return start, start
    end = date.fromisoformat(parsed[1])
    if end < start:
        start, end = end, start
    return start, end


def summary_text(start: date, end: date, days: list[KoDay]) -> str:
    total = period_total(days)
    title = format_date(start.isoformat())
    if end != start:
        title = f"{title}–{format_date(end.isoformat())}"
    rows = (
        ("Наличные", total.cash),
        ("СБП", total.sbp),
        ("Терминал", total.terminal),
        ("Неплательщики", total.debtors),
        ("Комплимент", total.compliment),
        ("Прочий приход", total.other),
        ("Общая выручка", total.gross),
        ("Расходы касса", total.expense),
        ("Чистая выручка", total.net),
        ("Сдано нал", total.handed),
        ("Расход сейф", total.safe),
    )
    body = "\n".join(f"{name}: {format_money(format(value, 'f'))}" for name, value in rows)
    return f"<b>К/О {title}</b>\nДней с отчётом: {len(days)}\n\n{body}"


def _slots(days: list[KoDay], start: date | None, end: date | None) -> list[tuple[date, KoDay | None]]:
    by_day = {item.day: item for item in days}
    if start is None or end is None:
        return [(item.day, item) for item in days]
    slots = []
    cursor = start
    while cursor <= end:
        slots.append((cursor, by_day.get(cursor)))
        cursor += timedelta(days=1)
    return slots


def workbook_bytes(days: list[KoDay], start: date | None = None, end: date | None = None) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "КО"
    bold = Font(bold=True)
    for column, header in enumerate(HEADERS, start=1):
        cell = sheet.cell(1, column, header)
        cell.font = bold
    slots = _slots(days, start, end)
    for index, (day, item) in enumerate(slots, start=2):
        sheet.cell(index, 1, day)
        sheet.cell(index, 1).number_format = "DD.MM.YYYY"
        if item is not None:
            values = (
                item.cash,
                item.sbp,
                item.terminal,
                item.debtors,
                item.compliment,
                item.other,
                None,
                item.expense,
            )
            for offset, value in enumerate(values, start=2):
                if value is None:
                    continue
                cell = sheet.cell(index, offset, float(value))
                cell.number_format = "#,##0.00"
        sheet.cell(index, 8, f"=SUM(B{index},C{index},D{index},G{index})")
        sheet.cell(index, 10, f"=H{index}-I{index}")
        if item is not None and item.handed_amount is not None:
            cell = sheet.cell(index, 11, float(item.handed_amount))
            cell.number_format = "#,##0.00"
        else:
            sheet.cell(index, 11, f"=B{index}-I{index}")
        for column in (8, 10, 11):
            sheet.cell(index, column).number_format = "#,##0.00"
        if item is not None and item.safe:
            cell = sheet.cell(index, 12, float(item.safe))
            cell.number_format = "#,##0.00"
    sheet.cell(1, 12, "Расход сейф").font = bold
    last = 1 + len(slots)
    total_row = last + 1
    sheet.cell(total_row, 1, "Итого").font = bold
    for column in range(2, 13):
        letter = get_column_letter(column)
        cell = sheet.cell(total_row, column, f"=SUM({letter}2:{letter}{last})")
        cell.font = bold
        cell.number_format = "#,##0.00"
    for column in range(1, 13):
        sheet.column_dimensions[get_column_letter(column)].width = 18
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def file_name(start: date, end: date) -> str:
    stamp = start.strftime("%d.%m.%Y")
    if end != start:
        stamp = f"{stamp}-{end.strftime('%d.%m.%Y')}"
    return f"КО_{stamp}.xlsx"
