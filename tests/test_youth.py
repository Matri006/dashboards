from datetime import datetime
from io import BytesIO
import unittest

from openpyxl import load_workbook

from analyzer import analyze_file
from app import app, DEMO_FILE, YOUTH_DEMO_FILE


def modified_demo(change):
    workbook = load_workbook(YOUTH_DEMO_FILE)
    try:
        change(workbook.active)
        output = BytesIO()
        workbook.save(output)
        return output.getvalue()
    finally:
        workbook.close()


class YouthTests(unittest.TestCase):
    def test_demo_preserves_header_and_limits_formatting_to_report_columns(self):
        workbook = load_workbook(YOUTH_DEMO_FILE)
        try:
            sheet = workbook.active
            self.assertEqual((sheet.max_row, sheet.max_column), (13, 13))
            self.assertEqual(len(sheet.column_dimensions), 13)
            self.assertTrue(all(d.min == d.max and d.max <= 13 for d in sheet.column_dimensions.values()))
            self.assertIn('F3:H3', {str(area) for area in sheet.merged_cells.ranges})
            self.assertEqual(sheet['F4'].value, 'Плановый, руб.')
        finally:
            workbook.close()

    def test_demo_is_detected_and_totals_exclude_header(self):
        result = analyze_file(YOUTH_DEMO_FILE.name, YOUTH_DEMO_FILE.read_bytes())
        self.assertEqual(result['profile'].code, 'F09')
        self.assertTrue(result['demo'])
        self.assertEqual(result['warnings'], [])
        records = result['youth']['records']
        self.assertEqual(len(records), 8)
        self.assertEqual(sum(row['budget_plan'] for row in records), 810000)
        self.assertEqual(sum(row['budget_actual'] or 0 for row in records), 606000)
        self.assertEqual(sum(row['participants_plan'] for row in records), 565)
        self.assertEqual(sum(row['participants_actual'] or 0 for row in records), 453)
        self.assertEqual({row['year'] for row in records}, {'2025', '2026'})
        self.assertEqual(sum(row['status'] == 'Без факта' for row in records), 2)

    def test_blank_zero_invalid_and_decimal_values(self):
        def change(sheet):
            sheet['F6'], sheet['G6'] = '1 234,50', None
            sheet['I6'], sheet['J6'] = -1, 1.5
            sheet['G10'], sheet['J10'] = 0, 0
            sheet['F7'] = True
        result = analyze_file('numbers.xlsx', modified_demo(change))
        row = result['youth']['records'][0]
        self.assertEqual(row['budget_plan'], 1234.5)
        self.assertIsNone(row['budget_actual'])
        self.assertIsNone(row['participants_plan'])
        self.assertIsNone(row['participants_actual'])
        self.assertEqual(result['youth']['records'][4]['budget_actual'], 0)
        self.assertEqual(result['youth']['records'][4]['participants_actual'], 0)
        self.assertIsNone(result['youth']['records'][1]['budget_plan'])
        self.assertIn('3', result['warnings'][0])

    def test_dates_delays_and_free_text_indicators(self):
        records = analyze_file('dates.xlsx', YOUTH_DEMO_FILE.read_bytes())['youth']['records']
        self.assertEqual(records[0]['planned_date'], '2025-03-20')
        self.assertEqual(records[0]['delay_days'], 2)
        self.assertEqual(records[4]['delay_days'], -1)
        self.assertIsNone(records[6]['delay_days'])
        self.assertEqual(records[0]['indicator_plan'], '8 предприятий')
        def change(sheet):
            sheet['C6'] = 'декабрь 2027'
            sheet['D6'] = 'уточняется'
            sheet['C7'] = '31.12.2025'
            sheet['D7'] = datetime(2026, 1, 2)
        rows = analyze_file('text.xlsx', modified_demo(change))['youth']['records']
        self.assertEqual(rows[0]['year'], '2027')
        self.assertEqual(rows[0]['actual_date'], 'уточняется')
        self.assertIsNone(rows[0]['delay_days'])
        self.assertEqual(rows[1]['delay_days'], 2)

    def test_totals_and_reference_block_are_excluded(self):
        def change(sheet):
            sheet['B14'], sheet['F14'] = 'ИТОГО', 999999
            sheet['A15'] = 'СПРАВОЧНО:'
            sheet['B16'], sheet['F16'] = 'Не мероприятие', 999999
        result = analyze_file('totals.xlsx', modified_demo(change))
        self.assertEqual(len(result['youth']['records']), 8)

    def test_empty_template_reports_missing_records(self):
        def change(sheet):
            for row in sheet.iter_rows(min_row=6):
                for cell in row:
                    cell.value = None
        result = analyze_file('empty.xlsx', modified_demo(change))
        self.assertEqual(result['profile'].code, 'F09')
        self.assertEqual(result['youth']['records'], [])
        self.assertTrue(result['warnings'])

    def test_missing_header_gives_actionable_warning(self):
        def change(sheet):
            sheet['F3'] = 'Изменённый шаблон'
        result = analyze_file('header.xlsx', modified_demo(change), selected_code='F09')
        self.assertEqual(result['youth']['records'], [])
        self.assertIn('A:M', result['warnings'][0])

    def test_shifted_header_can_be_read_with_manual_form_selection(self):
        def change(sheet):
            # Keep merged cells aligned when moving a report to a lower title block.
            merges = [str(area) for area in sheet.merged_cells.ranges]
            for area in merges:
                sheet.unmerge_cells(area)
            sheet.insert_rows(1, 12)
        result = analyze_file('shifted.xlsx', modified_demo(change), selected_code='F09')
        self.assertEqual(len(result['youth']['records']), 8)
        self.assertEqual(result['warnings'], [])

    def test_upload_redirect_and_summary_link(self):
        client = app.test_client()
        response = client.post('/', data={'files': [(BytesIO(YOUTH_DEMO_FILE.read_bytes()), 'youth.xlsx')]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/youth')
        page = client.get('/youth')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'youth.xlsx', page.data)
        self.assertIn(b'"budget_actual": 192000.0', page.data)
        self.assertIn(b'/youth?file=youth.xlsx', client.get('/summary').data)
        self.assertNotIn(b'youth.xlsx', client.get('/dashboards').data)

    def test_multi_file_upload_keeps_reports_separate(self):
        client = app.test_client()
        response = client.post('/', data={'files': [
            (BytesIO(YOUTH_DEMO_FILE.read_bytes()), 'youth.xlsx'),
            (BytesIO(DEMO_FILE.read_bytes()), 'students.xlsx'),
        ]})
        self.assertEqual(response.location, '/youth')
        self.assertNotIn(b'students.xlsx', client.get('/youth').data)
        self.assertIn(b'students.xlsx', client.get('/dashboards').data)
        self.assertIn(b'youth.xlsx', client.get('/summary').data)

    def test_demo_refresh_and_session_scope(self):
        client = app.test_client()
        self.assertEqual(client.post('/youth/demo').location, '/youth')
        for _ in range(2):
            self.assertIn(YOUTH_DEMO_FILE.name.encode(), client.get('/youth').data)
        with client.session_transaction() as state:
            self.assertTrue(state['demo_mode'])
        with app.test_client().session_transaction() as state:
            self.assertNotIn('demo_mode', state)

    def test_download_and_assets(self):
        client = app.test_client()
        response = client.get('/youth/demo/download')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, YOUTH_DEMO_FILE.read_bytes())
        response.close()
        for path in ('/static/youth.js', '/static/youth.css'):
            response = client.get(path)
            self.assertEqual(response.status_code, 200)
            response.close()


if __name__ == '__main__':
    unittest.main()
