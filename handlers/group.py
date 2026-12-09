import asyncio
from datetime import datetime

from aiogram import F, Router
from aiogram.types import Message

from database import db
from services import appscript
from services.daybook import LINES, sheet_amount
from services.report import parse_report
from services.values import format_date, format_money
from utils.htmlsafe import esc

router = Router(name="cash-group")


def _lines(report) -> list[tuple[int, str, str]]:
    values = {"cash": report.cash, "sbp": report.sbp, "terminal": report.terminal}
    rows = []
    for line in LINES:
        raw = values.get(line.key)
        if raw is None:
            continue
        rows.append((line.row, line.title, raw))
    return rows


def _reply(report, error: str | None) -> str:
    parts = [f"<b>{esc(format_date(report.entry_date))}</b>"]
    labels = (("cash", "Наличные"), ("sbp", "СБП"), ("terminal", "Терминал"))
    for key, title in labels:
        raw = getattr(report, key)
        if raw is None:
            continue
        note = " (факт)" if key == "terminal" else ""
        parts.append(f"{title}{note}: {esc(format_money(raw))}")
    if report.responsible:
        parts.append(f"Ответственный: {esc(report.responsible)}")
    if error:
        parts.append(esc(error))
    else:
        parts.append("Суммы добавлены в календарь.")
    return "\n".join(parts)


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def on_group(message: Message) -> None:
    report = parse_report(message.text or message.caption or "")
    if report is None or message.from_user is None:
        return
    if not await db.save_group_report(
        message.chat.id,
        message.message_id,
        report.entry_date,
        report.cash,
        report.sbp,
        report.terminal,
        report.responsible,
    ):
        return
    rows = _lines(report)
    await db.add_day(report.entry_date, rows, message.from_user.id)
    day = datetime.strptime(report.entry_date, "%Y-%m-%d").date()
    entries = [
        {"key": line.key, "amount": sheet_amount(line, raw)}
        for line in LINES
        for _, title, raw in rows
        if title == line.title
    ]
    error = await asyncio.to_thread(appscript.post_entries, day, entries)
    await message.reply(_reply(report, error))
