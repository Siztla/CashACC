from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

HOME = "Главное меню"


class Act(CallbackData, prefix="c"):
    a: str
    i: int = 0


def clip(text: str) -> str:
    text = " ".join((text or "").split())
    return text[:60] or "смена"


def home_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Записать день", callback_data=Act(a="new"))
    builder.button(text="Последние смены", callback_data=Act(a="list"))
    builder.button(text="Админ-панель", callback_data=Act(a="admin"))
    builder.adjust(1)
    return builder.as_markup()


def cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Отмена", callback_data=Act(a="cancel"))
    return builder.as_markup()


def today_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Сегодня", callback_data=Act(a="today"))
    builder.button(text="Отмена", callback_data=Act(a="cancel"))
    builder.adjust(1)
    return builder.as_markup()


def me_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Это я", callback_data=Act(a="me"))
    builder.button(text="Отмена", callback_data=Act(a="cancel"))
    builder.adjust(1)
    return builder.as_markup()


def skip_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Пропустить", callback_data=Act(a="skip"))
    builder.button(text="Отмена", callback_data=Act(a="cancel"))
    builder.adjust(1)
    return builder.as_markup()


def confirm_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Записать в таблицу", callback_data=Act(a="save"))
    builder.button(text="Отмена", callback_data=Act(a="cancel"))
    builder.adjust(1)
    return builder.as_markup()


def shifts_kb(shifts: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for shift in shifts:
        builder.button(
            text=clip(f"{shift['shift_date'][8:10]}.{shift['shift_date'][5:7]} {shift['shift_name']}"),
            callback_data=Act(a="open", i=shift["id"]),
        )
    builder.adjust(1)
    builder.button(text="В меню", callback_data=Act(a="home"))
    return builder.as_markup()


def shift_kb(shift_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Аннулировать", callback_data=Act(a="voidask", i=shift_id))
    builder.button(text="К списку", callback_data=Act(a="list"))
    builder.adjust(1)
    return builder.as_markup()


def void_kb(shift_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Да, аннулировать", callback_data=Act(a="void", i=shift_id))
    builder.button(text="Назад", callback_data=Act(a="open", i=shift_id))
    builder.adjust(1)
    return builder.as_markup()


def admin_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Проверить таблицу", callback_data=Act(a="sheet"))
    builder.button(text="Администраторы", callback_data=Act(a="admins"))
    builder.button(text="Резервная копия", callback_data=Act(a="backup"))
    builder.button(text="В меню", callback_data=Act(a="home"))
    builder.adjust(1)
    return builder.as_markup()


def admins_kb(ids: list[int]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for admin_id in ids:
        builder.button(text=f"Убрать {admin_id}", callback_data=Act(a="rm", i=admin_id))
    builder.adjust(1)
    builder.button(text="Добавить ID", callback_data=Act(a="addadmin"))
    builder.button(text="В админку", callback_data=Act(a="admin"))
    return builder.as_markup()
