/*
 * Settings page: theme, pieces, colour mode, sound, coordinates, legal moves, reduced motion, language.
 * Guests: saved in cookies. Signed-in users: saved in the database through PUT /api/v1/settings.
 */
(function () {
  'use strict';
  const { t, api, toast, setPref, PAGE, Sound } = window.ChessArena;

  document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('settings-form');
    if (!form) return;
    const html = document.documentElement;
    const preview = new window.ChessBoardUI(document.getElementById('preview-board'), { movable: 'none', pieceSet: form.piece_set.value });
    preview.setPosition('r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3', { lastMove: { from: 'b8', to: 'c6' } });
    preview.lock(true);

    const values = () => ({
      theme: form.theme.value, piece_set: form.piece_set.value, color_mode: form.color_mode.value,
      sound_enabled: form.sound_enabled.checked, show_coordinates: form.show_coordinates.checked,
      show_legal_moves: form.show_legal_moves.checked, auto_flip_local: form.auto_flip_local.checked,
      reduced_motion: form.reduced_motion.checked, language: form.language.value,
    });

    form.addEventListener('change', () => {
      const v = values();
      html.dataset.theme = v.theme;
      html.dataset.mode = v.color_mode;
      html.classList.toggle('reduced-motion', v.reduced_motion);
      preview.setPieceSet(v.piece_set);
      preview.setCoords(v.show_coordinates);
      Sound.enabled = v.sound_enabled;
    });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const v = values();
      const langChanged = v.language !== html.lang;
      try {
        if (PAGE.logged_in) await api('/settings', { method: 'PUT', body: v });
        Object.entries(v).forEach(([k, val]) => setPref(k === 'language' ? 'lang' : k, typeof val === 'boolean' ? (val ? '1' : '0') : val));
        toast(t('settings_saved'), 'success');
        if (langChanged) location.href = '/lang/' + v.language;
      } catch (err) { toast(err.message, 'error'); }
    });

    document.getElementById('btn-test-sound').addEventListener('click', () => { Sound.enabled = true; Sound.play('move'); setTimeout(() => Sound.play('capture'), 300); setTimeout(() => Sound.play('check'), 650); });
  });
}());
