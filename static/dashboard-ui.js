'use strict';

const DashboardUI = (() => {
  const fmt = v => v === null ? '-' : new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2}).format(v);
  const escapeHtml = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  function bindReportPicker(reports, render) {
    const select = document.getElementById('report-select');
    const url = new URL(window.location.href);
    const requested = url.searchParams.get('file');
    const index = reports.findIndex(report => report.filename === requested);
    if (index >= 0) select.value = String(index);
    const show = () => render(reports[Number(select.value)]);
    select.addEventListener('change', () => {
      url.searchParams.set('file', reports[Number(select.value)].filename);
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

  function renderColumns(container, groups, scaleValues, {
    multiple = false, unit = '', empty = 'Нет данных по выбранным фильтрам',
  } = {}) {
    if (!groups.length) {
      container.innerHTML = `<div class="empty-chart">${escapeHtml(empty)}</div>`;
      return;
    }
    const values = scaleValues ?? groups.flatMap(group => group.series.map(([, value]) => value ?? 0));
    const {percent, ticks} = columnScale(values);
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
    container.innerHTML = `<div class="column-widget"><div class="column-chart">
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

  return {bindChartPoints, bindReportPicker, renderColumns};
})();
