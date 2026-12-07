'use strict';

const reports = JSON.parse(document.getElementById('report-data').textContent);
const $ = id => document.getElementById(id);
const chartColors = {
  'На начало месяца': 'opening', 'На конец месяца': 'closing',
  'План': 'plan', 'Факт': 'actual', 'Трудоустроены': 'placement',
  'Записи': 'records', 'Учащиеся': 'pupils', 'Классы': 'classes', 'Наставники': 'mentors',
  'Приём / КЦП': 'intake', 'Целевые договоры': 'contracts', 'Финансирование': 'funding',
  'Обучающиеся': 'enrolled', 'Рабочие': 'operators',
  'Руководители, специалисты и служащие': 'staff', 'ИТР': 'engineers',
  'Оборудование': 'equipment', '10 класс': 'grade-10', '11 класс': 'grade-11',
  '10 класс: планируют': 'exam-planned', '11 класс: сдают': 'exam-taking',
  'Сумма чисел по программам': 'training',
};

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderChart(chart) {
  const panel = element('section', '', 'panel other-report-chart adaptive-chart');
  panel.append(element('h3', chart.title), element('p', chart.unit, 'muted'));
  const seriesColours = chart.labels.map(label => 'extra-' + chartColors[label]);
  if (chart.labels.length > 1) {
    const legend = element('div', '', 'legend');
    chart.labels.forEach((name, index) => {
      const item = element('span');
      item.append(element('i', '', seriesColours[index]), document.createTextNode(name));
      legend.append(item);
    });
    panel.append(legend);
  }
  const plot = element('div');
  const scale = chart.groups.flatMap(group => group.values.map(value => value ?? 0));
  const draw = query => {
    const groups = chart.groups.filter(group => group.name.toLocaleLowerCase('ru').includes(query))
      .map(group => ({name: group.name, series: chart.labels.map((label, index) =>
        [label, group.values[index], seriesColours[index]],
      )}));
    DashboardUI.renderColumns(plot, groups, scale, {unit: chart.unit});
  };
  if (chart.groups.length > 8) {
    const controls = element('div', '', 'chart-controls');
    const label = element('label', 'Поиск по подписям');
    const search = element('input', '', 'search-input');
    search.type = 'search';
    search.addEventListener('input', () => draw(search.value.trim().toLocaleLowerCase('ru')));
    label.append(search);
    controls.append(label);
    panel.append(controls);
  }
  panel.append(plot);
  draw('');
  return panel;
}

function renderReport(report) {
  const {charts = [], tables = [], note = ''} = report.additional ?? {};
  $('demo-tag').hidden = !report.demo;
  $('other-report-note').textContent = note;
  $('other-report-note').hidden = !note;
  $('warnings').replaceChildren(...report.warnings.map(value => element('p', value, 'notice')));
  $('other-report-charts').replaceChildren(...charts.map(renderChart));
  DashboardUI.renderDetailTables($('other-report-detail'), tables, {filename: report.filename});
}

if (reports.length) DashboardUI.bindReportPicker(reports, renderReport);
