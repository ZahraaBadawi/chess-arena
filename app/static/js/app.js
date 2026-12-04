/*
 * Chess Arena — app.js
 * Shared front-end helpers: i18n, API (fetch + CSRF), toasts, modals, sounds, theme, PWA,
 * real-time presence/notifications/challenges via Socket.IO.
 * No inline scripts are used (strict Content-Security-Policy); page data comes from JSON <script> blocks.
 */
(function () {
  'use strict';

  const readJSON = (id, fallback = {}) => {
    const el = document.getElementById(id);
    if (!el) return fallback;
    try { return JSON.parse(el.textContent); } catch (e) { return fallback; }
  };

  const I18N = readJSON('i18n-data');
  const PAGE = readJSON('page-data');
  const UI = readJSON('ui-data', { sound_enabled: true, piece_set: 'classic', show_coordinates: true, show_legal_moves: true });
  const csrfToken = () => (document.querySelector('meta[name="csrf-token"]') || {}).content || '';

  /** Translate a key with optional {params}. */
  function t(key, params = {}) {
    let s = I18N[key] || key;
    Object.entries(params).forEach(([k, v]) => { s = s.split('{' + k + '}').join(v); });
    return s;
  }

  // ------------------------------------------------------------------ API
  async function api(path, { method = 'GET', body, form } = {}) {
    const headers = { Accept: 'application/json' };
    if (method !== 'GET') headers['X-CSRFToken'] = csrfToken();
    let payload;
    if (form) payload = form;
    else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
    let res;
    try {
      res = await fetch('/api/v1' + path, { method, headers, body: payload, credentials: 'same-origin' });
    } catch (e) {
      const err = new Error(t('network_error')); err.code = 'network_error'; err.offline = true; throw err;
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-JSON */ }
    if (!res.ok || !data || data.success === false) {
      const err = new Error((data && data.error && data.error.message) || t('server_error'));
      err.code = data && data.error ? data.error.code : 'http_' + res.status;
      err.status = res.status;
      throw err;
    }
    return data.data;
  }

  // ------------------------------------------------------------------ toasts
  function toast(message, type = 'info', { timeout = 4500, actions = [] } = {}) {
    let stack = document.querySelector('.toast-stack');
    if (!stack) { stack = document.createElement('div'); stack.className = 'toast-stack'; stack.setAttribute('aria-live', 'polite'); document.body.appendChild(stack); }
    const el = document.createElement('div');
    el.className = 'toast ' + type;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    const body = document.createElement('div');
    const text = document.createElement('div');
    text.textContent = message;
    body.appendChild(text);
    if (actions.length) {
      const bar = document.createElement('div');
      bar.className = 'toast-actions';
      actions.forEach((a) => {
        const b = document.createElement('button');
        b.className = 'btn btn-sm ' + (a.primary ? 'btn-primary' : '');
        b.textContent = a.label;
        b.addEventListener('click', () => { a.onClick(); close(); });
        bar.appendChild(b);
      });
      body.appendChild(bar);
    }
    el.appendChild(body);
    const close = () => { el.classList.add('leaving'); setTimeout(() => el.remove(), 260); };
    el.addEventListener('dblclick', close);
    stack.appendChild(el);
    if (timeout) setTimeout(close, timeout);
    return close;
  }

  // ------------------------------------------------------------------ modal (confirm / prompt)
  function modal({ title, message, confirmText, cancelText, danger = false, input = null }) {
    return new Promise((resolve) => {
      const back = document.createElement('div');
      back.className = 'modal-backdrop open';
      const box = document.createElement('div');
      box.className = 'modal';
      box.setAttribute('role', 'dialog');
      box.setAttribute('aria-modal', 'true');
      const h = document.createElement('h3'); h.textContent = title || '';
      const p = document.createElement('p'); p.className = 'muted'; p.textContent = message || '';
      box.append(h, p);
      let field = null;
      if (input) {
        field = document.createElement(input.multiline ? 'textarea' : 'input');
        field.className = 'input';
        field.placeholder = input.placeholder || '';
        field.maxLength = input.maxLength || 500;
        box.appendChild(field);
      }
      const actions = document.createElement('div'); actions.className = 'modal-actions';
      const cancel = document.createElement('button'); cancel.className = 'btn'; cancel.textContent = cancelText || t('cancel');
      const ok = document.createElement('button'); ok.className = 'btn ' + (danger ? 'btn-danger' : 'btn-primary'); ok.textContent = confirmText || t('confirm');
      actions.append(cancel, ok); box.appendChild(actions); back.appendChild(box); document.body.appendChild(back);
      const finish = (val) => { back.remove(); document.removeEventListener('keydown', key); resolve(val); };
      const key = (e) => { if (e.key === 'Escape') finish(false); };
      cancel.addEventListener('click', () => finish(false));
      ok.addEventListener('click', () => finish(field ? field.value : true));
      back.addEventListener('click', (e) => { if (e.target === back) finish(false); });
      document.addEventListener('keydown', key);
      (field || ok).focus();
    });
  }

  // ------------------------------------------------------------------ sounds (local WAV files, Web Audio fallback)
  const Sound = {
    enabled: UI.sound_enabled !== false,
    cache: {},
    ctx: null,
    play(name) {
      if (!this.enabled) return;
      try {
        let a = this.cache[name];
        if (!a) { a = new Audio(`/static/sounds/${name}.wav`); a.preload = 'auto'; this.cache[name] = a; }
        const clone = a.cloneNode();
        clone.volume = 0.6;
        clone.play().catch(() => this.beep(name));
      } catch (e) { this.beep(name); }
    },
    beep(name) {
      try {
        this.ctx = this.ctx || new (window.AudioContext || window.webkitAudioContext)();
        const o = this.ctx.createOscillator(), g = this.ctx.createGain();
        o.frequency.value = { move: 300, capture: 200, check: 700, notify: 900 }[name] || 500;
        g.gain.setValueAtTime(0.15, this.ctx.currentTime);
        g.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.2);
        o.connect(g); g.connect(this.ctx.destination); o.start(); o.stop(this.ctx.currentTime + 0.2);
      } catch (e) { /* audio unavailable */ }
    },
    forMove(move, status) {
      if (status && (status.is_game_over || status.outcome)) return this.play('game-end');
      if (move && (move.is_check || move.check || (move.san || '').includes('+'))) return this.play('check');
      if (move && (move.captured || (move.san || '').includes('x'))) return this.play('capture');
      return this.play('move');
    },
  };

  function confetti() {
    if (document.documentElement.classList.contains('reduced-motion') || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const wrap = document.createElement('div');
    wrap.className = 'confetti';
    const colors = ['#d4b26a', '#10b981', '#f72585', '#4cc9f0', '#ffffff'];
    for (let i = 0; i < 80; i++) {
      const c = document.createElement('i');
      c.style.left = Math.random() * 100 + 'vw';
      c.style.background = colors[i % colors.length];
      c.style.animationDelay = Math.random() * 0.8 + 's';
      c.style.animationDuration = 1.8 + Math.random() * 1.6 + 's';
      wrap.appendChild(c);
    }
    document.body.appendChild(wrap);
    setTimeout(() => wrap.remove(), 4000);
  }

  // ------------------------------------------------------------------ guest preferences (cookies)
  function setPref(name, value) {
    document.cookie = `${name}=${encodeURIComponent(value)}; path=/; max-age=31536000; samesite=lax`;
  }

  function formatClock(ms) {
    if (ms === null || ms === undefined) return '∞';
    ms = Math.max(0, ms);
    const total = Math.floor(ms / 1000);
    const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
    if (h) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    if (ms < 10000) return `${m}:${String(s).padStart(2, '0')}.${Math.floor((ms % 1000) / 100)}`;
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  // ------------------------------------------------------------------ socket (signed-in users)
  let socket = null;
  function getSocket() {
    if (socket) return socket;
    if (!PAGE.logged_in) return null;
    if (typeof window.io !== 'function') {
      toast(t('socket_client_missing'), 'error', { timeout: 0 });
      return null;
    }
    socket = window.io({ transports: ['websocket', 'polling'], reconnection: true, reconnectionDelay: 800, reconnectionDelayMax: 4000 });
    socket.on('notification', (n) => {
      Sound.play('notify');
      const badge = document.querySelector('[data-notifications]');
      if (badge) badge.dataset.count = (+badge.dataset.count || 0) + 1;
      if (n.kind === 'challenge_received') return; // shown by the dedicated handler
      toast(t('notif_' + n.kind, Object.assign({ name: (document.documentElement.lang === 'ar' ? n.params.name_ar : n.params.name_en) || '' }, n.params)), 'info');
    });
    socket.on('challenge_received', (c) => {
      Sound.play('notify');
      toast(t('challenge_from', { username: c.from, tc: c.time_control }), 'info', {
        timeout: 30000,
        actions: [
          { label: t('accept'), primary: true, onClick: () => socket.emit('challenge_accepted', { invite_id: c.invite_id }) },
          { label: t('decline'), onClick: () => socket.emit('challenge_declined', { invite_id: c.invite_id }) },
        ],
      });
    });
    socket.on('challenge_declined', (d) => toast(t('challenge_declined_by', { username: d.by }), 'info'));
    socket.on('challenge_sent', (d) => toast(t('challenge_sent_to', { username: d.to }), 'success'));
    socket.on('match_found', (m) => {
      if (location.pathname !== m.url) { Sound.play('notify'); location.href = m.url; }
    });
    socket.on('error_message', (e) => toast(e.message || e.code, 'error'));
    socket.on('player_online', (p) => document.dispatchEvent(new CustomEvent('presence', { detail: { username: p.username, online: true } })));
    socket.on('player_offline', (p) => document.dispatchEvent(new CustomEvent('presence', { detail: { username: p.username, online: false } })));
    return socket;
  }

  // ------------------------------------------------------------------ UI wiring
  function wireUI() {
    const toggle = document.querySelector('.nav-toggle');
    const links = document.querySelector('.nav-links');
    if (toggle && links) toggle.addEventListener('click', () => { const open = links.classList.toggle('open'); toggle.setAttribute('aria-expanded', open); });
    document.querySelectorAll('.dropdown > button').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const dd = btn.parentElement; const open = !dd.classList.contains('open');
        document.querySelectorAll('.dropdown.open').forEach((d) => d.classList.remove('open'));
        dd.classList.toggle('open', open); btn.setAttribute('aria-expanded', open);
      });
    });
    document.addEventListener('click', () => document.querySelectorAll('.dropdown.open').forEach((d) => d.classList.remove('open')));

    // color mode toggle (works for guests through cookies, for users through the settings API)
    document.querySelectorAll('[data-toggle-mode]').forEach((btn) => btn.addEventListener('click', async () => {
      const html = document.documentElement;
      const mode = html.dataset.mode === 'light' ? 'dark' : 'light';
      html.dataset.mode = mode;
      setPref('color_mode', mode);
      if (PAGE.logged_in) { try { await api('/settings', { method: 'PUT', body: { color_mode: mode } }); } catch (e) { /* ignore */ } }
    }));

    // confirm dialogs for dangerous forms
    document.querySelectorAll('form[data-confirm]').forEach((form) => form.addEventListener('submit', async (e) => {
      if (form.dataset.confirmed) return;
      e.preventDefault();
      if (await modal({ title: t('are_you_sure'), message: form.dataset.confirm, danger: true })) { form.dataset.confirmed = '1'; form.submit(); }
    }));

    // generic API action buttons: <button data-api="/friends/request" data-method="POST" data-body='{"username":"x"}'>
    document.querySelectorAll('[data-api]').forEach((btn) => btn.addEventListener('click', async () => {
      if (btn.dataset.confirm && !(await modal({ title: t('are_you_sure'), message: btn.dataset.confirm, danger: true }))) return;
      btn.classList.add('loading');
      try {
        let body = btn.dataset.body ? JSON.parse(btn.dataset.body) : undefined;
        if (btn.dataset.prompt) {
          const value = await modal({ title: btn.dataset.prompt, input: { multiline: true, maxLength: 500 } });
          if (value === false) return;
          body = Object.assign(body || {}, { details: value });
        }
        await api(btn.dataset.api, { method: btn.dataset.method || 'POST', body });
        toast(btn.dataset.success || t('done'), 'success');
        if (btn.dataset.reload !== undefined) setTimeout(() => location.reload(), 500);
      } catch (e) { toast(e.message, 'error'); } finally { btn.classList.remove('loading'); }
    }));

    // flash messages → toasts
    document.querySelectorAll('[data-flash]').forEach((el) => { toast(el.textContent.trim(), el.dataset.flash); el.remove(); });

    if (UI.reduced_motion) document.documentElement.classList.add('reduced-motion');
  }

  // ------------------------------------------------------------------ PWA: service worker, install, update
  function setupPWA() {
    if (!('serviceWorker' in navigator) || PAGE.desktop_mode) return;
    navigator.serviceWorker.register('/service-worker.js', { scope: '/' }).then((reg) => {
      const promptUpdate = (worker) => toast(t('update_available'), 'info', {
        timeout: 0, actions: [{ label: t('update_now'), primary: true, onClick: () => worker.postMessage({ type: 'SKIP_WAITING' }) }],
      });
      if (reg.waiting && navigator.serviceWorker.controller) promptUpdate(reg.waiting);
      reg.addEventListener('updatefound', () => {
        const nw = reg.installing;
        nw && nw.addEventListener('statechange', () => { if (nw.state === 'installed' && navigator.serviceWorker.controller) promptUpdate(nw); });
      });
    }).catch(() => { /* SW unavailable (e.g. http on non-localhost) */ });
    let refreshing = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => { if (!refreshing) { refreshing = true; location.reload(); } });

    let deferred = null;
    const installBtns = document.querySelectorAll('[data-install-pwa]');
    window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); deferred = e; installBtns.forEach((b) => { b.hidden = false; }); });
    installBtns.forEach((b) => b.addEventListener('click', async () => {
      if (!deferred) { toast(t('install_not_available'), 'info'); return; }
      deferred.prompt();
      await deferred.userChoice;
      deferred = null; installBtns.forEach((x) => { x.hidden = true; });
    }));
    window.addEventListener('appinstalled', () => toast(t('installed'), 'success'));
  }

  window.ChessArena = { t, api, toast, modal, Sound, confetti, setPref, formatClock, getSocket, readJSON, PAGE, UI, I18N };

  document.addEventListener('DOMContentLoaded', () => {
    wireUI();
    setupPWA();
    if (PAGE.logged_in && PAGE.connect_socket) getSocket();
  });
}());
