import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.types import Message

import config
from database import db
from services.report import parse_report
from services.spend import is_spend_chat, parse_spend
from services.values import format_date, format_money

router = Router(name="cash-group")
log = logging.getLogger(__name__)


def _sent_on(message: Message):
    moment = message.edit_date or message.date
    if moment is None:
        return datetime.now(ZoneInfo("Europe/Moscow")).date()
    return moment.astimezone(ZoneInfo("Europe/Moscow")).date()


async def _save_spend(message: Message) -> None:
    parsed = parse_spend(message.text or message.caption or "", _sent_on(message))
    if parsed is None or message.from_user is None:
        return
    entry_date, amount, note = parsed
    await db.save_safe_spend(message.chat.id, message.message_id, entry_date, amount, note)


async def _warn_mismatch(message: Message, report) -> None:
    if not report.total_mismatch:
        return
    text = (
        f"<b>{format_date(report.entry_date)}</b>\n"
        f"В сообщении итог {format_money(report.total_all)}, "
        f"по строкам {format_money(report.total_all_calc)}: наличные + СБП + терминал факт."
    )
    for admin_id in config.ADMIN_IDS:
        try:
            await message.bot.send_message(admin_id, text)
        except Exception:
            log.warning("Не отправил расхождение %s администратору %s", report.entry_date, admin_id)


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def on_group(message: Message) -> None:
    if is_spend_chat(message.chat.title):
        await _save_spend(message)
        return
    report = parse_report(message.text or message.caption or "")
    if report is None or message.from_user is None:
        return
    if await db.get_group_report(message.chat.id, message.message_id):
        return
    await db.save_group_report(message.chat.id, message.message_id, report)
    await _warn_mismatch(message, report)


@router.edited_message(F.chat.type.in_({"group", "supergroup"}))
async def on_edit(message: Message) -> None:
    if is_spend_chat(message.chat.title):
        await _save_spend(message)
        return
    report = parse_report(message.text or message.caption or "")
    if report is None or message.from_user is None:
        return
    existing = await db.get_group_report(message.chat.id, message.message_id)
    if existing is None:
        await on_group(message)
        return
    await db.replace_group_report(message.chat.id, message.message_id, report)
    await _warn_mismatch(message, report)
