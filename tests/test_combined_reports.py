from copy import deepcopy
from io import BytesIO
import json
import re
import unittest

from analyzer import analyze_file
from app import app, demo_reports, report_url
from combined_reports import combine_reports
from test_app import sample_workbook


def page_reports(response):
    payload = re.search(rb'<script type="application/json" id="report-data">(.*?)</script>',
                        response.data, re.DOTALL)
    return json.loads(payload[1])


class CombinedReportTests(unittest.TestCase):
    def normalized(self, report):
        return {**deepcopy(report), "code": report["profile"].code, "title": report["profile"].title}

    def test_batch_of_each_form_offers_combined_and_original_data(self):
        for demo in demo_reports():
            code = demo["profile"].code
            with self.subTest(code=code), app.test_client() as client:
                # The same source report under two file names represents disjoint sites.
                import report_store
                left, right = deepcopy(demo), deepcopy(demo)
                left["filename"], right["filename"] = "site-a.xlsx", "site-b.xlsx"
                with client.session_transaction() as state:
                    state["report_key"] = report_store.save([left, right])
                with app.test_request_context():
                    url = report_url(code)
                response = client.get(url)
                self.assertEqual(response.status_code, 200)
                combined, first, second = page_reports(response)
                self.assertTrue(combined["combined"])
                self.assertEqual(combined["sources"], ["site-a.xlsx", "site-b.xlsx"])
                self.assertEqual([first["filename"], second["filename"]], combined["sources"])
                self.assertNotIn("combined", first)
                self.assertIn("Все файлы этой формы (2)".encode(), response.data)
                summary = client.get("/summary").data
                self.assertIn(b'file=__all__', summary)
                self.assertNotIn("Все файлы этой формы".encode(), summary)
                for field in ("students", "youth"):
                    if first.get(field):
                        rows = combined[field]["records"]
                        self.assertEqual(len(rows), len(first[field]["records"]) * 2)
                        self.assertEqual({row["source_file"] for row in rows}, set(combined["sources"]))
                if first.get("chart"):
                    self.assertEqual(combined["chart"]["values"], [value * 2 for value in first["chart"]["values"]])
                if first.get("additional"):
                    for chart, original in zip(combined["additional"]["charts"], first["additional"]["charts"]):
                        self.assertEqual(chart["labels"], original["labels"])
                        self.assertEqual([row["values"] for row in chart["groups"]],
                                         [[value * 2 if value is not None else None for value in row["values"]]
                                          for row in original["groups"]])
                    for table, original in zip(combined["additional"]["tables"], first["additional"]["tables"]):
                        self.assertEqual(table["columns"], ["Файл", *original["columns"]])
                        self.assertEqual(len(table["rows"]), len(original["rows"]) * 2)

    def test_personnel_sums_totals_without_counting_subcategories_twice(self):
        source = self.normalized(next(report for report in demo_reports() if report["profile"].code == "F10"))
        source["personnel"] = {
            "records": [
                {"role": role, "total": total, "subcategory": subcategory,
                 "headcount": headcount, "hired": None, "dismissed": 0, "reasons": ""}
                for role, total, subcategory, headcount in [
                    ("Специалисты", False, False, 10), ("из них ИТР", False, True, 4), ("Итого", True, False, 10)]
            ],
            "totals": {"headcount": 10, "hired": None, "dismissed": 0},
            "reason_frequencies": [{"reason": "Переезд", "count": 1}],
        }
        before = deepcopy(source)
        merged = combine_reports([source, source])["personnel"]
        self.assertEqual(merged["totals"], {"headcount": 20, "hired": None, "dismissed": 0})
        self.assertEqual(len(merged["category_totals"]), 1)
        self.assertEqual(merged["category_totals"][0]["headcount"], 20)
        self.assertEqual(merged["reason_frequencies"], [{"reason": "Переезд", "count": 2}])
        self.assertEqual(source, before)

    def test_mixed_training_formats_keep_all_completed_values_and_sources(self):
        shpm = self.normalized(next(report for report in demo_reports() if report["profile"].code == "F01"))
        legacy = self.normalized(analyze_file("legacy.xlsx", sample_workbook()))
        result = combine_reports([shpm, legacy])
        self.assertEqual(len(result["chart"]["labels"]), 12)
        self.assertEqual(result["chart"]["values"][0], shpm["chart"]["values"][0] + 7)
        rows = result["analytics"]["tables"][0]["rows"]
        self.assertEqual(sum(row["completed"] or 0 for row in rows), sum(shpm["chart"]["values"]) + 12)
        self.assertEqual({row["source_file"] for row in rows}, {shpm["filename"], "legacy.xlsx"})
        legacy_result = combine_reports([legacy, legacy])
        self.assertIsNone(legacy_result["analytics"])
        self.assertEqual(legacy_result["chart"]["values"], [14, 10])
        self.assertEqual(len(legacy_result["training_source_rows"]), 4)

    def test_upload_mixed_forms_combines_only_matching_reports(self):
        from app import DEMO_FILE, YOUTH_DEMO_FILE
        with app.test_client() as client:
            response = client.post("/", data={"files": [
                (BytesIO(DEMO_FILE.read_bytes()), "students-a.xlsx"),
                (BytesIO(DEMO_FILE.read_bytes()), "students-b.xlsx"),
                (BytesIO(YOUTH_DEMO_FILE.read_bytes()), "youth.xlsx"),
            ]})
            self.assertEqual(response.status_code, 302)
            students = page_reports(client.get("/dashboards"))
            self.assertEqual(len(students), 3)
            self.assertTrue(all(report["code"] == "F02A" for report in students))
            youth = page_reports(client.get("/youth"))
            self.assertEqual(len(youth), 1)
            self.assertNotIn("combined", youth[0])

    def test_refuses_cross_form_or_single_report_aggregation(self):
        reports = [self.normalized(report) for report in demo_reports()[:2]]
        for batch in ([], reports[:1], reports):
            with self.assertRaises(ValueError):
                combine_reports(batch)


if __name__ == "__main__":
    unittest.main()
