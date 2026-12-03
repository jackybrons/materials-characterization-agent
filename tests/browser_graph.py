from pathlib import Path
import os
from playwright.sync_api import sync_playwright

OUT=Path(__file__).resolve().parents[1]/'tmp/browser'
OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge')
    page=browser.new_page(viewport={'width':1440,'height':1050})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(os.environ.get('MATERIALS_TEST_URL', 'http://127.0.0.1:8000'))
    page.locator('#quick-sem').click()
    page.locator('#sample-name').filter(has_text='标准测试 SEM').wait_for()
    page.locator('#auto-replay').uncheck()
    assert page.locator('.sem-image').evaluate('(image)=>image.complete && image.naturalWidth===512')
    page.locator('#search-budget').fill('12')
    page.locator('#run-search').click()
    page.locator('#search-mode').filter(has_text='搜索完成').wait_for()
    assert page.locator('#candidate-grid button').count()==12
    assert page.locator('#search-graph [data-node]').count()>12
    assert page.locator('#search-graph .shared').count()>0
    page.locator('#replay-step').fill('1')
    assert page.locator('#candidate-grid button').count()==1
    assert page.locator('#search-graph [data-node]').count()==4
    assert 'P001' in page.locator('#selected-label').inner_text()
    page.locator('#replay-next').click()
    assert page.locator('#candidate-grid button').count()==2
    page.locator('#replay-play').click()
    page.wait_for_timeout(1000)
    page.get_by_role('button',name='暂停回放',exact=True).click()
    step=page.locator('#replay-step').input_value()
    page.wait_for_timeout(950)
    assert page.locator('#replay-step').input_value()==step
    page.locator('#replay-step').fill('12')
    page.locator('#search-graph [data-node]').first.click()
    assert '访问' in page.locator('#node-detail').inner_text()
    page.locator('#image-toggle').click()
    assert '输入显微图像' in page.locator('#plot-legend').inner_text()
    page.locator('#image-toggle').click()
    page.evaluate('document.activeElement.blur(); window.scrollTo(0,0)')
    page.wait_for_timeout(300)
    page.locator('#toast').evaluate('(e)=>e.hidden=true')
    page.screenshot(path=str(OUT/'graph-sem-desktop.png'),full_page=True)
    page.locator('#search-workspace').screenshot(path=str(OUT/'sem-graph-panel.png'))
    page.locator('#quick-xps').click()
    page.locator('#kind-tag').filter(has_text='XPS').wait_for()
    page.locator('#search-budget').fill('24')
    page.locator('#run-search').click()
    page.locator('#search-mode').filter(has_text='搜索完成').wait_for()
    assert page.locator('#candidate-grid button').count()==24
    assert page.locator('#search-graph .shared').count()>0
    assert '回传奖励' in page.locator('#iteration-detail').inner_text()
    page.evaluate('document.activeElement.blur(); window.scrollTo(0,0)')
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT/'graph-xps-desktop.png'),full_page=True)
    for width in [1024,768,390,320]:
        page.set_viewport_size({'width':width,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'overflow at {width}'
    page.screenshot(path=str(OUT/'graph-mobile.png'),full_page=True)
    # On a phone the decision panel must fit its container, not merely be clipped.
    assert page.locator('#iteration-detail').evaluate('(e)=>e.scrollWidth <= e.clientWidth')
    # The default guided mode is explicitly a replay, with matching prefix statistics.
    page.locator('#auto-replay').check()
    page.locator('#search-budget').fill('3')
    page.locator('#run-search').click()
    page.locator('#search-mode').filter(has_text='历史记录回放').wait_for()
    page.wait_for_function("Number(document.querySelector('#replay-step').value) >= 1")
    page.get_by_role('button',name='暂停回放',exact=True).click()
    page.locator('#replay-step').fill('1')
    assert page.locator('#candidate-grid button').count()==1
    assert '/ 1' in page.locator('#metrics .metric').first.inner_text()
    page.locator('#replay-next').click()
    assert page.locator('#candidate-grid button').count()==2
    assert not errors,errors
    browser.close()
print('Graph UI passed: real SEM/XPS, live stream, canonical merging, replay, pause, single step, image toggle, responsive layouts')
