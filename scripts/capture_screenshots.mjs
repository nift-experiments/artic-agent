// Reproducible screenshots for both migrations (Playwright).
// Usage: FAITHFUL_URL=http://127.0.0.1:18081 AGENT_URL=http://127.0.0.1:18084 node scripts/capture_screenshots.mjs
import { chromium } from 'playwright';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const outDir = join(here, '..', 'evidence', 'screenshots');
mkdirSync(outDir, { recursive: true });
const targets = [
  { key: 'faithful', base: process.env.FAITHFUL_URL || 'http://127.0.0.1:8080' },
  { key: 'agent', base: process.env.AGENT_URL || 'http://127.0.0.1:8081' },
];
const pages = [
  ['home', '/'],
  ['artwork', '/artworks/27992/a-sunday-on-la-grande-jatte-1884'],
  ['artist', '/artists/40482/paul-cezanne'],
  ['collection', '/collection'],
  ['search', '/search'],
  ['exhibition', '/exhibitions/10025/radical-clay-contemporary-women-artists-from-japan'],
];
const options = { headless: true };
if (process.env.PLAYWRIGHT_CHROMIUM) options.executablePath = process.env.PLAYWRIGHT_CHROMIUM;
const browser = await chromium.launch(options);
const report = {};
for (const target of targets) {
  report[target.key] = {};
  for (const viewport of [{ name: 'desktop', width: 1440, height: 900 }, { name: 'mobile', width: 390, height: 844 }]) {
    const context = await browser.newContext({ viewport: { width: viewport.width, height: viewport.height } });
    const page = await context.newPage();
    for (const [name, path] of pages) {
      await page.goto(target.base + path, { waitUntil: 'networkidle', timeout: 60000 });
      const key = `${name}-${viewport.name}`;
      await page.screenshot({ path: join(outDir, `${target.key}-${key}.png`), fullPage: true });
      report[target.key][key] = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        height: document.documentElement.scrollHeight,
        h1: document.querySelector('h1')?.textContent || '',
      }));
    }
    await context.close();
  }
}
await browser.close();
writeFileSync(join(outDir, 'report.json'), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify(report, null, 2));
