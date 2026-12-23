/* Actual browser + actual ASGI handlers over pipes on loopback-restricted hosts. */
const { chromium } = require('../.venv/Lib/site-packages/playwright/driver/package');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'browser-bundle-'+Date.now());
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
    await page.locator('#open-bundle').click();
    const directory=path.join(root,'datasets/xps/cases/wzr-1-sno2-interface');
    const files=fs.readdirSync(directory).filter(f=>f.endsWith('.csv') || f==='case.json').map(f=>path.join(directory,f));
    await page.locator('#bundle-files').setInputFiles(files);
    await page.waitForFunction(()=>document.querySelectorAll('[data-bundle-row]').length===14);
    await page.locator('#bundle-name').fill('Whole-study browser acceptance');
    await page.locator('#bundle-control-composition').fill('SnO2');
    await page.locator('#bundle-target-composition').fill('SnO2 + CB-1');
    await page.locator('#bundle-treatment').fill('CB-1 modification');
    await page.locator('#bundle-submit').click();
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('自动流程结束'),null,{timeout:180000});
    assert.equal(await page.locator('#study-title').innerText(),'Whole-study browser acceptance');
    assert.equal(await page.locator('#region-tabs button').count(),6);
    assert((await page.locator('#plan-count').innerText()).includes('2 全谱'));
    assert.equal(await page.locator('#workflow-summary tbody tr').count()>0,true);
    assert(await page.locator('.plan-detail').count()>=2);
    await page.locator('#plan-choice').selectOption('P2');
    await page.locator('#plan-basis').fill('核对整组观测范围');
    await page.locator('#plan-form button').click();
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('整组决策已保存'));
    await page.locator('[data-region="o1s"]').click();
    await page.locator('#interpretation').filter({hasText:'整组方案采用净面积'}).waitFor();
    await page.locator('#candidate-list [data-model]').first().click();
    await page.locator('.reference-upload > summary').click();
    await page.locator('#comparison-file').setInputFiles(path.join(directory,'fits/o1s_control.csv'));
    await page.locator('#compare-reference').click();
    await page.locator('#comparison-result').filter({hasText:'匹配 121/121'}).waitFor();
    assert.equal(await page.locator('#comparison-error').innerText(),'');
    await page.locator('#survey-section > summary').click();
    assert.equal(await page.locator('#survey-plot svg').count(),1);
    await page.screenshot({path:path.join(output,'whole-study-desktop.png'),fullPage:true});
    for(const width of [1024,768,390,320]){
      await page.setViewportSize({width,height:900});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Overflow at ${width}`);
    }
    await page.screenshot({path:path.join(output,'whole-study-mobile.png'),fullPage:true});
    await page.reload();
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('已恢复'),{timeout:60000});
    await page.locator('#comparison-history button').waitFor({state:'attached'});
    assert.equal(await page.locator('#comparison-history button').count(),1);
    assert.match(await page.locator('#workflow-summary').textContent(),/专家已采纳 P2/);
    assert.deepEqual(errors,[]);
    console.log('Browser passed: 14-file whole-study import, six-region analysis, surveys, reference comparison, persisted results, 1024/768/390/320 layouts. Screenshots: '+output);
  }finally{await browser.close();bridge.stdin.end();bridge.kill();}
})().catch(error=>{console.error(error);bridge.kill();process.exitCode=1;});
