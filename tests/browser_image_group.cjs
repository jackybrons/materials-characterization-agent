/* Multipart image acceptance against an isolated HTTP service. */
const { chromium } = require('../.venv/Lib/site-packages/playwright/driver/package');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'browser-contract-'+Date.now());
fs.mkdirSync(output, { recursive:true });
const fixture=spawnSync(path.join(root,'.venv','Scripts','python.exe'),['-c',"from pathlib import Path; from tests.test_xps_workbench import plotted_trace_fixture; Path('tmp/browser-panel-fixture.png').write_bytes(plotted_trace_fixture()[0])"],{cwd:root,windowsHide:true});
assert.equal(fixture.status,0);
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto((process.env.MATERIALS_TEST_URL || 'http://127.0.0.1:8768')+'/xps');
    await page.waitForFunction(()=>document.querySelector('#status').textContent.match(/分析已保存|已恢复/),{timeout:60000});
    assert(await page.locator('#candidate-list button').count()>0);
    assert(await page.locator('#spectrum-plot svg').count()===1);
    await page.setViewportSize({width:1440,height:1000});
    await page.locator('#open-import').click();
    await page.locator('#input-kind').selectOption('image');
    await page.locator('#image-file').setInputFiles(path.join(root,'参考资料/examples/xps-exp/wzr-1-sno2-interface/figures/narrow_overlay.png'));
    await page.waitForFunction(()=>sourceImage && sourceImage.width>1000);
    await page.locator('#detect-panels').click();
    await page.waitForFunction(()=>document.querySelectorAll('[data-panel]').length>0 || document.querySelector('#import-error').textContent.length>0);
    assert.equal(await page.locator('[data-panel]').count(),6,await page.locator('#import-error').innerText());
    await page.locator('[data-panel="0"]').click();
    assert(await page.locator('#pixel-left').inputValue());
    await page.locator('#import-name').fill('Two image curves');
    await page.locator('#sample-name').fill('oxide control');
    await page.locator('#sample-composition').fill('SnO2');
    await page.locator('#import-region').selectOption('o1s');
    await page.locator('#image-file').setInputFiles(path.join(root,'tmp/browser-panel-fixture.png'));
    await page.waitForFunction(()=>sourceImage && sourceImage.width===480);
    async function calibrate(){
      for(const [x,y] of [[55,265],[445,25],[283,65]]){
        const box=await page.locator('#image-canvas').boundingBox();
        await page.locator('#image-canvas').click({position:{x:x*box.width/480,y:y*box.height/300}});
      }
      for(const [field,value] of [['energy-left','538'],['energy-right','526'],['intensity-bottom','0'],['intensity-top','1200']])await page.locator('#'+field).fill(value);
      await page.locator('#submit-import').click();
      await page.locator('#digitized-preview').waitFor({state:'visible'});
    }
    await calibrate();
    await page.locator('#accept-next-panel').click();
    await page.waitForFunction(()=>document.querySelector('#append-current').checked && document.querySelector('#digitized-preview').hidden);
    assert.equal(await page.locator('#import-dialog').evaluate(el=>el.open),true);
    await page.locator('#import-role').selectOption('reference');
    await page.locator('#sample-name').fill('independent reference');
    await calibrate();
    await page.locator('#accept-digitized').click();
    await page.waitForFunction(()=>document.querySelector('#study-title').textContent==='Two image curves' && document.querySelector('#status').textContent.match(/分析已保存|已恢复/),{timeout:60000});
    assert.equal(await page.locator('#role-tabs button').count(),2);
    assert.deepEqual(errors,[]);
    console.log('Browser passed: six-panel proposals, retained source image, two confirmed image curves in one study.');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
