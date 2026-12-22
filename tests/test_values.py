import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

from openpyxl import load_workbook

from services.daybook import LINES, column_for, sheet_amount
from services.ko import KoDay, day_from_report, period_total, workbook_bytes
from services.report import calendar_changes, parse_report, report_template
from services.spend import parse_spend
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
        self.assertEqual(report.terminal_app, "13400.00")
        self.assertEqual(report.deferred, "0.00")
        self.assertEqual(report.tables, "1400.00")
        self.assertEqual(report.compliments, "400.00")
        self.assertEqual(report.responsible, "Раковец")
        self.assertEqual(report.total_all_calc, "47650.00")
        self.assertTrue(report.total_mismatch)
        self.assertIsNone(parse_report("добрый день"))

    def test_staff_form_checks_grand_total(self):
        text = (
            "Дата: 14.12.2026\n"
            "Наличные: 0\n"
            "Терминал:17170 сумма факт/ 16970 сумма\n"
            "приложение\n"
            "Приложение(СБП): 33020\n"
            "Отложенные оплаты: 0\n"
            "\n"
            "Представительские столы: 9080\n"
            "Комплименты: 0\n"
            "\n"
            "Расход Касса: 0\n"
            "Расход сейф: -600 вода\n"
            "\n"
            "Итого наличные: 0\n"
            "Итого общее: 49990\n"
            "\n"
            "Ответственный: Раковец"
        )
        report = parse_report(text)
        self.assertEqual(report.cash, "0.00")
        self.assertEqual(report.sbp, "33020.00")
        self.assertEqual(report.terminal, "17170.00")
        self.assertEqual(report.terminal_app, "16970.00")
        self.assertEqual(report.expense_safe, "-600.00")
        self.assertEqual(report.expense_safe_note, "вода")
        self.assertEqual(report.total_cash, "0.00")
        self.assertEqual(report.total_all, "49990.00")
        self.assertEqual(report.total_all_calc, "50190.00")
        self.assertTrue(report.total_mismatch)

    def test_blank_template_waits_for_amounts(self):
        blank = report_template(date(2026, 12, 15))
        for line in (
            "Наличные:",
            "Терминал:",
            "Приложение(СБП):",
            "Отложенные оплаты:",
            "Представительские столы:",
            "Комплименты:",
            "Расход Касса:",
            "Расход сейф:",
            "Итого наличные:",
            "Итого общее:",
            "Ответственный:",
        ):
            self.assertIn(line, blank)
        self.assertIsNone(parse_report(blank))
        filled = (
            blank.replace("Наличные: ", "Наличные: 25000", 1)
            .replace("Терминал: ", "Терминал: 29565 сумма факт / 28930 сумма приложение", 1)
            .replace("Приложение(СБП): ", "Приложение(СБП): 66523", 1)
            .replace("Ответственный: ", "Ответственный: Поднебесова")
        )
        report = parse_report(filled)
        self.assertEqual(report.entry_date, "2026-12-15")
        self.assertEqual(report.cash, "25000.00")
        self.assertEqual(report.terminal, "29565.00")
        self.assertEqual(report.terminal_app, "28930.00")
        self.assertEqual(report.sbp, "66523.00")
        self.assertEqual(report.total_all, "121088.00")
        self.assertFalse(report.total_all_typed)
        self.assertEqual(report.responsible, "Поднебесова")

    def test_later_message_replaces_calendar_amounts(self):
        first = SimpleNamespace(cash="3120.00", sbp="30780.00", terminal="13750.00")
        self.assertEqual(
            calendar_changes(first, None),
            [("cash", "3120.00"), ("sbp", "30780.00"), ("terminal", "13750.00")],
        )
        second = SimpleNamespace(cash="0.00", sbp="33020.00", terminal="17170.00")
        self.assertEqual(
            calendar_changes(second, first),
            [("cash", "-3120.00"), ("sbp", "2240.00"), ("terminal", "3420.00")],
        )
        self.assertEqual(calendar_changes(second, second), [])

    def test_ko_formulas_match_november_sheet(self):
        day = KoDay(
            day=date(2026, 11, 2),
            cash=Decimal("18500"),
            sbp=Decimal("62467"),
            terminal=Decimal("7450"),
            debtors=Decimal("950"),
            compliment=Decimal("450"),
            other=Decimal("0"),
            expense=Decimal("5800"),
        )
        self.assertEqual(day.gross, Decimal("88417"))
        self.assertEqual(day.net, Decimal("82617"))
        self.assertEqual(day.handed, Decimal("12700"))
        second = KoDay(
            day=date(2026, 11, 3),
            cash=Decimal("11380"),
            sbp=Decimal("44380"),
            terminal=Decimal("34530"),
            debtors=Decimal("0"),
            compliment=Decimal("19310"),
            other=Decimal("0"),
            expense=Decimal("0"),
        )
        total = period_total([day, second])
        self.assertEqual(total.cash, Decimal("29880"))
        self.assertEqual(total.gross, day.gross + second.gross)
        self.assertEqual(total.net, total.gross - total.expense)
        self.assertEqual(total.handed, total.cash - total.expense)

    def test_ko_uses_terminal_app_and_cash_expense(self):
        report = SimpleNamespace(
            cash="0.00",
            sbp="33020.00",
            terminal="17170.00",
            terminal_app="16970.00",
            deferred="0.00",
            compliments="0.00",
            expense_cash="-600.00",
        )
        day = day_from_report("2026-12-14", report)
        self.assertEqual(day.terminal, Decimal("17170.00"))
        self.assertEqual(day.expense, Decimal("600.00"))
        self.assertEqual(day.gross, Decimal("50190.00"))
        self.assertEqual(day.handed, Decimal("-600.00"))
        book = load_workbook(BytesIO(workbook_bytes([day])))
        sheet = book.active
        self.assertEqual([cell.value for cell in sheet[1]], list(
            ["Дата", "Наличные", "СБП", "Терминал", "Неплательщики", "Комплимент",
             "Прочий приход", "Общая выручка", "Расходы Касса", "Чистая выручка", "Сдано нал",
             "Расход сейф"]
        ))
        self.assertEqual(sheet["H2"].value, "=SUM(B2,C2,D2,G2)")
        self.assertEqual(sheet["J2"].value, "=H2-I2")
        self.assertEqual(sheet["K2"].value, "=B2-I2")
        self.assertEqual(sheet["H3"].value, "=SUM(H2:H2)")

    def test_spend_group_uses_written_date_and_kilo(self):
        sent = date(2026, 12, 16)
        self.assertEqual(parse_spend("16.12  4000 уборщица 11000 зарплата повару", sent)[0], "2026-12-16")
        self.assertEqual(parse_spend("16.12  4000 уборщица 11000 зарплата повару", sent)[1], "15000.00")
        self.assertEqual(parse_spend("15.12 - 4к", sent)[:2], ("2026-12-15", "4000.00"))
        self.assertEqual(parse_spend("покупка ключей-1200", sent)[:2], ("2026-12-16", "1200.00"))


if __name__ == "__main__":
    unittest.main()
