/*
 * Tiny dependency-free SVG charts (line + bars). Data comes from JSON <script> blocks.
 * <div class="chart" data-chart="line" data-source="rating-data" data-key="rating"></div>
 */
(function () {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const el = (name, attrs = {}) => { const e = document.createElementNS(NS, name); Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v)); return e; };

  function lineChart(container, values, labels, opts = {}) {
    const w = container.clientWidth || 600, h = container.clientHeight || 220, pad = 34;
    const svg = el('svg', { viewBox: `0 0 ${w} ${h}`, class: 'chart', role: 'img', 'aria-label': opts.label || 'chart' });
    if (!values.length) { container.innerHTML = `<p class="empty">${opts.empty || '—'}</p>`; return; }
    const min = opts.min !== undefined ? opts.min : Math.min(...values), max = opts.max !== undefined ? opts.max : Math.max(...values);
    const span = max - min || 1;
    const x = (i) => pad + (values.length === 1 ? (w - 2 * pad) / 2 : (i * (w - 2 * pad)) / (values.length - 1));
    const y = (v) => h - pad - ((v - min) / span) * (h - 2 * pad);
    for (let i = 0; i <= 4; i++) {
      const v = min + (span * i) / 4, yy = y(v);
      svg.appendChild(el('line', { x1: pad, x2: w - pad / 2, y1: yy, y2: yy, class: 'grid-line' }));
      const txt = el('text', { x: 2, y: yy + 4 }); txt.textContent = Math.round(v); svg.appendChild(txt);
    }
    const pts = values.map((v, i) => `${x(i)},${y(v)}`).join(' ');
    if (opts.zero !== undefined) svg.appendChild(el('line', { x1: pad, x2: w - pad / 2, y1: y(opts.zero), y2: y(opts.zero), class: 'grid-line', 'stroke-dasharray': '4 4' }));
    svg.appendChild(el('polygon', { points: `${x(0)},${h - pad} ${pts} ${x(values.length - 1)},${h - pad}`, class: 'area' }));
    svg.appendChild(el('polyline', { points: pts, class: 'line' }));
    values.forEach((v, i) => {
      const c = el('circle', { cx: x(i), cy: y(v), r: values.length > 60 ? 1.5 : 3, fill: 'var(--accent)' });
      const tt = el('title'); tt.textContent = (labels[i] ? labels[i] + ': ' : '') + v; c.appendChild(tt);
      if (opts.onClick) { c.style.cursor = 'pointer'; c.addEventListener('click', () => opts.onClick(i)); }
      svg.appendChild(c);
    });
    container.innerHTML = '';
    container.appendChild(svg);
  }

  function barChart(container, series, labels, opts = {}) {
    const w = container.clientWidth || 600, h = container.clientHeight || 220, pad = 30;
    const svg = el('svg', { viewBox: `0 0 ${w} ${h}`, class: 'chart', role: 'img', 'aria-label': opts.label || 'chart' });
    const max = Math.max(1, ...series.flatMap((s) => s.values));
    const groupW = (w - 2 * pad) / labels.length, barW = Math.max(2, (groupW * 0.7) / series.length);
    series.forEach((s, si) => s.values.forEach((v, i) => {
      const bh = (v / max) * (h - 2 * pad);
      const r = el('rect', { x: pad + i * groupW + si * barW + groupW * 0.15, y: h - pad - bh, width: barW - 1, height: bh, class: 'bar' + (si ? ' alt' : ''), rx: 2 });
      const tt = el('title'); tt.textContent = `${labels[i]} — ${s.name}: ${v}`; r.appendChild(tt);
      svg.appendChild(r);
    }));
    labels.forEach((l, i) => { if (i % Math.ceil(labels.length / 7) === 0) { const tx = el('text', { x: pad + i * groupW, y: h - 8 }); tx.textContent = l.slice(5); svg.appendChild(tx); } });
    container.innerHTML = '';
    container.appendChild(svg);
  }

  function auto() {
    document.querySelectorAll('[data-chart]').forEach((box) => {
      const data = window.ChessArena.readJSON(box.dataset.source, []);
      if (box.dataset.chart === 'line') {
        const rows = box.dataset.filter ? data.filter((r) => r.category === box.dataset.filter) : data;
        lineChart(box, rows.map((r) => r[box.dataset.key]), rows.map((r) => (r.date || '').slice(0, 10)), { empty: box.dataset.empty, label: box.getAttribute('aria-label') });
      } else if (box.dataset.chart === 'bars') {
        const keys = box.dataset.keys.split(',');
        barChart(box, keys.map((k) => ({ name: k, values: data.map((r) => r[k]) })), data.map((r) => r.day), { label: box.getAttribute('aria-label') });
      }
    });
  }

  window.Charts = { lineChart, barChart };
  document.addEventListener('DOMContentLoaded', auto);
}());
