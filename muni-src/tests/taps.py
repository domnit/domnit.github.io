"""Phone-size check of the finished page. Needs playwright and Chrome. Saves pictures in data/shots."""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).parents[2]; out=root/'muni-src/data/shots'; out.mkdir(parents=True,exist_ok=True); errs=[]
with sync_playwright() as p:
    exe=os.environ.get('CHROME'); b=p.chromium.launch(**({'executable_path':exe} if exe else {'channel':'chrome'}))
    g=b.new_context(viewport={'width':390,'height':740},device_scale_factor=2,has_touch=True).new_page()
    g.on('pageerror',lambda e:errs.append(str(e))); g.goto((root/'muni.html').as_uri()); g.wait_for_timeout(500); g.screenshot(path=out/'all.png')
    focus=lambda:g.evaluate("document.querySelector('#info').hidden?null:document.querySelector('#name').textContent")
    def tap(x,y): g.touchscreen.tap(x,y); g.wait_for_timeout(900)
    assert focus() is None
    tap(60,343); first=focus(); assert first,'tapping a line should focus it'
    for q in [(200,120),(60,300),(195,400),(320,200)]: tap(*q)
    assert focus()==first,'map taps should keep focus'
    tap(346,44); assert focus() is None,'the X should show all lines'
    n=g.evaluate("document.querySelectorAll('#lines button').length-1")
    for i in range(n):
        g.evaluate("i=>document.querySelectorAll('#lines button')[i].click()",i); g.wait_for_timeout(60); assert focus()
        for j in range(g.evaluate("document.querySelectorAll('#vars button').length")): g.evaluate("j=>document.querySelectorAll('#vars button')[j].click()",j); g.wait_for_timeout(60)
    g.wait_for_timeout(900); g.mouse.move(195,300)
    for _ in range(9): g.mouse.wheel(0,-150); g.wait_for_timeout(40)
    g.wait_for_timeout(500); g.screenshot(path=out/'close.png'); b.close()
assert not errs,errs
print('ok:',n,'badges')
