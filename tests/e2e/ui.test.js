/*
 * Front-end end-to-end test (Playwright) on the REAL templates rendered by render_harness.py.
 *   cd tests/e2e && python render_harness.py ar && python render_harness.py en
 *   python -m http.server 8765 --directory site &   then:  node ui.test.js
 * The API is mocked/aborted here; full-stack Socket.IO tests are in tests/test_online_multiplayer.py.
 */
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
(async () => {
  require('fs').mkdirSync('screens', { recursive: true });
  const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
  const page = await browser.newPage({ viewport: { width: 1300, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  // The API is not running in this harness: local mode must fall back to the JS engine.
  await page.route('**/api/v1/**', (r) => r.abort());
  await page.goto('http://127.0.0.1:8765/local-ar/');
  const sq = (s) => `#board .sq[data-square="${s}"]`;
  console.log('squares:', await page.locator('#board .sq').count());
  await page.click(sq('e2'));
  console.log('legal dots after e2:', await page.locator('#board .sq.legal').count());
  await page.click(sq('e4'));
  await page.waitForTimeout(300);
  console.log('piece on e4:', await page.locator(sq('e4') + ' .piece').getAttribute('data-piece'));
  // drag & drop for black: e7 -> e5
  const from = await page.locator(sq('e7')).boundingBox(); const to = await page.locator(sq('e5')).boundingBox();
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2); await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 8 }); await page.mouse.up();
  await page.waitForTimeout(300);
  console.log('after drag, e5:', await page.locator(sq('e5') + ' .piece').getAttribute('data-piece'));
  console.log('moves list:', (await page.locator('#moves').innerText()).replace(/\s+/g, ' '));
  // Scholar's mate
  for (const [a, b] of [['f1', 'c4'], ['b8', 'c6'], ['d1', 'h5'], ['g8', 'f6'], ['h5', 'f7']]) {
    await page.click(sq(a)); await page.click(sq(b)); await page.waitForTimeout(250);
  }
  console.log('status:', await page.locator('#status').innerText());
  console.log('check square highlighted:', await page.locator('#board .sq.check').count());
  await page.screenshot({ path: 'screens/local-mate.png' });

  // promotion dialog
  await page.goto('http://127.0.0.1:8765/offline-en/');
  await page.evaluate(() => {});
  console.log('offline page squares:', await page.locator('#board .sq').count());

  // computer page with mocked AI API
  await page.unroute('**/api/v1/**');
  await page.route('**/api/v1/ai/play', async (route) => {
    const body = JSON.parse(route.request().postData());
    route.fulfill({ json: { success: true, data: { player_move: { san: 'e4' }, ai_move: { uci: 'e7e5', san: 'e5', engine: 'minimax', depth: 3, nodes: 1234, score: 20 }, status: {} } } });
  });
  await page.goto('http://127.0.0.1:8765/computer-ar/');
  await page.click('#setup-form button[type=submit]');
  await page.click(sq('e2')); await page.click(sq('e4'));
  await page.waitForTimeout(600);
  console.log('computer replied e5:', await page.locator(sq('e5') + ' .piece').getAttribute('data-piece'));
  console.log('engine info:', await page.locator('#engine-info').innerText());
  await page.screenshot({ path: 'screens/computer.png' });

  for (const p of ['landing-ar', 'settings-en', 'rules-ar', 'analysis-en']) {
    await page.goto(`http://127.0.0.1:8765/${p}/`); await page.waitForTimeout(400);
    await page.screenshot({ path: `screens/${p}.png`, fullPage: false });
  }
  // mobile
  const m = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  await m.route('**/api/v1/**', (r) => r.abort());
  await m.goto('http://127.0.0.1:8765/local-ar/');
  await m.tap(sq('g1')); await m.tap(sq('f3')); await m.waitForTimeout(300);
  console.log('mobile tap move g1-f3:', await m.locator(sq('f3') + ' .piece').getAttribute('data-piece'));
  await m.screenshot({ path: 'screens/mobile.png' });
  console.log('JS errors:', errors.length ? errors : 'none');
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
