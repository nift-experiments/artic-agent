// Optional browser verification (Playwright). Usage:
//   BASE_URL=http://127.0.0.1:8080 node scripts/browser_check.mjs
//   BASE_URL=http://127.0.0.1:8081 node scripts/browser_check.mjs
//   PLAYWRIGHT_CHROMIUM=/path/to/chrome node scripts/browser_check.mjs
// Requires Playwright installed in the caller's environment (not a migration dependency).
import { chromium } from 'playwright';
const base = process.env.BASE_URL || 'http://127.0.0.1:8080';
const options = { headless: true };
if (process.env.PLAYWRIGHT_CHROMIUM) options.executablePath = process.env.PLAYWRIGHT_CHROMIUM;
const browser = await chromium.launch(options);
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const page = await context.newPage();
const errors = [];
page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
page.on('pageerror', e => errors.push('pageerror: ' + e.message));
page.on('requestfailed', r => { if (r.url().startsWith(base)) errors.push('requestfailed: ' + r.url()); });
const out = { base, errors, checks: {} };
async function visit(path) {
  const resp = await page.goto(base + path, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(150);
  return resp ? resp.status() : 0;
}
let status = await visit('/artworks/27992/a-sunday-on-la-grande-jatte-1884');
out.checks.artwork = {
  status,
  title: await page.title(),
  h1: (await page.locator('h1').first().textContent() || '').trim(),
  canonical: await page.locator('link[rel=canonical]').getAttribute('href'),
  placeholderOrImage: await page.locator('article figure img, article .ph, article .m-article-header__img-container').count(),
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
await page.setViewportSize({ width: 390, height: 844 });
status = await visit('/artworks/27992/a-sunday-on-la-grande-jatte-1884');
out.checks.mobile = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth, h1: document.querySelector('h1')?.textContent }));
await page.setViewportSize({ width: 1280, height: 900 });
status = await visit('/legal');
out.checks.legal = { status, h1: (await page.locator('h1').first().textContent() || '').trim() };
await browser.close();
console.log(JSON.stringify(out, null, 2));
if (errors.length) process.exitCode = 2;
