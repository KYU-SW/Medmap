const { chromium } = require('~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright');
const fs = require('node:fs');
const path = require('node:path');
(async () => {
  const output = path.resolve('../runtime/web_smoke86_r1.json');
  const screenshot = path.resolve('../runtime/verify86_r1.png');
  if (fs.existsSync(output) || fs.existsSync(screenshot)) throw new Error('Refusing overwrite');
  const browser = await chromium.launch({headless: true, executablePath: '~/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome', args: ['--disable-gpu']});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    let errors = 0;
    page.on('pageerror', () => { errors += 1; });
    await page.route('**/*', route => {
      const host = new URL(route.request().url()).hostname;
      return ['127.0.0.1', 'localhost'].includes(host) ? route.continue() : route.abort();
    });
    await page.goto('http://127.0.0.1:8779/#/verify', {waitUntil: 'networkidle'});
    const policy = await page.getByTestId('jv-policy').inputValue();
    const options = await page.getByTestId('jv-policy').locator('option').evaluateAll(nodes => nodes.map(node => node.value));
    await page.screenshot({path: screenshot, fullPage: true});
    const result = {synthetic_only: true, policy, explicit_T3_preserved: options.includes('T3'), textareas: await page.locator('textarea').count(), page_errors: errors, all_checks: policy === 'T2' && options.includes('T3') && errors === 0};
    fs.writeFileSync(output, JSON.stringify(result, null, 2), {flag: 'wx'});
    console.log(JSON.stringify(result));
    if (!result.all_checks) process.exitCode = 1;
  } finally { await browser.close(); }
})().catch(() => { console.error('WEB_SMOKE_FAILED'); process.exitCode = 1; });
