from io import BytesIO
import json
import re
import unittest

from openpyxl import Workbook

from additional_reports import CHARTS, additional_report
from analyzer import analyze_file
from app import ADDITIONAL_DEMOS, app


class AdditionalReportTests(unittest.TestCase):
    def test_examples_are_auto_detected_and_every_chart_has_values(self):
        for code, path in ADDITIONAL_DEMOS.items():
            with self.subTest(code=code):
                report = analyze_file(path.name, path.read_bytes())
                self.assertEqual(report["profile"].code, code)
                self.assertTrue(report["demo"])
                self.assertFalse(report["warnings"])
                charts = report["additional"]["charts"]
                self.assertEqual(len(charts), len(CHARTS[code]))
                tables = report["additional"]["tables"]
                self.assertTrue(tables)
                for table in tables:
                    self.assertTrue(table["rows"])
                    self.assertTrue(all(len(row) == len(table["columns"]) for row in table["rows"]))
                    self.assertEqual(len(set(table["columns"])), len(table["columns"]))
                for chart in charts:
                    self.assertTrue(chart["groups"])
                    self.assertTrue(all(any(value is not None for value in group["values"])
                                        for group in chart["groups"]))

    def test_upload_and_download_each_form(self):
        for code, path in ADDITIONAL_DEMOS.items():
            with self.subTest(code=code), app.test_client() as client:
                upload = client.post("/", data={"files": [(BytesIO(path.read_bytes()), path.name)]})
                self.assertEqual(upload.status_code, 302)
                self.assertEqual(upload.location, f"/other-reports?form={code}")
                page = client.get(upload.location)
                self.assertEqual(page.status_code, 200)
                data = re.search(rb'<script type="application/json" id="report-data">(.*?)</script>',
                                 page.data, re.DOTALL)
                self.assertEqual([report["code"] for report in json.loads(data[1])], [code])
                self.assertIn(f'/other-reports?form={code}&amp;file='.encode(), client.get("/summary").data)
                download = client.get(f"/other-reports/demo/{code}")
                self.assertEqual(download.data, path.read_bytes())
                download.close()

    def test_upload_batch_keeps_every_form_available(self):
        files = [(BytesIO(path.read_bytes()), path.name) for path in ADDITIONAL_DEMOS.values()]
        with app.test_client() as client:
            response = client.post("/", data={"files": files})
            self.assertEqual(response.location, "/other-reports?form=F02B")
            summary = client.get("/summary").data
            for code, path in ADDITIONAL_DEMOS.items():
                self.assertIn(path.name.encode(), summary)
                self.assertIn(f'/other-reports?form={code}'.encode(), summary)
            self.assertEqual(client.get("/other-reports/demo/UNKNOWN").status_code, 404)

    def test_navigation_opens_one_form_and_preserves_old_file_links(self):
        with app.test_client() as client:
            response = client.get("/other-reports", query_string={"file": ADDITIONAL_DEMOS["F11"].name})
            self.assertEqual(response.status_code, 302)
            self.assertIn("/other-reports?form=F11&file=", response.location)
            data = client.get(response.location).data
            self.assertIn(ADDITIONAL_DEMOS["F11"].name.encode(), data)
            self.assertNotIn(ADDITIONAL_DEMOS["F02B"].name.encode(), data)
            self.assertIn(b'href="/other-reports?form=F11" aria-current="page"', data)
            self.assertEqual(client.get("/other-reports?form=UNKNOWN").status_code, 404)

    def test_student_register_never_returns_names(self):
        path = ADDITIONAL_DEMOS["F03B"]
        result = analyze_file(path.name, path.read_bytes())["additional"]
        serialized = json.dumps(result, ensure_ascii=False)
        self.assertNotIn("Условный студент", serialized)
        self.assertEqual(sum(group["values"][0] for group in result["charts"][0]["groups"]), 7)

    def test_mentor_details_count_unique_people_without_exposing_names(self):
        path = ADDITIONAL_DEMOS["F04B"]
        result = analyze_file(path.name, path.read_bytes())["additional"]
        table = result["tables"][0]
        self.assertNotIn("Учебный наставник", json.dumps(table, ensure_ascii=False))
        self.assertEqual(sum(row[3] for row in table["rows"]), 7)
        self.assertTrue(all(row[1] > 0 for row in table["rows"]))

    def test_outreach_excludes_total_and_keeps_real_zero(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet["A1"] = "Профориентационное мероприятие"
        sheet["F1"] = "Количество школьников"
        sheet["H1"] = "Финансирование"
        sheet["A4"], sheet["F4"], sheet["H4"] = "Форум", 0, "0,00"
        sheet["A5"], sheet["F5"], sheet["G5"] = "Форум", 10, 8
        sheet["A6"], sheet["F6"] = "ИТОГО", 999
        sheet["A7"] = "Пустая строка"
        report, warnings = additional_report(workbook, "F06B")
        self.assertFalse(warnings)
        self.assertEqual(report["charts"][0]["groups"], [{"name": "Форум", "values": (10, 8)}])
        self.assertEqual(report["charts"][1]["groups"], [{"name": "Форум", "values": (0, None)}])

    def test_auxiliary_excludes_text_and_subtotals(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Программа обучения", "Январь", "Февраль"])
        sheet.append(["Техника", "12 человек", None])
        sheet.append(["Безопасность", 7, 0])
        sheet.append(["Итого", 200, 300])
        report, warnings = additional_report(workbook, "FEX")
        self.assertFalse(warnings)
        self.assertEqual(report["charts"][0]["groups"], [
            {"name": "Январь", "values": (7,)},
            {"name": "Февраль", "values": (0,)},
        ])


if __name__ == "__main__":
    unittest.main()
