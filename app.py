"""Загрузка Excel-отчётов, объединение данных и дашборды."""

from functools import lru_cache
from zipfile import BadZipFile
from pathlib import Path
import os
from secrets import token_hex
from xml.etree.ElementTree import ParseError

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for, session, send_file
from openpyxl.utils.exceptions import InvalidFileException

from additional_reports import CHARTS
from analyzer import analyze_file
from combined_reports import combine_reports
from detector import PROFILES, PROFILE_BY_CODE
from table_merge import merge_tables
from excel_export import export_table
import report_store


app = Flask(__name__)
app.secret_key = os.environ.get("DASHBOARDS_SECRET_KEY") or token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
DEMO_FILE = Path(__file__).parent / "examples" / "Зафарова_демо.xlsx"
TRAINING_DEMO_FILE = DEMO_FILE.with_name("Обучение_демо.xlsx")
YOUTH_DEMO_FILE = DEMO_FILE.with_name("Шиголина_демо.xlsx")
PERSONNEL_FILE = DEMO_FILE.with_name("10. УРП Движение персонала в возрасте до 35 лет.xlsx")
ADDITIONAL_DEMOS = {code: DEMO_FILE.parent / "reports" / f"{code}_демо.xlsx" for code in CHARTS}
ADDITIONAL_DASHBOARDS = {"F10": "personnel", "F09": "youth", **dict.fromkeys(CHARTS, "other_reports")}
REPORT_ENDPOINTS = {"F01": "training", "F02A": "dashboards", **ADDITIONAL_DASHBOARDS}
app.config["MAX_CONTENT_LENGTH"] = 210 * 1024 * 1024
MAX_FILES = 20
MAX_FILE_SIZE = 10 * 1024 * 1024


def report_url(code, filename=None):
    endpoint = REPORT_ENDPOINTS[code]
    values = {"form": code} if endpoint == "other_reports" else {}
    if filename is not None:
        values["file"] = filename
    return url_for(endpoint, **values)


@app.context_processor
def report_navigation():
    return {"navigation_profiles": PROFILES, "report_url": report_url}


@app.route("/", methods=["GET", "POST"])
def index():
    results = []
    page_error = None
    if request.method == "POST":
        files = [file for file in request.files.getlist("files") if file.filename]
        selected_code = request.form.get("form_type", "")
        if len(files) > MAX_FILES:
            page_error = f"Можно загрузить не более {MAX_FILES} файлов за раз."
        elif not files:
            page_error = "Выберите хотя бы один Excel-файл."
        else:
            for file in files:
                try:
                    content = file.read(MAX_FILE_SIZE + 1)
                    if len(content) > MAX_FILE_SIZE:
                        raise ValueError("Файл больше 10 МБ")
                    result = analyze_file(file.filename, content, selected_code)
                    results.append(result)
                except (ValueError, InvalidFileException, BadZipFile, OSError, KeyError):
                    results.append({"filename": file.filename, "error": "Не удалось прочитать файл. Проверьте, что это исправная книга .xlsx."})
            if results and all(result.get("profile") for result in results):
                session.pop("demo_mode", None)
                session["report_key"] = report_store.save(results)
                codes = {result["profile"].code for result in results}
                priority = (*ADDITIONAL_DASHBOARDS, "F02A", "F01")
                target = next(code for code in priority if code in codes)
                return redirect(report_url(target))
    return render_template("index.html", profiles=PROFILES, results=results, page_error=page_error)


@app.route("/merge-tables", methods=["GET", "POST"])
def merge_excel_tables():
    options = {"header_row": request.form.get("header_row", "1"),
               "all_sheets": request.form.get("all_sheets") == "1",
               "include_source": request.method == "GET" or request.form.get("include_source") == "1"}
    error = None
    if request.method == "POST":
        try:
            uploads = [file for file in request.files.getlist("files") if file.filename]
            if not uploads:
                raise ValueError("Выберите Excel-файлы для объединения.")
            if len(uploads) > MAX_FILES:
                raise ValueError(f"Можно объединить не более {MAX_FILES} файлов за раз.")
            files = []
            for file in uploads:
                content = file.read(MAX_FILE_SIZE + 1)
                if len(content) > MAX_FILE_SIZE:
                    raise ValueError(f"{file.filename}: файл больше 10 МБ.")
                files.append((file.filename, content))
            if request.form.get("action") == "import_reports":
                if len(files) < 2:
                    raise ValueError("Для объединённого отчёта выберите минимум два файла одной формы.")
                selected = request.form.get("form_type", "")
                results = [analyze_file(filename, content, selected) for filename, content in files]
                if any(not result.get("profile") for result in results):
                    raise ValueError("Не удалось определить форму всех файлов. Укажите тип формы или используйте скачивание обычной таблицы.")
                if any(warning.startswith(("Не найден", "Не найдена")) for result in results for warning in result["warnings"]):
                    raise ValueError("В одном из файлов не найдена шапка выбранной формы. Проверьте тип отчёта и исходные файлы.")
                prepared = [{**result, "code": result["profile"].code, "title": result["profile"].title}
                            for result in results]
                merged = combine_reports(prepared)
                merged["filename"] = f'Объединённый отчёт {merged["code"]} ({len(files)} файлов)'
                session["report_key"] = report_store.save([merged])
                session.pop("demo_mode", None)
                return redirect(report_url(merged["code"], "__all__"))
            try:
                header_row = int(options["header_row"])
            except ValueError:
                raise ValueError("Укажите номер строки заголовков от 1 до 100.") from None
            result = merge_tables(files, header_row=header_row, all_sheets=options["all_sheets"],
                                  include_source=options["include_source"])
            return send_file(result, as_attachment=True, download_name="Объединённая_таблица.xlsx",
                             mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        except ValueError as exc:
            error = str(exc)
        except (InvalidFileException, BadZipFile, OSError, KeyError, ParseError, EOFError):
            error = "Не удалось прочитать файл. Проверьте, что все файлы — исправные книги .xlsx без пароля."
    return render_template("merge_tables.html", active="merge_excel_tables", profiles=PROFILES,
                           options=options, error=error), 400 if error else 200


@app.post("/export-table")
def download_table_excel():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Не удалось получить данные таблицы."), 400
    try:
        result = export_table(data.get("columns"), data.get("rows"))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return send_file(result, as_attachment=True, download_name="Данные_отчёта.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/dashboards")
def dashboards():
    reports = dashboard_reports("F02A")
    return render_template("dashboards.html", reports=reports, active="students")


def current_reports():
    results = [] if session.get("demo_mode") else report_store.get(session.get("report_key"))
    if not results:
        results = demo_reports()
    return [{"filename": r["filename"], "code": r["profile"].code,
                "title": r["profile"].title, "demo": r.get("demo", False),
                "students": r.get("students"), "chart": r.get("chart"),
                "analytics": r.get("analytics"), "youth": r.get("youth"), "personnel": r.get("personnel"),
                "additional": r.get("additional"),
                **{key: r[key] for key in ("combined", "sources", "selection_key", "training_source_rows") if key in r},
                "sheets": r["sheets"], "warnings": r["warnings"]} for r in results]


def dashboard_reports(code):
    reports = [report for report in current_reports() if report["code"] == code]
    return [combine_reports(reports), *reports] if len(reports) > 1 else reports


@app.get("/summary")
def summary():
    reports = current_reports()
    chart_form = request.args.get("chart_form", "")
    return render_template("summary.html", reports=reports, active="summary", chart_form=chart_form,
                           warning_count=sum(len(r["warnings"]) for r in reports))


@app.get("/training")
def training():
    reports = dashboard_reports("F01")
    return render_template("dashboards.html", reports=reports, active="training")


@app.get("/youth")
def youth():
    reports = dashboard_reports("F09")
    return render_template("youth.html", reports=reports, active="youth")


@app.get("/personnel")
def personnel():
    reports = dashboard_reports("F10")
    return render_template("personnel.html", reports=reports, active="personnel")


@app.get("/other-reports")
def other_reports():
    code = request.args.get("form")
    reports = [report for report in current_reports() if report["code"] in CHARTS]
    if not code:
        filename = request.args.get("file")
        selected = next((report for report in reports if report["filename"] == filename), None)
        if selected:
            return redirect(report_url(selected["code"], filename))
        return redirect(report_url(reports[0]["code"] if reports else next(iter(CHARTS))))

    if code not in CHARTS:
        abort(404)
    return render_template("other_reports.html", profile=PROFILE_BY_CODE[code], active_form=code,
                           reports=dashboard_reports(code))


@app.post("/other-reports/demo")
def other_reports_demo():
    code = request.args.get("form")
    if code and code not in CHARTS:
        abort(404)
    return activate_demo("other_reports", **({"form": code} if code else {}))


@app.get("/other-reports/demo/<code>")
def download_other_demo(code):
    path = ADDITIONAL_DEMOS.get(code)
    if path is None:
        abort(404)
    return send_file(path, as_attachment=True)


@app.get("/data-quality")
def quality():
    return render_template("quality.html", reports=current_reports(), active="quality")


@app.post("/demo")
def demo():
    return activate_demo("dashboards")


@app.post("/youth/demo")
def youth_demo():
    return activate_demo("youth")


@app.post("/personnel")
def personnel_demo():
    return activate_demo("personnel")


def activate_demo(endpoint, **values):
    session["demo_mode"] = True
    return redirect(url_for(endpoint, **values))


@lru_cache(maxsize=1)
def demo_reports():
    reports = tuple(analyze_file(path.name, path.read_bytes()) for path in
                    (DEMO_FILE, TRAINING_DEMO_FILE, YOUTH_DEMO_FILE, PERSONNEL_FILE, *ADDITIONAL_DEMOS.values()))
    for report in reports:
        report["demo"] = True
    return reports


@app.get("/youth/demo/download")
def download_youth_demo():
    return send_file(YOUTH_DEMO_FILE, as_attachment=True)


@app.get("/personnel/demo/download")
def download_personnel_demo():
    return send_file(PERSONNEL_FILE, as_attachment=True)


@app.get("/demo/training/download")
def download_training_demo():
    return send_file(TRAINING_DEMO_FILE, as_attachment=True)


@app.get("/demo/download")
def download_demo():
    return send_file(DEMO_FILE, as_attachment=True, download_name=DEMO_FILE.name)


@app.errorhandler(413)
def too_large(_error):
    if request.path == "/merge-tables":
        return render_template("merge_tables.html", active="merge_excel_tables",
                               profiles=PROFILES,
                               options={"header_row": "1", "all_sheets": False, "include_source": True},
                               error="Общий размер загрузки слишком большой. Выберите меньше файлов."), 413
    return render_template("index.html", profiles=PROFILES, results=[], page_error="Общий размер загрузки слишком большой."), 413


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
