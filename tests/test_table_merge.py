from datetime import datetime
from contextlib import closing
from io import BytesIO
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook

from app import app
from table_merge import merge_tables


def book_bytes(sheets):
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets:
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def single(rows):
    return book_bytes([("Данные", rows)])


class TableMergeTests(unittest.TestCase):
    def test_column_names_reorder_rows_and_preserve_blanks_zero_dates_and_duplicates(self):
        first = single([["Отдел", "Количество", "Дата"], ["Цех", 0, datetime(2026, 12, 7)], ["Цех", None, None]])
        second = single([[" дата ", "ОТДЕЛ", "Количество"], [datetime(2026, 12, 8), "Склад", 12.5], [None, "Цех", None]])
        stream = merge_tables([("a.xlsx", first), ("b.xlsx", second)])
        workbook = load_workbook(stream)
        self.addCleanup(workbook.close)
        sheet = workbook.active
        rows = list(sheet.values)
        self.assertEqual(rows[0], ("Исходный файл", "Исходный лист", "Отдел", "Количество", "Дата"))
        self.assertEqual(rows[1], ("a.xlsx", "Данные", "Цех", 0, datetime(2026, 12, 7)))
        self.assertEqual(rows[2], ("a.xlsx", "Данные", "Цех", None, None))
        self.assertEqual(rows[3], ("b.xlsx", "Данные", "Склад", 12.5, datetime(2026, 12, 8)))
        self.assertEqual(rows[4], ("b.xlsx", "Данные", "Цех", None, None))
        self.assertTrue(sheet["E2"].is_date)
        self.assertEqual(sheet.freeze_panes, "A2")
        self.assertEqual(sheet.auto_filter.ref, "A1:E5")

    def test_first_sheet_default_all_sheets_and_header_offset(self):
        source = book_bytes([
            ("Первый", [["Пояснение"], ["A", "B"], [1, 2]]),
            ("Второй", [["Пояснение"], ["B", "A"], [4, 3]]),
            ("Пустой", []),
        ])
        with closing(load_workbook(merge_tables([("a.xlsx", source)], header_row=2, all_sheets=True))) as book:
            self.assertEqual(list(book.active.values)[1:], [("a.xlsx", "Первый", 1, 2), ("a.xlsx", "Второй", 3, 4)])
        with closing(load_workbook(merge_tables([("a.xlsx", source), ("b.xlsx", source)], header_row=2, include_source=False))) as book:
            self.assertEqual(list(book.active.values), [("A", "B"), (1, 2), (1, 2)])

    def test_rejects_mismatched_duplicate_missing_headers_and_hidden_extra_data(self):
        valid = single([["A", "B"], [1, 2]])
        bad_tables = [
            ([["A", "C"], [3, 4]], "столбцы отличаются"),
            ([["A", " a "], [3, 4]], "повторяются"),
            ([["A", None, "B"], [1, 2, 3]], "непустое название"),
            ([["A", "B"], [1, 2, 3]], "без заголовка"),
            ([[None, None], [1, 2]], "строка заголовков пуста"),
        ]
        for rows, message in bad_tables:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                merge_tables([("a.xlsx", valid), ("b.xlsx", single(rows))])

    def test_formula_without_cached_value_is_reported_instead_of_lost(self):
        source = single([["A"], ["=1+2"]])
        with self.assertRaisesRegex(ValueError, "A2: у формулы нет сохранённого значения"):
            merge_tables([("a.xlsx", source), ("b.xlsx", source)])

    def test_cached_formula_values_and_numeric_formats_survive(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Доля"])
        sheet.append(["=1/4"])
        sheet["A2"].number_format = "0.00%"
        raw = BytesIO()
        workbook.save(raw)
        workbook.close()
        rewritten = BytesIO()
        with ZipFile(raw) as source, ZipFile(rewritten, "w") as target:
            for entry in source.infolist():
                content = source.read(entry.filename)
                if entry.filename == "xl/worksheets/sheet1.xml":
                    xml = ElementTree.fromstring(content)
                    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                    xml.find('.//s:c[@r="A2"]/s:v', ns).text = "0.25"
                    content = ElementTree.tostring(xml)
                target.writestr(entry, content)
        data = rewritten.getvalue()
        with closing(load_workbook(merge_tables([("a.xlsx", data), ("b.xlsx", data)], include_source=False))) as result:
            self.assertEqual(list(result.active.values), [("Доля",), (0.25,), (0.25,)])
            self.assertEqual(result.active["A2"].number_format, "0.00%")
            self.assertNotEqual(result.active["A2"].data_type, "f")

    def test_formula_like_text_and_source_names_remain_literal(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["=Название"])
        sheet["A1"].data_type = "s"
        sheet.append(["=HYPERLINK(\"url\")"])
        sheet["A2"].data_type = "s"
        raw = BytesIO()
        workbook.save(raw)
        workbook.close()
        data = raw.getvalue()
        with closing(load_workbook(merge_tables([("=a.xlsx", data), ("b.xlsx", data)]))) as result:
            sheet = result.active
            self.assertEqual(sheet["A2"].value, "=a.xlsx")
            self.assertEqual(sheet["C2"].value, '=HYPERLINK("url")')
            for coordinate in ("A2", "C1", "C2"):
                self.assertEqual(sheet[coordinate].data_type, "s")

    def test_limits_and_source_column_collision(self):
        source = single([["Исходный файл", "Значение"], ["исходный", 2]])
        with closing(load_workbook(merge_tables([("a.xlsx", source), ("b.xlsx", source)]))) as result:
            self.assertEqual(result.active["A1"].value, "Исходный файл (2)")
        for options in ({"header_row": 0}, {"header_row": 101}):
            with self.assertRaises(ValueError):
                merge_tables([("a.xlsx", source), ("b.xlsx", source)], **options)
        with patch("table_merge.MAX_TABLE_CELLS", 5), self.assertRaisesRegex(ValueError, "лимит"):
            merge_tables([("a.xlsx", source), ("b.xlsx", source)])
        with self.assertRaisesRegex(ValueError, "минимум два"):
            merge_tables([("a.xlsx", source)])

    def test_page_download_validation_and_session_independence(self):
        source = single([["A", "B"], [1, 2]])
        with app.test_client() as client:
            self.assertEqual(client.get("/merge-tables").status_code, 200)
            self.assertIn(b'/merge-tables', client.get("/").data)
            with client.session_transaction() as state:
                state["demo_mode"] = True
                state["report_key"] = "existing-data"
            response = client.post("/merge-tables", data={"files": [
                (BytesIO(source), "a.xlsx"), (BytesIO(source), "b.xlsx")], "include_source": "1"})
            self.assertEqual(response.status_code, 200)
            self.assertIn("attachment", response.headers["Content-Disposition"])
            with closing(load_workbook(BytesIO(response.data))) as result:
                self.assertEqual(result.active.max_row, 3)
            with client.session_transaction() as state:
                self.assertEqual(state["report_key"], "existing-data")
                self.assertTrue(state["demo_mode"])
            response.close()
            for form in (
                {},
                {"files": [(BytesIO(source), "a.xlsx"), (BytesIO(source), "b.xlsx")], "header_row": "text"},
                {"files": [(BytesIO(b"invalid"), "a.xlsx"), (BytesIO(source), "b.xlsx")]},
            ):
                response = client.post("/merge-tables", data=form)
                self.assertEqual(response.status_code, 400)
                self.assertIn(b'role="alert"', response.data)
                self.assertIn("Объединить таблицы".encode(), response.data)


if __name__ == "__main__":
    unittest.main()
