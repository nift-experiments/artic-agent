// Reproducible browser verification for both migrations (Playwright).
// Usage:
//   FAITHFUL_URL=http://127.0.0.1:18081 AGENT_URL=http://127.0.0.1:18084 node scripts/browser_check.mjs > evidence/browser-report.json
//   PLAYWRIGHT_CHROMIUM=/path/to/chrome node scripts/browser_check.mjs
// Requires Playwright installed in the caller's environment (not a migration dependency).
import { chromium } from 'playwright';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
let playwrightVersion = 'unknown';
try { playwrightVersion = require('playwright/package.json').version; } catch {}

const targets = [
  { key: 'faithful', base: process.env.FAITHFUL_URL || 'http://127.0.0.1:8080' },
  { key: 'agent', base: process.env.AGENT_URL || 'http://127.0.0.1:8081' },
];
const options = { headless: true };
if (process.env.PLAYWRIGHT_CHROMIUM) options.executablePath = process.env.PLAYWRIGHT_CHROMIUM;
const browser = await chromium.launch(options);
const report = {
  _meta: { playwright: playwrightVersion, node: process.version, platform: process.platform, generated_at: new Date().toISOString(), desktop: '1440x900', mobile: '390x844' },
};
const failed = [];

for (const target of targets) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('requestfailed', r => { const err = r.failure()?.errorText || ''; if (r.url().startsWith(target.base) && !err.includes('ERR_ABORTED')) errors.push('requestfailed: ' + r.url() + ' ' + err); });
  const out = { base: target.base, errors, checks: {} };
  async function visit(path) {
    const resp = await page.goto(target.base + path, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForTimeout(150);
    return resp ? resp.status() : 0;
  }
  let status = await visit('/artworks/27992/a-sunday-on-la-grande-jatte-1884');
  out.checks.artwork = {
    status,
    title: await page.title(),
    h1: (await page.locator('h1').first().textContent() || '').trim(),
    canonical: await page.locator('link[rel=canonical]').getAttribute('href'),
    imgOrPh: await page.locator('.m-article-header__placeholder, article .ph, article .o-article__placeholder').count(),
    hasMeta: (await page.locator('dt, .o-tabbed-tombstone__label').allTextContents()).some(x => /Medium/.test(x)),
  };
  const tabs = page.locator('[role=tab]');
  if (await tabs.count() > 1) {
    await tabs.nth(1).click();
    out.checks.artwork.tabSwitched = await tabs.nth(1).getAttribute('aria-selected');
  }
  status = await visit('/artists/40482/paul-cezanne');
  out.checks.artist = { status, h1: (await page.locator('h1').first().textContent() || '').trim(), cards: await page.locator('.card, .m-listing--artwork').count() };
  status = await visit('/collection');
  await page.locator('#collection-search').fill('Seurat');
  await Promise.all([
    page.waitForFunction(() => /match/i.test(document.querySelector('#collection-status')?.textContent || ''), null, { timeout: 60000 }),
    page.locator('[data-collection-form] button[type=submit]').first().click(),
  ]);
  out.checks.collection = {
    status,
    statusText: (await page.locator('#collection-status').textContent()).slice(0, 160),
    cards: await page.locator('#artworksList .card, #artworksList .m-listing').count(),
    firstHref: await page.locator('#artworksList a').first().getAttribute('href').catch(() => null),
  };
  status = await visit('/search');
  await page.locator('#site-search').fill('Seurat');
  await Promise.all([
    page.waitForFunction(() => /match/i.test(document.querySelector('#search-status')?.textContent || ''), null, { timeout: 60000 }),
    page.locator('[data-search-form] button[type=submit]').first().click(),
  ]);
  out.checks.search = {
    status,
    statusText: (await page.locator('#search-status').textContent()).slice(0, 160),
    results: await page.locator('#search-results li').count(),
  };
  status = await visit('/exhibitions');
  out.checks.exhibitions = { status, cards: await page.locator('.grid li, .o-grid-listing > li').count() };
  status = await visit('/events');
  const beforeEvents = await page.locator('#events-listing li').count();
  await page.locator('#events-filter').fill('King');
  await page.locator('#events-filter').press('Enter');
  await page.waitForTimeout(200);
  const visibleEvents = await page.locator('#events-listing li').evaluateAll(els => els.filter(el => el.style.display !== 'none').length);
  out.checks.eventsFilter = { status, before: beforeEvents, visibleAfterFilter: visibleEvents };
  await page.setViewportSize({ width: 390, height: 844 });
  status = await visit('/artworks/27992/a-sunday-on-la-grande-jatte-1884');
  out.checks.mobile = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
    status: document.querySelector('h1')?.textContent,
    visibleNavLinks: Array.from(document.querySelectorAll('header nav a')).filter(a => {
      const r = a.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && getComputedStyle(a).visibility !== 'hidden';
    }).length,
  }));
  await page.setViewportSize({ width: 1440, height: 900 });
  status = await visit('/legal');
  out.checks.legal = { status, h1: (await page.locator('h1').first().textContent() || '').trim() };
  const c = out.checks;
  const expect = (ok, label) => { if (!ok) failed.push(`${target.key}: ${label}`); };
  expect(c.artwork.status === 200, 'artwork status 200');
  expect(c.artwork.title.includes('A Sunday on La Grande Jatte — 1884'), 'artwork title');
  expect(c.artwork.h1 === 'A Sunday on La Grande Jatte — 1884', 'artwork h1');
  expect(c.artwork.canonical === '/artworks/27992/a-sunday-on-la-grande-jatte-1884', 'artwork canonical');
  expect(c.artwork.imgOrPh >= 1, 'artwork placeholder');
  expect(c.artwork.hasMeta, 'artwork tombstone metadata');
  expect(c.artist.status === 200 && c.artist.cards > 0, 'artist page/cards');
  expect(c.collection.status === 200 && c.collection.cards === 14 && c.collection.statusText.includes('14 artworks match'), 'collection query result');
  expect(c.collection.firstHref === '/artworks/20199/final-study-for-bathers-at-asnieres', 'collection first result');
  expect(c.search.status === 200 && c.search.results > 0 && c.search.statusText.includes('36 local records match'), 'unified search result');
  expect(c.exhibitions.status === 200 && c.exhibitions.cards > 0, 'exhibitions listing');
  expect(c.eventsFilter.status === 200 && c.eventsFilter.before > 0 && c.eventsFilter.visibleAfterFilter > 0, 'events text filter');
  expect(c.mobile.scrollWidth <= c.mobile.innerWidth && c.mobile.visibleNavLinks > 0 && c.mobile.status.includes('A Sunday on La Grande Jatte'), 'mobile layout/navigation');
  expect(c.legal.status === 200 && c.legal.h1.includes('Licence'), 'legal page');
  report[target.key] = out;
  await context.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 2));
for (const [key, t] of Object.entries(report)) {
  if (key !== '_meta' && t.errors.length) failed.push(`${key}: browser errors (${t.errors.length})`);
}
if (failed.length) {
  console.error('FAILED:', failed.join('; '));
  process.exitCode = 2;
}
