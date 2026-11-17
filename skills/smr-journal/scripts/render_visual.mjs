#!/usr/bin/env node
// Render an HTML/CSS/SVG scheme to WebP with a real Chrome.
// Uses playwright-core from the smr-web checkout (no extra install) and the
// locally installed Google Chrome. Prints JSON; exits 1 when rendering failed.
//
//   node render_visual.mjs --web <smr-web> --in scheme.html --out scheme.webp [--width 1600 --height 900]
import { existsSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const args = Object.fromEntries(
  process.argv.slice(2).reduce((pairs, value, index, all) => {
    if (value.startsWith('--')) pairs.push([value.slice(2), all[index + 1]]);
    return pairs;
  }, []),
);
const fail = (message) => {
  console.log(JSON.stringify({ ok: false, error: message }));
  process.exit(1);
};

if (!args.web || !args.in || !args.out) {
  fail('usage: --web <smr-web> --in <file.html> --out <file.webp> [--width --height --quality]');
}
const width = Number(args.width ?? 1600);
const height = Number(args.height ?? 900);
const quality = Number(args.quality ?? 0.9);
const chromePath =
  process.env.CHROME_PATH ??
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

let chromium;
try {
  ({ chromium } = createRequire(resolve(args.web, 'package.json'))('playwright-core'));
} catch {
  fail('playwright-core не найден в node_modules smr-web — выполнить npm ci в smr-web');
}
if (!existsSync(chromePath)) fail(`Chrome не найден: ${chromePath} (задать CHROME_PATH)`);
if (!existsSync(args.in)) fail(`нет файла ${args.in}`);

const browser = await chromium.launch({ executablePath: chromePath, headless: true });
try {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await page.goto(pathToFileURL(resolve(args.in)).href, { waitUntil: 'networkidle' });
  // Geist Mono comes from the site's own `geist` package, as on ai.bysmr.uz.
  const geistMono = resolve(args.web, 'node_modules/geist/dist/fonts/geist-mono/GeistMono-Variable.woff2');
  if (existsSync(geistMono)) {
    await page.addStyleTag({
      content: `@font-face { font-family: "Geist Mono"; src: url("${pathToFileURL(geistMono).href}") format("woff2"); font-weight: 100 900; }`,
    });
    await page.evaluate(() => document.fonts.load('16px "Geist Mono"'));
  }
  const fonts = await page.evaluate(async () => {
    await document.fonts.ready;
    return ['Unbounded', 'Inter', 'Geist Mono'].map((family) => ({
      family,
      loaded: document.fonts.check(`16px "${family}"`),
    }));
  });
  const png = await page.screenshot({ type: 'png', clip: { x: 0, y: 0, width, height } });
  // Chrome encodes WebP itself: draw the screenshot to a canvas and export it.
  const dataUrl = await page.evaluate(
    async ({ b64, w, h, q }) => {
      const image = new Image();
      image.src = `data:image/png;base64,${b64}`;
      await image.decode();
      const canvas = Object.assign(document.createElement('canvas'), { width: w, height: h });
      canvas.getContext('2d').drawImage(image, 0, 0);
      return canvas.toDataURL('image/webp', q);
    },
    { b64: png.toString('base64'), w: width, h: height, q: quality },
  );
  if (!dataUrl.startsWith('data:image/webp')) fail('браузер не выдал WebP');
  const bytes = Buffer.from(dataUrl.split(',')[1], 'base64');
  writeFileSync(args.out, bytes);
  console.log(
    JSON.stringify({ ok: true, out: resolve(args.out), width, height, bytes: bytes.length, fonts }),
  );
} finally {
  await browser.close();
}
