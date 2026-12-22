"""Optional end-to-end UI test. Requires a running local studio and Playwright."""
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import app, access


def check_activation(browser):
    """Exercise native form submission with the HTTPS proxy's privacy header."""
    base = 'https://testserver'
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        setup = root/'setup'
        code, password = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        setup.write_text(code)
        with patch.dict(os.environ, STUDIO_HOST='testserver', STUDIO_SETUP_FILE=str(setup)), \
                patch.object(app,'ROOT',root), patch.object(access,'sessions',{}), \
                TestClient(app.app,base_url=base,follow_redirects=False) as client:
            page = browser.new_page()
            page.set_default_timeout(12000)
            submitted = []

            def proxy(route):
                req = route.request
                if req.url not in (base+'/', base+'/login'):
                    return route.fulfill(status=404)
                headers = req.all_headers()
                client.cookies.clear()
                res = client.request(req.method,req.url,headers=headers,content=req.post_data_buffer)
                if req.method == 'POST':
                    submitted.append((headers.get('origin'),res.status_code))
                if res.status_code == 303:
                    # Follow locally so the synthetic hostname never needs DNS.
                    assert 'id="setup"' in client.get('/').text
                    return route.fulfill(content_type='text/html',body='<h1>Studio open</h1>')
                route.fulfill(status=res.status_code,headers={**res.headers,'referrer-policy':'no-referrer'},
                              body=res.content)

            page.route('**/*',proxy)
            for first in (True,False):
                page.context.clear_cookies()
                page.goto(base+'/')
                if first:
                    page.locator('[name=code]').fill(code)
                page.locator('[name=password]').fill(password)
                with page.expect_response(lambda r: r.request.method=='POST'):
                    page.locator('button').click()
                assert submitted[-1] == (base,303), submitted
                page.get_by_text('Studio open').wait_for()
            page.close()


with sync_playwright() as p:
    browser = p.chromium.launch()
    check_activation(browser)
    page = browser.new_page()
    page.set_default_timeout(90000)
    errors = []
    page.on('pageerror',lambda exc: errors.append(str(exc)))
    page.goto('http://127.0.0.1:8080/')
    page.locator('#voiceA option').first.wait_for(state='attached')
    page.locator('#art').select_option('cast')
    page.locator('#voiceA').select_option('rms')
    assert page.locator('#voiceAImage').get_attribute('alt')=='Male presenter'
    assert page.locator('#voiceAImage').get_attribute('src')=='/api/presenter/rms/A'
    page.locator('#paste summary').click()
    page.locator('#sample').click()
    assert page.locator('#skipFront').is_checked()
    text=page.locator('#text').input_value()
    page.locator('#text').fill('Preface\nThanks.\nChapter One\n...\n'+text)
    page.locator('#submit').click()
    page.locator('#script').wait_for()
    assert page.locator('#script').input_value()=='Chapter One\n'+text
    page.on('dialog',lambda dialog:dialog.accept())
    page.locator('#script').evaluate('(el)=>el.setSelectionRange(12,12)')
    page.locator('#trim').click()
    assert page.locator('#script').input_value()==text
    assert page.locator('#cast img').get_attribute('alt')=='Male presenter'
    page.wait_for_function("document.querySelector('#cast img').naturalWidth > 0")
    page.locator('#video').check()
    page.locator('#render').click()
    page.locator('#clips').wait_for()
    assert page.locator('#downloads a[download="episode-hosts.mp4"]').count()==1
    page.set_viewport_size(dict(width=375,height=812))
    assert page.locator('#primaryFiles a').count()==3
    assert 'Checked' in page.locator('#primaryFiles a[download="episode-hosts.mp4"]').inner_text()
    assert page.locator('#primaryFiles a[download="thumbnail.jpg"]').count()==1
    page.locator('#length').fill('3')
    assert 'Shorts only' in page.locator('#clipInfo').inner_text()
    page.locator('#clip').click()
    page.locator('#reel').wait_for()
    with page.expect_download() as d:
        page.locator('#clipDownload').click()
    assert d.value.suggested_filename=='clip-0-3000-hosts.mp4'
    assert d.value.path().stat().st_size>1000
    assert page.evaluate('document.documentElement.scrollWidth <= 375')
    page.locator('#delete').click()
    page.locator('#setup').wait_for()
    assert not errors,errors
    browser.close()
