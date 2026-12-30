import subprocess,os,tempfile,time,urllib.request as u
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as folder,sync_playwright() as pw:
    def start():
        proc=subprocess.Popen([os.sys.executable,'board.py','--demo'],env=dict(os.environ,JOB_DATA=folder),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        assert b'8765' in proc.stdout.readline()
        return proc
    p=start()
    try:
        b=pw.chromium.launch(headless=True)
        page=b.new_page(viewport={"width":1280,"height":760})
        page.set_default_timeout(4000)
        url='http://127.0.0.1:8765'
        page.goto(url)
        page.wait_for_selector('article')
        assert page.locator('article').count()==2
        assert page.locator('h1').inner_text() == 'Filtered roles'
        assert page.locator('nav button').first.inner_text().startswith('Filtered')
        page.fill('#q','director')
        assert page.locator('article').count()==1
        page.click('article button')
        assert page.locator('#stage option:checked').inner_text() == 'Filtered'
        page.select_option('#stage','Submitted')
        page.fill('#notes','=1+2')
        page.click('#save')
        page.wait_for_selector('h1:text("Submitted roles")')
        with page.expect_download() as f: page.click('#csv')
        assert "'=1+2" in f.value.path().read_text()
        p.terminate();p.wait()
        p=start()
        page.reload()
        page.locator('nav button').nth(1).click()
        page.click('article button')
        assert page.input_value('#notes')=='=1+2'
        page.select_option('#stage','Closed')
        page.click('#save')
        page.wait_for_selector('h1:text("Closed roles")')
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.request.post(url+'/status',data={}).status==403
        assert page.request.get(url+'/private/demo.db').status==404
        print('Browser checks passed')
        b.close()
    finally:
        p.terminate();p.wait()
