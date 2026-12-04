/*
 * Online lobby: matchmaking, private rooms, joining by code, online players & challenges.
 * All actions are Socket.IO events; the server answers with match_found → redirect to the game.
 */
(function () {
  'use strict';
  const { t, toast, modal, getSocket } = window.ChessArena;

  const formValue = (form, name, fallback) => { const v = new FormData(form).get(name); return v === null ? fallback : v; };

  document.addEventListener('DOMContentLoaded', () => {
    const socket = getSocket();
    if (!socket) return;

    // ------------------------------------------------------------ matchmaking
    const findForm = document.getElementById('find-form');
    if (findForm) {
      const searching = document.getElementById('searching');
      let started = null, timer = null;
      const stopUi = () => { searching.hidden = true; findForm.hidden = false; clearInterval(timer); };
      findForm.addEventListener('submit', (e) => {
        e.preventDefault();
        socket.emit('find_match', { time_control: formValue(findForm, 'time_control', '5+0'), rated: formValue(findForm, 'rated', '1') === '1' });
        findForm.hidden = true; searching.hidden = false; started = Date.now();
        clearInterval(timer);
        timer = setInterval(() => { document.getElementById('search-time').textContent = Math.floor((Date.now() - started) / 1000) + 's'; }, 1000);
      });
      document.getElementById('btn-cancel-search').addEventListener('click', () => { socket.emit('cancel_matchmaking', {}); stopUi(); });
      socket.on('matchmaking_waiting', (d) => { document.getElementById('queue-size').textContent = d.queue; });
      socket.on('matchmaking_cancelled', stopUi);
      socket.on('error_message', stopUi);
      window.addEventListener('beforeunload', () => socket.emit('cancel_matchmaking', {}));
    }

    // ------------------------------------------------------------ create private room
    const roomForm = document.getElementById('room-form');
    if (roomForm) {
      const box = document.getElementById('room-created');
      roomForm.addEventListener('submit', (e) => {
        e.preventDefault();
        socket.emit('create_room', { time_control: formValue(roomForm, 'time_control', '5+0'), rated: formValue(roomForm, 'rated', '0') === '1', color: formValue(roomForm, 'color', 'random') });
      });
      socket.on('room_created', (r) => {
        roomForm.hidden = true; box.hidden = false;
        document.getElementById('room-code').textContent = r.code;
        const link = location.origin + r.invite_path;
        document.getElementById('room-link').value = link;
        box.dataset.code = r.code;
      });
      document.getElementById('btn-copy-link').addEventListener('click', async () => {
        const input = document.getElementById('room-link');
        try { await navigator.clipboard.writeText(input.value); toast(t('copied'), 'success'); } catch (err) { input.select(); document.execCommand('copy'); toast(t('copied'), 'success'); }
      });
      const share = document.getElementById('btn-share-link');
      if (share) {
        share.hidden = !navigator.share;
        share.addEventListener('click', () => navigator.share({ title: 'Chess Arena', text: t('join_my_game'), url: document.getElementById('room-link').value }).catch(() => {}));
      }
      document.getElementById('btn-close-room').addEventListener('click', () => {
        socket.emit('leave_room', { code: box.dataset.code });
        box.hidden = true; roomForm.hidden = false;
      });
    }

    // ------------------------------------------------------------ join by code
    const joinForm = document.getElementById('join-form');
    if (joinForm) {
      joinForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const code = formValue(joinForm, 'code', '').trim().toUpperCase();
        if (code.length < 4) { toast(t('room_not_found'), 'error'); return; }
        socket.emit('join_room', { code });
      });
      if (joinForm.dataset.autojoin === '1') {
        const go = () => socket.emit('join_room', { code: formValue(joinForm, 'code', '') });
        if (socket.connected) go(); else socket.once('connect', go);
      }
    }

    // ------------------------------------------------------------ challenges (players list, friends, profile)
    document.querySelectorAll('[data-challenge]').forEach((btn) => btn.addEventListener('click', async () => {
      const tcSelect = document.getElementById('challenge-tc');
      const ratedBox = document.getElementById('challenge-rated');
      const tc = tcSelect ? tcSelect.value : '5+0';
      const rated = ratedBox ? ratedBox.checked : false;
      if (!(await modal({ title: t('challenge'), message: t('challenge_confirm', { username: btn.dataset.challenge, tc }) }))) return;
      socket.emit('challenge_player', { username: btn.dataset.challenge, time_control: tc, rated, color: 'random' });
    }));

    // pending invites on the lobby page
    document.querySelectorAll('[data-invite-accept]').forEach((b) => b.addEventListener('click', () => socket.emit('challenge_accepted', { invite_id: +b.dataset.inviteAccept })));
    document.querySelectorAll('[data-invite-decline]').forEach((b) => b.addEventListener('click', () => { socket.emit('challenge_declined', { invite_id: +b.dataset.inviteDecline }); b.closest('li').remove(); }));

    // live presence on the players page
    document.addEventListener('presence', (e) => {
      const row = document.querySelector(`[data-player="${CSS.escape(e.detail.username || '')}"]`);
      if (row) row.querySelector('.status-dot').classList.toggle('on', e.detail.online);
    });
  });
}());
