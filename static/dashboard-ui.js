'use strict';

const DashboardUI = (() => {
  const formatter = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2});
  const fmt = value => value === null ? '-' : formatter.format(value);
  const escapeHtml = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  function bindReportPicker(reports, render) {
    const select = document.getElementById('report-select');
    const url = new URL(window.location.href);
    const requested = url.searchParams.get('file');
    const reportKey = report => report.selection_key ?? report.filename;
    const index = reports.findIndex(report => reportKey(report) === requested);
    if (index >= 0) select.value = String(index);
    const show = () => {
      const report = reports[Number(select.value)];
      const note = document.getElementById('combined-report-note');
      if (note) note.hidden = !report.combined;
      render(report);
    };
    select.addEventListener('change', () => {
      url.searchParams.set('file', reportKey(reports[Number(select.value)]));
      window.history.replaceState(null, '', url);
      show();
    });
    show();
  }

  function bindChartPoints(container, selector, render, {multiple = false, reset = null} = {}) {
    const targets = [...container.querySelectorAll(selector)];
    const selected = new Set();
    let preview = null;
    const refresh = () => {
      for (const target of targets) {
        const active = target.dataset.point === (preview ?? (multiple ? null : selected.values().next().value));
        target.classList.toggle('is-active', active);
        if (target.matches('button')) {
          target.setAttribute('aria-pressed', String(selected.has(target.dataset.point)));
        }
      }
      render(preview ?? selected.values().next().value ?? null, [...selected]);
    };
    for (const target of targets) {
      const point = target.dataset.point;
      target.addEventListener('pointerenter', event => {
        if (event.pointerType === 'touch') return;
        preview = point;
        refresh();
      });
      target.addEventListener('pointerleave', () => { preview = null; refresh(); });
      target.addEventListener('focus', () => {
        if (target.matches(':focus-visible')) { preview = point; refresh(); }
      });
      target.addEventListener('blur', () => { preview = null; refresh(); });
      target.addEventListener('click', () => {
        if (selected.has(point)) {
          selected.delete(point);
        } else {
          if (!multiple) selected.clear();
          selected.add(point);
        }
        preview = null;
        refresh();
      });
    }
    const clear = () => {
      selected.clear();
      preview = null;
      refresh();
    };
    reset?.addEventListener('click', clear);
    container.addEventListener('keydown', event => {
      if (event.key === 'Escape') clear();
    });
  }

  function columnScale(values) {
    let lower = 0;
    let upper = 0;
    for (const value of values) {
      lower = Math.min(lower, value);
      upper = Math.max(upper, value);
    }
    const interval = (upper - lower || 4) / 4;
    const magnitude = 10 ** Math.floor(Math.log10(interval));
    const step = ([1, 2, 2.5, 5, 10].find(factor => factor * magnitude >= interval) || 10) * magnitude;
    const min = Math.floor(lower / step);
    const max = Math.max(min + 1, Math.ceil(upper / step));
    const percent = value => (max - value / step) / (max - min) * 100;
    const ticks = Array.from({length: max - min + 1}, (_, index) => (max - index) * step);
    return {percent, ticks};
  }

  function drawColumns(container, groups, scaleValues, {
    multiple = false, unit = '', empty = 'Нет данных по выбранным фильтрам',
  } = {}) {
    if (!groups.length) {
      container.innerHTML = `<div class="empty-chart">${escapeHtml(empty)}</div>`;
      return;
    }
    const values = scaleValues ?? groups.flatMap(group => group.series.map(([, value]) => value ?? 0));
    const {percent, ticks} = columnScale(values);
    const seriesCount = groups.reduce((max, group) => Math.max(max, group.series.length), 0);
    const groupWidth = Math.max(86, seriesCount * 48 + 4);
    const display = value => value === null ? 'нет значения' : `${fmt(value)}${unit ? ' ' + unit : ''}`;
    const zero = percent(0);
    const points = [];
    const columns = groups.map(({name, series, note}) => {
      const bars = series.map(([label, value, kind]) => {
        const index = points.push({name, label, value, note}) - 1;
        const description = `${name}, ${label}: ${display(value)}`;
        const position = percent(value ?? 0);
        const top = Math.min(position, zero);
        const height = Math.abs(position - zero);
        const shape = `<span class="column-shape ${value === null ? 'is-missing' : ''}"></span>`;
        const attrs = `class="column-button ${kind}" style="--column-top:${top}%;--column-height:${height}%"`;
        if (multiple && value === null) return `<span role="img" aria-label="${escapeHtml(description)}" ${attrs}>${shape}</span>`;
        return `<button type="button" ${attrs} data-point="${index}" aria-pressed="false"
          aria-label="${escapeHtml(description)}">${shape}</button>`;
      }).join('');
      return `<div class="column-group"><div class="column-series">${bars}</div><span class="column-label" title="${escapeHtml(name)}">${escapeHtml(name)}</span></div>`;
    }).join('');
    const axis = ticks.map(value => `<span style="top:${percent(value)}%">${fmt(value)}</span>`).join('');
    const lines = ticks.map(value => `<i class="${value === 0 ? 'is-zero' : ''}" style="top:${percent(value)}%"></i>`).join('');
    const hint = multiple ? 'Выберите один или несколько столбцов, чтобы увидеть сумму.' : 'Выберите столбец, чтобы увидеть значение.';
    container.innerHTML = `<div class="column-widget" style="--compact-group-width:${groupWidth}px"><div class="column-chart">
      <div class="column-axis" aria-hidden="true">${axis}</div>
      <div class="column-scroll" tabindex="0" role="region" aria-label="Столбцы диаграммы">
        <div class="column-plot"><div class="column-grid" aria-hidden="true">${lines}</div>${columns}</div>
      </div>
    </div><div class="column-summary">
      <p class="column-total" aria-live="polite" hidden></p>
      <p class="column-readout" aria-live="polite">${hint}</p>
      ${multiple ? '<button type="button" class="button column-reset">Сбросить выбор</button>' : ''}
    </div></div>`;
    const readout = container.querySelector('.column-readout');
    const total = container.querySelector('.column-total');
    bindChartPoints(container.firstElementChild, 'button.column-button', (index, selected) => {
      const point = index === null ? null : points[Number(index)];
      const selection = multiple && selected.length > 0;
      total.hidden = !selection;
      total.textContent = selection
        ? `Сумма по выбранным столбцам: ${fmt(selected.reduce((count, key) => count + points[Number(key)].value, 0))} чел. (${selected.length} выбрано)`
        : '';
      readout.textContent = point
        ? `${point.name} · ${point.label}: ${display(point.value)}${point.note ? '. ' + point.note : ''}`
        : hint;
    }, {multiple, reset: container.querySelector('.column-reset')});
  }

  function renderColumns(container, groups, scaleValues, options = {}) {
    if (!groups.length) return drawColumns(container, groups, scaleValues, options);
    const labels = [...new Set(groups.flatMap(group => group.series.map(([label]) => label)))];
    const defaultLimit = groups.length > 25 ? '25' : '';
    container.innerHTML = `<details class="chart-settings"><summary>Фильтры этой диаграммы</summary>
      <div class="chart-controls">
        <label>Поиск по подписям<input class="chart-search search-input" type="search" placeholder="Название категории"></label>
        <label>Показать<select class="chart-limit filter-select"><option value="10">Первые 10</option><option value="25">Первые 25</option><option value="50">Первые 50</option><option value="">Все</option></select></label>
        <label>Порядок<select class="chart-sort filter-select"><option value="">Как в отчёте</option><option value="desc">По убыванию значений</option><option value="asc">По возрастанию значений</option><option value="name">По названию</option></select></label>
      </div>
      <fieldset class="chart-series-filter"><legend>Показатели</legend>${labels.map((label, index) =>
        `<label><input type="checkbox" value="${index}" checked> ${escapeHtml(label)}</label>`).join('')}</fieldset>
      <button class="button chart-clear" type="button">Сбросить фильтры диаграммы</button>
    </details><p class="chart-filter-count" aria-live="polite"></p><div class="chart-display"></div>`;
    const search = container.querySelector('.chart-search');
    const limit = container.querySelector('.chart-limit');
    const sort = container.querySelector('.chart-sort');
    const boxes = [...container.querySelectorAll('.chart-series-filter input')];
    const plot = container.querySelector('.chart-display');
    limit.value = defaultLimit;
    const normalize = value => value.toLocaleLowerCase('ru').replaceAll('ё', 'е');
    const draw = () => {
      const selected = new Set(boxes.filter(box => box.checked).map(box => labels[Number(box.value)]));
      let matches = groups.filter(group => normalize(group.name).includes(normalize(search.value.trim())))
        .map(group => ({...group, series: group.series.filter(([label]) => selected.has(label))}));
      const value = group => group.series.reduce((total, [, amount]) => total + (amount ?? 0), 0);
      if (sort.value === 'name') matches.sort((a, b) => a.name.localeCompare(b.name, 'ru', {numeric: true}));
      if (sort.value === 'asc' || sort.value === 'desc') matches.sort((a, b) => (value(a) - value(b)) * (sort.value === 'desc' ? -1 : 1));
      const shown = limit.value ? matches.slice(0, Number(limit.value)) : matches;
      container.querySelector('.chart-filter-count').textContent = `Показано категорий: ${shown.length} из ${matches.length}${matches.length !== groups.length ? `; в отчёте ${groups.length}` : ''}`;
      drawColumns(plot, selected.size ? shown : [], scaleValues, {...options,
        empty: selected.size ? 'Нет категорий по выбранным фильтрам диаграммы.' : 'Выберите хотя бы один показатель.'});
    };
    search.addEventListener('input', draw);
    for (const control of [limit, sort, ...boxes]) control.addEventListener('change', draw);
    container.querySelector('.chart-clear').addEventListener('click', () => {
      search.value = ''; limit.value = defaultLimit; sort.value = '';
      boxes.forEach(box => { box.checked = true; });
      draw();
    });
    draw();
  }

  async function saveTableExcel(filename, columns, rows, button) {
    const status = document.createElement('span');
    status.className = 'export-status';
    status.setAttribute('role', 'status');
    button?.parentElement?.querySelector('.export-status')?.remove();
    button?.parentElement?.append(status);
    if (button) button.disabled = true;
    status.textContent = 'Готовим Excel…';
    try {
      const response = await fetch('/export-table', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({columns, rows})});
      if (!response.ok) {
        const error = response.headers.get('content-type')?.includes('application/json') ? await response.json() : {};
        throw new Error(error.error || 'Не удалось создать файл Excel. Попробуйте уменьшить число строк.');
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = filename.replace(/\.xlsx$/i, '').replace(/[<>:"/\\|?*]/g, '_') + '.xlsx';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      status.textContent = 'Excel готов';
    } catch (error) {
      status.textContent = error instanceof TypeError ? 'Не удалось связаться с приложением. Повторите скачивание.'
        : error.message || 'Не удалось скачать Excel. Попробуйте ещё раз.';
      status.className = 'export-status notice error';
      status.setAttribute('role', 'alert');
    } finally {
      if (button) button.disabled = false;
    }
  }

  function saveTableCsv(filename, columns, rows) {
    const cell = value => {
      const content = typeof value === 'string' && /^[\s\u0000-\u001f]*[=+@-]/u.test(value) ? "'" + value : String(value ?? '');
      return '"' + content.replaceAll('"', '""') + '"';
    };
    const csv = [columns, ...rows].map(row => row.map(cell).join(';')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['\uFEFF', csv], {type: 'text/csv;charset=utf-8'}));
    const download = document.createElement('a');
    download.href = url;
    download.download = filename.replace(/[<>:"/\\|?*]/g, '_') + '.csv';
    download.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function renderDetailTables(container, tables, {filename, note = ''} = {}) {
    const stem = filename.replace(/\.xlsx$/i, '');
    const perPage = 50;
    container.innerHTML = `<section class="panel report-detail">
      <div class="panel-heading"><div><h2>Детализация отчёта</h2>${note ? `<p>${escapeHtml(note)}</p>` : ''}</div></div>
      ${tables.length ? '' : '<p class="muted">Нет заполненных строк.</p>'}
    </section>`;
    const detail = container.firstElementChild;
    for (const table of tables) {
      const block = document.createElement('div');
      block.className = 'report-detail-table';
      block.innerHTML = `
        <h3>${escapeHtml(table.title)}</h3>
        <div class="report-detail-controls">
          <label><span class="visually-hidden">Поиск: ${escapeHtml(table.title)}</span><input type="search" class="search-input" placeholder="Поиск по таблице"></label>
          <span class="detail-count muted" aria-live="polite"></span>
          <div class="download-actions"><button type="button" class="button button--primary detail-excel">Скачать Excel</button><button type="button" class="button detail-download">Скачать CSV</button></div>
        </div>
        <div class="table-scroll" tabindex="0" role="region" aria-label="${escapeHtml(table.title)}">
          <table class="data-table" style="--detail-width:${table.columns.length * 106}px">
            <thead><tr>${table.columns.map(name => `<th scope="col">${escapeHtml(name)}</th>`).join('')}</tr></thead><tbody></tbody>
          </table>
        </div>
        <div class="report-detail-pages" hidden>
          <button type="button" class="button detail-prev">Назад</button>
          <span class="detail-range" aria-live="polite"></span>
          <button type="button" class="button detail-next">Далее</button>
        </div>`;
      detail.append(block);

      const search = block.querySelector('input');
      const count = block.querySelector('.detail-count');
      const download = block.querySelector('.detail-download');
      const excel = block.querySelector('.detail-excel');
      const body = block.querySelector('tbody');
      const scroll = block.querySelector('.table-scroll');
      const pages = block.querySelector('.report-detail-pages');
      const previous = block.querySelector('.detail-prev');
      const next = block.querySelector('.detail-next');
      const range = block.querySelector('.detail-range');
      const normalize = value => String(value ?? '').toLocaleLowerCase('ru').replaceAll('ё', 'е');
      const rows = table.rows.map((values, i) => ({values, type: table.rowClasses?.[i] ?? ''}));
      let matches = rows;
      let page = 0;

      function draw() {
        const first = page * perPage;
        const batch = matches.slice(first, first + perPage);
        const columnCount = table.columns.length;
        body.innerHTML = batch.map(({values, type}) => `<tr class="${escapeHtml(type)}">${values.map(value =>
          `<td>${escapeHtml(typeof value === 'number' || value === null ? fmt(value) : value)}</td>`).join('')}</tr>`).join('')
          || `<tr><td colspan="${columnCount}">Нет строк по выбранному запросу</td></tr>`;
        count.textContent = `Строк: ${matches.length} из ${rows.length}`;
        download.disabled = matches.length === 0;
        excel.disabled = matches.length === 0;
        pages.hidden = matches.length <= perPage;
        range.textContent = `${first + 1}–${first + batch.length} из ${matches.length}`;
        previous.disabled = page === 0;
        next.disabled = first + batch.length >= matches.length;
        scroll.scrollTop = 0;
      }

      search.addEventListener('input', () => {
        const query = normalize(search.value).trim();
        matches = query ? rows.filter(row => row.values.some(value => normalize(value).includes(query))) : rows;
        page = 0;
        draw();
      });
      previous.addEventListener('click', () => { page--; draw(); });
      next.addEventListener('click', () => { page++; draw(); });
      download.addEventListener('click', () => {
        const name = tables.length > 1 ? stem + ' — ' + table.title : stem;
        saveTableCsv(name, table.columns, matches.map(row => row.values));
      });
      excel.addEventListener('click', () => {
        const name = tables.length > 1 ? stem + ' — ' + table.title : stem;
        saveTableExcel(name, table.columns, matches.map(row => row.values), excel);
      });
      draw();
    }
  }

  return {bindChartPoints, bindReportPicker, renderColumns, renderDetailTables, saveTableExcel};
})();
