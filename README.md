# CashACC

Отдельный бот кассовых смен PokerSpot. Свой токен и своя база.

Кнопка «Записать день» пишет в лист «Платежный календарь месяц» только выручку по типам оплаты: наличные, СБП и терминал. Итог выручки считает формула таблицы. Накладные и постоянные месячные траты ведёт DNBot.

```bash
cd CashACC
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python bot.py
```
