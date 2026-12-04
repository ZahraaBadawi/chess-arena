/*
 * Play against the computer.
 * The browser shows legal moves instantly (chess-core.js) but every move is sent to the Python
 * back-end (/api/v1/ai/play) which validates it with python-chess and answers with the AI move.
 * The request is asynchronous, so the page never freezes while the engine thinks.
 */
(function () {
  'use strict';
  const { t, api, toast, modal, Sound, confetti, PAGE, UI } = window.ChessArena;
  const GC = window.GameCommon;
  const { Chess } = window.ChessCore;
  const SAVE_KEY = 'chessarena.computer.saved';

  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('computer-game');
    if (!root) return;
    const $ = (s) => root.querySelector(s);
    let game = new Chess();
    let settings = null;
    let over = null;
    let thinking = false;
    let paused = false;
    let viewIndex = null;
    let lastEval = null;

    const board = new window.ChessBoardUI($('#board'), {
      pieceSet: UI.piece_set || 'classic', showCoords: UI.show_coordinates !== false, showLegal: UI.show_legal_moves !== false,
      movable: 'white',
      getLegalTargets: (from) => game.moves({ square: from, verbose: true }).map((m) => ({ to: m.to, capture: !!m.captured, promotion: m.promotion })),
      onMove: (from, to, promotion) => playerMove(from + to + (promotion || '')),
    });

    const humanColor = () => settings.color;
    const humanTurn = () => (game.turn === 'w') === (humanColor() === 'white');

    function render(anim) {
      const live = viewIndex === null;
      const fen = live ? game.fen() : (viewIndex < 0 ? game.initialFen : game.sanHistory[viewIndex].fen);
      const last = live ? game.lastMove() : (viewIndex >= 0 ? game.sanHistory[viewIndex] : null);
      let check = null;
      if (live && game.inCheck()) { const k = game.kingSquare(game.turn); check = 'abcdefgh'[k & 7] + ((k >> 3) + 1); }
      board.setPosition(fen, { lastMove: last && { from: last.from, to: last.to }, check, animate: !!anim });
      board.lock(!settings || !!over || thinking || paused || !live || !humanTurn());
      const human = humanColor ? (settings ? settings.color : 'white') : 'white';
      const ai = `${t('computer')} · ${t('level_' + (settings ? settings.level : 'intermediate'))}`;
      $('#name-bottom').textContent = PAGE.username || t('you');
      $('#name-top').textContent = ai;
      const cap = GC.capturedFromFen(fen);
      const humanWhite = human === 'white';
      GC.renderCaptured($('#captured-bottom'), humanWhite ? cap.byWhite : cap.byBlack, Math.max(0, humanWhite ? cap.material : -cap.material), board.opts.pieceSet);
      GC.renderCaptured($('#captured-top'), humanWhite ? cap.byBlack : cap.byWhite, Math.max(0, humanWhite ? -cap.material : cap.material), board.opts.pieceSet);
      GC.renderMoves($('#moves'), game.history(), live ? game.sanHistory.length - 1 : viewIndex, (i) => { viewIndex = i === game.sanHistory.length - 1 ? null : i; render(); });
      GC.setStatus($('#status'), { outcome: over, turn: game.turn, check: game.inCheck(), claimable: !over && game.claimableDraw(),
        extra: thinking ? t('thinking') : (paused ? t('paused') : '') });
      $('#thinking').hidden = !thinking;
      $('#btn-claim').hidden = !!over || !game.claimableDraw();
      $('#btn-analyse').hidden = !over;
      if (lastEval !== null) $('#eval-fill').style.width = Math.round(50 + Math.max(-48, Math.min(48, lastEval / 20))) + '%';
    }

    async function askAI(uci) {
      thinking = true; render();
      const history = game.historyUci();
      if (uci) history.pop(); // the server receives the history BEFORE the player's move + the move itself
      try {
        const res = await api('/ai/play', { method: 'POST', body: { initial_fen: game.initialFen, history, uci: uci || null, level: settings.level, engine: settings.engine } });
        thinking = false;
        if (res.ai_move) {
          const mv = game.move(res.ai_move.uci);
          if (typeof res.ai_move.score === 'number') lastEval = res.ai_move.score;
          $('#engine-info').textContent = `${res.ai_move.engine === 'stockfish' ? 'Stockfish' : 'Minimax α-β'}${res.ai_move.depth ? ' · ' + t('depth') + ' ' + res.ai_move.depth : ''}${res.ai_move.nodes ? ' · ' + res.ai_move.nodes.toLocaleString() + ' ' + t('nodes') : ''}`;
          Sound.forMove(mv, res.status);
          render({ from: mv.from, to: mv.to });
        }
        checkEnd();
        save();
      } catch (e) {
        thinking = false;
        if (uci) game.undo(); // server rejected the move → take it back
        toast(e.message, 'error');
        render();
      }
    }

    function playerMove(uci) {
      if (!settings || over || thinking || paused) return false;
      const mv = game.move(uci);
      if (!mv) return false;
      Sound.forMove(mv);
      render({ from: mv.from, to: mv.to });
      if (checkEnd()) { save(); return true; }
      askAI(uci);
      return true;
    }

    function checkEnd() {
      over = game.outcome();
      if (!over) return false;
      finish();
      return true;
    }

    function finish(claimed) {
      localStorage.removeItem(SAVE_KEY);
      render();
      const humanWon = (over.result === '1-0' && humanColor() === 'white') || (over.result === '0-1' && humanColor() === 'black');
      if (humanWon) { confetti(); toast(t('you_won'), 'success'); } else Sound.play('game-end');
      if (PAGE.logged_in && game.sanHistory.length) {
        api('/games/offline', { method: 'POST', body: { mode: 'computer', moves: game.historyUci(), initial_fen: game.initialFen, player_color: humanColor(), claimed: claimed || null, ai_level: settings.level, ai_engine: settings.engine } })
          .then(() => toast(t('game_saved'), 'success')).catch(() => {});
      }
    }

    function save() {
      if (!settings || over) return;
      try { localStorage.setItem(SAVE_KEY, JSON.stringify({ settings, initial: game.initialFen, moves: game.historyUci(), at: Date.now() })); } catch (e) { /* storage unavailable */ }
    }

    function start(newSettings, saved) {
      settings = newSettings;
      if (settings.color === 'random') settings.color = Math.random() < 0.5 ? 'white' : 'black';
      game = new Chess(saved ? saved.initial : undefined);
      if (saved) saved.moves.forEach((m) => game.move(m));
      over = null; viewIndex = null; paused = false; lastEval = null;
      board.setOrientation(settings.color);
      board.setMovable(settings.color);
      $('#setup').hidden = true; $('#game-area').hidden = false;
      render();
      if (!humanTurn() && !game.outcome()) askAI(null);
      save();
    }

    function readSetup() {
      const f = new FormData($('#setup-form'));
      return { color: f.get('color') || 'white', level: f.get('level') || 'intermediate', engine: f.get('engine') || 'minimax' };
    }

    $('#setup-form').addEventListener('submit', (e) => { e.preventDefault(); start(readSetup()); });

    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(SAVE_KEY) || 'null'); } catch (e) { saved = null; }
    if (saved && saved.moves) {
      $('#resume-box').hidden = false;
      $('#btn-resume-saved').addEventListener('click', () => start(saved.settings, saved));
      $('#btn-discard-saved').addEventListener('click', () => { localStorage.removeItem(SAVE_KEY); $('#resume-box').hidden = true; });
    }

    root.addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-action]');
      if (!btn || !settings) return;
      const a = btn.dataset.action;
      if (a === 'new') { if (game.sanHistory.length && !over && !(await modal({ title: t('new_game'), message: t('confirm_new_game') }))) return; localStorage.removeItem(SAVE_KEY); settings = null; $('#setup').hidden = false; $('#game-area').hidden = true; }
      if (a === 'rematch') start(Object.assign({}, settings));
      if (a === 'flip') { board.flip(); render(); }
      if (a === 'undo' && !thinking && !over && game.sanHistory.length) {
        game.undo();
        if (!humanTurn() && game.sanHistory.length) game.undo();
        if (!humanTurn()) { render(); askAI(null); } else render();
        save();
      }
      if (a === 'hint' && !over && !thinking && humanTurn()) {
        btn.classList.add('loading');
        try {
          const h = await api('/ai/hint', { method: 'POST', body: { initial_fen: game.initialFen, history: game.historyUci(), engine: settings.engine } });
          if (h.uci) { board.showHint(h.uci.slice(0, 2), h.uci.slice(2, 4)); toast(t('hint_is', { move: h.san }), 'info'); }
        } catch (err) { toast(err.message, 'error'); } finally { btn.classList.remove('loading'); }
      }
      if (a === 'pause' && !over) { paused = !paused; btn.textContent = paused ? t('resume') : t('pause'); save(); render(); if (paused) toast(t('game_saved_locally'), 'info'); }
      if (a === 'resign' && !over && game.sanHistory.length && await modal({ title: t('resign'), message: t('confirm_resign'), danger: true })) {
        over = { result: humanColor() === 'white' ? '0-1' : '1-0', termination: 'resignation' }; finish('resign');
      }
      if (a === 'claim' && !over) { const r = game.claimableDraw(); if (r) { over = { result: '1/2-1/2', termination: r }; finish('draw'); } }
      if (a === 'pgn') GC.download('chess-arena-vs-computer.pgn', game.pgn({ Event: 'Chess Arena vs computer', White: humanColor() === 'white' ? (PAGE.username || 'Player') : 'Computer', Black: humanColor() === 'black' ? (PAGE.username || 'Player') : 'Computer', Result: over ? over.result : '*' }));
      if (a === 'analyse') { sessionStorage.setItem('chessarena.analysis', JSON.stringify({ initial_fen: game.initialFen, moves: game.historyUci() })); location.href = '/analysis'; }
      if (a === 'first') { viewIndex = game.sanHistory.length ? -1 : null; render(); }
      if (a === 'prev') { const cur = viewIndex === null ? game.sanHistory.length - 1 : viewIndex; viewIndex = Math.max(-1, cur - 1); render(); }
      if (a === 'next') { if (viewIndex !== null) { viewIndex += 1; if (viewIndex >= game.sanHistory.length - 1) viewIndex = null; } render(); }
      if (a === 'last') { viewIndex = null; render(); }
    });
  });
}());
