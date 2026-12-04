/* Friends page: search players and send friend requests through the REST API. */
(function () {
  'use strict';
  const { t, api, toast } = window.ChessArena;
  document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('friend-search');
    if (!form) return;
    const list = document.getElementById('friend-results');
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const q = document.getElementById('friend-q').value.trim();
      if (q.length < 2) return;
      list.innerHTML = '<li><div class="skeleton" style="height:1.4em;width:100%"></div></li>';
      try {
        const users = await api('/users/search?q=' + encodeURIComponent(q));
        list.innerHTML = '';
        if (!users.length) { list.innerHTML = `<li class="muted">${t('no_results')}</li>`; return; }
        users.forEach((u) => {
          const li = document.createElement('li');
          const a = document.createElement('a'); a.href = '/profile/' + encodeURIComponent(u.username); a.textContent = u.display_name + ' (@' + u.username + ')';
          const btn = document.createElement('button'); btn.className = 'btn btn-sm btn-primary'; btn.style.marginInlineStart = 'auto'; btn.textContent = t('add_friend');
          btn.addEventListener('click', async () => {
            try { await api('/friends/request', { method: 'POST', body: { username: u.username } }); toast(t('friend_request_sent'), 'success'); btn.disabled = true; } catch (err) { toast(err.message, 'error'); }
          });
          li.append(a, btn); list.appendChild(li);
        });
      } catch (err) { list.innerHTML = ''; toast(err.message, 'error'); }
    });
  });
}());
