"""Run against a local dev server; writes visual artifacts under tmp/browser."""
from pathlib import Path
import json
import os
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/browser'
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width':1440,'height':1100}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(os.environ.get('MATERIALS_TEST_URL', 'http://127.0.0.1:8000'))
    page.locator('#public-import').click()
    page.locator('#kind-tag').filter(has_text='XPS').wait_for()
    page.locator('#analysis').wait_for(state='visible')
    page.locator('.candidate-cell').first.wait_for()
    assert page.locator('.candidate-cell').count() == 24
    assert page.locator('#plot svg').count() == 1
    page.screenshot(path=str(OUT / 'desktop.png'), full_page=True)
    # Candidate detail must respond to actual selection.
    page.locator('.candidate-cell').nth(4).click()
    assert 'P005' in page.locator('#selected-label').inner_text()
    page.locator('#tab-impact').click()
    assert page.locator('.impact-row').count() == 4
    page.locator('#hint-field').select_option('峰形')
    page.locator('#hint-value').select_option('Asymmetric')
    page.locator('#hint-scope').select_option('sample')
    page.locator('#hint-note').fill('浏览器流程验证')
    page.get_by_role('button', name='应用专家提示').click()
    page.locator('#affected').filter(has_text='已应用').wait_for()
    assert page.locator('#sample-name').inner_text() in page.locator('#affected').inner_text()
    page.locator('#tab-history').click()
    page.get_by_role('button', name='撤销提示').click()
    page.locator('#detail-content').get_by_text('尚未应用专家提示。').wait_for()
    with page.expect_download() as download_info:
        page.locator('#export-md').click()
    download = download_info.value
    download.save_as(OUT / 'analysis.md')
    assert '候选 24 个' in (OUT / 'analysis.md').read_text(encoding='utf-8')
    page.get_by_role('button', name='导入表征数据').click()
    page.locator('#import-name').fill('浏览器导入样品')
    page.locator('#import-batch').fill('浏览器检查')
    from tests.real_data import xps_csv
    payload = xps_csv()
    page.locator('#import-file').set_input_files({'name':'Control-Pb4f.csv','mimeType':'text/csv','buffer':payload})
    page.get_by_role('button', name='导入并生成候选').click()
    page.locator('#sample-name').filter(has_text='浏览器导入样品').wait_for()
    imported_id = page.evaluate('sample.id')
    assert page.locator('.candidate-cell').count() == 72
    page.locator('#quick-sem').click()
    page.locator('#sample-name').filter(has_text='标准测试 SEM').wait_for()
    page.locator('.sem-image').wait_for()
    assert page.locator('.candidate-cell').count() == 12
    assert page.locator('.sem-image').evaluate('(image) => image.complete && image.naturalWidth > 0')
    page.locator('#tab-diagnosis').click()
    page.screenshot(path=str(OUT / 'sem.png'), full_page=True)
    for width in [1024,768,390,320]:
        page.set_viewport_size({'width':width,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), f'Overflow at {width}'
        page.screenshot(path=str(OUT / f'width-{width}.png'), full_page=True)
    assert not errors, errors
    (OUT / 'result.json').write_text(json.dumps({'browser_errors':errors,'widths':[1440,1024,768,390,320],'workflow':'candidate selection, batch hints, undo, export, CSV import, SEM overlay'}, ensure_ascii=False), encoding='utf-8')
    browser.close()
    # Remove only the sample this run imported, keeping the demonstration workspace useful.
    import sqlite3
    with sqlite3.connect(os.environ.get('MATERIALS_TEST_DB', str(ROOT / 'data/workspace.sqlite3'))) as db:
        db.execute('DELETE FROM records WHERE id=?', (imported_id,))
print('Browser workflow passed; screenshots: tmp/browser')
