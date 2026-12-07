"""Чтение мероприятий формы F09 из столбцов A:M."""

from datetime import date, datetime
import math
from numbers import Real
import re

from openpyxl.utils.datetime import from_excel

from detector import normalize


def _text(value):
    return "" if value is None else str(value).strip()


def _number(value, integer=False):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.replace("\u00a0", "").replace(" ", "").replace(",", "."))
        except ValueError:
            return None
    if not isinstance(value, Real) or not math.isfinite(value) or value < 0:
        return None
    if integer and value != int(value):
        return None
    return int(value) if integer else float(value)


def _date(value, epoch):
    if value is None or value == "":
        return "", None
    parsed = value
    if isinstance(value, Real) and not isinstance(value, bool):
        try:
            parsed = from_excel(value, epoch)
        except (ValueError, OverflowError):
            parsed = None
    elif isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
            try:
                parsed = datetime.strptime(value.strip(), fmt)
                break
            except ValueError:
                continue
    if isinstance(parsed, datetime):
        parsed = parsed.date()
    if isinstance(parsed, date):
        return parsed.isoformat(), parsed
    return _text(value), None


def youth_report(workbook):
    records, warnings = [], []
    found = False
    invalid = 0
    for sheet in workbook.worksheets:
        header = None
        for index, row in enumerate(sheet.iter_rows(max_row=min(sheet.max_row, 30), max_col=13, values_only=True), 1):
            names = [normalize(v) for v in row]
            if (names[1] == "мероприятие" and "сроки" in names[2]
                    and "бюджет" in names[5] and "количество участников" in names[8]
                    and "показател" in names[11]):
                header = index
                break
        if header is None:
            continue
        found = True
        for row in sheet.iter_rows(min_row=header + 1, max_col=13, values_only=True):
            names = [normalize(v) for v in row]
            if any(v.startswith("справочно") for v in names):
                break
            event = _text(row[1])
            if not event or not names[1] or names[1] == "2":
                continue
            if any(v.startswith(("итого", "всего")) for v in names[:2]):
                continue
            metrics = {}
            for key, position, integer in (
                ("budget_plan", 5, False), ("budget_actual", 6, False),
                ("participants_plan", 8, True), ("participants_actual", 9, True),
            ):
                metrics[key] = _number(row[position], integer)
                invalid += metrics[key] is None and row[position] not in (None, "")
            planned_text, planned = _date(row[2], workbook.epoch)
            actual_text, actual = _date(row[3], workbook.epoch)
            year_match = re.search(r"\b(?:19|20)\d{2}\b", planned_text)
            has_actual = bool(actual_text or _text(row[12])) or any(
                metrics[key] is not None for key in ("budget_actual", "participants_actual")
            )
            records.append({
                "event": event,
                "planned_date": planned_text,
                "actual_date": actual_text,
                "year": str(planned.year) if planned else year_match.group() if year_match else "Не указан",
                "status": "Факт заполнен" if has_actual else "Без факта",
                "delay_days": (actual - planned).days if actual and planned else None,
                "timing_reason": _text(row[4]),
                "budget_reason": _text(row[7]),
                "participants_reason": _text(row[10]),
                "indicator_plan": _text(row[11]),
                "indicator_actual": _text(row[12]),
                **metrics,
            })
    if not found:
        warnings.append("Не найдена шапка формы F09. Ожидается шаблон Шиголиной со столбцами A:M.")
    elif not records:
        warnings.append("В шаблоне F09 нет заполненных мероприятий. Загрузите заполненный отчёт или откройте демо.")
    if invalid:
        warnings.append(f"Некорректные числовые значения пропущены: {invalid}. Бюджет не может быть отрицательным, участники — дробными.")
    return {"records": records}, warnings
