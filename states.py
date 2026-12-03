from aiogram.fsm.state import State, StatesGroup


class Shift(StatesGroup):
    date = State()
    amount = State()
    name = State()
    employee = State()
    opening = State()
    cash_in = State()
    card_in = State()
    collection = State()
    expenses = State()
    comment = State()
    confirm = State()
    admin_id = State()
