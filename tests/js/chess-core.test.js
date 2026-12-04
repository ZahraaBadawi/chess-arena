/*
 * Tests for app/static/js/chess-core.js — run with:  node tests/js/chess-core.test.js
 * Perft numbers are the standard published reference values (chessprogramming.org/Perft_Results).
 */
'use strict';
const assert = require('assert');
const path = require('path');
const { Chess } = require(path.join(__dirname, '../../app/static/js/chess-core.js'));

let passed = 0;
let failed = 0;
function test(name, fn) {
  try { fn(); passed++; console.log('  ✔', name); } catch (e) { failed++; console.log('  ✘', name, '\n    ', e.message); }
}

const PERFT = [
  ['start position', 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', [20, 400, 8902, 197281]],
  ['kiwipete', 'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1', [48, 2039, 97862]],
  ['position 3', '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1', [14, 191, 2812, 43238]],
  ['position 4', 'r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1', [6, 264, 9467]],
  ['position 5', 'rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8', [44, 1486, 62379]],
];

console.log('perft:');
for (const [name, fen, counts] of PERFT) {
  counts.forEach((expected, i) => {
    test(`${name} depth ${i + 1} = ${expected}`, () => assert.strictEqual(new Chess(fen).perft(i + 1), expected));
  });
}

console.log('rules:');
test('FEN round-trip', () => {
  const fen = 'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1';
  assert.strictEqual(new Chess(fen).fen(), fen);
});
test('illegal move rejected', () => assert.strictEqual(new Chess().move('e2e5'), null));
test('SAN + check + mate (fool\'s mate)', () => {
  const c = new Chess();
  ['f2f3', 'e7e5', 'g2g4'].forEach((m) => assert.ok(c.move(m)));
  const mate = c.move('d8h4');
  assert.strictEqual(mate.san, 'Qh4#');
  assert.ok(c.isCheckmate());
  assert.deepStrictEqual(c.outcome(), { result: '0-1', termination: 'checkmate' });
});
test('castling both sides + SAN', () => {
  const c = new Chess('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1');
  assert.strictEqual(c.move('e1g1').san, 'O-O');
  assert.strictEqual(c.move('e8c8').san, 'O-O-O');
  assert.strictEqual(c.get('f1'), 'R');
  assert.strictEqual(c.get('d8'), 'r');
  assert.strictEqual(c.castling, '');
});
test('cannot castle through check', () => {
  const c = new Chess('4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1');
  assert.strictEqual(c.move('e1g1'), null);
});
test('en passant', () => {
  const c = new Chess('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1');
  const m = c.move('e5d6');
  assert.ok(m);
  assert.strictEqual(m.san, 'exd6');
  assert.strictEqual(c.get('d5'), null);
});
test('promotion needs choice and works for knight', () => {
  const c = new Chess('8/4P3/8/8/8/8/8/k6K w - - 0 1');
  assert.ok(c.isPromotion('e7', 'e8'));
  const m = c.move({ from: 'e7', to: 'e8', promotion: 'n' });
  assert.strictEqual(m.san, 'e8=N');
  assert.strictEqual(c.get('e8'), 'N');
});
test('stalemate', () => {
  const c = new Chess('7k/5Q2/6K1/8/8/8/8/8 b - - 0 1');
  assert.ok(c.isStalemate());
  assert.strictEqual(c.outcome().termination, 'stalemate');
});
test('insufficient material K+B vs K', () => {
  assert.ok(new Chess('8/8/8/8/8/8/5B2/k6K w - - 0 1').insufficientMaterial());
  assert.ok(!new Chess('8/8/8/8/8/8/5R2/k6K w - - 0 1').insufficientMaterial());
});
test('threefold repetition is claimable, not automatic', () => {
  const c = new Chess();
  for (let i = 0; i < 2; i++) ['g1f3', 'g8f6', 'f3g1', 'f6g8'].forEach((m) => assert.ok(c.move(m)));
  assert.strictEqual(c.claimableDraw(), 'threefold_repetition');
  assert.strictEqual(c.outcome(), null);
});
test('fifty-move rule claimable', () => {
  assert.strictEqual(new Chess('8/8/8/8/8/8/5R2/k6K w - - 100 80').claimableDraw(), 'fifty_moves');
});
test('undo restores position', () => {
  const c = new Chess();
  const before = c.fen();
  c.move('e2e4'); c.move('e7e5');
  c.undo(); c.undo();
  assert.strictEqual(c.fen(), before);
});
test('SAN disambiguation', () => {
  const sans = new Chess('7k/8/8/8/8/8/8/R4R1K w - - 0 1').moves();
  assert.ok(sans.includes('Rad1') && sans.includes('Rfd1'), sans.join(','));
  const ranks = new Chess('7k/R7/8/8/8/8/8/R6K w - - 0 1').moves();
  assert.ok(ranks.includes('R1a4') && ranks.includes('R7a4'), ranks.join(','));
});
test('PGN export', () => {
  const c = new Chess();
  c.move('e4'); c.move('e5'); c.move('Nf3');
  assert.strictEqual(c.pgn(), '1. e4 e5 2. Nf3 *');
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
