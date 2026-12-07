"""Export the rows currently selected in a dashboard table."""

from io import BytesIO
from math import isfinite

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from table_merge import MAX_TABLE_CELLS, MAX_TABLE_COLUMNS, MAX_TABLE_ROWS


def export_table(columns, rows):
    if not isinstance(columns, list) or not columns or len(columns) > MAX_TABLE_COLUMNS:
        raise ValueError("У таблицы должны быть заголовки, не более 256 столбцов.")
    if any(not isinstance(value, str) or not value.strip() or len(value) > 32767 for value in columns):
        raise ValueError("Некорректное название столбца.")
    if not isinstance(rows, list) or len(rows) > MAX_TABLE_ROWS or (len(rows) + 1) * len(columns) > MAX_TABLE_CELLS:
        raise ValueError("Таблица превышает лимит строк или ячеек для выгрузки.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Данные отчёта"
    try:
        for index, row in enumerate([columns, *rows], 1):
            if not isinstance(row, list) or len(row) != len(columns):
                raise ValueError("Количество значений строки не совпадает с количеством столбцов.")
            for position, value in enumerate(row, 1):
                if value is not None and not isinstance(value, (str, bool, int, float)):
                    raise ValueError("Ячейка содержит неподдерживаемое значение.")
                if isinstance(value, (int, float)) and (abs(value) > 1e308 or not isfinite(value)):
                    raise ValueError("В таблице есть некорректное число.")
                if isinstance(value, str) and len(value) > 32767:
                    raise ValueError("Текст ячейки превышает ограничение Excel.")
                cell = sheet.cell(index, position, value)
                if isinstance(value, str):
                    cell.data_type = "s"
                if index == 1:
                    cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="243B55")
                    cell.alignment = Alignment(wrap_text=True)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.row_dimensions[1].height = 32
        for index in range(1, len(columns) + 1):
            sheet.column_dimensions[get_column_letter(index)].width = 26
        result = BytesIO()
        book.save(result)
        result.seek(0)
        return result
    finally:
        book.close()
