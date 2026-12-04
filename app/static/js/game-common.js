/*
 * Chess Arena — game-common.js
 * Pieces shared by every game screen: move list, captured pieces, status line, local clock, replay.
 */
(function () {
  'use strict';
  const { t, formatClock } = window.ChessArena;
  const VALUES = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
  const START_COUNT = { p: 8, n: 2, b: 2, r: 2, q: 1 };

  function renderMoves(el, sans, current, onClick, labels = []) {
    el.innerHTML = '';
    for (let i = 0; i < sans.length; i += 2) {
      const num = document.createElement('div');
      num.className = 'num'; num.textContent = (i / 2 + 1) + '.';
      el.appendChild(num);
      [i, i + 1].forEach((idx) => {
        const cell = document.createElement('div');
        if (idx < sans.length) {
          cell.className = 'mv' + (idx === current ? ' current' : '') + (labels[idx] ? ' ' + labels[idx] : '');
          cell.textContent = sans[idx];
          cell.tabIndex = 0;
          cell.setAttribute('role', 'button');
          if (onClick) {
            cell.addEventListener('click', () => onClick(idx));
            cell.addEventListener('keydown', (e) => { if (e.key === 'Enter') onClick(idx); });
          }
        }
        el.appendChild(cell);
      });
    }
    const cur = el.querySelector('.current');
    if (cur) cur.scrollIntoView({ block: 'nearest' });
    else el.scrollTop = el.scrollHeight;
  }

  /** Pieces captured by each colour, computed from what is missing on the board. */
  function capturedFromFen(fen) {
    const placement = fen.split(' ')[0];
    const count = {};
    for (const ch of placement) if (/[a-z]/i.test(ch)) count[ch] = (count[ch] || 0) + 1;
    const byWhite = [], byBlack = [];
    let material = 0;
    for (const [type, n] of Object.entries(START_COUNT)) {
      const blackMissing = Math.max(0, n - (count[type] || 0));
      const whiteMissing = Math.max(0, n - (count[type.toUpperCase()] || 0));
      for (let i = 0; i < blackMissing; i++) byWhite.push(type);
      for (let i = 0; i < whiteMissing; i++) byBlack.push(type.toUpperCase());
    }
    for (const ch of placement) {
      if (/[pnbrq]/.test(ch)) material -= VALUES[ch];
      if (/[PNBRQ]/.test(ch)) material += VALUES[ch.toLowerCase()];
    }
    return { byWhite, byBlack, material };
  }

  function renderCaptured(el, pieces, advantage, set) {
    if (!el) return;
    el.innerHTML = '';
    const order = 'qrbnp';
    pieces.sort((a, b) => order.indexOf(a.toLowerCase()) - order.indexOf(b.toLowerCase())).forEach((p) => {
      const img = document.createElement('img');
      img.src = window.ChessBoardUI.pieceUrl(set, p); img.alt = p;
      el.appendChild(img);
    });
    if (advantage > 0) { const s = document.createElement('span'); s.className = 'adv'; s.textContent = '+' + advantage; el.appendChild(s); }
  }

  function resultText(result) {
    if (result === '1-0') return t('white_wins');
    if (result === '0-1') return t('black_wins');
    if (result === '1/2-1/2') return t('draw');
    return t('game_aborted');
  }

  function outcomeText(outcome) {
    if (!outcome) return '';
    return `${resultText(outcome.result)} — ${t('term_' + outcome.termination)}`;
  }

  function setStatus(el, { outcome, turn, check, claimable, extra }) {
    if (!el) return;
    el.classList.remove('over', 'check');
    if (outcome) { el.classList.add('over'); el.textContent = outcomeText(outcome); return; }
    let text = turn === 'w' || turn === 'white' ? t('white_to_move') : t('black_to_move');
    if (check) { el.classList.add('check'); text += ' — ' + t('check'); }
    if (claimable) text += ' — ' + t('draw_claimable');
    if (extra) text += ' — ' + extra;
    el.textContent = text;
  }

  /** Client-side clock for offline modes (online clocks are authoritative on the server). */
  class LocalClock {
    constructor({ initialMs, incrementMs = 0, onTick, onFlag }) {
      this.times = { w: initialMs, b: initialMs };
      this.inc = incrementMs; this.onTick = onTick; this.onFlag = onFlag;
      this.turn = 'w'; this.running = false; this.last = 0; this.timer = null; this.unlimited = initialMs == null;
    }
    start(turn) { if (this.unlimited) return; this.turn = turn; this.running = true; this.last = performance.now(); this._loop(); }
    _loop() {
      clearInterval(this.timer);
      this.timer = setInterval(() => {
        const now = performance.now();
        this.times[this.turn] -= now - this.last; this.last = now;
        if (this.times[this.turn] <= 0) { this.times[this.turn] = 0; this.stop(); this.onFlag && this.onFlag(this.turn); }
        this.onTick && this.onTick(this.times, this.turn, this.running);
      }, 100);
    }
    press() {
      if (this.unlimited) return;
      if (this.running) { const now = performance.now(); this.times[this.turn] -= now - this.last; this.times[this.turn] += this.inc; }
      this.turn = this.turn === 'w' ? 'b' : 'w';
      this.last = performance.now();
      if (!this.running) this.start(this.turn);
      this.onTick && this.onTick(this.times, this.turn, this.running);
    }
    pause() { if (!this.running) return; this.times[this.turn] -= performance.now() - this.last; this.running = false; clearInterval(this.timer); this.onTick && this.onTick(this.times, this.turn, false); }
    resume() { if (this.unlimited || this.running) return; this.start(this.turn); }
    stop() { this.running = false; clearInterval(this.timer); }
    snapshot() { return { times: { ...this.times }, inc: this.inc, turn: this.turn, unlimited: this.unlimited }; }
    restore(s) { this.times = { ...s.times }; this.inc = s.inc; this.turn = s.turn; this.unlimited = s.unlimited; this.onTick && this.onTick(this.times, this.turn, false); }
  }

  function renderClock(el, ms, active, unlimited) {
    if (!el) return;
    el.classList.toggle('hidden', !!unlimited);
    el.textContent = formatClock(ms);
    el.classList.toggle('running', !!active);
    el.classList.toggle('low', !!active && ms !== null && ms < 20000);
  }

  /** Read a "M+I" time-control string → {initialMs, incrementMs} or nulls for unlimited. */
  function parseTc(tc) {
    if (!tc || tc === 'unlimited') return { initialMs: null, incrementMs: 0 };
    const [m, i] = tc.split('+').map(Number);
    return { initialMs: m * 60000, incrementMs: (i || 0) * 1000 };
  }

  function download(filename, text, type = 'application/x-chess-pgn') {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  window.GameCommon = { renderMoves, capturedFromFen, renderCaptured, resultText, outcomeText, setStatus, LocalClock, renderClock, parseTc, download };
}());
