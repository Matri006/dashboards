const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {youthSum, youthComparison, youthFilter, youthReasons, youthCsv} = require('../static/youth.js');

const rows = [
  {event: 'Форум', year: '2025', status: 'Факт заполнен', budget_plan: 100, budget_actual: 120, participants_plan: 10, participants_actual: 12, timing_reason: 'Перенос площадки', budget_reason: '', participants_reason: ''},
  {event: 'Хакатон', year: '2026', status: 'Факт заполнен', budget_plan: 50, budget_actual: null, participants_plan: 8, participants_actual: 0, timing_reason: ' перенос  площадки ', budget_reason: 'Рост цен', participants_reason: ''},
  {event: 'Встреча', year: '2026', status: 'Без факта', budget_plan: 200, budget_actual: null, participants_plan: 20, participants_actual: null, timing_reason: '', budget_reason: '', participants_reason: ''},
];

test('ratios and deltas use the same complete pairs, excluding unfilled actuals', () => {
  assert.deepEqual(youthComparison(rows, 'budget'), {count: 1, plan: 100, actual: 120, delta: 20, percent: 120});
  assert.equal(youthComparison(rows, 'participants').actual, 12);
  assert.equal(youthComparison(rows, 'participants').plan, 18);
  assert.equal(youthSum(rows, 'budget_plan'), 350);
});

test('empty values stay absent, real zero stays zero, zero plan has no ratio', () => {
  assert.equal(youthSum([], 'budget_actual'), null);
  assert.equal(youthSum([{budget_actual: 0}], 'budget_actual'), 0);
  assert.equal(youthComparison([{budget_plan: 0, budget_actual: 0}], 'budget').percent, null);
  assert.deepEqual(youthComparison([], 'budget'), {count: 0, plan: null, actual: null, delta: null, percent: null});
});

test('year, actual availability and search apply together', () => {
  assert.deepEqual(youthFilter(rows, {year: '2026', status: 'Факт заполнен', query: 'ХАК'}), [rows[1]]);
  assert.equal(youthFilter(rows, {query: 'рост цен'}).length, 1);
  assert.equal(youthFilter(rows, {year: '2024'}).length, 0);
  assert.equal(youthFilter(rows, {}).length, 3);
});

test('reasons count cells, fold whitespace and case, and filter by metric', () => {
  assert.deepEqual(youthReasons(rows)[0], {reason: 'Перенос площадки', count: 2});
  assert.deepEqual(youthReasons(rows, 'budget_reason'), [{reason: 'Рост цен', count: 1}]);
  assert.deepEqual(youthReasons([], ''), []);
});

test('CSV preserves all source fields, blanks and zero, and escapes formulas and quotes', () => {
  const csv = youthCsv([{...rows[1], event: ' \t=HYPERLINK("url")', indicator_plan: '12 проектов', indicator_actual: '11 проектов'}]);
  assert.ok(csv.startsWith('\uFEFF'));
  assert.ok(csv.includes('"\' \t=HYPERLINK(""url"")"'));
  assert.ok(csv.includes('"50";"";"Рост цен";"8";"0"'));
  assert.ok(csv.includes('"12 проектов";"11 проектов"'));
  assert.equal(csv.split('\r\n').length, 2);
  assert.equal(youthCsv([]).split('\r\n').length, 1);
});

test('page initializes, filters every view, exports and handles an empty result', () => {
  class Element {
    constructor() { this.value = ''; this.innerHTML = ''; this.textContent = ''; this.listeners = {}; this.children = []; }
    addEventListener(type, callback) { this.listeners[type] = callback; }
    replaceChildren(...children) { this.children = children; }
    append(child) { this.children.push(child); }
    add(child) { this.children.push(child); }
    click() { this.clicked = true; }
    remove() {}
  }
  const ids = ['report-data', 'report-select', 'demo-tag', 'warnings', 'year-filter', 'status-filter',
    'event-search', 'reason-filter', 'youth-kpis', 'filter-summary', 'row-count', 'budget-chart',
    'participants-chart', 'reason-chart', 'detail-body', 'export-csv', 'export-excel', 'reset-filters'];
  const elements = Object.fromEntries(ids.map(id => [id, new Element()]));
  elements['report-select'].value = '0';
  const pageRows = rows.map(row => ({...row, planned_date: '', actual_date: '', delay_days: null, indicator_plan: '', indicator_actual: ''}));
  pageRows[0].event = '<script>alert(1)</script>';
  elements['report-data'].textContent = JSON.stringify([{filename: 'example.xlsx', demo: true, warnings: ['Проверка'], youth: {records: pageRows}}]);
  let exported;
  const context = {
    document: {getElementById: id => elements[id], createElement: () => new Element(), body: new Element()},
    Option: class {constructor(text, value) { this.text = text; this.value = value; }},
    DashboardUI: {
      bindReportPicker: (reports, render) => render(reports[0]),
      renderColumns: (element, groups) => { element.groups = groups; },
    },
    Intl,
    Blob: class {constructor(parts) { exported = parts.join(''); }},
    URL: {createObjectURL: () => 'blob:example', revokeObjectURL: () => {}},
    setTimeout: callback => callback(),
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/youth.js'), 'utf8'), context);
  assert.equal(elements['row-count'].textContent, 3);
  assert.equal(elements['demo-tag'].hidden, false);
  assert.equal(elements.warnings.children.length, 1);
  assert.ok(elements['detail-body'].innerHTML.includes('&lt;script&gt;'));
  assert.ok(!elements['detail-body'].innerHTML.includes('<script>'));
  elements['year-filter'].value = '2026';
  elements['status-filter'].value = 'Факт заполнен';
  elements['year-filter'].listeners.change();
  assert.equal(elements['row-count'].textContent, 1);
  assert.deepEqual(Array.from(elements['budget-chart'].groups, group => group.name), ['Хакатон']);
  elements['export-csv'].listeners.click();
  assert.ok(exported.includes('Хакатон'));
  assert.ok(!exported.includes('Встреча'));
  elements['event-search'].value = 'Не найдено';
  elements['event-search'].listeners.input();
  assert.equal(elements['row-count'].textContent, 0);
  assert.equal(elements['export-csv'].disabled, true);
  assert.ok(elements['detail-body'].innerHTML.includes('Нет мероприятий'));
  elements['reset-filters'].listeners.click();
  assert.equal(elements['row-count'].textContent, 3);
});
