"""Aggregate the reports that share the report browser and chart controls."""

from math import isfinite
from numbers import Real
import re

from detector import normalize

# The chart series use the same order as the values supplied by the readers.
CHARTS = {
    "F02B": (
        ("Контингент по вузам", "чел.", ("На начало месяца", "На конец месяца")),
        ("Трудоустройство выпускников по вузам", "чел.", ("План", "Трудоустроены")),
    ),
    "F03A": (
        ("Записи о студентах по вузам", "зап.", ("Записи",)),
        ("Записи о студентах по программам", "зап.", ("Записи",)),
    ),
    "F03B": (
        ("Записи о студентах по вузам", "зап.", ("Записи",)),
        ("Записи о студентах по статусам", "зап.", ("Записи",)),
    ),
    "F04A": (
        ("Учащиеся инженерных классов по школам", "чел.", ("Учащиеся",)),
        ("Инженерные классы по параллелям", "кл.", ("Классы",)),
    ),
    "F04B": (
        ("Наставники по категориям", "чел.", ("Наставники",)),
    ),
    "F05A": (
        ("Приём и целевые договоры по годам", "чел.", ("Приём / КЦП", "Целевые договоры")),
        ("Финансирование по годам", "₽", ("Финансирование",)),
        ("Показатели по организациям", "чел.", ("Обучающиеся", "Целевые договоры", "Трудоустроены")),
    ),
    "F05B": (
        ("Обучение персонала по программам", "чел.", ("Рабочие", "Руководители, специалисты и служащие", "ИТР")),
        ("Расходы на обучение по программам", "₽", ("Рабочие", "Руководители, специалисты и служащие", "ИТР")),
    ),
    "F06B": (
        ("Школьники на мероприятиях", "чел.", ("План", "Факт")),
        ("Финансирование мероприятий", "₽", ("План", "Факт")),
    ),
    "F07A": (
        ("Заполненные записи по аудиториям", "зап.", ("Записи",)),
        ("Заполненные записи по каналам", "зап.", ("Записи",)),
    ),
    "F07B": (
        ("Выпуск специалистов по месяцам", "чел.", ("План", "Факт")),
    ),
    "F08": (
        ("Обучение и трудоустройство по партнёрам", "чел.", ("Обучающиеся", "Целевые договоры", "Трудоустроены")),
        ("Финансирование по партнёрам", "₽", ("Финансирование",)),
    ),
    "F11": (
        ("Учащиеся по образовательным организациям", "чел.", ("Учащиеся",)),
        ("Оборудование по образовательным организациям", "шт.", ("Оборудование",)),
    ),
    "F12": (
        ("Школьники по организациям", "чел.", ("10 класс", "11 класс")),
        ("Профильные ЕГЭ по организациям", "чел.", ("10 класс: планируют", "11 класс: сдают")),
    ),
    "FEX": (
        ("Числовые показатели по месяцам", "чел.", ("Сумма чисел по программам",)),
    ),
}

NOTES = {
    "F03A": "В графиках учитываются заполненные строки реестра.",
    "F03B": "В графиках учитываются заполненные строки реестра.",
    "F04B": "В каждой категории повторяющиеся ФИО наставников учитываются один раз.",
    "F05A": "Годы, отмеченные как плановые в Excel, показаны отдельно.",
    "F05B": "Показатели берутся из итоговых строк категорий. Один работник может учитываться в нескольких программах.",
    "F06B": "Количество школьников показано по мероприятиям. Повторные участия возможны.",
    "F07A": "Учитываются строки, в которых заполнены описание или периодичность.",
    "FEX": "Суммируются числовые значения по программам. Текстовые сводки и строки итога исключены.",
}

TOTAL_PREFIXES = ("итого", "всего", "справочно")
MONTH_PATTERN = re.compile(r"^(январь|февраль|март|апрель|май|июнь|июль|август|сентябрь|октябрь|ноябрь|декабрь)\b")


def text(value):
    return " ".join(str(value).split()) if value is not None else ""


def label(value):
    return text(value) if re.search(r"[а-яёa-z]", text(value), flags=re.I) else ""


def number(value):
    if isinstance(value, str):
        try:
            value = float("".join(value.split()).replace(",", "."))
        except ValueError:
            return None
    if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) and value >= 0:
        return value
    return None


def total(*values):
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def footer(*values):
    return any(normalize(value).startswith(TOTAL_PREFIXES) for value in values)


def read_rows(sheet, start, width):
    if (sheet.max_row or 0) < start:
        return ()
    return sheet.iter_rows(min_row=start, max_col=width, values_only=True)


def headers(workbook, width, clues):
    """Yield the first anchored header of each matching worksheet."""
    for sheet in workbook.worksheets:
        candidates = sheet.iter_rows(max_row=min(sheet.max_row or 0, 30), max_col=width, values_only=True)
        for index, row in enumerate(candidates, 1):
            if all(fragment in normalize(row[column]) for column, fragment in clues.items()):
                yield sheet, index, row
                break


class ReportData:
    def __init__(self, definitions):
        self.definitions = definitions
        self.values = [dict() for _ in definitions]
        self.tables = []

    def table(self, title, *columns):
        rows = []
        self.tables.append({"title": title, "columns": columns, "rows": rows})
        return rows.append

    def add(self, chart, name, *values):
        if not name or all(value is None for value in values):
            return
        rows = self.values[chart]
        if name in rows:
            rows[name] = tuple(total(a, b) for a, b in zip(rows[name], values))
        else:
            rows[name] = values

    def payload(self):
        return [
            {
                "title": title,
                "unit": unit,
                "labels": list(series),
                "groups": [{"name": name, "values": values} for name, values in rows.items()],
            }
            for (title, unit, series), rows in zip(self.definitions, self.values) if rows
        ]


def monthly_students(workbook, charts):
    add_row = charts.table("Контингент и движение студентов", "Вуз", "Год набора", "Вид обучения",
                           "Договоры", "На начало месяца", "На конец месяца", "Ушли в академотпуск",
                           "Отчислены", "Расторгнуты", "План трудоустройства", "Трудоустроены")
    found = False
    for sheet, index, _ in headers(workbook, 23, {7: "образовательной организации", 14: "контингент студентов", 15: "контингент студентов"}):
        found = True
        for row in read_rows(sheet, index + 3, 23):
            university = label(row[7])
            if university and not footer(*row[:8]):
                counts = [number(row[column]) for column in (11, 14, 15, 16, 17, 20, 21, 22)]
                if any(value is not None for value in counts):
                    add_row([university, text(row[3]) or None, label(row[5]) or None, *counts])
                charts.add(0, university, counts[1], counts[2])
                charts.add(1, university, counts[-2], counts[-1])
    return found


def student_register(workbook, charts, code):
    tracked = code == "F03A"
    university = 4 if tracked else 3
    segment = 8 if tracked else 11
    clues = {university: "образовательн", 10: "студента", segment: "программы" if tracked else "статус студента"}
    add_row = charts.table("Записи реестра без ФИО", "Вуз", "Год набора", "Программа" if tracked else "Статус", "Записей")
    counts = {}
    found = False
    for sheet, index, _ in headers(workbook, 12, clues):
        found = True
        for row in read_rows(sheet, index + (2 if tracked else 3), 12):
            if label(row[10]) and not footer(*row[:2]):
                school = label(row[university]) or "Вуз не указан"
                category = label(row[segment]) or "Не указано"
                key = (school, text(row[1 if tracked else 5]) or None, category)
                counts[key] = counts.get(key, 0) + 1
                charts.add(0, school, 1)
                charts.add(1, category, 1)
    for key, count in counts.items():
        add_row([*key, count])
    return found


def engineering_classes(workbook, charts):
    add_row = charts.table("Инженерные классы по школам", "Организация ОДК", "Школа", "Статус",
                           *(f"{grade} класс" for grade in range(5, 12)), "Учащиеся", "Преподаватели с повышением квалификации")
    found = False
    for sheet, index, _ in headers(workbook, 15, {2: "образовательная организация партнер", 6: "количество инженерных классов", 13: "количество учащихся"}):
        found = True
        organisation = ""
        for row in read_rows(sheet, index + 3, 15):
            if footer(*row[:3]):
                organisation = ""
                continue
            organisation = label(row[1]) or organisation
            school = label(row[2])
            if not school:
                continue
            values = [number(value) for value in row[6:15]]
            if any(value is not None for value in values):
                add_row([organisation or None, school, label(row[3]) or None, *values])
            charts.add(0, school, values[7])
            for grade, count in enumerate(values[:7], 5):
                charts.add(1, f"{grade} класс", count)
    return found


def mentor_register(workbook, charts):
    add_row = charts.table("Наставники и назначения по категориям", "Категория", "Наставников",
                           "Наставников с данными об обучении", "Строк с назначенными студентами")
    found = False
    by_category = {}
    for sheet, index, _ in headers(workbook, 12, {1: "категория наставника", 2: "фио наставника"}):
        found = True
        for row in read_rows(sheet, index + 3, 12):
            mentor = normalize(label(row[2]))
            if not mentor or footer(row[0], row[1]):
                continue
            category = label(row[1]) or "Категория не указана"
            item = by_category.setdefault(normalize(category), [category, set(), set(), 0])
            item[1].add(mentor)
            if text(row[7]) or text(row[8]):
                item[2].add(mentor)
            if label(row[11]):
                item[3] += 1
    for category, mentors, trained, assignments in by_category.values():
        charts.add(0, category, len(mentors))
        add_row([category, len(mentors), len(trained), assignments])
    return found


def federal_project(workbook, charts):
    add_year = charts.table("Показатели по организациям и годам", "Организация ОДК", "Период", "Партнёрские организации",
                            "Программы", "Приём / КЦП", "Целевые договоры", "Трудоустройство",
                            "Переходящий контингент", "Финансирование, ₽")
    add_program = charts.table("Программы партнёров", "Организация ОДК", "Партнёр", "Программа",
                               "Обучающиеся", "Целевые договоры", "Трудоустроены")
    found = False
    for sheet, index, row in headers(workbook, 41, {1: "организация одк", 2: "год"}):
        metrics = next(iter(read_rows(sheet, index + 1, 41)), ())
        if not metrics or "образовательных организаций" not in normalize(metrics[2]):
            continue
        found = True
        years = [(column, text(value)) for column, value in enumerate(row)
                 if re.search(r"\b20\d\d\b", text(value)) and "год" in normalize(value)]
        for record in read_rows(sheet, index + 3, 41):
            if not label(record[1]) or footer(*record[:2]):
                continue
            for column, year in years:
                if column + 6 < len(record):
                    values = [number(value) for value in record[column:column + 7]]
                    if any(value is not None for value in values):
                        add_year([label(record[1]), year, *values])
                    charts.add(0, year, values[2], values[3])
                    charts.add(1, year, values[6])

    for sheet, index, _ in headers(workbook, 19, {1: "наименование организации одк", 2: "получатель гранта", 7: "перечень образовательных программ"}):
        found = True
        organisation = partner = ""
        for row in read_rows(sheet, index + 3, 19):
            if footer(*row[:3]):
                organisation = partner = ""
                continue
            new_organisation = label(row[1])
            if new_organisation and new_organisation != organisation:
                organisation, partner = new_organisation, ""
            partner = label(row[2]) or partner
            values = [number(value) for value in row[10:13]]
            if organisation and any(value is not None for value in values):
                add_program([organisation, partner or None, label(row[8]) or None, *values])
            charts.add(2, organisation, *values)
    return found


def personnel_training(workbook, charts):
    add_row = charts.table("Показатели по программам и категориям", "Программа", "Категория персонала",
                           "Обучение, чел.", "Расходы, ₽")
    found = False
    categories = {
        "месячная форм по рабочим": {"1": 0},
        "месячная форм по рсс": {"1": 1, "2": 2},
    }
    programs = ("Повышение квалификации", "Переподготовка", "Второе образование", "Магистратура", "Обязательное обучение")
    values = [[dict() for _ in programs] for _ in range(2)]
    for sheet, index, _ in headers(workbook, 34, {1: "номер строки", 2: "категория персонала", 3: "показатели"}):
        category_ids = categories.get(normalize(sheet.title))
        if not category_ids:
            continue
        found = True
        category = None
        for row in read_rows(sheet, index + 3, 34):
            if row[1] is not None:
                category = category_ids.get(text(row[1]).rstrip("."))
            unit = normalize(row[3])
            if category is None or unit not in {"чел", "руб"}:
                continue
            for program, start in enumerate(range(4, 34, 6)):
                aggregate = number(row[start + 5])
                if aggregate is None:
                    aggregate = total(*(number(value) for value in row[start:start + 5]))
                chart = 0 if unit == "чел" else 1
                values[chart][program][category] = aggregate
    for chart, entries in enumerate(values):
        for program, amounts in zip(programs, entries):
            charts.add(chart, program, *(amounts.get(category) for category in range(3)))
    for i, program in enumerate(programs):
        for category, caption in enumerate(CHARTS["F05B"][0][2]):
            trained, expense = values[0][i].get(category), values[1][i].get(category)
            if trained is not None or expense is not None:
                add_row([program, caption, trained, expense])
    return found


def school_outreach(workbook, charts):
    add_row = charts.table("План и факт по мероприятиям", "Мероприятие", "Уровень", "Начало", "Окончание",
                           "Школьники: план", "Школьники: факт", "Расходы: план, ₽", "Расходы: факт, ₽")
    found = False
    for sheet, index, _ in headers(workbook, 9, {0: "профориентационное мероприятие", 5: "количество школьников", 7: "финансирование"}):
        found = True
        for row in read_rows(sheet, index + 3, 9):
            event = label(row[0])
            if event and not footer(row[0]):
                values = [number(value) for value in row[5:9]]
                if any(value is not None for value in values):
                    add_row([event, label(row[1]) or None, text(row[3]) or None, text(row[4]) or None, *values])
                charts.add(0, event, *values[:2])
                charts.add(1, event, *values[2:])
    return found


def information_outreach(workbook, charts):
    add_row = charts.table("Каналы и периодичность", "Аудитория", "Канал", "Периодичность", "Описание заполнено")
    found = False
    for sheet, index, _ in headers(workbook, 5, {0: "инструменты распространения информации", 2: "краткое описание", 4: "периодичность"}):
        found = True
        audience = "Аудитория не указана"
        for row in read_rows(sheet, index + 1, 5):
            channel = label(row[0])
            if normalize(channel).startswith("инструменты распространения информации"):
                heading = normalize(channel)
                if "среди работников" in heading:
                    audience = "Работники организации"
                elif "образовательных организациях" in heading:
                    audience = "Образовательные организации"
                elif "внешней среде" in heading:
                    audience = "Внешняя аудитория"
                continue
            if channel and not footer(channel) and (text(row[2]) or text(row[4])):
                charts.add(0, audience, 1)
                charts.add(1, channel, 1)
                add_row([audience, channel, text(row[4]) or None, "Да" if text(row[2]) else "Нет"])
    return found


def multi_skilled(workbook, charts):
    add_row = charts.table("План и фактический выпуск", "Месяц", "План, чел.", "Факт, чел.", "Отклонение, чел.")
    found = False
    for sheet, index, row in headers(workbook, 28, {0: "численность мультиквалифицированных специалистов", 1: "2025 чел", 3: "всего чел"}):
        found = True
        records = iter(read_rows(sheet, index + 1, 28))
        next(records, None)  # Plan/fact labels.
        organisation = next(records, ())
        if not organisation:
            continue
        for column, value in enumerate(row[:-1]):
            match = MONTH_PATTERN.match(normalize(value))
            if match:
                plan, actual = number(organisation[column]), number(organisation[column + 1])
                charts.add(0, text(value), plan, actual)
                if plan is not None or actual is not None:
                    delta = actual - plan if plan is not None and actual is not None else None
                    add_row([text(value), plan, actual, delta])
    return found


def short_federal_project(workbook, charts):
    add_row = charts.table("Показатели по партнёрам и программам", "Партнёр", "Программа", "Обучающиеся",
                           "Целевые договоры", "Трудоустроены", "Финансирование, ₽", "Год финансирования")
    found = False
    for sheet, index, _ in headers(workbook, 16, {1: "образовательная организация партнер", 6: "перечень образовательных программ", 12: "финансовое обеспечение"}):
        found = True
        partner = ""
        for row in read_rows(sheet, index + 3, 16):
            if footer(*row[:2]):
                partner = ""
                continue
            partner = label(row[1]) or partner
            values = [number(value) for value in (*row[9:12], row[13])]
            if partner and any(value is not None for value in values):
                add_row([partner, label(row[7]) or None, *values, text(row[14]) or None])
            charts.add(0, partner, *values[:3])
            charts.add(1, partner, values[3])
    return found


def simple_engineering_classes(workbook, charts):
    add_row = charts.table("Классы и оборудование", "Школа", "Статус", "Инженерный класс",
                           "Учащиеся", "Оборудование", "Количество, шт.")
    found = False
    for sheet, index, _ in headers(workbook, 8, {1: "образовательная организация партнер", 5: "количество обучающихся", 6: "материально техническое оснащение"}):
        found = True
        partner = ""
        for row in read_rows(sheet, index + 3, 8):
            if footer(*row[:2]):
                partner = ""
                continue
            partner = label(row[1]) or partner
            students, equipment = number(row[5]), number(row[7])
            if partner and (students is not None or equipment is not None):
                add_row([partner, label(row[2]) or None, label(row[4]) or None, students,
                         label(row[6]) or None, equipment])
            charts.add(0, partner, students)
            charts.add(1, partner, equipment)
    return found


def exam_plans(workbook, charts):
    add_row = charts.table("Школьники и профильные ЕГЭ", "Организация",
                           "10 класс: всего", "10 класс: планируют юноши", "10 класс: планируют девушки", "10 класс: планируют всего",
                           "11 класс: всего", "11 класс: сдают юноши", "11 класс: сдают девушки", "11 класс: сдают всего")
    found = False
    for sheet, index, _ in headers(workbook, 11, {1: "наименование организации одк", 3: "десятиклассники", 7: "одиннадцатиклассники"}):
        found = True
        for row in read_rows(sheet, index + 4, 11):
            organisation = label(row[1])
            if not organisation or footer(*row[:2]):
                continue
            younger = [number(value) for value in row[3:7]]
            older = [number(value) for value in row[7:11]]
            for cohort in (younger, older):
                if cohort[3] is None:
                    cohort[3] = total(*cohort[1:3])
            if any(value is not None for value in (*younger, *older)):
                add_row([organisation, *younger, *older])
            charts.add(0, organisation, younger[0], older[0])
            charts.add(1, organisation, younger[3], older[3])
    return found


def auxiliary_training(workbook, charts):
    add_row = charts.table("Числовые ячейки по программам", "Лист", "Программа", "Месяц", "Число из отчёта")
    found = False
    for sheet, index, row in headers(workbook, 13, {0: "программа обучения", 1: "январь"}):
        found = True
        months = [(i, match[1]) for i, value in enumerate(row[1:], 1) if (match := MONTH_PATTERN.match(normalize(value)))]
        for record in read_rows(sheet, index + 1, 13):
            if label(record[0]) and not footer(record[0]):
                for column, month in months:
                    value = number(record[column])
                    if value is not None:
                        add_row([sheet.title, label(record[0]), month.capitalize(), value])
                        charts.add(0, month.capitalize(), value)
    return found


READERS = {
    "F02B": monthly_students,
    "F03A": lambda workbook, charts: student_register(workbook, charts, "F03A"),
    "F03B": lambda workbook, charts: student_register(workbook, charts, "F03B"),
    "F04A": engineering_classes,
    "F04B": mentor_register,
    "F05A": federal_project,
    "F05B": personnel_training,
    "F06B": school_outreach,
    "F07A": information_outreach,
    "F07B": multi_skilled,
    "F08": short_federal_project,
    "F11": simple_engineering_classes,
    "F12": exam_plans,
    "FEX": auxiliary_training,
}


def additional_report(workbook, code):
    charts = ReportData(CHARTS[code])
    found = READERS[code](workbook, charts)
    payload = charts.payload()
    warnings = []
    if not found:
        warnings.append("Не найдена шапка этой формы. Проверьте шаблон отчёта.")
    elif not payload:
        warnings.append("В форме нет заполненных данных для диаграмм.")
    return {"charts": payload, "tables": [table for table in charts.tables if table["rows"]],
            "note": NOTES.get(code, "")}, warnings
