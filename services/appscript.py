"""Запись в таблицу через веб-приложение Apps Script."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import date

import config


class _StopRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read(url: str, body: bytes) -> str:
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(_StopRedirect)
    try:
        with opener.open(request, timeout=30) as response:
            return response.read().decode()
    except urllib.error.HTTPError as exc:
        if exc.code not in (301, 302, 303, 307, 308):
            raise
        follow = exc.headers.get("Location")
        if not follow:
            raise
        with urllib.request.urlopen(follow, timeout=30) as response:
            return response.read().decode()


def post_entries(day: date, entries: list[dict]) -> str | None:
    if not config.SHEETS_WEBHOOK_URL or not config.SHEETS_WEBHOOK_SECRET:
        return "Секрет таблицы не задан. Сумма сохранена в базе бота."
    body = json.dumps(
        {"secret": config.SHEETS_WEBHOOK_SECRET, "date": day.isoformat(), "entries": entries},
        ensure_ascii=False,
    ).encode()
    try:
        raw = _read(config.SHEETS_WEBHOOK_URL, body)
    except urllib.error.HTTPError as exc:
        return f"Таблица не открылась: {exc.code}."
    except Exception as exc:
        return f"Таблица не открылась: {exc}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return "Таблица ответила не тем форматом. Сумма сохранена в базе бота."
    if payload.get("ok"):
        return None
    return f"Таблица не записала суммы: {payload.get('error') or 'ошибка'}"
