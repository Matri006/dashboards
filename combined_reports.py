"""Combine normalized reports of one form without changing their source data."""

from collections import defaultdict
from copy import deepcopy

from ETL import MONTHS


def canonical_month(value):
    normalized = str(value).strip().casefold()
    return normalized if normalized in MONTHS else value


def sum_present(values):
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def source_records(reports, field):
    return [dict(row, source_file=report["filename"])
            for report in reports for row in (report.get(field) or {}).get("records", [])]


def combine_charts(charts):
    combined = {}
    for chart in charts:
        key = (chart["title"], chart["unit"], tuple(chart["labels"]))
        target = combined.setdefault(key, {**deepcopy(chart), "groups": {}})
        for group in chart["groups"]:
            values = target["groups"].setdefault(group["name"], [None] * len(chart["labels"]))
            for index, value in enumerate(group["values"]):
                values[index] = sum_present((values[index], value))
    return [{**chart, "groups": [{"name": name, "values": values}
                                for name, values in chart["groups"].items()]}
            for chart in combined.values()]


def combine_training(reports):
    monthly = defaultdict(list)
    detail = []
    has_analytics = any(report.get("analytics") for report in reports)
    for report in reports:
        chart = report.get("chart") or {"labels": [], "values": []}
        for month, value in zip(chart["labels"], chart["values"]):
            monthly[canonical_month(month)].append(value)
        analytics = report.get("analytics")
        if analytics:
            detail.extend(dict(row, month=canonical_month(row["month"]), source_file=report["filename"])
                          for table in analytics["tables"] if table["id"] == "detail"
                          for row in table["rows"])
        else:
            detail.extend({"month": canonical_month(month), "program": "Без детализации по курсам",
                           "completed": value, "hours": None, "in_progress": None,
                           "source_file": report["filename"]}
                          for month, value in zip(chart["labels"], chart["values"]))
    months = sorted(monthly, key=lambda month: MONTHS.index(month) if month in MONTHS else len(MONTHS))
    detail.sort(key=lambda row: MONTHS.index(row["month"]) if row["month"] in MONTHS else len(MONTHS))
    chart = {"labels": months, "values": [sum_present(monthly[month]) for month in months]}
    # Keep source rows for detail and CSV; the chart groups them by month and course.
    analytics = {"tables": [{"id": "detail", "title": "Месяцы и программы", "rows": detail}]} if has_analytics else None
    return chart if monthly else None, analytics, detail


def combine_reports(reports):
    if len(reports) < 2 or len({report["code"] for report in reports}) != 1:
        raise ValueError("Для объединения нужны минимум два отчёта одной формы.")
    result = deepcopy(reports[0])
    result.update(filename=f"Все файлы этой формы ({len(reports)})", selection_key="__all__",
                  combined=True, sources=[report["filename"] for report in reports],
                  demo=all(report["demo"] for report in reports),
                  sheets=[{**sheet, "name": f'{report["filename"]} · {sheet["name"]}'}
                          for report in reports for sheet in report["sheets"]],
                  warnings=[f'{report["filename"]}: {warning}'
                            for report in reports for warning in report["warnings"]])
    code = result["code"]
    if code == "F02A":
        result["students"] = {"records": source_records(reports, "students")}
    elif code == "F09":
        result["youth"] = {"records": source_records(reports, "youth")}
    elif code == "F01":
        result["chart"], result["analytics"], result["training_source_rows"] = combine_training(reports)
    elif code == "F10":
        metrics = ("headcount", "dismissed", "hired")
        records = source_records(reports, "personnel")
        categories = {}
        reasons = defaultdict(int)
        for row in records:
            if row["total"] or row["subcategory"]:
                continue
            target = categories.setdefault(row["role"], {**row, **dict.fromkeys(metrics)})
            for key in metrics:
                target[key] = sum_present((target[key], row[key]))
        for report in reports:
            for item in report["personnel"]["reason_frequencies"]:
                reasons[item["reason"]] += item["count"]
        result["personnel"] = {
            "records": records, "category_totals": list(categories.values()),
            "totals": {key: sum_present(report["personnel"]["totals"][key] for report in reports)
                       for key in metrics},
            "reason_frequencies": [{"reason": reason, "count": count}
                                   for reason, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0]))],
        }
    else:
        tables = {}
        for report in reports:
            for table in report["additional"]["tables"]:
                key = (table["title"], tuple(table["columns"]))
                target = tables.setdefault(key, {"title": table["title"],
                                                  "columns": ["Файл", *table["columns"]], "rows": []})
                target["rows"].extend([[report["filename"], *row] for row in table["rows"]])
        result["additional"] = {
            "charts": combine_charts(chart for report in reports for chart in report["additional"]["charts"]),
            "tables": list(tables.values()), "note": result["additional"].get("note", ""),
        }
    return result
