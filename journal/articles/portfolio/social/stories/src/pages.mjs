// Снимки страниц PDF-набора для второй сторис.
import { createRequire } from 'node:module';
const [web, html, outdir] = process.argv.slice(2);
const { chromium } = createRequire(web + '/package.json')('playwright-core');
const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
const p = await b.newPage({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 1.5 });
await p.goto('file://' + html, { waitUntil: 'networkidle' });
await p.evaluate(() => document.fonts.ready);
const pages = await p.$$('.page');
for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: `${outdir}/pdf-page-${i + 1}.png` });
await b.close();
console.log('pages', pages.length);
