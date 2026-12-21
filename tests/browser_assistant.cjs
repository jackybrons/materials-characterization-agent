/* Real browser checks task edits, rule reuse, actual refit and responsive layout. */
const { chromium } = require('../.venv/Lib/site-packages/playwright/driver/package');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'browser-assistant-'+Date.now());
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
    await page.goto('http://localhost:8765/xps');
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('分析已保存'),{timeout:60000});
    await page.screenshot({path:path.join(output,'workspace-desktop.png')});
    await page.locator('#research-assistant > summary').click();
    await page.locator('#task-question-input').fill('比较处理前后氧信号');
    await page.locator('#task-scenario-input').fill('专家录入的化学背景');
    await page.locator('#save-task-brief').click();
    await page.waitForFunction(()=>document.querySelector('#assistant-message').textContent.includes('任务已保存'));
    assert((await page.locator('#study-scenario').textContent()).includes('化学背景'));
    await page.locator('[data-assistant-tab="rules"]').click();
    await page.locator('#literature > summary').click();
    await page.locator('#literature-region').selectOption('o1s');
    assert((await page.locator('#literature-content').innerText()).includes('氧空位'));
    assert(await page.locator('#literature-content a[href*="121894"]').count());
    await page.locator('#literature-region').selectOption('sn3d');
    assert(!(await page.locator('#literature-content').innerText()).includes('氧空位'));
    assert((await page.locator('#literature-content').innerText()).includes('486.6 eV'));
    await page.route('**/literature/search',route=>route.fulfill({json:{
      query:'SnO2 XPS',region:'sn3d',warnings:[],
      sources:[{title:'Sn test',kind:'论文摘要',url:'https://openalex.org/W1',text:'Sn 486.6 eV'}],
      drafts:[{source:0,quote:'Sn 486.6 eV',quantity:'center',value:486.6,title:'Sn',
        applicability:'SnO2',action:'试用峰位',reference:'未知',constraints:{model:'generic',initial_centers:[486.6]}}]
    }}));
    await page.locator('#search-material').fill('SnO2');
    await page.locator('#extract-papers').click();
    await page.locator('[data-draft]').click();
    assert.equal(await page.locator('#expert-rule-region').inputValue(),'sn3d');
    assert.deepEqual(JSON.parse(await page.locator('#assistant-constraints').inputValue()).initial_centers,[486.6]);
    assert.equal(await page.locator('#initial-centers').inputValue(),'');
    await page.locator('#literature > summary').click();
    await page.locator('#expert-rule-title').fill('O 1s 背景比较');
    await page.locator('#expert-rule-region').selectOption('o1s');
    await page.locator('#expert-rule-scope').fill('当前氧化物配对样品');
    await page.locator('#expert-rule-source').fill('浏览器验收专家');
    await page.locator('#expert-rule-reason').fill('比较线性背景影响');
    await page.locator('#assistant-constraints').fill('{"background":"Linear","component_count":2}');
    await page.locator('#save-expert-rule').click();
    await page.waitForFunction(()=>document.querySelector('#assistant-message').textContent.includes('v1'));
    await page.locator('#use-assistant-constraints').click();
    assert.equal(await page.locator('#background').inputValue(),'Linear');
    assert((await page.locator('#hint-note').inputValue()).includes('浏览器验收专家'));
    const count=await page.locator('#history-list button').count();
    await page.locator('#apply-hints').click();
    await page.waitForFunction(n=>document.querySelectorAll('#history-list button').length>n,count,{timeout:60000});
    assert.equal(await page.locator('#spectrum-plot svg').count(),1);
    await page.locator('#research-assistant > summary').click();
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.screenshot({path:path.join(output,'workspace-result.png')});
    await page.locator('#research-assistant > summary').click();
    await page.locator('#research-assistant').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'assistant-desktop.png'),fullPage:true});
    for(const width of [1024,768,390]){
      await page.setViewportSize({width,height:900});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),`horizontal overflow at ${width}`);
    }
    await page.screenshot({path:path.join(output,'assistant-mobile.png'),fullPage:true});
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({result:'passed',output,checks:['task context','rule persistence','actual refit','curve rendered','1024/768/390 layout','no JS errors']}));
  }finally{await browser.close();bridge.stdin.end();}
})().catch(error=>{console.error(error);bridge.kill();process.exitCode=1;});
