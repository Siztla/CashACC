import os
import time
from decimal import Decimal
from typing import Optional

import aiosqlite

import config


def _now() -> int:
    return int(time.time())


async def get_conn() -> aiosqlite.Connection:
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    conn = await aiosqlite.connect(config.DB_PATH)
    conn.row_factory = aiosqlite.Row
    return conn


async def init_db() -> None:
    conn = await get_conn()
    try:
        await conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                added_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS day_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_date TEXT NOT NULL,
                row_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                amount TEXT NOT NULL,
                created_by INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS group_reports (
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                entry_date TEXT NOT NULL,
                cash TEXT,
                sbp TEXT,
                terminal TEXT,
                terminal_app TEXT,
                deferred TEXT,
                tables_amount TEXT,
                compliments TEXT,
                expense_cash TEXT,
                expense_cash_note TEXT NOT NULL DEFAULT '',
                expense_safe TEXT,
                expense_safe_note TEXT NOT NULL DEFAULT '',
                total_cash TEXT,
                total_cash_note TEXT NOT NULL DEFAULT '',
                total_all TEXT,
                other_income TEXT,
                total_cash_typed INTEGER,
                responsible TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                PRIMARY KEY (chat_id, message_id)
            );

            CREATE TABLE IF NOT EXISTS safe_spends (
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                entry_date TEXT NOT NULL,
                amount TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                PRIMARY KEY (chat_id, message_id)
            );

            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shift_date TEXT NOT NULL,
                shift_name TEXT NOT NULL,
                employee TEXT NOT NULL,
                opening TEXT NOT NULL,
                cash_in TEXT NOT NULL,
                card_in TEXT NOT NULL,
                collection TEXT NOT NULL,
                expenses TEXT NOT NULL,
                closing TEXT NOT NULL,
                comment TEXT NOT NULL DEFAULT '',
                sheet_row INTEGER,
                voided INTEGER NOT NULL DEFAULT 0,
                created_by INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            );
            """
        )
        await _ensure_report_columns(conn)
        for admin_id in config.ADMIN_IDS:
            await conn.execute(
                "INSERT OR IGNORE INTO admins (user_id, added_at) VALUES (?, ?)",
                (admin_id, _now()),
            )
        await conn.commit()
    finally:
        await conn.close()
    await import_known_reports()


async def import_known_reports() -> None:
    from database.history import IMPORT_CHAT, december_reports

    for report in december_reports():
        existing = await latest_for_date(report.entry_date)
        if (
            existing
            and existing.get("chat_id") != IMPORT_CHAT
            and existing.get("total_cash_typed") is not None
            and not _thin_report(existing)
        ):
            continue
        message_id = int(report.entry_date.replace("-", ""))
        if await get_group_report(IMPORT_CHAT, message_id):
            await replace_group_report(IMPORT_CHAT, message_id, report)
        else:
            await save_group_report(IMPORT_CHAT, message_id, report)


def _thin_report(row: dict) -> bool:
    """Старая сборка сохраняла только наличные, СБП и терминал."""
    return row.get("terminal_app") is None and row.get("deferred") is None and row.get("expense_cash") is None


async def save_safe_spend(chat_id: int, message_id: int, entry_date: str, amount: str, note: str) -> None:
    conn = await get_conn()
    try:
        await conn.execute(
            """
            INSERT INTO safe_spends (chat_id, message_id, entry_date, amount, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, message_id) DO UPDATE SET
                entry_date = excluded.entry_date,
                amount = excluded.amount,
                note = excluded.note
            """,
            (chat_id, message_id, entry_date, amount, note, _now()),
        )
        await conn.commit()
    finally:
        await conn.close()


async def safe_totals(start: str, end: str) -> dict[str, str]:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            SELECT entry_date, amount FROM safe_spends
            WHERE entry_date >= ? AND entry_date <= ?
            """,
            (start, end),
        )
        rows = await cur.fetchall()
    finally:
        await conn.close()
    totals: dict[str, Decimal] = {}
    for row in rows:
        totals[row["entry_date"]] = totals.get(row["entry_date"], Decimal("0")) + Decimal(row["amount"])
    return {day: format(amount, "f") for day, amount in totals.items()}


async def get_admin_ids() -> set[int]:
    conn = await get_conn()
    try:
        cur = await conn.execute("SELECT user_id FROM admins")
        return {row["user_id"] for row in await cur.fetchall()}
    finally:
        await conn.close()


async def add_admin(user_id: int) -> None:
    conn = await get_conn()
    try:
        await conn.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_at) VALUES (?, ?)",
            (user_id, _now()),
        )
        await conn.commit()
    finally:
        await conn.close()


async def remove_admin(user_id: int) -> None:
    conn = await get_conn()
    try:
        await conn.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        await conn.commit()
    finally:
        await conn.close()


async def _ensure_report_columns(conn: aiosqlite.Connection) -> None:
    cur = await conn.execute("PRAGMA table_info(group_reports)")
    have = {row["name"] for row in await cur.fetchall()}
    columns = {
        "terminal_app": "TEXT",
        "deferred": "TEXT",
        "tables_amount": "TEXT",
        "compliments": "TEXT",
        "expense_cash": "TEXT",
        "expense_cash_note": "TEXT NOT NULL DEFAULT ''",
        "expense_safe": "TEXT",
        "expense_safe_note": "TEXT NOT NULL DEFAULT ''",
        "total_cash": "TEXT",
        "total_cash_note": "TEXT NOT NULL DEFAULT ''",
        "total_all": "TEXT",
        "other_income": "TEXT",
        "total_cash_typed": "INTEGER",
    }
    for name, column_type in columns.items():
        if name not in have:
            await conn.execute(f"ALTER TABLE group_reports ADD COLUMN {name} {column_type}")


async def save_group_report(chat_id: int, message_id: int, report) -> bool:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            INSERT OR IGNORE INTO group_reports (
                chat_id, message_id, entry_date, cash, sbp, terminal, terminal_app,
                deferred, tables_amount, compliments, expense_cash, expense_cash_note,
                expense_safe, expense_safe_note, total_cash, total_cash_note, total_all,
                other_income, total_cash_typed,
                responsible, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (chat_id, message_id, *_report_values(report), _now()),
        )
        await conn.commit()
        return cur.rowcount == 1
    finally:
        await conn.close()


def _report_values(report) -> tuple:
    return (
        report.entry_date,
        report.cash,
        report.sbp,
        report.terminal,
        report.terminal_app,
        report.deferred,
        report.tables,
        report.compliments,
        report.expense_cash,
        report.expense_cash_note,
        report.expense_safe,
        report.expense_safe_note,
        report.total_cash,
        report.total_cash_note,
        report.total_all,
        getattr(report, "other", None),
        1 if getattr(report, "total_cash_typed", False) else 0,
        report.responsible,
    )


async def get_group_report(chat_id: int, message_id: int) -> dict | None:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            "SELECT * FROM group_reports WHERE chat_id = ? AND message_id = ?",
            (chat_id, message_id),
        )
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


async def latest_for_date(entry_date: str) -> dict | None:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            SELECT * FROM group_reports
            WHERE entry_date = ?
            ORDER BY created_at DESC, message_id DESC
            LIMIT 1
            """,
            (entry_date,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


async def replace_group_report(chat_id: int, message_id: int, report) -> None:
    conn = await get_conn()
    try:
        await conn.execute(
            """
            UPDATE group_reports SET
                entry_date = ?, cash = ?, sbp = ?, terminal = ?, terminal_app = ?,
                deferred = ?, tables_amount = ?, compliments = ?,
                expense_cash = ?, expense_cash_note = ?,
                expense_safe = ?, expense_safe_note = ?,
                total_cash = ?, total_cash_note = ?, total_all = ?, other_income = ?,
                total_cash_typed = ?, responsible = ?
            WHERE chat_id = ? AND message_id = ?
            """,
            (*_report_values(report), chat_id, message_id),
        )
        await conn.commit()
    finally:
        await conn.close()


async def report_months() -> list[tuple[int, int]]:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            SELECT DISTINCT substr(entry_date, 1, 7) AS month
            FROM group_reports
            ORDER BY month DESC
            """
        )
        rows = await cur.fetchall()
    finally:
        await conn.close()
    months = []
    for row in rows:
        year, month = row["month"].split("-")
        months.append((int(year), int(month)))
    return months


async def reports_between(start: str, end: str) -> list[dict]:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            SELECT * FROM group_reports
            WHERE entry_date >= ? AND entry_date <= ?
            ORDER BY entry_date, created_at
            """,
            (start, end),
        )
        rows = [dict(row) for row in await cur.fetchall()]
    finally:
        await conn.close()
    latest: dict[str, dict] = {}
    for row in rows:
        latest[row["entry_date"]] = row
    return [latest[key] for key in sorted(latest)]


async def add_day(entry_date: str, rows: list[tuple[int, str, str]], user_id: int) -> None:
    conn = await get_conn()
    try:
        await conn.executemany(
            """
            INSERT INTO day_entries (entry_date, row_number, title, amount, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [(entry_date, row, title, amount, user_id, _now()) for row, title, amount in rows],
        )
        await conn.commit()
    finally:
        await conn.close()


async def add_shift(data: dict, user_id: int) -> int:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            INSERT INTO shifts (
                shift_date, shift_name, employee, opening, cash_in, card_in,
                collection, expenses, closing, comment, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["shift_date"],
                data["shift_name"],
                data["employee"],
                data["opening"],
                data["cash_in"],
                data["card_in"],
                data["collection"],
                data["expenses"],
                data["closing"],
                data.get("comment", ""),
                user_id,
                _now(),
            ),
        )
        await conn.commit()
        return cur.lastrowid
    finally:
        await conn.close()


async def set_sheet_row(shift_id: int, sheet_row: int | None) -> None:
    conn = await get_conn()
    try:
        await conn.execute("UPDATE shifts SET sheet_row = ? WHERE id = ?", (sheet_row, shift_id))
        await conn.commit()
    finally:
        await conn.close()


async def get_shift(shift_id: int) -> Optional[dict]:
    conn = await get_conn()
    try:
        cur = await conn.execute("SELECT * FROM shifts WHERE id = ?", (shift_id,))
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


async def list_shifts(limit: int = 15) -> list[dict]:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            "SELECT * FROM shifts WHERE voided = 0 ORDER BY shift_date DESC, id DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in await cur.fetchall()]
    finally:
        await conn.close()


async def void_shift(shift_id: int) -> None:
    conn = await get_conn()
    try:
        await conn.execute("UPDATE shifts SET voided = 1 WHERE id = ?", (shift_id,))
        await conn.commit()
    finally:
        await conn.close()
