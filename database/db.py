import os
import time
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
                responsible TEXT NOT NULL DEFAULT '',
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
        for admin_id in config.ADMIN_IDS:
            await conn.execute(
                "INSERT OR IGNORE INTO admins (user_id, added_at) VALUES (?, ?)",
                (admin_id, _now()),
            )
        await conn.commit()
    finally:
        await conn.close()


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


async def save_group_report(
    chat_id: int,
    message_id: int,
    entry_date: str,
    cash: str | None,
    sbp: str | None,
    terminal: str | None,
    responsible: str,
) -> bool:
    conn = await get_conn()
    try:
        cur = await conn.execute(
            """
            INSERT OR IGNORE INTO group_reports (
                chat_id, message_id, entry_date, cash, sbp, terminal, responsible, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (chat_id, message_id, entry_date, cash, sbp, terminal, responsible, _now()),
        )
        await conn.commit()
        return cur.rowcount == 1
    finally:
        await conn.close()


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
