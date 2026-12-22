"""Optional end-to-end UI test. Requires a running local studio and Playwright."""
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.set_default_timeout(90000)
    errors = []
    page.on('pageerror',lambda exc: errors.append(str(exc)))
    page.goto('http://127.0.0.1:8080/')
    page.locator('#voiceA option').first.wait_for(state='attached')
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
    page.locator('#video').check()
    page.locator('#render').click()
    page.locator('#clips').wait_for()
    assert page.locator('#downloads a[download="episode-hosts.mp4"]').count()==1
    page.set_viewport_size(dict(width=375,height=812))
    page.locator('#length').fill('3')
    page.locator('#clip').click()
    page.locator('#reel').wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= 375')
    page.locator('#delete').click()
    page.locator('#setup').wait_for()
    assert not errors,errors
    browser.close()
