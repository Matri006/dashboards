'use strict';

(() => {
  const search = document.getElementById('report-search');
  const list = document.getElementById('report-list');
  const empty = document.getElementById('report-search-empty');
  const toggle = document.querySelector('.report-nav-toggle');
  toggle?.addEventListener('click', () => {
    const expanded = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', String(expanded));
    toggle.closest('.report-navigation').classList.toggle('is-open', expanded);
    if (expanded) search.focus();
  });
  const normalize = value => value.toLocaleLowerCase('ru').replaceAll('ё', 'е');
  const entries = Array.from(list.children, node => ({
    node, text: normalize(node.textContent),
  }));

  function filter() {
    const words = normalize(search.value).trim().split(/\s+/);
    let shown = 0;
    for (const {node, text} of entries) {
      node.hidden = !words.every(word => text.includes(word));
      if (!node.hidden) shown++;
    }
    empty.hidden = shown !== 0;
    list.scrollTop = 0;
  }

  search.addEventListener('input', filter);
  search.addEventListener('keydown', event => {
    if (event.key === 'Escape' && search.value) {
      search.value = '';
      filter();
    } else if (event.key === 'Enter') {
      const links = list.querySelectorAll('li:not([hidden]) a');
      if (links.length === 1) links[0].click();
    }
  });

  if (search.value) filter();
  const current = list.querySelector('[aria-current="page"]');
  if (current && !current.parentElement.hidden) {
    const item = current.getBoundingClientRect();
    const viewport = list.getBoundingClientRect();
    if (item.bottom > viewport.bottom) list.scrollTop += item.top - viewport.top;
  }
})();
