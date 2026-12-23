/* Actual browser + actual ASGI handlers over pipes on loopback-restricted hosts. */
const { chromium } = require('../.venv/Lib/site-packages/playwright/driver/package');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'browser-contract-'+Date.now());
fs.mkdirSync(output, { recursive:true });
const bridge = spawn(path.join(root,'.venv','Scripts','python.exe'), ['-u','-m','tests.browser_bridge',output], {cwd:root,stdio:['pipe','pipe','inherit'],windowsHide:true});
const pending = new Map();
let sequence = 0;
readline.createInterface({input:bridge.stdout}).on('line',line=>{const response=JSON.parse(line);pending.get(response.id)?.(response);pending.delete(response.id);});
function request(method,url,body,headers={}) {
  const id=++sequence;
  return new Promise(resolve=>{pending.set(id,resolve);bridge.stdin.write(JSON.stringify({id,method,url,headers,body:Buffer.from(body || '').toString('base64')})+'\n');});
}
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/*',async route=>{
      const req=route.request(),url=new URL(req.url());
      const response=await request(req.method(),url.pathname+url.search,req.postDataBuffer(),req.headers());
      delete response.headers['content-length'];
      await route.fulfill({status:response.status,headers:response.headers,body:Buffer.from(response.body,'base64')});
    });
    await page.goto('http://localhost:8765/xps');
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('分析已保存'),{timeout:60000});
    assert(await page.locator('#candidate-list button').count()>0);
    assert(await page.locator('#spectrum-plot svg').count()===1);
    await page.locator('#open-import').click();
    await page.locator('#import-name').fill('Browser contract oxide');
    await page.locator('#sample-name').fill('oxide control');
    await page.locator('#sample-composition').fill('SnO2');
    await page.locator('#import-region').selectOption('o1s');
    const curve='binding_energy_eV,intensity\n'+Array.from({length:100},(_,i)=>{const x=526+i*11/99;return `${x},${100+900*Math.exp(-4*Math.log(2)*((x-531)/1.4)**2)}`;}).join('\n');
    await page.locator('#import-control').setInputFiles({name:'oxide.csv',mimeType:'text/csv',buffer:Buffer.from(curve)});
    await page.locator('#submit-import').click();
    await page.waitForFunction(()=>document.querySelector('#study-title').textContent==='Browser contract oxide' && document.querySelector('#status').textContent.includes('分析已保存'),{timeout:60000});
    assert((await page.locator('#interpretation').innerText()).includes('化学归属待核验'));
    await page.locator('#expert-options > summary').click();
    await page.locator('#background').selectOption('Linear');
    await page.locator('#state-priors').fill('主环境, 531\n另一个环境, 533, 处理');
    await page.locator('#component-count').selectOption('1');
    await page.locator('#hint-note').fill('Single analytic peak; constrain structure');
    await page.locator('#apply-hints').click();
    await page.waitForFunction(()=>document.querySelectorAll('#history-list button').length===2,{timeout:30000});
    assert.equal(await page.locator('#component-rows tr').count(),1);
    assert((await page.locator('#search-path').textContent()).includes('不适用于该样品'));
    assert((await page.locator('#candidate-list').innerText()).includes('主环境'));
    await page.locator('#decision-basis').fill('主峰与预期一致，待核验归属');
    await page.locator('#decision-form button').click();
    await page.locator('#decision-record').filter({hasText:'专家已采纳'}).waitFor();
    await page.reload();
    await page.locator('#decision-record').filter({hasText:'专家已采纳'}).waitFor();
    assert.equal(await page.locator('#history-list button').count(),3);
    await page.locator('#search-path summary').filter({hasText:'查看筛选过程'}).click();
    await page.screenshot({path:path.join(output,'desktop.png'),fullPage:true});
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:path.join(output,'mobile.png'),fullPage:true});
    assert.deepEqual(errors,[]);
    console.log('Browser passed: import, background round, anonymous claims, feedback, history, desktop and mobile.');
  }finally{await browser.close();bridge.stdin.end();bridge.kill();}
})().catch(error=>{console.error(error);bridge.kill();process.exitCode=1;});
