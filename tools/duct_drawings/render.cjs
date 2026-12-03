// Prints the estimate set to PDF (11 x 17 in) and, with --png, one preview image per sheet.
//   node tools/duct_drawings/render.cjs out_dir [--png]
const { chromium } = require('playwright');
const path = require('node:path');
(async () => {
  const out = path.resolve(process.argv[2] || 'out');
  const png = process.argv.includes('--png');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1632, height: 1056 }, deviceScaleFactor: png ? 1.5 : 1 });
  await page.goto('file://' + path.join(out, 'duct-estimate-set.html'));
  await page.pdf({ path: path.join(out, 'duct-estimate-set.pdf'), width: '17in', height: '11in', printBackground: true });
  if (png) {
    const n = await page.locator('.sheet').count();
    for (let i = 0; i < n; i++) await page.locator('.sheet').nth(i).screenshot({ path: path.join(out, `sheet-${i}.png`) });
  }
  await browser.close();
  console.log('wrote', path.join(out, 'duct-estimate-set.pdf'));
})();
