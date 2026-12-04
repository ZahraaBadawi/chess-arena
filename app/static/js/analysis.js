/*
 * Game detail / replay / analysis page.
 * Sources (in order): a stored game (page-data.game), a game just played vs computer (sessionStorage),
 * or a PGN pasted by the user (imported and validated by the Python back-end).
 */
(function () {
  'use strict';
  const { t, api, toast, PAGE, UI } = window.ChessArena;
  const GC = window.GameCommon;
  const { Chess } = window.ChessCore;

  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('analysis');
    if (!root) return;
    const $ = (s) => root.querySelector(s);
    let game = new Chess();
    let index = -1;            // -1 = initial position
    let labels = [];
    let evals = [];
    let playTimer = null;

    const board = new window.ChessBoardUI($('#board'), { pieceSet: UI.piece_set || 'classic', showCoords: UI.show_coordinates !== false, movable: 'none' });
    board.lock(true);

    function load(initialFen, ucis) {
      game = new Chess(initialFen || undefined);
      for (const u of ucis) if (!game.move(u)) break;
      index = game.sanHistory.length - 1;
      labels = []; evals = [];
      $('#analysis-result').hidden = true;
      $('#btn-run').disabled = !game.sanHistory.length;
      render(false);
    }

    function render(anim) {
      const fen = index < 0 ? game.initialFen : game.sanHistory[index].fen;
      const mv = index >= 0 ? game.sanHistory[index] : null;
      const probe = new Chess(fen);
      let check = null;
      if (probe.inCheck()) { const k = probe.kingSquare(probe.turn); check = 'abcdefgh'[k & 7] + ((k >> 3) + 1); }
      board.setPosition(fen, { lastMove: mv && { from: mv.from, to: mv.to }, check, animate: anim });
      GC.renderMoves($('#moves'), game.history(), index, (i) => { index = i; render(false); }, labels);
      $('#fen').value = fen;
      const ev = index >= 0 ? evals[index] : null;
      if (ev) {
        $('#eval-fill').style.width = Math.round(50 + Math.max(-48, Math.min(48, ev.eval / 20))) + '%';
        $('#move-note').textContent = `${ev.san}: ${t('label_' + ev.label)}${ev.best && ev.best !== ev.uci ? ' — ' + t('best_was') + ' ' + ev.best : ''} (${(ev.eval / 100).toFixed(2)})`;
        if (ev.best && ev.best !== ev.uci && ev.label !== 'good') board.showHint(ev.best.slice(0, 2), ev.best.slice(2, 4));
      } else { $('#move-note').textContent = ''; }
      const out = probe.outcome();
      GC.setStatus($('#status'), { outcome: index === game.sanHistory.length - 1 ? out : null, turn: probe.turn, check: !!check });
    }

    function step(delta) { index = Math.max(-1, Math.min(game.sanHistory.length - 1, index + delta)); render(delta === 1); }

    root.addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-action]');
      if (!btn) return;
      const a = btn.dataset.action;
      if (a === 'first') { index = -1; render(false); }
      if (a === 'prev') step(-1);
      if (a === 'next') step(1);
      if (a === 'last') { index = game.sanHistory.length - 1; render(false); }
      if (a === 'flip') board.flip();
      if (a === 'play') {
        if (playTimer) { clearInterval(playTimer); playTimer = null; btn.textContent = t('autoplay'); return; }
        btn.textContent = t('stop');
        playTimer = setInterval(() => { if (index >= game.sanHistory.length - 1) { clearInterval(playTimer); playTimer = null; btn.textContent = t('autoplay'); } else step(1); }, 900);
      }
      if (a === 'export') GC.download('chess-arena-analysis.pgn', game.pgn({ Event: 'Chess Arena analysis', Result: (game.outcome() || {}).result || '*' }));
      if (a === 'run') runAnalysis(btn);
    });

    document.addEventListener('keydown', (e) => {
      if (e.target.closest('input, textarea, select')) return;
      if (e.key === 'ArrowLeft') step(-1);
      if (e.key === 'ArrowRight') step(1);
    });

    async function runAnalysis(btn) {
      btn.classList.add('loading'); btn.disabled = true;
      $('#analysis-loading').hidden = false;
      try {
        const body = PAGE.game && PAGE.game.id ? { game_id: PAGE.game.id } : { initial_fen: game.initialFen, moves: game.historyUci() };
        body.engine = $('#engine').value;
        const res = await api('/ai/analyse', { method: 'POST', body });
        evals = res.moves;
        labels = res.moves.map((m) => (['blunder', 'mistake', 'inaccuracy'].includes(m.label) ? m.label : ''));
        const s = res.summary;
        $('#sum-white').textContent = `${t('accuracy')} ${s.white.accuracy}% · ${t('label_inaccuracy')} ${s.white.inaccuracy} · ${t('label_mistake')} ${s.white.mistake} · ${t('label_blunder')} ${s.white.blunder}`;
        $('#sum-black').textContent = `${t('accuracy')} ${s.black.accuracy}% · ${t('label_inaccuracy')} ${s.black.inaccuracy} · ${t('label_mistake')} ${s.black.mistake} · ${t('label_blunder')} ${s.black.blunder}`;
        $('#analysis-engine').textContent = res.engine === 'stockfish' ? 'Stockfish' : 'Minimax α-β';
        $('#analysis-result').hidden = false;
        window.Charts.lineChart($('#eval-chart'), evals.map((m) => Math.max(-1000, Math.min(1000, m.eval))), evals.map((m) => m.san),
          { min: -1000, max: 1000, zero: 0, label: t('evaluation'), onClick: (i) => { index = i; render(false); } });
        render(false);
      } catch (err) { toast(err.message, 'error'); } finally { btn.classList.remove('loading'); btn.disabled = false; $('#analysis-loading').hidden = true; }
    }

    const importForm = document.getElementById('pgn-form');
    if (importForm) importForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const pgn = importForm.querySelector('textarea').value;
      try {
        const data = await api('/chess/import-pgn', { method: 'POST', body: { pgn } });
        PAGE.game = null;
        load(data.initial_fen, data.moves.map((m) => m.uci));
        toast(t('pgn_imported', { count: data.moves.length }), 'success');
      } catch (err) {
        // offline fallback: parse SAN moves with the JS engine
        if (err.offline) {
          const g = new Chess();
          pgn.replace(/\[[^\]]*\]/g, '').replace(/\{[^}]*\}/g, '').replace(/\d+\.(\.\.)?/g, ' ').split(/\s+/).filter(Boolean)
            .forEach((tok) => { if (!/^(1-0|0-1|1\/2-1\/2|\*)$/.test(tok)) g.move(tok); });
          load(undefined, g.historyUci());
        } else toast(err.message, 'error');
      }
    });

    // initial source
    if (PAGE.game && PAGE.game.moves) load(PAGE.game.initial_fen, PAGE.game.moves);
    else {
      let stored = null;
      try { stored = JSON.parse(sessionStorage.getItem('chessarena.analysis') || 'null'); } catch (e) { stored = null; }
      if (stored) load(stored.initial_fen, stored.moves); else load(undefined, []);
    }
  });
}());
