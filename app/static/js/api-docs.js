/* Renders /static/openapi.json as a readable endpoint list (no external Swagger UI needed). */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', async () => {
    const box = document.getElementById('api-list');
    if (!box) return;
    try {
      const spec = await (await fetch('/static/openapi.json')).json();
      box.innerHTML = '';
      const groups = {};
      Object.entries(spec.paths).forEach(([path, methods]) => Object.entries(methods).forEach(([method, op]) => {
        const tag = (op.tags || ['other'])[0];
        (groups[tag] = groups[tag] || []).push({ path, method, op });
      }));
      Object.entries(groups).forEach(([tag, ops]) => {
        const h = document.createElement('h3'); h.textContent = tag; h.style.marginTop = '1.2rem'; box.appendChild(h);
        const table = document.createElement('table'); table.className = 'table';
        ops.forEach(({ path, method, op }) => {
          const tr = document.createElement('tr');
          const m = document.createElement('td'); m.innerHTML = `<span class="tag ${method === 'get' ? 'draw' : method === 'delete' ? 'loss' : 'win'}">${method.toUpperCase()}</span>`;
          const p = document.createElement('td'); const code = document.createElement('code'); code.textContent = spec.servers[0].url + path; p.appendChild(code);
          const d = document.createElement('td'); d.textContent = op.summary || ''; d.style.whiteSpace = 'normal';
          const a = document.createElement('td'); a.textContent = op.security && op.security.length === 0 ? 'public' : (op['x-auth'] || 'login');
          a.className = 'muted small';
          tr.append(m, p, d, a); table.appendChild(tr);
        });
        box.appendChild(table);
      });
    } catch (e) { box.textContent = 'Could not load openapi.json'; }
  });
}());
