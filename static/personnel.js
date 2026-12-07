'use strict';
const reports = JSON.parse(document.getElementById('report-data').textContent);
const $ = id => document.getElementById(id);
const fmt = value => value === null ? '-' : new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 1}).format(value);
const metrics = [
  ['headcount', 'Среднесписочная численность'],
  ['dismissed', 'Уволено за период'],
  ['hired', 'Принято за период']
];
const colors = {headcount: 'personnel-headcount', dismissed: 'personnel-dismissed', hired: 'personnel-hired'};

function renderReport(report) {
  $('demo-tag').hidden = !report.demo;
  $('warnings').replaceChildren();
  report.warnings.forEach(warning => {
    const message = document.createElement('p');
    message.className = 'notice';
    message.textContent = warning;
    $('warnings').append(message);
  });

  const data = report.personnel;
  $('personnel-kpis').innerHTML = metrics.map(([key, label]) =>
    `<article class="metric"><h2 class="metric__label">${label}</h2><p class="metric__value">${fmt(data.totals[key])}</p><p class="metric__note">По строке «ИТОГО», человек</p></article>`
  ).join('');

  const categories = (data.category_totals ?? data.records).filter(row => !row.total && !row.subcategory
    && metrics.some(([key]) => row[key] !== null)).map(row => ({
    name: row.role, series: metrics.map(([key, label]) => [label, row[key], colors[key]]),
  }));
  DashboardUI.renderColumns($('personnel-category-chart'), categories, undefined, {
    unit: 'чел.', empty: 'Числовые показатели в этой книге не заполнены.',
  });

  const topCount = data.reason_frequencies[0]?.count;
  const reasons = data.reason_frequencies.map(({reason, count}) => ({
    name: reason, series: [['Упоминания', count, 'personnel-reason']],
    note: count === topCount ? 'Наиболее частая причина' : '',
  }));
  DashboardUI.renderColumns($('personnel-reason-chart'), reasons, undefined, {
    empty: 'В отчёте не указаны причины увольнения.',
  });

  const tables = data.records.length ? [{
    title: 'Движение персонала по категориям',
    columns: [...(report.combined ? ['Файл'] : []), 'Категория персонала', ...metrics.map(([, label]) => label), 'Причины увольнения'],
    rows: data.records.map(row => [...(report.combined ? [row.source_file] : []), row.role, ...metrics.map(([key]) => row[key]), row.reasons || null]),
    rowClasses: data.records.map(row => row.total ? 'personnel-total' : row.subcategory ? 'personnel-subcategory' : ''),
  }] : [];
  DashboardUI.renderDetailTables($('personnel-detail'), tables, {
    filename: report.filename, note: 'Подкатегории показаны отдельно от итогов по основным категориям.',
  });
}

if (reports.length) DashboardUI.bindReportPicker(reports, renderReport);
