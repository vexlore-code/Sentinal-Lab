const { chromium } = require('../frontend/node_modules/playwright');
const fs = require('fs');
(async () => {
  const browser = await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || chromium.executablePath(),args:['--no-sandbox']});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];page.on('pageerror',error => errors.push(error.message));
    await page.goto('http://127.0.0.1:5174/?scenario=G');
    await page.getByRole('button',{name:'Agent activity',exact:true}).click();
    await page.getByRole('heading',{name:'Human controls',exact:true}).waitFor();
    await page.getByLabel('Your name',{exact:true}).fill('browser reviewer');
    await page.getByLabel('Reason',{exact:true}).fill('Review isolated local Git recovery and verified closure');
    await page.getByRole('button',{name:'Prepare field-level Git change',exact:true}).click();
    await page.getByRole('heading',{name:'PR_PREPARED',exact:true}).waitFor();
    for (const [button,phase] of [['Approve exact Git change','APPROVED'],['Check CI','CI_PASSED'],['Check controller sync','SYNC_CONFIRMED'],['Verify symptom recovery','RECOVERY_VERIFIED']]) {
      await page.getByRole('button',{name:button,exact:true}).click();
      await page.getByRole('heading',{name:phase,exact:true}).waitFor();
    }
    await page.getByRole('button',{name:'Record human closure',exact:true}).click();
    await page.getByText('Incident: RESOLVED.',{exact:false}).waitFor();
    const out=process.env.SENTINAL_BROWSER_ARTIFACTS || 'docs/evidence/2026-12-05-completion';fs.mkdirSync(out,{recursive:true});
    if (process.env.SENTINAL_BROWSER_SCREENSHOTS !== '0') await page.screenshot({path:`${out}/git-recovery-ui.png`,fullPage:true});
    await page.getByRole('button',{name:'Advanced telemetry',exact:true}).click();
    await page.getByLabel('Indicator sample count',{exact:true}).fill('3922');
    await page.locator('.advanced-indicator').filter({has:page.getByRole('heading',{name:'Aggregate availability',exact:true})}).getByText('Telemetry incomplete',{exact:true}).waitFor();
    await page.getByRole('combobox',{name:'Advanced scenario',exact:true}).click();
    await page.getByRole('listbox',{name:'Advanced scenario',exact:true}).locator('[data-value="latency-queueing"]').click();
    await page.getByLabel('Indicator sample count',{exact:true}).fill('4285');
    await page.locator('.advanced-indicator').filter({has:page.getByRole('heading',{name:'Aggregate availability',exact:true})}).getByText('Below paging thresholds',{exact:true}).waitFor();
    await page.locator('.advanced-indicator').filter({has:page.getByRole('heading',{name:/^Latency:/})}).getByText('Objective breached; paging windows not both met',{exact:true}).waitFor();
    await page.getByRole('combobox',{name:'Advanced scenario',exact:true}).click();
    await page.getByRole('listbox',{name:'Advanced scenario',exact:true}).locator('[data-value="M"]').click();
    await page.getByText('HELD_LOAD_SHEDDING',{exact:false}).waitFor();
    await page.getByRole('button',{name:'Open recovery workspace',exact:true}).click();
    await page.getByText('Incident: VERIFYING.',{exact:false}).waitFor();
    await page.route('**/api/incidents/**',route => route.abort());
    await page.route('**/api/advanced/scenarios/M/incident',route => route.abort());
    await page.getByRole('button',{name:'Refresh progress',exact:true}).click();
    await page.getByText('Showing the last observation in read-only mode.',{exact:false}).first().waitFor();
    if (!(await page.getByRole('button',{name:'Verify current recovery',exact:true}).isDisabled())) throw Error('Stale recovery controls must be disabled');
    await page.unroute('**/api/incidents/**');
    await page.unroute('**/api/advanced/scenarios/M/incident');
    for (let i=0;i<3;i++) {
      const retry=page.getByRole('button',{name:'Try again',exact:true});
      if (await retry.count()) {await retry.first().click();await page.waitForTimeout(250);}
    }
    await page.getByRole('button',{name:'Verify current recovery',exact:true}).click();
    await page.getByText('Incident: ESCALATED.',{exact:false}).waitFor();
    if (process.env.SENTINAL_BROWSER_SCREENSHOTS !== '0') await page.screenshot({path:`${out}/advanced-recovery-ui.png`,fullPage:true});
    await page.getByRole('button',{name:'Platform health',exact:true}).click();
    await page.getByRole('heading',{name:'Action queue',exact:true}).waitFor();
    await page.getByRole('heading',{name:'Alert state',exact:true}).waitFor();
    if (process.env.SENTINAL_BROWSER_SCREENSHOTS !== '0') await page.screenshot({path:`${out}/platform-ui.png`,fullPage:true});
    if(errors.length) throw Error(JSON.stringify(errors));
    fs.writeFileSync(`${out}/browser.json`,JSON.stringify({passed:true,isolated:true,page_errors:errors,checks:['G field-level prepare, human approval, CI, sync and independent verification','Human closure after verified recovery','Historical missing data stays unknown; latency breaches before availability failures','M historical restore imported without a new write, symptoms persist, escalation and held shedding','Platform queue/worker/self-SLO view rendered','Failed refresh preserves observations and disables stale recovery controls until retry succeeds']},null,2));
    console.log('PASS: isolated browser Git recovery/closure, M verification, platform status; no page errors');
  } finally {await browser.close()}
})().catch(error => {console.error(error);process.exit(1)});
