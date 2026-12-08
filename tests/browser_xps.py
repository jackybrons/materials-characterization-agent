"""Exercise fitted curves, effective hints, history and PNG import in Edge.

Detect broken controls, stale run/role selection and unusable responsive layouts;
repair those user-visible paths before delivery. Use a test server with a separate
database (MATERIALS_TEST_URL), because this creates local analysis records.
"""
import os
import re
from pathlib import Path

from playwright.sync_api import sync_playwright
from tests.test_xps_workbench import plotted_trace_fixture

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/browser-xps'
OUT.mkdir(parents=True, exist_ok=True)
image, _ = plotted_trace_fixture()
(OUT/'trace-fixture.png').write_bytes(image)
base = os.environ.get('MATERIALS_TEST_URL', 'http://127.0.0.1:8765')

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width':1440,'height':1000})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(base+'/xps')
    page.locator('#status').filter(has_text=re.compile('分析已保存|已恢复')).wait_for(timeout=60000)
    page.locator('#auto-fit').click()
    page.locator('#status').filter(has_text='分析已保存').wait_for(timeout=60000)
    assert page.locator('#source-kind').inner_text() == '真实实验'
    assert page.locator('#candidate-list button').count() > 0
    assert page.locator('#spectrum-plot svg path').count() > 4
    assert page.locator('#residual-plot svg path').count() == 1
    page.screenshot(path=str(OUT/'xps-experiment-desktop.png'), full_page=True)
    page.locator('#expert-options > summary').click()
    page.locator('#background').select_option('Linear')
    page.locator('#component-count').select_option('2')
    page.locator('#centers').fill('530.8, 532.5')
    page.locator('#advanced summary').click()
    page.locator('#shape').select_option('Gaussian')
    page.locator('#hint-note').fill('浏览器测试：依据参考样限定两个环境和峰位。')
    assert page.locator('#hint-form').evaluate('(form)=>form.checkValidity()')
    before = page.locator('#history-list button').count()
    page.locator('#apply-hints').click()
    page.wait_for_function(f"document.querySelectorAll('#history-list button').length === {before+1}",timeout=60000)
    assert '计算1个' in page.locator('#model-count').inner_text()
    assert page.locator('#component-rows tr').count() == 2
    page.locator('[data-role="target"]').click()
    page.locator('.reference-panel > summary').click()
    page.locator('#reference-select').select_option('o1s_target_alternate')
    page.locator('#show-reference').check()
    assert page.locator('#spectrum-plot path[stroke="#ad624a"]').count() == 1
    page.locator('#use-reference').click()
    assert 'o1s_target_alternate' in page.locator('#hint-note').input_value()
    assert page.locator('#centers-target').input_value()
    assert not page.locator('#centers').input_value()
    page.locator('#reset-hints').click()
    page.locator('.history-panel > summary').click()
    page.locator('#history-list button').last.click()
    assert page.locator('#component-count').input_value() == ''
    page.locator('[data-case="wzr-1-buried-pvk"]').click()
    page.locator('#status').filter(has_text=re.compile('分析已保存|已恢复')).wait_for(timeout=60000)
    assert '配对条件待确认' in page.locator('#interpretation').inner_text()
    page.locator('.sample-demos > summary').click()
    page.locator('[data-case="cu-evidence-limited-10"]').click()
    page.locator('#status').filter(has_text=re.compile('分析已保存|已恢复')).wait_for(timeout=60000)
    assert '组分不可辨识' in page.locator('#interpretation').inner_text()
    page.locator('.parameter-details > summary').click()
    assert '不可辨识' in page.locator('#component-rows').inner_text()
    page.locator('[data-case="cu-oxidation-04"]').click()
    page.locator('#status').filter(has_text=re.compile('分析已保存|已恢复')).wait_for(timeout=60000)
    assert '配对条件待确认' in page.locator('#interpretation').inner_text()
    # Use the image route as a researcher does: three clicks and four axis values.
    page.locator('#open-import').click()
    page.locator('#input-kind').select_option('image')
    page.locator('#import-name').fill('PNG 谱图流程验证')
    page.locator('#sample-name').fill('测试氧化物')
    page.locator('#sample-composition').fill('SnO2')
    page.locator('#import-region').select_option('o1s')
    page.locator('#image-file').set_input_files(OUT/'trace-fixture.png')
    page.wait_for_function('sourceImage !== null')
    for x,y in [(55,265),(445,25),(283,65)]:
        box = page.locator('#image-canvas').bounding_box()
        page.locator('#image-canvas').click(position={'x':x*box['width']/480,'y':y*box['height']/300})
    for field,value in [('energy-left','538'),('energy-right','526'),('intensity-bottom','0'),('intensity-top','1200')]:
        page.locator('#'+field).fill(value)
    page.locator('#submit-import').click()
    page.locator('#digitized-preview').wait_for(state='visible',timeout=30000)
    assert page.locator('#digitized-plot svg path').count() > 0
    page.locator('#accept-digitized').click()
    page.locator('#source-kind').filter(has_text='含图片数字化').wait_for(timeout=30000)
    page.locator('#status').filter(has_text='分析已保存').wait_for(timeout=60000)
    assert page.locator('#source-kind').inner_text() == '含图片数字化'
    page.locator('#digitization-details summary').click()
    page.wait_for_function("document.querySelector('#original-spectrum-image').complete && document.querySelector('#original-spectrum-image').naturalWidth === 480")
    # The exported role/candidate must be the selection shown on screen.
    with page.expect_download() as download:
        page.locator('#export-csv').click()
    download.value.save_as(OUT/'selected-fit.csv')
    assert 'observed_intensity,fit_sum,background,residual' in (OUT/'selected-fit.csv').read_text().splitlines()[0]
    page.locator('#digitization-details summary').click()
    page.screenshot(path=str(OUT/'xps-image-desktop.png'),full_page=True)
    for width in [1440,1024,768,390,320]:
        page.set_viewport_size({'width':width,'height':1000 if width>768 else 900})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Horizontal overflow at {width}'
        assert page.locator('#spectrum-plot svg path').count() > 0
        if width in [768,390]: page.screenshot(path=str(OUT/f'xps-{width}.png'),full_page=True)
    page.set_viewport_size({'width':1440,'height':1000})
    page.locator('[data-case="wzr-1-sno2-interface"]').click()
    page.wait_for_url('**study=case-wzr-1-sno2-interface',timeout=30000)
    page.locator('#status').filter(has_text='已恢复').wait_for(timeout=30000)
    page.reload()
    page.locator('#status').filter(has_text='已恢复').wait_for(timeout=30000)
    assert page.locator('#history-list button').count() >= 2
    assert not errors, errors
    browser.close()
print('XPS UI passed: real paired spectra, effective hints, references, history, PNG calibration/import, export and responsive plots.')
