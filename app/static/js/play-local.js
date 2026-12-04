/*
 * Local multiplayer: two people on one device. Works fully offline (PWA / desktop).
 * When the server is reachable every move is ALSO validated by Python (/api/v1/chess/move);
 * if the network is unavailable the built-in JavaScript rules engine is used.
 */
(function () {
  'use strict';
  const { t, api, toast, modal, Sound, confetti, PAGE, UI } = window.ChessArena;
  const GC = window.GameCommon;
  const { Chess } = window.ChessCore;

  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('local-game');
    if (!root) return;
    const $ = (sel) => root.querySelector(sel);
    const offlineOnly = root.dataset.offline === '1';
    let game = new Chess();
    let clock = null;
    let over = null;
    let viewIndex = null; // replay position (null = live)
    let serverValidation = !offlineOnly;
    const autoFlip = $('#auto-flip');

    const board = new window.ChessBoardUI($('#board'), {
      pieceSet: UI.piece_set || 'classic', showCoords: UI.show_coordinates !== false, showLegal: UI.show_legal_moves !== false,
      getLegalTargets: (from) => game.moves({ square: from, verbose: true }).map((m) => ({ to: m.to, capture: !!m.captured, promotion: m.promotion })),
      onMove: (from, to, promotion) => play(from, to, promotion),
    });

    function bars() {
      const whiteBottom = board.opts.orientation === 'white';
      return {
        w: { clock: $(whiteBottom ? '#clock-bottom' : '#clock-top'), name: $(whiteBottom ? '#name-bottom' : '#name-top'), cap: $(whiteBottom ? '#captured-bottom' : '#captured-top') },
        b: { clock: $(whiteBottom ? '#clock-top' : '#clock-bottom'), name: $(whiteBottom ? '#name-top' : '#name-bottom'), cap: $(whiteBottom ? '#captured-top' : '#captured-bottom') },
      };
    }

    function render(animateMove) {
      const fen = viewIndex === null ? game.fen() : (viewIndex < 0 ? game.initialFen : game.sanHistory[viewIndex].fen);
      const last = viewIndex === null ? game.lastMove() : (viewIndex >= 0 ? game.sanHistory[viewIndex] : null);
      const check = viewIndex === null && game.inCheck() ? squareOfKing(game) : null;
      board.setPosition(fen, { lastMove: last ? { from: last.from, to: last.to } : null, check, animate: !!animateMove });
      board.lock(!!over || viewIndex !== null);
      const b = bars();
      b.w.name.textContent = t('white'); b.b.name.textContent = t('black');
      const cap = GC.capturedFromFen(fen);
      GC.renderCaptured(b.w.cap, cap.byWhite, Math.max(0, cap.material), board.opts.pieceSet);
      GC.renderCaptured(b.b.cap, cap.byBlack, Math.max(0, -cap.material), board.opts.pieceSet);
      GC.renderMoves($('#moves'), game.history(), viewIndex === null ? game.sanHistory.length - 1 : viewIndex, (i) => { viewIndex = i === game.sanHistory.length - 1 ? null : i; render(); });
      GC.setStatus($('#status'), { outcome: over, turn: game.turn, check: game.inCheck(), claimable: !over && game.claimableDraw() });
      $('#btn-claim').hidden = !!over || !game.claimableDraw();
      renderClocks();
    }

    function squareOfKing(g) {
      const idx = g.kingSquare(g.turn);
      return 'abcdefgh'[idx & 7] + ((idx >> 3) + 1);
    }

    function renderClocks() {
      const b = bars();
      if (!clock) { GC.renderClock(b.w.clock, null, false, true); GC.renderClock(b.b.clock, null, false, true); return; }
      GC.renderClock(b.w.clock, clock.times.w, clock.running && clock.turn === 'w', clock.unlimited);
      GC.renderClock(b.b.clock, clock.times.b, clock.running && clock.turn === 'b', clock.unlimited);
    }

    async function play(from, to, promotion) {
      const uci = from + to + (promotion || '');
      const history = game.historyUci();
      if (serverValidation) {
        try {
          await api('/chess/move', { method: 'POST', body: { initial_fen: game.initialFen, history, uci } });
        } catch (e) {
          if (e.offline || e.status === 0) { serverValidation = false; toast(t('offline_validation'), 'info'); }
          else { toast(e.message, 'error'); render(); return false; }
        }
      }
      const move = game.move(uci);
      if (!move) { render(); return false; }
      if (clock) { if (game.sanHistory.length === 1 && !clock.running) clock.start('b'); else clock.press(); }
      over = game.outcome();
      Sound.forMove(move, { is_game_over: !!over });
      if (over) finish();
      if (autoFlip && autoFlip.checked && !over) board.setOrientation(game.turn === 'w' ? 'white' : 'black');
      render({ from, to });
      return true;
    }

    function finish(claimed) {
      if (clock) clock.stop();
      board.lock(true);
      if (over.result !== '1/2-1/2') { confetti(); const king = over.result === '1-0' ? 'K' : 'k'; const sq = Object.entries(window.ChessBoardUI.parsePlacement(game.fen())).find(([, p]) => p === king); if (sq) setTimeout(() => board.celebrate(sq[0]), 250); }
      if (PAGE.logged_in && game.sanHistory.length) {
        api('/games/offline', { method: 'POST', body: { mode: 'local', moves: game.historyUci(), initial_fen: game.initialFen, claimed: claimed || null } })
          .then(() => toast(t('game_saved'), 'success')).catch(() => {});
      }
    }

    function newGame() {
      game = new Chess(); over = null; viewIndex = null;
      if (clock) clock.stop();
      const tc = GC.parseTc($('#tc').value);
      clock = tc.initialMs === null ? null : new GC.LocalClock({ initialMs: tc.initialMs, incrementMs: tc.incrementMs, onTick: renderClocks,
        onFlag: (side) => { over = { result: side === 'w' ? '0-1' : '1-0', termination: game.insufficientMaterial() ? 'timeout_vs_insufficient' : 'timeout' }; if (over.termination === 'timeout_vs_insufficient') over.result = '1/2-1/2'; Sound.play('game-end'); render(); finish(side === 'w' ? 'resign_white' : 'resign_black'); } });
      board.setOrientation('white');
      render();
    }

    root.addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-action]');
      if (!btn) return;
      const action = btn.dataset.action;
      if (action === 'new') { if (game.sanHistory.length && !over && !(await modal({ title: t('new_game'), message: t('confirm_new_game') }))) return; newGame(); }
      if (action === 'flip') { board.flip(); render(); }
      if (action === 'undo' && !over && game.sanHistory.length) { game.undo(); viewIndex = null; render(); }
      if (action === 'resign' && !over && game.sanHistory.length) {
        const side = game.turn;
        if (await modal({ title: t('resign'), message: t(side === 'w' ? 'white_resigns_q' : 'black_resigns_q'), danger: true })) {
          over = { result: side === 'w' ? '0-1' : '1-0', termination: 'resignation' }; finish(side === 'w' ? 'resign_white' : 'resign_black'); render();
        }
      }
      if (action === 'draw' && !over && game.sanHistory.length) {
        if (await modal({ title: t('offer_draw'), message: t('local_draw_q') })) { over = { result: '1/2-1/2', termination: 'agreement' }; finish('draw_agreed'); render(); }
      }
      if (action === 'claim' && !over) { const reason = game.claimableDraw(); if (reason) { over = { result: '1/2-1/2', termination: reason }; finish('draw'); render(); } }
      if (action === 'pause' && clock) { if (clock.running) { clock.pause(); board.lock(true); btn.textContent = t('resume'); } else { clock.resume(); board.lock(!!over); btn.textContent = t('pause'); } }
      if (action === 'pgn') GC.download('chess-arena-local.pgn', game.pgn({ Event: 'Chess Arena local game', White: t('white'), Black: t('black'), Result: over ? over.result : '*' }));
      if (action === 'first') { viewIndex = game.sanHistory.length ? -1 : null; render(); }
      if (action === 'prev') { const cur = viewIndex === null ? game.sanHistory.length - 1 : viewIndex; viewIndex = Math.max(-1, cur - 1); render(); }
      if (action === 'next') { if (viewIndex !== null) { viewIndex += 1; if (viewIndex >= game.sanHistory.length - 1) viewIndex = null; } render(); }
      if (action === 'last') { viewIndex = null; render(); }
    });
    $('#tc').addEventListener('change', newGame);
    newGame();
  });
}());
