/*
 * Chess Arena — chess-core.js
 * A complete, dependency-free chess rules engine for the browser (and Node.js for tests).
 *
 * لماذا محرك قواعد في JavaScript إذا كان الخادم يتحقق بـ Python؟
 *  - لتمييز الحركات القانونية فوراً عند اختيار القطعة (تجربة استخدام سريعة).
 *  - للعب المحلي في وضع PWA دون إنترنت.
 * لكن في المباريات الأونلاين وضد الحاسوب، القرار النهائي دائماً للخادم (python-chess).
 *
 * Squares: 0 = a1, 7 = h1, 56 = a8, 63 = h8. White pieces are UPPER case.
 */
(function (root) {
  'use strict';

  const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const FILES = 'abcdefgh';
  const KNIGHT = [[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]];
  const KING = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
  const BISHOP = [[1, 1], [1, -1], [-1, 1], [-1, -1]];
  const ROOK = [[1, 0], [-1, 0], [0, 1], [0, -1]];

  const fileOf = (s) => s & 7;
  const rankOf = (s) => s >> 3;
  const squareName = (s) => FILES[s & 7] + ((s >> 3) + 1);
  const parseSquare = (n) => {
    if (typeof n !== 'string' || !/^[a-h][1-8]$/.test(n)) return -1;
    return (n.charCodeAt(0) - 97) + (parseInt(n[1], 10) - 1) * 8;
  };
  const colorOf = (p) => (p ? (p === p.toUpperCase() ? 'w' : 'b') : null);
  const offset = (s, df, dr) => {
    const f = fileOf(s) + df, r = rankOf(s) + dr;
    return (f < 0 || f > 7 || r < 0 || r > 7) ? -1 : r * 8 + f;
  };

  class Chess {
    constructor(fen) {
      this.load(fen || START_FEN);
    }

    // ------------------------------------------------------------------ FEN
    load(fen) {
      const parts = String(fen).trim().split(/\s+/);
      if (parts.length < 4) throw new Error('Invalid FEN');
      const rows = parts[0].split('/');
      if (rows.length !== 8) throw new Error('Invalid FEN');
      const board = new Array(64).fill(null);
      for (let i = 0; i < 8; i++) {
        let file = 0;
        const rank = 7 - i;
        for (const ch of rows[i]) {
          if (/[1-8]/.test(ch)) file += parseInt(ch, 10);
          else if (/[prnbqkPRNBQK]/.test(ch)) { if (file > 7) throw new Error('Invalid FEN'); board[rank * 8 + file] = ch; file++; }
          else throw new Error('Invalid FEN');
        }
        if (file !== 8) throw new Error('Invalid FEN');
      }
      if (board.filter((p) => p === 'K').length !== 1 || board.filter((p) => p === 'k').length !== 1) {
        throw new Error('Invalid FEN: kings');
      }
      this.board = board;
      this.turn = parts[1] === 'b' ? 'b' : 'w';
      this.castling = parts[2] === '-' ? '' : parts[2].replace(/[^KQkq]/g, '');
      this.ep = parts[3] === '-' ? -1 : parseSquare(parts[3]);
      this.halfmove = parseInt(parts[4] || '0', 10) || 0;
      this.fullmove = parseInt(parts[5] || '1', 10) || 1;
      this.initialFen = this.fen();
      this.stack = [];       // undo information
      this.sanHistory = [];  // [{san, uci, from, to, ...}]
      this.positions = new Map();
      this._countPosition(1);
      return this;
    }

    fen() {
      let out = '';
      for (let r = 7; r >= 0; r--) {
        let empty = 0;
        for (let f = 0; f < 8; f++) {
          const p = this.board[r * 8 + f];
          if (!p) { empty++; continue; }
          if (empty) { out += empty; empty = 0; }
          out += p;
        }
        if (empty) out += empty;
        if (r) out += '/';
      }
      return `${out} ${this.turn} ${this.castling || '-'} ${this.ep >= 0 ? squareName(this.ep) : '-'} ${this.halfmove} ${this.fullmove}`;
    }

    _positionKey() {
      // En-passant counts only if a capture is actually possible (FIDE repetition rule).
      let ep = '-';
      if (this.ep >= 0) {
        const pawn = this.turn === 'w' ? 'P' : 'p';
        const dr = this.turn === 'w' ? -1 : 1;
        if ([offset(this.ep, -1, dr), offset(this.ep, 1, dr)].some((s) => s >= 0 && this.board[s] === pawn)) {
          ep = squareName(this.ep);
        }
      }
      return this.fen().split(' ').slice(0, 3).join(' ') + ' ' + ep;
    }

    _countPosition(delta) {
      const key = this._positionKey();
      const n = (this.positions.get(key) || 0) + delta;
      if (n <= 0) this.positions.delete(key); else this.positions.set(key, n);
    }

    get(square) { const s = typeof square === 'number' ? square : parseSquare(square); return s >= 0 ? this.board[s] : null; }

    kingSquare(color) { return this.board.indexOf(color === 'w' ? 'K' : 'k'); }

    // ------------------------------------------------------------------ attacks
    isAttacked(s, by) {
      const b = this.board;
      const pawn = by === 'w' ? 'P' : 'p';
      const pr = by === 'w' ? -1 : 1; // attacker sits one rank "behind" the target
      for (const df of [-1, 1]) { const t = offset(s, df, pr); if (t >= 0 && b[t] === pawn) return true; }
      const knight = by === 'w' ? 'N' : 'n';
      for (const [df, dr] of KNIGHT) { const t = offset(s, df, dr); if (t >= 0 && b[t] === knight) return true; }
      const king = by === 'w' ? 'K' : 'k';
      for (const [df, dr] of KING) { const t = offset(s, df, dr); if (t >= 0 && b[t] === king) return true; }
      const [bq, rq] = by === 'w' ? [['B', 'Q'], ['R', 'Q']] : [['b', 'q'], ['r', 'q']];
      for (const [dirs, attackers] of [[BISHOP, bq], [ROOK, rq]]) {
        for (const [df, dr] of dirs) {
          let t = offset(s, df, dr);
          while (t >= 0) {
            const p = b[t];
            if (p) { if (attackers.includes(p)) return true; break; }
            t = offset(t, df, dr);
          }
        }
      }
      return false;
    }

    inCheck(color) {
      const c = color || this.turn;
      return this.isAttacked(this.kingSquare(c), c === 'w' ? 'b' : 'w');
    }

    // ------------------------------------------------------------------ move generation
    _pseudoMoves() {
      const moves = [];
      const b = this.board, us = this.turn, them = us === 'w' ? 'b' : 'w';
      const add = (from, to, flags, promotion) => {
        moves.push({ from, to, piece: b[from], captured: flags === 'e' ? (us === 'w' ? 'p' : 'P') : b[to], flags, promotion: promotion || null });
      };
      for (let s = 0; s < 64; s++) {
        const p = b[s];
        if (!p || colorOf(p) !== us) continue;
        const type = p.toLowerCase();
        if (type === 'p') {
          const dir = us === 'w' ? 1 : -1;
          const startRank = us === 'w' ? 1 : 6;
          const lastRank = us === 'w' ? 7 : 0;
          const one = offset(s, 0, dir);
          const pushPawn = (to, flags) => {
            if (rankOf(to) === lastRank) for (const promo of ['q', 'r', 'b', 'n']) add(s, to, flags + 'p', promo);
            else add(s, to, flags);
          };
          if (one >= 0 && !b[one]) {
            pushPawn(one, 'n');
            const two = offset(s, 0, 2 * dir);
            if (rankOf(s) === startRank && !b[two]) add(s, two, 'b');
          }
          for (const df of [-1, 1]) {
            const t = offset(s, df, dir);
            if (t < 0) continue;
            if (b[t] && colorOf(b[t]) === them) pushPawn(t, 'c');
            else if (t === this.ep) add(s, t, 'e');
          }
        } else if (type === 'n' || type === 'k') {
          for (const [df, dr] of (type === 'n' ? KNIGHT : KING)) {
            const t = offset(s, df, dr);
            if (t < 0) continue;
            if (!b[t]) add(s, t, 'n'); else if (colorOf(b[t]) === them) add(s, t, 'c');
          }
          if (type === 'k') this._castlingMoves(s, add);
        } else {
          const dirs = type === 'b' ? BISHOP : type === 'r' ? ROOK : BISHOP.concat(ROOK);
          for (const [df, dr] of dirs) {
            let t = offset(s, df, dr);
            while (t >= 0) {
              if (!b[t]) add(s, t, 'n');
              else { if (colorOf(b[t]) === them) add(s, t, 'c'); break; }
              t = offset(t, df, dr);
            }
          }
        }
      }
      return moves;
    }

    _castlingMoves(kingSq, add) {
      const us = this.turn, them = us === 'w' ? 'b' : 'w', b = this.board;
      const home = us === 'w' ? 4 : 60;
      if (kingSq !== home || this.isAttacked(home, them)) return;
      const [kRight, qRight, rook] = us === 'w' ? ['K', 'Q', 'R'] : ['k', 'q', 'r'];
      if (this.castling.includes(kRight) && b[home + 3] === rook && !b[home + 1] && !b[home + 2]
        && !this.isAttacked(home + 1, them) && !this.isAttacked(home + 2, them)) add(home, home + 2, 'k');
      if (this.castling.includes(qRight) && b[home - 4] === rook && !b[home - 1] && !b[home - 2] && !b[home - 3]
        && !this.isAttacked(home - 1, them) && !this.isAttacked(home - 2, them)) add(home, home - 2, 'q');
    }

    _make(m) {
      const b = this.board, us = this.turn;
      this.stack.push({ board: b.slice(), turn: us, castling: this.castling, ep: this.ep, halfmove: this.halfmove, fullmove: this.fullmove });
      b[m.to] = m.promotion ? (us === 'w' ? m.promotion.toUpperCase() : m.promotion) : b[m.from];
      b[m.from] = null;
      if (m.flags === 'e') b[us === 'w' ? m.to - 8 : m.to + 8] = null;
      if (m.flags === 'k') { b[m.to - 1] = b[m.to + 1]; b[m.to + 1] = null; }
      if (m.flags === 'q') { b[m.to + 1] = b[m.to - 2]; b[m.to - 2] = null; }
      // castling rights
      const strip = (chars) => { for (const c of chars) this.castling = this.castling.replace(c, ''); };
      if (m.piece === 'K') strip('KQ');
      if (m.piece === 'k') strip('kq');
      for (const s of [m.from, m.to]) {
        if (s === 0) strip('Q'); if (s === 7) strip('K'); if (s === 56) strip('q'); if (s === 63) strip('k');
      }
      this.ep = m.flags === 'b' ? (m.from + m.to) / 2 : -1;
      this.halfmove = (m.piece.toLowerCase() === 'p' || m.captured) ? 0 : this.halfmove + 1;
      if (us === 'b') this.fullmove++;
      this.turn = us === 'w' ? 'b' : 'w';
    }

    _unmake() {
      const st = this.stack.pop();
      if (!st) return;
      this.board = st.board; this.turn = st.turn; this.castling = st.castling;
      this.ep = st.ep; this.halfmove = st.halfmove; this.fullmove = st.fullmove;
    }

    _legalMoves() {
      const us = this.turn, them = us === 'w' ? 'b' : 'w';
      const legal = [];
      for (const m of this._pseudoMoves()) {
        this._make(m);
        if (!this.isAttacked(this.kingSquare(us), them)) legal.push(m);
        this._unmake();
      }
      return legal;
    }

    /** Legal moves. options: {square: 'e2', verbose: true} */
    moves(options = {}) {
      let list = this._legalMoves();
      if (options.square) {
        const s = parseSquare(options.square);
        list = list.filter((m) => m.from === s);
      }
      if (!options.verbose) return list.map((m) => this._san(m, list));
      const all = options.square ? this._legalMoves() : list;
      return list.map((m) => this._describe(m, all));
    }

    _describe(m, all) {
      return {
        from: squareName(m.from), to: squareName(m.to), piece: m.piece, captured: m.captured || null,
        promotion: m.promotion, flags: m.flags, uci: squareName(m.from) + squareName(m.to) + (m.promotion || ''),
        san: this._san(m, all), color: colorOf(m.piece),
      };
    }

    _san(m, legal) {
      let san;
      if (m.flags === 'k') san = 'O-O';
      else if (m.flags === 'q') san = 'O-O-O';
      else {
        const type = m.piece.toUpperCase();
        const capture = !!m.captured;
        if (type === 'P') {
          san = (capture ? FILES[fileOf(m.from)] + 'x' : '') + squareName(m.to);
          if (m.promotion) san += '=' + m.promotion.toUpperCase();
        } else {
          const others = legal.filter((o) => o !== m && o.piece === m.piece && o.to === m.to && o.from !== m.from);
          let dis = '';
          if (others.length) {
            const sameFile = others.some((o) => fileOf(o.from) === fileOf(m.from));
            const sameRank = others.some((o) => rankOf(o.from) === rankOf(m.from));
            if (!sameFile) dis = FILES[fileOf(m.from)];
            else if (!sameRank) dis = String(rankOf(m.from) + 1);
            else dis = squareName(m.from);
          }
          san = type + dis + (capture ? 'x' : '') + squareName(m.to);
        }
      }
      this._make(m);
      if (this.inCheck()) san += this._legalMoves().length === 0 ? '#' : '+';
      this._unmake();
      return san;
    }

    /** Play a move: 'e2e4', 'e7e8q', a SAN string like 'Nf3', or {from, to, promotion}. Returns the move or null. */
    move(input) {
      const legal = this._legalMoves();
      let found = null;
      if (typeof input === 'string' && /^[a-h][1-8][a-h][1-8][qrbn]?$/.test(input)) {
        input = { from: input.slice(0, 2), to: input.slice(2, 4), promotion: input[4] };
      }
      if (typeof input === 'string') {
        const clean = (s) => s.replace(/[+#?!]/g, '');
        found = legal.find((m) => clean(this._san(m, legal)) === clean(input)) || null;
      } else if (input && input.from && input.to) {
        const from = parseSquare(input.from), to = parseSquare(input.to);
        const promo = input.promotion ? String(input.promotion).toLowerCase() : null;
        found = legal.find((m) => m.from === from && m.to === to && (m.promotion || null) === (m.promotion ? (promo || 'q') : null)) || null;
      }
      if (!found) return null;
      const desc = this._describe(found, legal);
      this._make(found);
      this._countPosition(1);
      desc.fen = this.fen();
      this.sanHistory.push(desc);
      return desc;
    }

    undo() {
      if (!this.sanHistory.length) return null;
      this._countPosition(-1);
      this._unmake();
      return this.sanHistory.pop();
    }

    history() { return this.sanHistory.map((m) => m.san); }
    historyUci() { return this.sanHistory.map((m) => m.uci); }
    lastMove() { return this.sanHistory[this.sanHistory.length - 1] || null; }

    /** Does a pawn move from→to need a promotion choice? */
    isPromotion(from, to) {
      const s = parseSquare(from), t = parseSquare(to);
      const p = this.board[s];
      if (!p || p.toLowerCase() !== 'p') return false;
      if (rankOf(t) !== (colorOf(p) === 'w' ? 7 : 0)) return false;
      return this._legalMoves().some((m) => m.from === s && m.to === t);
    }

    // ------------------------------------------------------------------ game state
    isCheckmate() { return this.inCheck() && this._legalMoves().length === 0; }
    isStalemate() { return !this.inCheck() && this._legalMoves().length === 0; }
    isThreefold() { return (this.positions.get(this._positionKey()) || 0) >= 3; }
    isFivefold() { return (this.positions.get(this._positionKey()) || 0) >= 5; }
    isFiftyMoves() { return this.halfmove >= 100; }
    isSeventyFiveMoves() { return this.halfmove >= 150; }

    insufficientMaterial() {
      const pieces = this.board.map((p, s) => (p ? { p, s } : null)).filter(Boolean).filter((x) => x.p.toLowerCase() !== 'k');
      if (pieces.length === 0) return true;
      if (pieces.some((x) => 'pqrPQR'.includes(x.p))) return false;
      if (pieces.length === 1) return true; // K+minor vs K
      // only bishops, all on the same colour squares
      if (pieces.every((x) => x.p.toLowerCase() === 'b')) {
        const shade = (s) => (fileOf(s) + rankOf(s)) % 2;
        return pieces.every((x) => shade(x.s) === shade(pieces[0].s));
      }
      return false;
    }

    /** Automatic end of game (no claim needed). Returns {result, termination} or null. */
    outcome() {
      const legal = this._legalMoves().length;
      if (legal === 0) {
        if (this.inCheck()) return { result: this.turn === 'w' ? '0-1' : '1-0', termination: 'checkmate' };
        return { result: '1/2-1/2', termination: 'stalemate' };
      }
      if (this.insufficientMaterial()) return { result: '1/2-1/2', termination: 'insufficient_material' };
      if (this.isSeventyFiveMoves()) return { result: '1/2-1/2', termination: 'seventyfive_moves' };
      if (this.isFivefold()) return { result: '1/2-1/2', termination: 'fivefold_repetition' };
      return null;
    }

    claimableDraw() {
      if (this.isThreefold()) return 'threefold_repetition';
      if (this.isFiftyMoves()) return 'fifty_moves';
      return null;
    }

    isGameOver() { return this.outcome() !== null; }

    /** Pieces captured by each side, from the move history. */
    captured() {
      const out = { w: [], b: [] };
      for (const m of this.sanHistory) if (m.captured) out[m.color].push(m.captured);
      return out;
    }

    pgn(headers = {}) {
      const tags = Object.entries(headers).map(([k, v]) => `[${k} "${String(v).replace(/"/g, "'")}"]`).join('\n');
      const replay = new Chess(this.initialFen);
      let text = '';
      this.sanHistory.forEach((m) => {
        if (replay.turn === 'w') text += `${replay.fullmove}. `;
        else if (!text) text += `${replay.fullmove}... `;
        text += m.san + ' ';
        replay.move(m.uci);
      });
      return (tags ? tags + '\n\n' : '') + (text + (headers.Result || '*')).trim();
    }

    /** Count leaf nodes to a given depth (used by the test-suite to prove correctness). */
    perft(depth) {
      if (depth === 0) return 1;
      const moves = this._legalMoves();
      if (depth === 1) return moves.length;
      let nodes = 0;
      for (const m of moves) { this._make(m); nodes += this.perft(depth - 1); this._unmake(); }
      return nodes;
    }
  }

  const api = { Chess, START_FEN, squareName, parseSquare };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.ChessCore = api;
}(typeof globalThis !== 'undefined' ? globalThis : this));
