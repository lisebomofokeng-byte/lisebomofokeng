// Renders afribiz-christmas-2026.html to PNG (1080×1080 and 2160×2160).
// Usage: node export.mjs   (requires: npm i playwright)
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const dir = path.dirname(fileURLToPath(import.meta.url));
const url = pathToFileURL(path.join(dir, 'afribiz-christmas-2026.html')).href;
const browser = await chromium.launch();
for (const scale of [1, 2]) {
  const page = await browser.newPage({ viewport: { width: 1080, height: 1080 }, deviceScaleFactor: scale });
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  const out = path.join(dir, scale === 1 ? 'afribiz-christmas-2026.png' : 'afribiz-christmas-2026@2x.png');
  await page.locator('#canvas').screenshot({ path: out });
  console.log('saved', out);
  await page.close();
}
await browser.close();
