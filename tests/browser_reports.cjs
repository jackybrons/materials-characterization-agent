/* Browser checks per-task requirements, fixed results, model answers and report downloads. */
const { chromium } = require('../.venv/Lib/site-packages/playwright/driver/package');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'browser-reports-'+Date.now());
fs.mkdirSync(output,{recursive:true});
const bridge=spawn(path.join(root,'.venv','Scripts','python.exe'),['-u','-m','tests.browser_report_bridge',output],{cwd:root,stdio:['pipe','pipe','inherit'],windowsHide:true});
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
    await page.goto('http://localhost:8765/xps');
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('分析已保存'));
    await page.locator('.sample-demos > summary').click();
    await page.locator('[data-case="fe-oxidation-05"]').click();
    await page.waitForFunction(()=>document.querySelector('#task-submission-input').value.split('\n').length===4 && !busy);
    await page.locator('#research-assistant > summary').click();
    assert((await page.locator('#task-question-input').inputValue()).includes('三价铁'));
    await page.locator('[data-assistant-tab="report"]').click();
    await page.locator('#ask-study').click();
    await page.waitForFunction(()=>document.querySelector('#assistant-report').textContent.includes('## 三、任务要求逐项回答'));
    const report=await page.locator('#assistant-report').innerText();
    assert(report.indexOf('## 一、分峰分析结果')<report.indexOf('## 二、研究问题与回答'));
    assert(report.includes('### 要求 4'));
    assert(report.includes('主峰位 / eV'));
    assert(report.includes('模型逐项回答 4'));
    await page.locator('[data-assistant-tab="context"]').click();
    await page.locator('#task-submission-input').fill('解释铁谱的观测结果\n说明目前缺少的证据');
    await page.locator('#save-task-brief').click();
    await page.waitForFunction(()=>document.querySelector('#assistant-message').textContent.includes('任务已保存'));
    const downloadPromise=page.waitForEvent('download');
    await page.locator('#export-md').click();
    const download=await downloadPromise;
    const downloaded=path.join(output,'task-report.md');
    await download.saveAs(downloaded);
    const content=fs.readFileSync(downloaded,'utf8');
    assert(content.includes('解释铁谱的观测结果'));
    assert(content.includes('说明目前缺少的证据'));
    assert(!content.includes('### 要求 3'));
    assert(content.includes('关联轮次'));
    await page.setViewportSize({width:390,height:844});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
    await page.screenshot({path:path.join(output,'report-mobile.png'),fullPage:true});
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({result:'passed',output,checks:['FE default question and four submissions','fixed result tables before model answers','custom submission edits','top report export calls model and downloads composed report','mobile layout','no JS errors']}));
  }finally{await browser.close();bridge.stdin.end();}
})().catch(error=>{console.error(error);bridge.kill();process.exitCode=1;});
