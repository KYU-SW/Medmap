const { chromium } = require('~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright');
const fs = require('node:fs');
const path = require('node:path');
(async () => {
  const output = path.resolve('../runtime/web_flow86_r1.json');
  const screenshot = path.resolve('../runtime/verify_result86_r1.png');
  if (fs.existsSync(output) || fs.existsSync(screenshot)) throw new Error('Refusing overwrite');
  const browser = await chromium.launch({headless: true, executablePath: '~/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome', args: ['--disable-gpu']});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    page.setDefaultTimeout(0);
    let errors = 0;
    page.on('pageerror', () => { errors += 1; });
    await page.route('**/*', route => ['127.0.0.1', 'localhost'].includes(new URL(route.request().url()).hostname) ? route.continue() : route.abort());
    await page.goto('http://127.0.0.1:8779/#/verify', {waitUntil: 'networkidle'});
    await page.getByTestId('jv-demo').selectOption('t2d');
    const responsePromise = page.waitForResponse(response => response.url().endsWith('/v1/integration/jv/verify') && response.request().method() === 'POST', {timeout: 0});
    const start = Date.now();
    await page.getByTestId('jv-run').click();
    console.log('SYNTHETIC_UI_REQUEST_SUBMITTED');
    const response = await responsePromise;
    if (response.status() !== 200) throw new Error('Verify failed');
    await page.getByTestId('jv-axes').waitFor({state: 'visible'});
    const checks = {};
    for (const key of ['jv-axes', 'jv-reasons', 'jv-alternatives', 'jv-questions', 'jv-tests', 'jv-explanation', 'jv-update', 'jv-history']) {
      checks[key] = await page.getByTestId(key).isVisible();
    }
    checks.default_T2 = await page.getByTestId('jv-policy').inputValue() === 'T2';
    checks.version86 = (await page.locator('body').textContent()).includes('코어(jv86)');
    checks.no_page_errors = errors === 0;
    await page.getByTestId('jv-version').evaluate(node => { node.style.visibility = 'hidden'; });
    await page.screenshot({path: screenshot, fullPage: true});
    const result = {synthetic_only: true, checks, all_checks: Object.values(checks).every(Boolean), seconds: (Date.now() - start) / 1000};
    fs.writeFileSync(output, JSON.stringify(result, null, 2), {flag: 'wx'});
    console.log(JSON.stringify(result));
    if (!result.all_checks) process.exitCode = 1;
  } finally { await browser.close(); }
})().catch(() => { console.error('WEB_FLOW_FAILED'); process.exitCode = 1; });
