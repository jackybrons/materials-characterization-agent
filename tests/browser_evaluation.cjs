/* Browser verifies visible peak results and answer comparisons follow the selected sample and version. */
const { chromium } = require('../.venv/Lib/site-packages/playwright/driver/package');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'browser-evaluation-'+Date.now());
fs.mkdirSync(output,{recursive:true});
const bridge=spawn(path.join(root,'.venv','Scripts','python.exe'),['-u','-m','tests.browser_bridge',output],{cwd:root,stdio:['pipe','pipe','inherit'],windowsHide:true});
let sequence=0;
const pending=new Map();
readline.createInterface({input:bridge.stdout}).on('line',line=>{const response=JSON.parse(line);pending.get(response.id)?.(response);pending.delete(response.id);});
function request(method,url,body,headers={}){const id=++sequence;return new Promise(resolve=>{pending.set(id,resolve);bridge.stdin.write(JSON.stringify({id,method,url,headers,body:Buffer.from(body || '').toString('base64')})+'\n');});}
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',async route=>{const req=route.request(),url=new URL(req.url());const res=await request(req.method(),url.pathname+url.search,req.postDataBuffer(),req.headers());delete res.headers['content-length'];await route.fulfill({status:res.status,headers:res.headers,body:Buffer.from(res.body,'base64')});});
    const evaluations=[];
    page.on('request',r=>{if(/references\?|answer-evaluation/.test(r.url()))evaluations.push(r.url());});
    await page.goto('http://localhost:8765/xps');
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('分析已保存'));
    assert.deepEqual(evaluations,[]);
    await page.locator('#test-answers > summary').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('系统 3 / 人工 2'),{timeout:60000});
    assert(await page.locator('#component-rows').isVisible());
    assert.equal(await page.locator('#component-rows tr').count(),3);
    assert.equal(await page.locator('#answer-result svg').count(),1);
    assert.equal(await page.locator('#group-legend > span').count(),3);
    await page.locator('[data-role="target"]').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('系统 3 / 人工 3'));
    assert((await page.locator('#component-summary').innerText()).includes('CB-1'));
    assert((await page.locator('#interpretation .result-lead').innerText()).includes('处理'));
    await page.locator('#answer-reference').selectOption('o1s_target_alternate');
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('62 / 当前 121'));
    assert((await page.locator('#answer-result').innerText()).includes('系统 3 / 人工 2'));
    await page.locator('#answer-result').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'manual-answer.png'),fullPage:true});
    for(const width of [1024,768,390,320]){
      await page.setViewportSize({width,height:900});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),`horizontal overflow at ${width}`);
    }
    await page.screenshot({path:path.join(output,'manual-answer-mobile.png'),fullPage:true});
    await page.setViewportSize({width:1440,height:1000});
    await page.locator('[data-region="sn3d"]').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('暂无内置人工答案'),{timeout:60000});
    await page.locator('.sample-demos > summary').click();
    await page.locator('[data-case="si-oxidation-01"]').click();
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('分析已保存') && !document.querySelector('#test-answers').open);
    await page.locator('#test-answers > summary').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('模拟标准答案'));
    await page.locator('[data-role="control"]').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('75.37'),{timeout:60000});
    assert((await page.locator('#answer-result').innerText()).includes('模拟标准答案'));
    await page.locator('[data-role="target"]').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('80.43'));
    await page.locator('[data-case="s-chemical-state-overlap-01"]').click();
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('分析已保存') && !document.querySelector('#test-answers').open);
    await page.locator('#test-answers > summary').click();
    await page.waitForFunction(()=>document.querySelector('#answer-result').textContent.includes('不按强行分出的组分比例评分'),{timeout:60000});
    assert((await page.locator('#component-rows').innerText()).includes('不可辨识'));
    if(await page.locator('[data-case="H06"]').count()){
      const before=evaluations.length;
      await page.locator('[data-case="H06"]').click();
      await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('两张全谱'));
      await page.locator('#automate').click();
      await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('自动流程结束'),null,{timeout:90000});
      assert.match(await page.locator('#workflow-summary').textContent(),/缺少Cu LMM/);
      assert.equal(await page.locator('.plan-detail').count(),3);
      await page.locator('#analysis-goal').selectOption('signal_only');
      await page.locator('#automate').click();
      await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('自动流程结束') && document.querySelector('#workflow-summary').textContent.includes('拟合 0 个谱区'));
      assert.equal(await page.locator('#candidate-list [data-model]').count(),0);
      await page.locator('[data-case="H02"]').click();
      await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('两张全谱'));
      await page.locator('#automate').click();
      await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('自动流程结束'),null,{timeout:90000});
      assert.match(await page.locator('.plan-detail').first().textContent(),/联合差谱/);
      await page.locator('#plan-choice').selectOption('P1');
      await page.locator('#plan-basis').fill('核对配对差谱，不报告绝对份额');
      await page.locator('#plan-form button').click();
      await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('整组决策已保存'));
      assert.match(await page.locator('#interpretation').textContent(),/差谱投影/);
      assert.equal(evaluations.length,before);
    }
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({result:'passed',output,checks:['visible component table','opt-in manual answers','matching sample','alternate cropped answer','missing answer','simulated answers','indistinguishable states','1024/768/390/320 widths','no JS errors']}));
  }finally{await browser.close();bridge.stdin.end();}
})().catch(error=>{console.error(error);bridge.kill();process.exitCode=1;});
