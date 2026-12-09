import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date, datetime

from services.daybook import LINES, column_for, sheet_amount
from services.report import parse_report
from services.values import closing_balance, parse_money


class CashTests(unittest.TestCase):
    def test_closing(self):
        self.assertEqual(closing_balance("1000.00", "5000.00", "4000.00", "200.00"), "1800.00")
        self.assertEqual(closing_balance("100.00", "0.00", "250.00", "0.00"), "-150.00")

    def test_zero(self):
        self.assertEqual(parse_money("0"), "0.00")

    def test_day_column_and_sign(self):
        header = ["Даты —", datetime(2026, 12, 1), "2 декабря", "3 декабря"]
        self.assertEqual(column_for(header, date(2026, 12, 2)), 3)
        cash = next(line for line in LINES if line.title == "Наличные")
        card = next(line for line in LINES if line.title == "Терминал")
        self.assertEqual([line.title for line in LINES], ["Наличные", "СБП", "Терминал"])
        self.assertEqual(sheet_amount(cash, "1500.50"), 1500.5)
        self.assertEqual(sheet_amount(card, "1000.00"), 1000.0)

    def test_group_report_uses_terminal_fact(self):
        text = (
            "Дата: 08.12.2026 Наличные: 3120 Терминал: 13750 сумма факт/ 13400 сумма приложение "
            "Приложение(СБП): 30780 Отложенные оплаты: 0 Представительские столы: 1400 "
            "Комплименты: 400 Расход Касса: 0 Расход сейф: 0 "
            "Итого наличные:3120 Итого общее: 47200 Ответственный: Раковец"
        )
        report = parse_report(text)
        self.assertIsNotNone(report)
        self.assertEqual(report.entry_date, "2026-12-08")
        self.assertEqual(report.cash, "3120.00")
        self.assertEqual(report.sbp, "30780.00")
        self.assertEqual(report.terminal, "13750.00")
        self.assertEqual(report.responsible, "Раковец")
        self.assertIsNone(parse_report("добрый день"))


if __name__ == "__main__":
    unittest.main()
