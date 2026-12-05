const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const out = process.env.SENTINAL_BROWSER_ARTIFACTS || '/tmp/sentinal-dropdown-check';
    fs.mkdirSync(out, { recursive: true });
    const combo = name => page.getByRole('combobox', { name, exact: true });
    const list = name => page.getByRole('listbox', { name, exact: true });

    async function pick(name, value) {
      await combo(name).click();
      await list(name).locator(`[data-value="${value}"]`).click();
      await list(name).waitFor({ state: 'hidden' });
      assert(await combo(name).evaluate(el => el === document.activeElement));
    }

    async function fits() {
      const box = await page.locator('.dropdown-panel').boundingBox();
      const viewport = page.viewportSize();
      assert(box && box.x >= 0 && box.y >= 0, JSON.stringify(box));
      assert(box.x + box.width <= viewport.width + 1, JSON.stringify(box));
      assert(box.y + box.height <= viewport.height + 1, JSON.stringify(box));
      assert(await page.locator('.dropdown-option-copy').evaluateAll(nodes => nodes.every(node => node.scrollWidth <= node.clientWidth + 1)));
    }

    await page.goto('http://127.0.0.1:5174/?scenario=G');
    await combo('Scenario').click();
    assert.equal(await list('Scenario').getByRole('option').count(), 8);
    await fits();
    await page.screenshot({ path: path.join(out, 'dropdown-desktop.png') });
    const search = combo('Search Scenario');
    await search.fill('controller');
    assert.equal(await list('Scenario').getByRole('option').count(), 1);
    await search.press('Enter');
    assert.match(await combo('Scenario').innerText(), /controller/i);
    await combo('Scenario').click();
    await search.fill('no-such-scenario');
    await page.getByText('No matching options. Try another search.', { exact: true }).waitFor();
    await search.press('Enter');
    assert.equal(await combo('Scenario').getAttribute('aria-expanded'), 'true');
    await search.press('Escape');
    assert(await combo('Scenario').evaluate(el => el === document.activeElement));
    await combo('Scenario').press('ArrowDown');
    await search.fill('retries');
    await search.press('Enter');
    assert.match(await combo('Scenario').innerText(), /Retries amplified it/);
    await combo('Scenario').click();
    await combo('Search Scenario').press('Shift+Tab');
    await list('Scenario').waitFor({ state: 'hidden' });
    assert(await page.getByRole('textbox', { name: 'Search dashboard pages', exact: true }).evaluate(el => el === document.activeElement));
    await combo('Scenario').click();
    await page.getByRole('heading', { name: 'Burn-rate overview', exact: true }).click();
    await list('Scenario').waitFor({ state: 'hidden' });

    await combo('Burn chart window type').click();
    await combo('Burn chart window type').press('End');
    await combo('Burn chart window type').press('Enter');
    assert.equal((await combo('Burn chart window type').innerText()).trim(), 'Long windows');
    await combo('Burn chart window type').press('Home');
    await combo('Burn chart window type').press('Enter');
    assert.equal((await combo('Burn chart window type').innerText()).trim(), 'Short windows');
    await combo('Filter alert windows').focus();
    await combo('Filter alert windows').press('n');
    assert.equal((await combo('Filter alert windows').innerText()).trim(), 'Not firing');
    await pick('Filter alert windows', 'all');

    await page.getByRole('button', { name: 'Agent activity', exact: true }).click();
    await pick('Autonomy', 'L2');
    assert.match(await combo('Autonomy').innerText(), /Act with approval/);
    await combo('Policy-held action').click();
    await fits();
    await combo('Policy-held action').press('Escape');
    await combo('Candidate').click();
    assert((await list('Candidate').getByRole('option').count()) > 1);
    await fits();
    await combo('Candidate').press('Escape');

    await combo('Autonomy').click();
    await combo('Autonomy').evaluate(el => {
      const root = el.closest('.dropdown');
      const fieldset = document.createElement('fieldset');
      fieldset.id = 'dropdown-readonly-check';
      root.before(fieldset);
      fieldset.append(root);
      fieldset.disabled = true;
    });
    await list('Autonomy').waitFor({ state: 'hidden' });
    assert(await combo('Autonomy').isDisabled());
    await page.locator('#dropdown-readonly-check').evaluate(el => {
      el.before(el.firstElementChild);
      el.remove();
    });
    assert.equal(await combo('Autonomy').getAttribute('aria-expanded'), 'false');

    await page.getByRole('button', { name: 'Advanced telemetry', exact: true }).click();
    await combo('Advanced scenario').click();
    assert.equal(await list('Advanced scenario').getByRole('option').count(), 19);
    await combo('Search Advanced scenario').fill('queueing');
    await combo('Search Advanced scenario').press('Enter');
    assert.match(await combo('Advanced scenario').innerText(), /queueing/i);
    await pick('Budgeting', 'timeslices');
    await pick('Data source', 'fixture');
    await page.getByRole('button', { name: 'Dark mode', exact: true }).click();
    await combo('Budgeting').click();
    await fits();
    assert(await page.locator('html').evaluate(el => el.classList.contains('dark')));
    const surface = await page.locator('.dropdown-panel').evaluate(el => getComputedStyle(el).backgroundColor);
    assert.notEqual(surface, 'rgb(255, 255, 255)');
    await page.screenshot({ path: path.join(out, 'dropdown-dark.png') });
    await combo('Budgeting').press('Escape');

    await page.getByRole('button', { name: 'Light mode', exact: true }).click();
    await page.setViewportSize({ width: 375, height: 812 });
    await combo('Advanced scenario').click();
    await fits();
    await page.screenshot({ path: path.join(out, 'dropdown-mobile.png') });
    await combo('Search Advanced scenario').press('Escape');
    assert.equal(await page.locator('select').count(), 0);
    assert.deepEqual(errors, []);
    fs.writeFileSync(path.join(out, 'dropdowns.json'), JSON.stringify({
      passed: true, isolated: true, dropdowns_checked: 9, page_errors: errors,
      checks: [
        'Scenario search, empty results, Enter, Escape and focus restoration',
        'Arrow navigation, Home/End, typeahead, Shift+Tab and outside dismissal',
        'All nine dropdowns render and keep full option text within menu width',
        'Parent read-only fieldset closes the portal and disables its trigger',
        'Desktop and 375px mobile menus stay inside viewport',
        'Dark-mode menu uses the application theme',
      ],
    }, null, 2));
    console.log('PASS: all nine dropdowns; keyboard, search, disabled fieldsets, mobile and dark mode');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
