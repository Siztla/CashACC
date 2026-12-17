from aiogram import F, Router
from aiogram.types import Message

from database import db
from services.report import parse_report

router = Router(name="cash-group")


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def on_group(message: Message) -> None:
    report = parse_report(message.text or message.caption or "")
    if report is None or message.from_user is None:
        return
    if await db.get_group_report(message.chat.id, message.message_id):
        return
    await db.save_group_report(message.chat.id, message.message_id, report)


@router.edited_message(F.chat.type.in_({"group", "supergroup"}))
async def on_edit(message: Message) -> None:
    report = parse_report(message.text or message.caption or "")
    if report is None or message.from_user is None:
        return
    existing = await db.get_group_report(message.chat.id, message.message_id)
    if existing is None:
        await on_group(message)
        return
    await db.replace_group_report(message.chat.id, message.message_id, report)
