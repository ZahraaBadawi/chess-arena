/*
 * Chess Arena — board.js
 * Interactive chess board UI component: SVG pieces, click-to-move, drag & drop (mouse + touch via
 * Pointer Events), legal-move dots, last-move / check highlights, smooth animations, capture effects,
 * promotion picker, board flip, coordinates and keyboard navigation.
 *
 * The board does NOT decide legality by itself: it asks `getLegalTargets(from)` and reports the user's
 * choice to `onMove(from, to, promotion)`, which may be validated by the Python server.
 */
(function (root) {
  'use strict';

  const FILES = 'abcdefgh';
  const PIECE_BASE = '/static/pieces';

  function parsePlacement(fen) {
    const map = {};
    const rows = fen.split(' ')[0].split('/');
    rows.forEach((row, i) => {
      let f = 0;
      for (const ch of row) {
        if (/\d/.test(ch)) { f += +ch; continue; }
        map[FILES[f] + (8 - i)] = ch;
        f++;
      }
    });
    return map;
  }

  function pieceUrl(set, p) {
    const color = p === p.toUpperCase() ? 'w' : 'b';
    return `${PIECE_BASE}/${set}/${color}${p.toUpperCase()}.svg`;
  }

  const reducedMotion = () => document.documentElement.classList.contains('reduced-motion')
    || window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  class ChessBoardUI {
    constructor(container, opts = {}) {
      this.el = typeof container === 'string' ? document.querySelector(container) : container;
      this.opts = Object.assign({
        orientation: 'white', pieceSet: 'classic', showCoords: true, showLegal: true,
        movable: 'both', // 'white' | 'black' | 'both' | 'none'
        getLegalTargets: () => [], onMove: async () => true, onSelect: null, label: 'Chess board',
      }, opts);
      this.position = {};
      this.selected = null;
      this.legal = [];
      this.locked = false;
      this.focusSquare = 'e2';
      this._build();
    }

    // ---------------------------------------------------------------- building
    _build() {
      this.el.innerHTML = '';
      this.el.classList.add('chessboard');
      this.el.setAttribute('role', 'grid');
      this.el.setAttribute('aria-label', this.opts.label);
      this.el.classList.toggle('no-coords', !this.opts.showCoords);
      this.squares = {};
      for (let r = 0; r < 8; r++) {
        const row = document.createElement('div');
        row.setAttribute('role', 'row');
        row.style.display = 'contents';
        for (let f = 0; f < 8; f++) {
          const sqEl = document.createElement('div');
          sqEl.className = 'sq';
          sqEl.setAttribute('role', 'gridcell');
          sqEl.tabIndex = -1;
          row.appendChild(sqEl);
          sqEl._pos = [r, f];
        }
        this.el.appendChild(row);
      }
      this._layout();
      this.el.addEventListener('pointerdown', (e) => this._onPointerDown(e));
      this.el.addEventListener('keydown', (e) => this._onKey(e));
      this.el.addEventListener('contextmenu', (e) => e.preventDefault());
    }

    _layout() {
      const white = this.opts.orientation === 'white';
      const cells = this.el.querySelectorAll('.sq');
      this.squares = {};
      cells.forEach((cell) => {
        const [r, f] = cell._pos;
        const file = white ? f : 7 - f;
        const rank = white ? 8 - r : r + 1;
        const name = FILES[file] + rank;
        cell.dataset.square = name;
        cell.className = 'sq ' + ((file + rank) % 2 === 0 ? 'dark' : 'light');
        cell.innerHTML = '';
        if (r === 7) cell.insertAdjacentHTML('beforeend', `<span class="coord file">${FILES[file]}</span>`);
        if (f === 0) cell.insertAdjacentHTML('beforeend', `<span class="coord rank">${rank}</span>`);
        cell.setAttribute('aria-label', name);
        this.squares[name] = cell;
      });
      this._focusable(this.focusSquare);
      this._renderPieces();
    }

    _focusable(name) {
      Object.values(this.squares).forEach((s) => { s.tabIndex = -1; });
      if (this.squares[name]) { this.squares[name].tabIndex = 0; this.focusSquare = name; }
    }

    // ---------------------------------------------------------------- public API
    setPosition(fen, info = {}) {
      const previous = this.position;
      this.position = parsePlacement(fen);
      this.fen = fen;
      this._clearSelection();
      this._renderPieces(info.animate && !reducedMotion() ? { previous, move: info.lastMove } : null);
      this._mark('last', info.lastMove ? [info.lastMove.from, info.lastMove.to] : []);
      this._mark('check', info.check ? [info.check] : []);
      this._mark('hint', []);
    }

    setOrientation(color) { if (color !== this.opts.orientation) { this.opts.orientation = color; this._relayout(); } }
    flip() { this.setOrientation(this.opts.orientation === 'white' ? 'black' : 'white'); }
    setPieceSet(set) { this.opts.pieceSet = set; this._renderPieces(); }
    setCoords(show) { this.opts.showCoords = show; this.el.classList.toggle('no-coords', !show); }
    setMovable(who) { this.opts.movable = who; }
    lock(flag) { this.locked = !!flag; this.el.classList.toggle('locked', this.locked); if (flag) this._clearSelection(); }
    showHint(from, to) { this._mark('hint', [from, to]); }

    celebrate(square) {
      const cell = this.squares[square];
      const piece = cell && cell.querySelector('.piece');
      if (piece && !reducedMotion()) piece.classList.add('win-fx');
    }

    _relayout() {
      const last = [...this.el.querySelectorAll('.sq.last')].map((s) => s.dataset.square);
      const check = [...this.el.querySelectorAll('.sq.check')].map((s) => s.dataset.square);
      this._layout();
      this._mark('last', last);
      this._mark('check', check);
    }

    _mark(cls, squares) {
      this.el.querySelectorAll('.sq.' + cls).forEach((s) => s.classList.remove(cls));
      squares.forEach((n) => this.squares[n] && this.squares[n].classList.add(cls));
    }

    // ---------------------------------------------------------------- rendering
    _renderPieces(anim) {
      const rects = {};
      if (anim && anim.move) {
        const fromCell = this.squares[anim.move.from];
        if (fromCell) rects.from = fromCell.getBoundingClientRect();
        const capturedPiece = anim.previous[anim.move.to];
        if (capturedPiece && this.squares[anim.move.to]) this._captureEffect(anim.move.to, capturedPiece);
      }
      Object.values(this.squares).forEach((cell) => cell.querySelectorAll('.piece:not(.captured-fx)').forEach((p) => p.remove()));
      for (const [square, p] of Object.entries(this.position)) {
        const cell = this.squares[square];
        if (!cell) continue;
        const div = document.createElement('div');
        div.className = 'piece';
        div.dataset.piece = p;
        div.style.backgroundImage = `url("${pieceUrl(this.opts.pieceSet, p)}")`;
        cell.appendChild(div);
        cell.setAttribute('aria-label', `${square} ${this._pieceName(p)}`);
      }
      Object.entries(this.squares).forEach(([sq, cell]) => { if (!this.position[sq]) cell.setAttribute('aria-label', sq); });
      if (rects.from && anim.move) {
        const toCell = this.squares[anim.move.to];
        const piece = toCell && toCell.querySelector('.piece');
        if (piece) {
          const to = toCell.getBoundingClientRect();
          piece.animate([
            { transform: `translate(${rects.from.left - to.left}px, ${rects.from.top - to.top}px)` },
            { transform: 'translate(0, 0)' },
          ], { duration: 180, easing: 'cubic-bezier(.2,.8,.2,1)' });
        }
        // castling: animate the rook too (it simply appears; king animation is enough feedback)
      }
    }

    _captureEffect(square, p) {
      const cell = this.squares[square];
      const fx = document.createElement('div');
      fx.className = 'piece captured-fx';
      fx.style.backgroundImage = `url("${pieceUrl(this.opts.pieceSet, p)}")`;
      cell.appendChild(fx);
      setTimeout(() => fx.remove(), 400);
    }

    _pieceName(p) {
      const names = { k: 'king', q: 'queen', r: 'rook', b: 'bishop', n: 'knight', p: 'pawn' };
      return (p === p.toUpperCase() ? 'white ' : 'black ') + names[p.toLowerCase()];
    }

    // ---------------------------------------------------------------- selection
    _canMovePiece(p) {
      if (this.locked || !p) return false;
      const color = p === p.toUpperCase() ? 'white' : 'black';
      const sideToMove = this.fen && this.fen.split(' ')[1] === 'b' ? 'black' : 'white';
      if (color !== sideToMove) return false;
      return this.opts.movable === 'both' || this.opts.movable === color;
    }

    _select(square) {
      this._clearSelection();
      this.selected = square;
      this.legal = this.opts.getLegalTargets(square) || [];
      this.squares[square].classList.add('selected');
      if (this.opts.showLegal) {
        this.legal.forEach((m) => {
          const cell = this.squares[m.to];
          if (cell) { cell.classList.add('legal'); if (m.capture) cell.classList.add('capture'); }
        });
      }
      if (this.opts.onSelect) this.opts.onSelect(square);
    }

    _clearSelection() {
      this.selected = null;
      this.legal = [];
      this.el.querySelectorAll('.sq.selected, .sq.legal, .sq.drag-over').forEach((s) => s.classList.remove('selected', 'legal', 'capture', 'drag-over'));
    }

    async _tryMove(from, to) {
      const options = this.legal.filter((m) => m.to === to);
      if (!options.length) return false;
      let promotion = null;
      if (options.some((m) => m.promotion)) {
        promotion = await this._askPromotion(to, this.position[from]);
        if (!promotion) { this._clearSelection(); return false; }
      }
      this._clearSelection();
      // optimistic display; the owner calls setPosition() with the authoritative result
      return this.opts.onMove(from, to, promotion);
    }

    _askPromotion(square, pawn) {
      return new Promise((resolve) => {
        const white = pawn === pawn.toUpperCase();
        const cell = this.squares[square];
        const boardRect = this.el.getBoundingClientRect();
        const rect = cell.getBoundingClientRect();
        const picker = document.createElement('div');
        picker.className = 'promotion-picker';
        picker.setAttribute('role', 'dialog');
        picker.setAttribute('aria-label', 'Promotion');
        picker.style.setProperty('--sq-size', rect.width + 'px');
        picker.style.left = (rect.left - boardRect.left) + 'px';
        const atTop = rect.top - boardRect.top < boardRect.height / 2;
        if (atTop) picker.style.top = (rect.top - boardRect.top) + 'px';
        else { picker.style.bottom = (boardRect.bottom - rect.bottom) + 'px'; picker.style.flexDirection = 'column-reverse'; }
        const done = (val) => { picker.remove(); document.removeEventListener('keydown', onKey); resolve(val); };
        ['q', 'r', 'b', 'n'].forEach((t) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          const p = white ? t.toUpperCase() : t;
          btn.style.backgroundImage = `url("${pieceUrl(this.opts.pieceSet, p)}")`;
          btn.setAttribute('aria-label', this._pieceName(p));
          btn.addEventListener('click', (e) => { e.stopPropagation(); done(t); });
          picker.appendChild(btn);
        });
        const cancel = document.createElement('button');
        cancel.type = 'button'; cancel.className = 'cancel'; cancel.textContent = '✕';
        cancel.addEventListener('click', (e) => { e.stopPropagation(); done(null); });
        picker.appendChild(cancel);
        const onKey = (e) => { if (e.key === 'Escape') done(null); };
        document.addEventListener('keydown', onKey);
        this.el.appendChild(picker);
        picker.querySelector('button').focus();
      });
    }

    // ---------------------------------------------------------------- pointer (mouse + touch + pen)
    _squareAt(x, y) {
      const el = document.elementFromPoint(x, y);
      const cell = el && el.closest && el.closest('.sq');
      return cell && this.el.contains(cell) ? cell.dataset.square : null;
    }

    _onPointerDown(e) {
      if (e.button !== undefined && e.button !== 0) return;
      if (e.target.closest('.promotion-picker')) return;
      const cell = e.target.closest('.sq');
      if (!cell) return;
      const square = cell.dataset.square;
      const piece = this.position[square];

      // second click on a legal target
      if (this.selected && this.legal.some((m) => m.to === square)) {
        e.preventDefault();
        this._tryMove(this.selected, square);
        return;
      }
      if (!this._canMovePiece(piece)) { this._clearSelection(); return; }
      e.preventDefault();
      const wasSelected = this.selected === square;
      this._select(square);
      this._focusable(square);

      const pieceEl = cell.querySelector('.piece');
      const startX = e.clientX, startY = e.clientY;
      let drag = null;
      const size = cell.getBoundingClientRect().width;
      const move = (ev) => {
        if (!drag && Math.hypot(ev.clientX - startX, ev.clientY - startY) > 4) {
          drag = pieceEl.cloneNode(true);
          drag.classList.add('dragging');
          drag.style.width = drag.style.height = size + 'px';
          document.body.appendChild(drag);
          pieceEl.classList.add('ghost');
        }
        if (drag) {
          drag.style.left = ev.clientX + 'px';
          drag.style.top = ev.clientY + 'px';
          const over = this._squareAt(ev.clientX, ev.clientY);
          this.el.querySelectorAll('.drag-over').forEach((s) => s.classList.remove('drag-over'));
          if (over && this.legal.some((m) => m.to === over)) this.squares[over].classList.add('drag-over');
        }
      };
      const up = (ev) => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        window.removeEventListener('pointercancel', up);
        if (drag) {
          drag.remove();
          pieceEl.classList.remove('ghost');
          const target = this._squareAt(ev.clientX, ev.clientY);
          if (target && target !== square && this.legal.some((m) => m.to === target)) this._tryMove(square, target);
          else this.el.querySelectorAll('.drag-over').forEach((s) => s.classList.remove('drag-over'));
        } else if (wasSelected) {
          this._clearSelection(); // clicking the selected piece again deselects it
        }
      };
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      window.addEventListener('pointercancel', up);
    }

    // ---------------------------------------------------------------- keyboard
    _onKey(e) {
      const cell = e.target.closest('.sq');
      if (!cell) return;
      const name = cell.dataset.square;
      let f = FILES.indexOf(name[0]), r = +name[1];
      const white = this.opts.orientation === 'white';
      const dirs = { ArrowUp: [0, 1], ArrowDown: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
      if (dirs[e.key]) {
        e.preventDefault();
        const [df, dr] = dirs[e.key];
        f = Math.min(7, Math.max(0, f + (white ? df : -df)));
        r = Math.min(8, Math.max(1, r + (white ? dr : -dr)));
        const next = FILES[f] + r;
        this._focusable(next);
        this.squares[next].focus();
      } else if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        if (this.selected && this.legal.some((m) => m.to === name)) this._tryMove(this.selected, name);
        else if (this._canMovePiece(this.position[name])) this._select(name);
        else this._clearSelection();
      } else if (e.key === 'Escape') {
        this._clearSelection();
      }
    }
  }

  ChessBoardUI.parsePlacement = parsePlacement;
  ChessBoardUI.pieceUrl = pieceUrl;
  root.ChessBoardUI = ChessBoardUI;
}(window));
