/* Landing page: an animated demo board replaying a short famous opening line. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', () => {
    const el = document.getElementById('hero-board');
    if (!el || !window.ChessBoardUI) return;
    const { Chess } = window.ChessCore;
    const board = new window.ChessBoardUI(el, { movable: 'none', pieceSet: (window.ChessArena.UI || {}).piece_set || 'classic', label: 'Demo board' });
    board.lock(true);
    const line = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'f8c5', 'c2c3', 'g8f6', 'd2d4', 'e5d4', 'c3d4', 'c5b4', 'b1c3', 'f6e4', 'e1g1'];
    let game = new Chess();
    let i = 0;
    board.setPosition(game.fen());
    setInterval(() => {
      if (i >= line.length) { game = new Chess(); i = 0; board.setPosition(game.fen()); return; }
      const mv = game.move(line[i++]);
      board.setPosition(game.fen(), { lastMove: { from: mv.from, to: mv.to }, animate: true });
    }, 1400);
  });
}());
