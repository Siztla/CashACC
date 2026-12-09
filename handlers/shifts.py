import asyncio
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message, TelegramObject

import config
from database import db
from keyboards import (
    HOME,
    Act,
    admin_kb,
    admins_kb,
    cancel_kb,
    confirm_kb,
    home_kb,
    me_kb,
    shift_kb,
    shifts_kb,
    skip_kb,
    today_kb,
    void_kb,
)
from services import appscript, sheets
from services.daybook import LINES, sheet_amount
from services.values import closing_balance, format_date, format_money, parse_date, parse_money
from states import Shift
from utils.htmlsafe import esc

router = Router(name="cash-public")
private = Router(name="cash-private")


async def is_admin(user_id: int) -> bool:
    return user_id in await db.get_admin_ids()


class IsAdmin(BaseFilter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and await is_admin(user.id))


private.message.filter(IsAdmin())
private.callback_query.filter(IsAdmin())

HOME_TEXT = (
    "<b>CashACC · PokerSpot</b>\n\n"
    "День пишется в лист «Платежный календарь месяц» только по типам оплаты: наличные, СБП и терминал.\n"
    "Итог выручки считает формула таблицы. Накладные и постоянные траты вносит другой бот."
)


def _person(user) -> str:
    name = " ".join(part for part in (user.first_name or "", user.last_name or "") if part).strip()
    return name or str(user.id)


def _today() -> str:
    return datetime.now(ZoneInfo("Europe/Moscow")).strftime("%Y-%m-%d")


def _summary(data: dict) -> str:
    closing = data["closing"]
    warning = ""
    if closing.startswith("-"):
        warning = "\n\nОстаток получился отрицательным. Проверьте суммы перед записью."
    return (
        "<b>Смена</b>\n\n"
        f"Дата: {esc(format_date(data['shift_date']))}\n"
        f"Смена: {esc(data['shift_name'])}\n"
        f"Сотрудник: {esc(data['employee'])}\n"
        f"Начало: {esc(format_money(data['opening']))}\n"
        f"Наличные: {esc(format_money(data['cash_in']))}\n"
        f"Безнал: {esc(format_money(data['card_in']))}\n"
        f"Инкассация: {esc(format_money(data['collection']))}\n"
        f"Расходы: {esc(format_money(data['expenses']))}\n"
        f"Конец: {esc(format_money(closing))}\n"
        f"Комментарий: {esc(data.get('comment') or '—')}"
        f"{warning}"
    )


def _card(shift: dict) -> str:
    status = "аннулирована" if shift["voided"] else "проведена"
    return (
        f"<b>Смена #{shift['id']}</b> · {esc(status)}\n\n"
        f"Дата: {esc(format_date(shift['shift_date']))}\n"
        f"Смена: {esc(shift['shift_name'])}\n"
        f"Сотрудник: {esc(shift['employee'])}\n"
        f"Начало: {esc(format_money(shift['opening']))}\n"
        f"Наличные: {esc(format_money(shift['cash_in']))}\n"
        f"Безнал: {esc(format_money(shift['card_in']))}\n"
        f"Инкассация: {esc(format_money(shift['collection']))}\n"
        f"Расходы: {esc(format_money(shift['expenses']))}\n"
        f"Конец: {esc(format_money(shift['closing']))}\n"
        f"Комментарий: {esc(shift['comment'] or '—')}"
    )


async def show_home(message: Message, state: FSMContext | None = None) -> None:
    if state is not None:
        await state.clear()
    await message.answer(HOME_TEXT, reply_markup=home_kb())


async def _money_step(message: Message, state: FSMContext, key: str, nxt, prompt: str, markup) -> None:
    value = parse_money(message.text or "")
    if value is None:
        await message.answer("Нужна сумма: 0, 1500 или 1 500,50.")
        return
    await state.update_data(**{key: value})
    await state.set_state(nxt)
    await message.answer(prompt, reply_markup=markup)


@router.message(CommandStart(), F.chat.type == "private")
@router.message(Command("admin"), F.chat.type == "private")
@router.message(F.text == HOME, F.chat.type == "private")
async def start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        await message.answer("CashACC ведёт кассовые смены PokerSpot. Доступ выдаёт администратор.")
        return
    await show_home(message, state)


@private.callback_query(Act.filter(F.a.in_({"home", "cancel"})))
@private.message(Command("cancel"))
async def cancel(event: CallbackQuery | Message, state: FSMContext) -> None:
    message = event.message if isinstance(event, CallbackQuery) else event
    if isinstance(event, CallbackQuery):
        try:
            await event.message.delete()
        except Exception:
            pass
        await event.answer()
    await show_home(message, state)


def _prompt(index: int) -> str:
    line = LINES[index]
    previous = LINES[index - 1].section if index else ""
    head = f"<b>{esc(line.section)}</b>\n\n" if line.section != previous else ""
    kind = "поступление" if line.income else "расход"
    return f"{head}{esc(line.title)} — {kind}.\nСумма или «Пропустить», если по этой строке пусто."


async def _ask_line(message: Message, state: FSMContext, edit: bool = False) -> None:
    data = await state.get_data()
    index = data["index"]
    if index >= len(LINES):
        await _to_confirm(message, state)
        return
    await state.set_state(Shift.amount)
    text = _prompt(index)
    if edit:
        await message.edit_text(text, reply_markup=skip_kb())
    else:
        await message.answer(text, reply_markup=skip_kb())


async def _begin_day(message: Message, state: FSMContext, shift_date: str, edit: bool = False) -> None:
    await state.set_data({"shift_date": shift_date, "index": 0, "amounts": {}})
    await _ask_line(message, state, edit=edit)


@private.callback_query(Act.filter(F.a == "new"))
async def new_shift(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Shift.date)
    await state.set_data({})
    await callback.message.edit_text(
        "Дата дня в календаре. Можно нажать «Сегодня» или написать 03.12.2026.",
        reply_markup=today_kb(),
    )
    await callback.answer()


@private.callback_query(Act.filter(F.a == "today"), Shift.date)
async def today(callback: CallbackQuery, state: FSMContext) -> None:
    await _begin_day(callback.message, state, _today(), edit=True)
    await callback.answer()


@private.message(F.text, Shift.date)
async def shift_date(message: Message, state: FSMContext) -> None:
    parsed = parse_date(message.text or "")
    if parsed is None:
        await message.answer("Дата нужна в виде 03.12.2026.", reply_markup=today_kb())
        return
    await _begin_day(message, state, parsed)


async def _store_amount(message: Message, state: FSMContext, value: str | None) -> None:
    data = await state.get_data()
    index = data["index"]
    amounts = dict(data.get("amounts") or {})
    if value is not None:
        amounts[str(LINES[index].row)] = value
    data["amounts"] = amounts
    data["index"] = index + 1
    await state.set_data(data)
    await _ask_line(message, state)


@private.callback_query(Act.filter(F.a == "skip"), Shift.amount)
async def skip_line(callback: CallbackQuery, state: FSMContext) -> None:
    await _store_amount(callback.message, state, None)
    await callback.answer()


@private.message(F.text, Shift.amount)
async def line_amount(message: Message, state: FSMContext) -> None:
    value = parse_money(message.text or "")
    if value is None:
        await message.answer("Нужна сумма: 1500 или 1 500,50. Пустую строку пропустите кнопкой.")
        return
    await _store_amount(message, state, value)


async def _to_confirm(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    amounts = data.get("amounts") or {}
    if not amounts:
        await state.clear()
        await message.answer("Все строки пропущены, записывать нечего.", reply_markup=home_kb())
        return
    lines = []
    for line in LINES:
        raw = amounts.get(str(line.row))
        if raw is None:
            continue
        sign = "" if line.income else "−"
        lines.append(f"{esc(line.title)}: {sign}{esc(format_money(raw))}")
    text = f"<b>{esc(format_date(data['shift_date']))}</b>\n\n" + "\n".join(lines)
    text += "\n\nИтог выручки таблица посчитает сама."
    await state.set_state(Shift.confirm)
    await message.answer(text, reply_markup=confirm_kb())


@private.callback_query(Act.filter(F.a == "save"), Shift.confirm)
async def save(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    amounts = {int(row): value for row, value in (data.get("amounts") or {}).items()}
    stored = []
    entries = []
    for line in LINES:
        raw = amounts.get(line.row)
        if raw is None:
            continue
        stored.append((line.row, line.title, raw))
        entries.append({"key": line.key, "amount": sheet_amount(line, raw)})
    await db.add_day(data["shift_date"], stored, callback.from_user.id)
    day = datetime.strptime(data["shift_date"], "%Y-%m-%d").date()
    error = await asyncio.to_thread(appscript.post_entries, day, entries)
    await state.clear()
    note = f"\n\n{esc(error)}" if error else "\n\nСуммы записаны в колонку этого дня."
    await callback.message.edit_text(f"День {esc(format_date(data['shift_date']))} сохранён.{note}", reply_markup=home_kb())
    await callback.answer()


@private.callback_query(Act.filter(F.a == "list"))
async def shift_list(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    items = await db.list_shifts()
    text = "<b>Последние смены</b>" if items else "<b>Смен пока нет</b>"
    await callback.message.edit_text(text, reply_markup=shifts_kb(items))
    await callback.answer()


@private.callback_query(Act.filter(F.a == "open"))
async def open_shift(callback: CallbackQuery, callback_data: Act, state: FSMContext) -> None:
    await state.clear()
    shift = await db.get_shift(callback_data.i)
    if shift is None:
        await callback.answer("Смена не найдена", show_alert=True)
        return
    markup = shift_kb(shift["id"]) if not shift["voided"] else home_kb()
    await callback.message.edit_text(_card(shift), reply_markup=markup)
    await callback.answer()


@private.callback_query(Act.filter(F.a == "voidask"))
async def void_ask(callback: CallbackQuery, callback_data: Act) -> None:
    await callback.message.edit_text(
        "Аннулировать смену? Строка в таблице получит статус «аннулирована», из списка пропадёт.",
        reply_markup=void_kb(callback_data.i),
    )
    await callback.answer()


@private.callback_query(Act.filter(F.a == "void"))
async def void(callback: CallbackQuery, callback_data: Act) -> None:
    shift = await db.get_shift(callback_data.i)
    if shift is None:
        await callback.answer("Смена не найдена", show_alert=True)
        return
    await db.void_shift(shift["id"])
    error = await asyncio.to_thread(sheets.update_status, shift["sheet_row"], "аннулирована")
    note = f"\n\n{esc(error)}" if error else ""
    await callback.message.edit_text(f"Смена #{shift['id']} аннулирована.{note}", reply_markup=home_kb())
    await callback.answer()


@private.callback_query(Act.filter(F.a == "admin"))
async def admin(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("<b>Админ-панель CashACC</b>", reply_markup=admin_kb())
    await callback.answer()


@private.callback_query(Act.filter(F.a == "sheet"))
async def sheet(callback: CallbackQuery) -> None:
    error = await asyncio.to_thread(appscript.post_entries, datetime.now(ZoneInfo("Europe/Moscow")).date(), [])
    text = f"Таблица не открылась.\n\n{esc(error)}" if error else "Таблица подключена: Платежный календарь месяц."
    await callback.message.edit_text(text, reply_markup=admin_kb())
    await callback.answer()


@private.callback_query(Act.filter(F.a == "admins"))
async def admins(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    ids = sorted(await db.get_admin_ids())
    body = "\n".join(str(item) for item in ids) or "Список пуст."
    await callback.message.edit_text(f"<b>Администраторы</b>\n\n{body}", reply_markup=admins_kb(ids))
    await callback.answer()


@private.callback_query(Act.filter(F.a == "addadmin"))
async def add_admin(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Shift.admin_id)
    await callback.message.edit_text("Пришлите числовой Telegram ID.", reply_markup=cancel_kb())
    await callback.answer()


@private.message(F.text, Shift.admin_id)
async def on_admin_id(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("Нужен числовой ID.")
        return
    await db.add_admin(int(raw))
    await state.clear()
    ids = sorted(await db.get_admin_ids())
    await message.answer(f"Администратор {raw} добавлен.", reply_markup=admins_kb(ids))


@private.callback_query(Act.filter(F.a == "rm"))
async def remove_admin(callback: CallbackQuery, callback_data: Act) -> None:
    ids = await db.get_admin_ids()
    if callback_data.i not in ids:
        await callback.answer()
        return
    if len(ids) <= 1:
        await callback.answer("Нельзя удалить последнего администратора.", show_alert=True)
        return
    await db.remove_admin(callback_data.i)
    left = sorted(await db.get_admin_ids())
    await callback.message.edit_text("Администратор удалён.", reply_markup=admins_kb(left))
    await callback.answer()


@private.callback_query(Act.filter(F.a == "backup"))
async def backup(callback: CallbackQuery) -> None:
    if not os.path.exists(config.DB_PATH):
        await callback.answer("База ещё не создана.", show_alert=True)
        return
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    await callback.message.answer_document(
        FSInputFile(config.DB_PATH, filename=f"cashacc_{stamp}.db"),
        caption=f"Копия базы CashACC на {stamp}",
    )
    await callback.answer()


@router.callback_query()
async def deny_callback(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await callback.answer()


@router.message(F.chat.type == "private")
async def deny_message(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        await message.answer("Нет доступа к кассе PokerSpot.")
        return
    await show_home(message, state)
