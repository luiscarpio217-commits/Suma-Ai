// Run against an isolated instance of demo/server.py only.
const { chromium } = require('playwright');
const { randomUUID } = require('node:crypto');
const assert = require('node:assert/strict');
const base = 'http://localhost:' + (process.env.PORT || '4196');
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || '/usr/bin/chromium'});
  try {
    const p = await browser.newPage({viewport:{width:375,height:812}});
    const stranger = await browser.newPage();
    for (const page of [p, stranger]) {
      page.setDefaultTimeout(5000);
      await page.route('https://fonts.**', r => r.abort());
      await page.goto(base+'/signup');
    }
    const shot = async (name, lang) => {
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),375);
      await p.screenshot({path:(process.env.SCREENSHOT_DIR || 'docs/screenshots')+'/demo-'+name+'-'+lang+'.png'});
    };
    for (const lang of ['en','es']) {
      await p.waitForSelector('#sendInvite:enabled');
      await p.click('input[value='+lang+']');
      await p.waitForSelector('html[lang='+lang+'] #sendInvite:enabled');
      assert.equal(await p.isVisible('#password'),false);
      const email = await p.inputValue('#demoEmail');
      assert.equal(await stranger.evaluate(async email => (await fetch('/api/auth/link',
        {method:'POST',headers:{'X-Suma':'1','Content-Type':'application/json'},
          body:JSON.stringify({email,locale:'en'})})).status,email),403);
      await shot('signup',lang);
      await p.click('#sendInvite');
      await p.waitForSelector('#openInvite:visible');
      await shot('inbox',lang);
      assert.equal(await stranger.evaluate(async()=> (await fetch('/api/demo/message',
        {method:'POST',headers:{'X-Suma':'1'}})).status),404);
      await p.click('#openInvite');
      await p.waitForSelector('html[lang='+lang+'] #password');
      assert(!p.url().includes('#'));
      await shot('password',lang);
      const temporary = randomUUID();
      await p.fill('#password',temporary);
      await p.click('#login');
      await p.waitForSelector('#btnIn');
      await p.waitForFunction(()=>document.querySelector('#numIn').textContent.includes('0.00'));
      assert.equal(await p.locator('#txnList li').count(),0);
      assert.equal(await p.evaluate(async()=> (await (await fetch('/api/ledger/verify')).json()).entries),0);
      await shot('empty',lang);
      await p.click('#logout');
      await p.waitForSelector('#password');
      await p.fill('#password',temporary);
      await p.click('#login');
      await p.waitForSelector('#btnIn');
      await p.click('#restartDemo');
      await p.waitForSelector('#sendInvite:enabled');
      assert.equal(await p.evaluate(async()=> (await fetch('/api/auth/me')).status),401);
      assert.notEqual(await p.inputValue('#demoEmail'),email);
      console.log(lang,'signup, isolated inbox, empty books, returning login, restart passed');
    }
  } finally { await browser.close(); }
})().catch(err=>{console.error(err.message);process.exitCode=1});
