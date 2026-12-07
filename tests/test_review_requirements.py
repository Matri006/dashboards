from contextlib import closing
from io import BytesIO
import json
import re
import unittest

from openpyxl import load_workbook

from app import app, ADDITIONAL_DEMOS, DEMO_FILE, PERSONNEL_FILE, TRAINING_DEMO_FILE, YOUTH_DEMO_FILE, report_url


class ReviewRequirementsTests(unittest.TestCase):
    def test_merge_and_import_each_form_produces_one_combined_report(self):
        demos = {"F02A": DEMO_FILE, "F01": TRAINING_DEMO_FILE, "F09": YOUTH_DEMO_FILE,
                 "F10": PERSONNEL_FILE, **ADDITIONAL_DEMOS}
        for code, path in demos.items():
            with self.subTest(code=code), app.test_client() as client:
                client.post("/demo")
                response = client.post("/merge-tables", data={"action": "import_reports", "header_row": "not-used",
                    "files": [(BytesIO(path.read_bytes()), "a.xlsx"), (BytesIO(path.read_bytes()), "b.xlsx")]})
                self.assertEqual(response.status_code, 302)
                with app.test_request_context():
                    expected = report_url(code, "__all__")
                self.assertEqual(response.location, expected)
                page = client.get(response.location)
                self.assertEqual(page.status_code, 200)
                data = re.search(rb'<script type="application/json" id="report-data">(.*?)</script>', page.data, re.DOTALL)
                reports = json.loads(data[1])
                self.assertEqual(len(reports), 1)
                self.assertTrue(reports[0]["combined"])
                self.assertEqual(reports[0]["sources"], ["a.xlsx", "b.xlsx"])
                self.assertEqual(reports[0]["code"], code)
                with client.session_transaction() as state:
                    self.assertNotIn("demo_mode", state)

    def test_mixed_form_import_fails_without_replacing_current_data(self):
        with app.test_client() as client:
            client.post("/demo")
            response = client.post("/merge-tables", data={"action": "import_reports", "files": [
                (BytesIO(DEMO_FILE.read_bytes()), "students.xlsx"),
                (BytesIO(YOUTH_DEMO_FILE.read_bytes()), "youth.xlsx")]})
            self.assertEqual(response.status_code, 400)
            self.assertIn("одной формы".encode(), response.data)
            with client.session_transaction() as state:
                self.assertTrue(state["demo_mode"])

    def test_excel_download_uses_supplied_filtered_rows_and_keeps_types(self):
        with app.test_client() as client:
            response = client.post("/export-table", json={"columns": ["Вуз", "План", "Факт"],
                "rows": [["МАИ", 12, 0], ["=текст", None, 2.5]]})
            self.assertEqual(response.status_code, 200)
            self.assertIn("attachment", response.headers["Content-Disposition"])
            with closing(load_workbook(BytesIO(response.data))) as book:
                sheet = book.active
                self.assertEqual(list(sheet.values), [("Вуз", "План", "Факт"), ("МАИ", 12, 0), ("=текст", None, 2.5)])
                self.assertEqual(sheet["A3"].data_type, "s")
            response.close()
            for body in (None, {}, {"columns": ["A"], "rows": [[1, 2]]},
                         {"columns": ["A"], "rows": [[{"invalid": 1}]]}):
                self.assertEqual(client.post("/export-table", json=body).status_code, 400)

    def test_source_selector_is_in_header_and_excel_is_first(self):
        with app.test_client() as client:
            page = client.get("/dashboards").data.decode()
            header = page.split('<header class="app-header">', 1)[1].split('</header>', 1)[0]
            self.assertIn('id="report-select"', header)
            self.assertNotIn('>Загрузить XLSX<', header)
            self.assertEqual(page.count('id="report-select"'), 1)
            self.assertLess(page.index('id="export-excel"'), page.index('id="export-csv"'))
            self.assertIn("Какие строки входят в показатели".encode(), client.get("/data-quality").data)


if __name__ == "__main__":
    unittest.main()
