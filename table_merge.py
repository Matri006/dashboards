"""Append ordinary Excel tables by column names, independently of report forms."""

from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


MAX_TABLE_ROWS = 100_000
MAX_TABLE_COLUMNS = 256
MAX_TABLE_CELLS = 1_000_000


def header_key(value):
    return " ".join(str(value).split()).casefold()


def merge_tables(files, *, header_row=1, all_sheets=False, include_source=True):
    """Return one values-only table. Reject incompatible or ambiguous headers."""
    if not 1 <= header_row <= 100:
        raise ValueError("Строка заголовков должна быть числом от 1 до 100.")
    if not files or (len(files) < 2 and not all_sheets):
        raise ValueError("Выберите минимум два файла или включите объединение всех листов.")

    output = Workbook()
    target = output.active
    target.title = "Объединённая таблица"
    columns = None
    source_columns = []
    row_count = 0
    table_count = 0
    try:
        for filename, content in files:
            if not filename.lower().endswith(".xlsx"):
                raise ValueError(f"{filename}: поддерживаются только файлы .xlsx.")
            with BytesIO(content) as raw_stream, BytesIO(content) as values_stream:
                raw_book = load_workbook(raw_stream, read_only=True, data_only=False)
                try:
                    values_book = load_workbook(values_stream, read_only=True, data_only=True)
                    try:
                        worksheets = raw_book.worksheets if all_sheets else raw_book.worksheets[:1]
                        for raw_sheet in worksheets:
                            where = f"{filename} · {raw_sheet.title}"
                            if raw_sheet.max_row is None or raw_sheet.max_column is None:
                                raw_sheet.calculate_dimension(force=True)
                            if raw_sheet.max_column > MAX_TABLE_COLUMNS:
                                raise ValueError(f"{where}: лист содержит больше {MAX_TABLE_COLUMNS} столбцов, включая пустые оформленные столбцы.")
                            if raw_sheet.max_row and raw_sheet.max_row > header_row + MAX_TABLE_ROWS:
                                raise ValueError(f"{where}: лист превышает лимит {MAX_TABLE_ROWS:,} строк после шапки.")
                            width = min(raw_sheet.max_column or MAX_TABLE_COLUMNS + 1, MAX_TABLE_COLUMNS + 1)
                            raw_rows = raw_sheet.iter_rows(min_row=header_row, max_col=width)
                            values_rows = values_book[raw_sheet.title].iter_rows(min_row=header_row, max_col=width)
                            header = list(next(raw_rows, ()))
                            next(values_rows, ())
                            while header and header[-1].value in (None, ""):
                                header.pop()
                            if not header:
                                if any(cell.value not in (None, "") for row in raw_rows for cell in row):
                                    raise ValueError(f"{where}: строка заголовков пуста. Укажите правильный номер строки.")
                                continue
                            if len(header) > MAX_TABLE_COLUMNS:
                                raise ValueError(f"{where}: допускается до {MAX_TABLE_COLUMNS} столбцов.")
                            if any(cell.value in (None, "") or not header_key(cell.value) or cell.data_type in ("f", "e")
                                   for cell in header):
                                raise ValueError(f"{where}: у каждого столбца должно быть непустое название без формул и ошибок.")
                            names = [" ".join(str(cell.value).split()) for cell in header]
                            keys = [header_key(name) for name in names]
                            if len(set(keys)) != len(keys):
                                raise ValueError(f"{where}: названия столбцов повторяются. Сделайте их уникальными.")
                            if columns is None:
                                columns = keys
                                if include_source:
                                    used = set(keys)
                                    for label in ("Исходный файл", "Исходный лист"):
                                        title, number = label, 2
                                        while header_key(title) in used:
                                            title = f"{label} ({number})"
                                            number += 1
                                        source_columns.append(title)
                                        used.add(header_key(title))
                                target.append([*source_columns, *names])
                                for cell in target[1]:
                                    cell.data_type = "s"
                                    cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
                                    cell.fill = PatternFill("solid", fgColor="243B55")
                                    cell.alignment = Alignment(wrap_text=True, vertical="center")
                                target.row_dimensions[1].height = 30
                            elif set(keys) != set(columns):
                                missing = [key for key in columns if key not in keys]
                                extra = [key for key in keys if key not in columns]
                                details = []
                                if missing:
                                    details.append("отсутствуют: " + ", ".join(missing))
                                if extra:
                                    details.append("лишние: " + ", ".join(extra))
                                raise ValueError(f"{where}: столбцы отличаются от первой таблицы ({'; '.join(details)}).")
                            table_count += 1
                            positions = [keys.index(key) for key in columns]
                            for raw_row, values_row in zip(raw_rows, values_rows):
                                if not any(cell.value not in (None, "") for cell in raw_row):
                                    continue
                                if any(cell.value not in (None, "") for cell in raw_row[len(keys):]):
                                    raise ValueError(f"{where}: есть данные в столбце без заголовка.")
                                row_count += 1
                                if row_count > MAX_TABLE_ROWS or (row_count + 1) * (len(columns) + len(source_columns)) > MAX_TABLE_CELLS:
                                    raise ValueError("Результат превышает лимит 100 000 строк или 1 000 000 ячеек. Выберите меньше файлов.")
                                result_row = row_count + 1
                                if include_source:
                                    for index, value in enumerate((filename, raw_sheet.title), 1):
                                        cell = target.cell(result_row, index, value)
                                        cell.data_type = "s"
                                for offset, position in enumerate(positions, len(source_columns) + 1):
                                    original, cached = raw_row[position], values_row[position]
                                    if original.data_type == "f" and cached.value is None:
                                        raise ValueError(f"{where}, {original.coordinate}: у формулы нет сохранённого значения. Пересчитайте и сохраните файл в Excel.")
                                    cell = target.cell(result_row, offset, cached.value)
                                    if isinstance(cached.value, str) and cached.data_type != "e":
                                        cell.data_type = "s"
                                    cell.number_format = cached.number_format or "General"
                    finally:
                        values_book.close()
                finally:
                    raw_book.close()
        if table_count < 2:
            raise ValueError("Для объединения нужны минимум две непустые таблицы с заголовками.")
        if not row_count:
            raise ValueError("В выбранных таблицах нет строк данных.")
        target.freeze_panes = "A2"
        target.auto_filter.ref = target.dimensions
        for index in range(1, target.max_column + 1):
            target.column_dimensions[get_column_letter(index)].width = 24
        result = BytesIO()
        output.save(result)
        result.seek(0)
        return result
    finally:
        output.close()
