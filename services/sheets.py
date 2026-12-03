import os
from datetime import datetime
from zoneinfo import ZoneInfo

import gspread
from google.oauth2.service_account import Credentials

import config

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET = "Кассовые смены"
HEADERS = [
    "Записано",
    "ID",
    "Дата смены",
    "Смена",
    "Сотрудник",
    "Начало",
    "Наличные",
    "Безнал",
    "Инкассация",
    "Расходы",
    "Конец",
    "Комментарий",
    "Статус",
    "Telegram",
]
STATUS_COL = 13


def stamp() -> str:
    return datetime.now(ZoneInfo("Europe/Moscow")).strftime("%d.%m.%Y %H:%M")


def enabled() -> bool:
    return bool(config.SHEET_ID and os.path.isfile(config.GOOGLE_SA_FILE))


def _sheet():
    creds = Credentials.from_service_account_file(config.GOOGLE_SA_FILE, scopes=SCOPES)
    client = gspread.authorize(creds)
    return client.open_by_key(config.SHEET_ID)


def _worksheet():
    book = _sheet()
    try:
        worksheet = book.worksheet(SHEET)
    except gspread.WorksheetNotFound:
        worksheet = book.add_worksheet(title=SHEET, rows=1000, cols=len(HEADERS) + 2)
    if not worksheet.row_values(1):
        worksheet.append_row(HEADERS, value_input_option="USER_ENTERED")
    return worksheet


def append_row(row: list) -> tuple[int | None, str | None]:
    if not enabled():
        return None, "Google Таблица не подключена. Смена сохранена в базе бота."
    try:
        worksheet = _worksheet()
        row_number = len(worksheet.get_all_values()) + 1
        worksheet.append_row(row, value_input_option="USER_ENTERED")
        return row_number, None
    except Exception as exc:
        return None, f"Не удалось записать в Google Таблицу: {exc}"


def update_status(row_number: int | None, status: str) -> str | None:
    if not row_number:
        return None
    if not enabled():
        return "Google Таблица не подключена, статус в таблице не изменён."
    try:
        worksheet = _worksheet()
        worksheet.update_cell(row_number, STATUS_COL, status)
        return None
    except Exception as exc:
        return f"В базе статус изменён, в таблице нет: {exc}"


def spreadsheet_title() -> tuple[str | None, str | None]:
    if not enabled():
        return None, "Ключ сервисного аккаунта или ID таблицы не заданы."
    try:
        return _sheet().title, None
    except Exception as exc:
        return None, str(exc)
