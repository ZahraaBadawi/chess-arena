/*
 * Online game screen (Socket.IO).
 * The SERVER is the authority for moves, clocks and results: the client only displays the state it
 * receives (board_updated / clock_updated / game_over) and sends intentions (make_move, resign, ...).
 */
(function () {
  'use strict';
  const { t, api, toast, modal, Sound, confetti, PAGE, UI, getSocket } = window.ChessArena;
  const GC = window.GameCommon;
  const { Chess } = window.ChessCore;

  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('online-game');
    if (!root) return;
    const $ = (s) => root.querySelector(s);
    const gameId = PAGE.game_id;
    const socket = getSocket();
    if (!socket) return;

    let state = null;          // last authoritative state from the server
    let game = new Chess();
    let myColor = null;
    let clockBase = null;      // {white_ms, black_ms, turn, running, at}
    let viewIndex = null;
    let flagRequested = false;
    let muted = localStorage.getItem('chessarena.mute.' + gameId) === '1';
    let disconnectTimer = null;
    let flipped = false;

    const board = new window.ChessBoardUI($('#board'), {
      pieceSet: UI.piece_set || 'classic', showCoords: UI.show_coordinates !== false, showLegal: UI.show_legal_moves !== false,
      movable: 'none',
      getLegalTargets: (from) => game.moves({ square: from, verbose: true }).map((m) => ({ to: m.to, capture: !!m.captured, promotion: m.promotion })),
      onMove: (from, to, promo) => sendMove(from + to + (promo || '')),
    });

    function rebuild(s) {
      const g = new Chess(s.initial_fen);
      s.moves.forEach((m) => g.move(m.uci));
      return g;
    }

    const opponentColor = () => (myColor === 'white' ? 'black' : 'white');

    function applyState(s, animate) {
      const prevPly = state ? state.ply : -1;
      state = s;
      if (s.your_color) myColor = s.your_color;
      game = rebuild(s);
      clockBase = Object.assign({}, s.clocks, { at: performance.now() });
      flagRequested = false;
      const last = game.lastMove();
      render(animate && s.ply === prevPly + 1 && last ? { from: last.from, to: last.to } : null);
      if (animate && s.ply > prevPly && last) Sound.forMove(last, { is_game_over: s.status !== 'active' });
    }

    function render(anim) {
      if (!state) return;
      const live = viewIndex === null;
      const fen = live ? game.fen() : (viewIndex < 0 ? game.initialFen : game.sanHistory[viewIndex].fen);
      const last = live ? game.lastMove() : (viewIndex >= 0 ? game.sanHistory[viewIndex] : null);
      const base = myColor || 'white';
      board.setOrientation(flipped ? (base === 'white' ? 'black' : 'white') : base);
      board.setPosition(fen, { lastMove: last && { from: last.from, to: last.to }, check: live ? state.check_square : null, animate: !!anim });
      const active = state.status === 'active';
      board.setMovable(active && live ? myColor : 'none');
      board.lock(!active || !live);

      const me = state[myColor] || {}, opp = state[opponentColor()] || {};
      $('#name-bottom').textContent = me.display_name || me.username || '';
      $('#rating-bottom').textContent = me.rating ? `(${me.rating})` : '';
      $('#name-top').textContent = opp.display_name || opp.username || '';
      $('#rating-top').textContent = opp.rating ? `(${opp.rating})` : '';
      $('#avatar-top').src = opp.avatar_url || '/static/images/default-avatar.svg';
      $('#avatar-bottom').src = me.avatar_url || '/static/images/default-avatar.svg';
      $('#opp-link').href = opp.username ? '/profile/' + encodeURIComponent(opp.username) : '#';
      const cap = GC.capturedFromFen(fen);
      const iAmWhite = myColor === 'white';
      GC.renderCaptured($('#captured-bottom'), iAmWhite ? cap.byWhite : cap.byBlack, Math.max(0, iAmWhite ? cap.material : -cap.material), board.opts.pieceSet);
      GC.renderCaptured($('#captured-top'), iAmWhite ? cap.byBlack : cap.byWhite, Math.max(0, iAmWhite ? -cap.material : cap.material), board.opts.pieceSet);
      GC.renderMoves($('#moves'), game.history(), live ? game.sanHistory.length - 1 : viewIndex, (i) => { viewIndex = i === game.sanHistory.length - 1 ? null : i; render(); });

      const outcome = state.outcome ? { result: state.outcome.result, termination: state.outcome.termination } : null;
      const myTurn = active && ((game.turn === 'w') === (myColor === 'white'));
      GC.setStatus($('#status'), { outcome, turn: game.turn, check: !!state.check_square, claimable: myTurn && state.claimable_draw, extra: active ? (myTurn ? t('your_turn') : t('opponent_turn')) : '' });
      $('#bar-top').classList.toggle('to-move', active && !myTurn);
      $('#bar-bottom').classList.toggle('to-move', myTurn);

      const offerByOpp = state.draw_offer_by && state.draw_offer_by !== myColor;
      $('#draw-offer').hidden = !(active && offerByOpp);
      $('#btn-draw').disabled = !active || state.draw_offer_by === myColor;
      $('#btn-resign').hidden = !active;
      $('#btn-draw').hidden = !active;
      $('#btn-claim').hidden = !(myTurn && state.claimable_draw);
      $('#after-game').hidden = active;
      $('#btn-rematch').textContent = state.rematch_offer_by && state.rematch_offer_by !== myColor ? t('accept_rematch') : t('rematch');
      $('#btn-rematch').disabled = state.rematch_offer_by === myColor;
      $('#tc-label').textContent = `${state.time_control === 'unlimited' ? t('unlimited') : state.time_control} · ${state.rated ? t('rated') : t('casual')}`;
      if (outcome && state.outcome) {
        const ch = myColor === 'white' ? state.outcome.white_change : state.outcome.black_change;
        $('#rating-change').textContent = typeof ch === 'number' ? `${t('rating_change')}: ${ch > 0 ? '+' : ''}${ch}` : '';
      }
      renderClocks();
    }

    function currentClocks() {
      if (!clockBase) return null;
      const c = { white: clockBase.white_ms, black: clockBase.black_ms };
      if (state && state.status === 'active' && clockBase.running && c.white !== null) {
        const elapsed = performance.now() - clockBase.at;
        c[clockBase.turn] = Math.max(0, c[clockBase.turn] - elapsed);
      }
      return c;
    }

    function renderClocks() {
      const c = currentClocks();
      if (!c || !state) return;
      const unlimited = clockBase.unlimited;
      const running = state.status === 'active' && clockBase.running;
      GC.renderClock($('#clock-bottom'), c[myColor || 'white'], running && clockBase.turn === myColor, unlimited);
      GC.renderClock($('#clock-top'), c[opponentColor()], running && clockBase.turn === opponentColor(), unlimited);
      // When a clock reaches zero, ask the server to verify (the server decides the result).
      if (running && !flagRequested && c[clockBase.turn] <= 0) { flagRequested = true; socket.emit('sync_clock', { game_id: gameId }); }
    }
    setInterval(renderClocks, 100);
    setInterval(() => { if (state && state.status === 'active') socket.emit('sync_clock', { game_id: gameId }); }, 15000);

    function sendMove(uci) {
      if (!state || state.status !== 'active') return false;
      const mv = game.move(uci); // optimistic display
      if (!mv) return false;
      board.setPosition(game.fen(), { lastMove: { from: mv.from, to: mv.to }, animate: true });
      board.lock(true);
      Sound.forMove(mv);
      socket.emit('make_move', { game_id: gameId, uci, ply: state.ply });
      return true;
    }

    // ---------------------------------------------------------------- socket events
    const join = () => socket.emit('reconnect_game', { game_id: gameId });
    if (socket.connected) join();
    socket.on('connect', () => { $('#conn-banner').classList.remove('show'); join(); });
    socket.on('disconnect', () => { $('#conn-banner').textContent = t('connection_lost'); $('#conn-banner').classList.add('show'); });
    socket.on('game_state', (s) => {
      if (s.id !== gameId) return;
      applyState(s, false);
      $('#chat-log').innerHTML = '';
      (s.chat || []).forEach(addMessage);
    });
    socket.on('board_updated', (s) => { if (s.id === gameId) applyState(s, true); });
    socket.on('clock_updated', (c) => { if (state && c) { clockBase = Object.assign({}, c, { at: performance.now() }); flagRequested = false; renderClocks(); } });
    socket.on('move_accepted', () => {});
    socket.on('invalid_move', (e) => { toast(e.message, 'error'); if (state) applyState(state, false); });
    socket.on('draw_offered', (d) => { if (d.by !== myColor) { toast(t('draw_offered_by_opponent'), 'info'); Sound.play('notify'); } else toast(t('draw_offer_sent'), 'info'); });
    socket.on('draw_declined', (d) => { if (d.by !== myColor) toast(t('draw_declined'), 'info'); });
    socket.on('rematch_offered', (d) => { if (d.by !== myColor) { toast(t('rematch_offered'), 'info'); Sound.play('notify'); } });
    socket.on('rematch_started', (d) => { location.href = d.url; });
    socket.on('game_over', (g) => {
      if (g.game_id !== gameId) return;
      Sound.play('game-end');
      const won = (g.result === '1-0' && myColor === 'white') || (g.result === '0-1' && myColor === 'black');
      if (won) { confetti(); }
      modal({ title: won ? t('you_won') : (g.result === '1/2-1/2' ? t('draw') : (g.result === '*' ? t('game_aborted') : t('you_lost'))),
        message: g.termination_text || '', confirmText: t('ok'), cancelText: t('close') });
    });
    socket.on('opponent_disconnected', (d) => {
      if (d.color === myColor) return;
      let left = d.grace_seconds;
      const banner = $('#opp-banner');
      banner.classList.add('show');
      clearInterval(disconnectTimer);
      const tick = () => { banner.textContent = t('opponent_disconnected', { seconds: left }); left -= 1; if (left < 0) clearInterval(disconnectTimer); };
      tick(); disconnectTimer = setInterval(tick, 1000);
    });
    socket.on('opponent_reconnected', (d) => { if (d.color !== myColor) { clearInterval(disconnectTimer); $('#opp-banner').classList.remove('show'); toast(t('opponent_reconnected'), 'info'); } });

    // ---------------------------------------------------------------- chat
    function addMessage(m) {
      if (muted && m.sender_id !== PAGE.user_id) return;
      const div = document.createElement('div');
      div.className = 'msg' + (m.sender_id === PAGE.user_id ? ' mine' : '');
      const b = document.createElement('b'); b.textContent = m.sender;
      const span = document.createElement('span'); span.textContent = m.body;
      div.append(b, span);
      div.dataset.id = m.id;
      const log = $('#chat-log');
      log.appendChild(div);
      log.scrollTop = log.scrollHeight;
    }
    socket.on('receive_message', addMessage);
    socket.on('message_filtered', () => toast(t('message_filtered'), 'info'));
    $('#chat-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const input = $('#chat-input');
      const body = input.value.trim();
      if (!body) return;
      socket.emit('send_message', { game_id: gameId, body });
      input.value = '';
    });
    const muteBtn = $('#btn-mute');
    const syncMute = () => { muteBtn.textContent = muted ? t('unmute') : t('mute'); muteBtn.setAttribute('aria-pressed', muted); };
    syncMute();
    muteBtn.addEventListener('click', () => { muted = !muted; localStorage.setItem('chessarena.mute.' + gameId, muted ? '1' : '0'); syncMute(); join(); });

    // ---------------------------------------------------------------- buttons
    root.addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-action]');
      if (!btn) return;
      const a = btn.dataset.action;
      if (a === 'resign' && await modal({ title: t('resign'), message: t('confirm_resign'), danger: true })) socket.emit('resign', { game_id: gameId });
      if (a === 'draw') socket.emit('offer_draw', { game_id: gameId });
      if (a === 'accept-draw') socket.emit('accept_draw', { game_id: gameId });
      if (a === 'decline-draw') socket.emit('decline_draw', { game_id: gameId });
      if (a === 'claim') socket.emit('claim_draw', { game_id: gameId });
      if (a === 'rematch') socket.emit('request_rematch', { game_id: gameId });
      if (a === 'flip') { flipped = !flipped; render(); }
      if (a === 'report') {
        const opp = state && state[opponentColor()];
        if (!opp) return;
        const details = await modal({ title: t('report_player'), message: t('report_help'), input: { multiline: true, maxLength: 500 }, confirmText: t('send_report') });
        if (details === false) return;
        try { await api(`/users/${encodeURIComponent(opp.username)}/report`, { method: 'POST', body: { reason: 'abuse', details, game_id: gameId } }); toast(t('report_sent'), 'success'); } catch (err) { toast(err.message, 'error'); }
      }
      if (a === 'first') { viewIndex = game.sanHistory.length ? -1 : null; render(); }
      if (a === 'prev') { const cur = viewIndex === null ? game.sanHistory.length - 1 : viewIndex; viewIndex = Math.max(-1, cur - 1); render(); }
      if (a === 'next') { if (viewIndex !== null) { viewIndex += 1; if (viewIndex >= game.sanHistory.length - 1) viewIndex = null; } render(); }
      if (a === 'last') { viewIndex = null; render(); }
    });
  });
}());
