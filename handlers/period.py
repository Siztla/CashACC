import calendar
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from database import db
from keyboards import HOME, Act, cancel_kb, period_kb
from services.ko import (
    day_from_report,
    file_name,
    parse_period,
    previous_month,
    summary_text,
    this_month,
    this_week,
    workbook_bytes,
)
from states import Shift
from utils.htmlsafe import esc

router = Router(name="cash-period")


def _today():
    return datetime.now(ZoneInfo("Europe/Moscow")).date()


async def _send(message: Message, start, end) -> None:
    rows = await db.reports_between(start.isoformat(), end.isoformat())
    if not rows:
        await message.answer(
            f"За {esc(start.strftime('%d.%m.%Y'))}–{esc(end.strftime('%d.%m.%Y'))} отчётов нет.",
            reply_markup=period_kb(await db.report_months()),
        )
        return
    days = [day_from_report(row["entry_date"], SimpleNamespace(**row)) for row in rows]
    spends = await db.safe_totals(start.isoformat(), end.isoformat())
    days = [
        replace(day, safe=Decimal(spends[day.day.isoformat()]))
        if day.day.isoformat() in spends
        else day
        for day in days
    ]
    await message.answer(summary_text(start, end, days))
    await message.answer_document(
        BufferedInputFile(workbook_bytes(days, start, end), filename=file_name(start, end)),
        caption="Книга К/О: в строке дня числа, общая выручка, чистая и сдано нал — формулы.",
    )


@router.callback_query(Act.filter(F.a == "period"))
async def ask_period(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    months = await db.report_months()
    if not months:
        text = "Пока нет записанных дней. Когда закрывающий напишет отчёт, его можно будет выгрузить."
    else:
        text = "За какой период выгрузить К/О? Ниже месяцы, которые уже записаны. Свои даты — любой промежуток."
    await callback.message.edit_text(text, reply_markup=period_kb(months))
    await callback.answer()


@router.callback_query(Act.filter(F.a == "pmon"))
async def period_stored_month(callback: CallbackQuery, callback_data: Act, state: FSMContext) -> None:
    await state.clear()
    year, month = divmod(callback_data.i, 100)
    if not 1 <= month <= 12:
        await callback.answer("Такого месяца нет")
        return
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    await callback.answer()
    await _send(callback.message, start, end)


@router.callback_query(Act.filter(F.a == "pmonth"))
async def period_month(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    start, end = this_month(_today())
    await callback.answer()
    await _send(callback.message, start, end)


@router.callback_query(Act.filter(F.a == "pprev"))
async def period_prev(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    start, end = previous_month(_today())
    await callback.answer()
    await _send(callback.message, start, end)


@router.callback_query(Act.filter(F.a == "pweek"))
async def period_week(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    start, end = this_week(_today())
    await callback.answer()
    await _send(callback.message, start, end)


@router.callback_query(Act.filter(F.a == "pcustom"))
async def period_custom(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Shift.period)
    await callback.message.edit_text(
        "Напишите одну дату или две через пробел: 01.12.2026 15.12.2026.",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(F.text, Shift.period)
async def period_dates(message: Message, state: FSMContext) -> None:
    if (message.text or "").strip() == HOME:
        from handlers.shifts import show_home

        await show_home(message, state)
        return
    bounds = parse_period(message.text or "")
    if bounds is None:
        await message.answer("Нужны даты в виде 01.12.2026 или 01.12.2026 15.12.2026.", reply_markup=cancel_kb())
        return
    await state.clear()
    await _send(message, *bounds)
