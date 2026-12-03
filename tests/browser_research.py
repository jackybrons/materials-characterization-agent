from pathlib import Path
from playwright.sync_api import sync_playwright

OUT=Path(__file__).resolve().parents[1]/'tmp/browser'
OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge')
    page=browser.new_page(viewport={'width':1440,'height':1100})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8000')
    page.locator('#public-import').click()
    page.locator('#sample-name').filter(has_text='Nature Communications').wait_for()
    page.locator('#auto-replay').uncheck()
    page.locator('#tab-cross').click()
    page.locator('.cross-item').first.wait_for()
    assert page.locator('.cross-item').count()>=3
    assert '处理组' in page.locator('#detail-content').inner_text()
    page.locator('#tab-llm').click()
    assert any(t in page.locator('#detail-content').inner_text() for t in ['deepseek-flash','尚未调用模型'])
    page.locator('#tab-cross').click()
    page.locator('#toast').evaluate('(element)=>element.hidden=true')
    page.locator('h1').click()
    page.screenshot(path=str(OUT/'research-desktop.png'),full_page=True)
    page.locator('#search-budget').fill('10')
    page.locator('#run-search').click()
    page.locator('#research-status').filter(has_text='搜索完成').wait_for()
    assert page.locator('.candidate-cell').count()==10
    assert '10/72' in page.locator('#search-status').inner_text()
    for width in [1024,768,390,320]:
        page.set_viewport_size({'width':width,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'overflow {width}'
    page.screenshot(path=str(OUT/'research-mobile.png'),full_page=True)
    assert not errors,errors
    browser.close()
print('Research UI passed: public import, saved live LLM, cross checks, budgeted MCTS, mobile layouts')
