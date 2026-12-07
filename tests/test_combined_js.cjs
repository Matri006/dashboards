const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {youthCsv, youthComparison, youthFilter} = require('../static/youth.js');
const script = name => fs.readFileSync(path.join(__dirname, '../static', name), 'utf8');

test('combined picker switches to originals, preserves links and restores aggregate selection', () => {
  for (const requested of ['__all__', 'site-b.xlsx', null]) {
    const listeners = {};
    const select = {value: '0', addEventListener: (event, callback) => {listeners[event] = callback;}};
    const note = {hidden: false};
    const shown = [];
    let replaced;
    const reports = [
      {filename: 'Все файлы этой формы (2)', selection_key: '__all__', combined: true},
      {filename: 'site-a.xlsx'}, {filename: 'site-b.xlsx'},
    ];
    const url = new URL('http://localhost/other-reports?form=F11');
    if (requested) url.searchParams.set('file', requested);
    const context = vm.createContext({URL, Intl, reports, render: report => shown.push(report),
      window: {location: {href: url.href}, history: {replaceState: (_, __, value) => {replaced = value;}}},
      document: {getElementById: id => id === 'report-select' ? select : note},
    });
    vm.runInContext(script('dashboard-ui.js') + '\nDashboardUI.bindReportPicker(reports, render);', context);
    assert.equal(shown[0], reports[requested === 'site-b.xlsx' ? 2 : 0]);
    assert.equal(note.hidden, requested === 'site-b.xlsx');
    select.value = '1';
    listeners.change();
    assert.equal(shown.at(-1), reports[1]);
    assert.equal(replaced.searchParams.get('file'), 'site-a.xlsx');
    assert.equal(replaced.searchParams.get('form'), 'F11');
    assert.equal(note.hidden, true);
    select.value = '0';
    listeners.change();
    assert.equal(replaced.searchParams.get('file'), '__all__');
    assert.equal(note.hidden, false);
  }
});

test('training combines each month and course once, keeping missing distinct from zero', () => {
  const context = vm.createContext({Intl, DashboardUI: {},
    document: {getElementById: () => ({textContent: '[]'})}});
  vm.runInContext(script('dashboard.js'), context);
  const rows = [
    {month: 'январь', program: 'Базовый курс', completed: 3},
    {month: 'январь', program: 'Базовый курс', completed: 7},
    {month: 'январь', program: 'Продвинутый курс', completed: null},
    {month: 'январь', program: 'Продвинутый курс', completed: null},
    {month: 'февраль', program: 'Базовый курс', completed: 0},
    {month: 'февраль', program: 'Базовый курс', completed: null},
  ];
  context.input = {analytics: {tables: [{id: 'detail', rows}]}};
  const result = JSON.parse(JSON.stringify(vm.runInContext('getTrainingGroups(input)', context)));
  assert.deepEqual(result, [
    {name: 'январь', series: [['Базовый курс', 10, 'course-1'], ['Продвинутый курс', null, 'course-2']]},
    {name: 'февраль', series: [['Базовый курс', 0, 'course-1']]},
  ]);
});

test('combined youth data recalculates ratios, filters rows and exports escaped source files', () => {
  const rows = [
    {source_file: 'site-a.xlsx', year: '2025', budget_plan: 100, budget_actual: 120},
    {source_file: 'site-b.xlsx', year: '2025', budget_plan: 300, budget_actual: 300},
    {source_file: ' =unsafe.xlsx', year: '2026', budget_plan: 1000, budget_actual: null},
  ];
  assert.equal(youthComparison(rows, 'budget').percent, 105);
  assert.equal(youthFilter(rows, {year: '2025'}).length, 2);
  const csv = youthCsv(rows);
  assert.ok(csv.startsWith('\uFEFF"Файл";'));
  assert.ok(csv.includes('"site-a.xlsx"'));
  assert.ok(csv.includes('"\' =unsafe.xlsx"'));
});
