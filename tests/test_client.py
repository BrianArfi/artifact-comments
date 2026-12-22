# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The browser client, driven on a real page. Skipped when no Chrome, Edge or Chromium is installed."""
import json
import re
import subprocess
import sys
import threading
import time

import pytest

import chrome
from conftest import SCRIPTS, free_port, request, wait_port

LIMIT = 60  # seconds for one test

PAGE = '''<!doctype html>
<html><head><meta charset="utf-8"><title>Garden plan</title>
<style>body{font:16px/1.5 sans-serif;max-width:700px;margin:40px auto;padding:0 16px}</style></head>
<body>
<h1>Garden plan</h1>
<p id="intro">We plant the tomatoes along the south wall in early spring.</p>
<h2>Budget</h2>
<p id="budget">The soil and seeds cost about forty coins for the whole season.</p>
<p><button id="btn" type="button">Order seeds</button></p>
<div style="height:1400px"></div>
<p id="low">The pond comes last.</p>
</body></html>
'''


@pytest.fixture(scope='module')
def browser():
    try:
        b = chrome.Browser(timeout=30)
    except chrome.NoBrowser as e:
        pytest.skip('no browser: %s' % e)
    yield b
    b.close()


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp('site')
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(SCRIPTS / 'comments.py'), 'open', str(folder), '--port', str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_port(port, proc)
    yield folder, 'http://127.0.0.1:%d' % port
    proc.kill()
    proc.wait(10)


class Page:
    """A tab plus the few gestures a reader makes. Clicks and typing are real input events."""

    def __init__(self, tab, url):
        self.tab, self.url = tab, url

    def open(self, url=None, clear=False):
        self.tab.goto(url or self.url)
        if clear:
            self.tab.eval('localStorage.clear()')
            self.tab.goto('about:blank')
            self.tab.goto(url or self.url)
        self.wait('window.__artifactComments')
        return self

    def js(self, js):
        return self.tab.eval(js)

    def ui(self, expr):
        """An expression with `r` as the shadow root and `q` as a query in it."""
        return self.tab.eval('(() => { const r = document.querySelector("artifact-comments").shadowRoot;'
                             ' const q = s => r.querySelector(s); return (%s); })()' % expr)

    def wait(self, js, seconds=8, ui=False):
        end, got = time.time() + seconds, None
        while time.time() < end:
            try:
                got = self.ui(js) if ui else self.js(js)
            except chrome.PageError as e:
                got, error = None, e
            if got:
                return got
            time.sleep(0.05)
        raise AssertionError('never true in %ss: %s' % (seconds, js))

    def see(self, expr, seconds=8):
        return self.wait(expr, seconds, ui=True)

    def mouse(self, x, y):
        for kind in ('mouseMoved', 'mousePressed', 'mouseReleased'):
            self.tab.call('Input.dispatchMouseEvent', type=kind, x=x, y=y, button='left',
                          buttons=1 if kind == 'mousePressed' else 0, clickCount=1)

    def _centre(self, find):
        """The middle of a box, once it has stopped moving (a bubble is placed one frame after it shows)."""
        box = self.wait('(async () => { const at = () => { const e = %s; if (!e) return null;'
                        ' const b = e.getBoundingClientRect();'
                        ' return b.width && b.height ? [b.left + b.width / 2, b.top + b.height / 2] : null; };'
                        ' const a = at(); await new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f)));'
                        ' const b = at(); return a && b && String(a) === String(b) ? b : null; })()' % find)
        return box[0], box[1]

    def click(self, selector):
        """Click something of the comment UI."""
        self.mouse(*self._centre('document.querySelector("artifact-comments").shadowRoot.querySelector(%s)'
                                 % json.dumps(selector)))

    def click_page(self, selector):
        self.js('document.querySelector(%s).scrollIntoView({block: "center"})' % json.dumps(selector))
        self.mouse(*self._centre('document.querySelector(%s)' % json.dumps(selector)))

    def type(self, text):
        self.tab.call('Input.insertText', text=text)

    def key(self, key, code, vk, modifiers=0, text=None):
        for kind in ('keyDown', 'keyUp'):
            p = dict(type=kind, key=key, code=code, windowsVirtualKeyCode=vk, modifiers=modifiers)
            if text and kind == 'keyDown':
                p['text'] = text
            self.tab.call('Input.dispatchKeyEvent', **p)

    def fill(self, selector, text):
        self.click(selector)
        self.type(text)

    def pin(self, selector, text, name=None):
        """Press Comment, click the page part, write, post."""
        self.click('.fab-add')
        self.click_page(selector)
        self.see('!q(".compose").hidden')
        if name:
            self.fill('.compose input.name', name)
        self.fill('.compose textarea.text', text)
        self.click('.compose button[type=submit]')
        self.see('q(".compose").hidden')
        return self.saved(text)

    def saved(self, text):
        """The id of a comment once the server (or file mode) has taken it."""
        find = ('(window.__artifactComments.threads().flatMap(t => [t.root, ...t.replies])'
                '.find(c => c.text === %s && !/^tmp-/.test(c.id)) || {}).id' % json.dumps(text))
        return self.wait(find)

    def select(self, selector, words):
        self.js('''(() => { const el = document.querySelector(%s); el.scrollIntoView({block: "center"});
            const n = el.firstChild, i = n.nodeValue.indexOf(%s), g = document.createRange();
            g.setStart(n, i); g.setEnd(n, i + %d);
            getSelection().removeAllRanges(); getSelection().addRange(g); })()'''
                % (json.dumps(selector), json.dumps(words), len(words)))
        self.see('!q(".selbtn").hidden')

    def highlighted(self):
        return self.js('[...CSS.highlights.entries()].flatMap(([k, h]) => k.startsWith("artifact-comments")'
                       ' ? [...h].map(String) : [])')


@pytest.fixture
def tab(browser):
    t = browser.tab(1280, 720)
    timer = threading.Timer(LIMIT, browser.close)  # a hung test ends here, not never
    timer.daemon = True
    timer.start()
    yield t
    timer.cancel()
    try:
        t.close()
    except Exception:
        pass


@pytest.fixture
def make(tab, site, request):
    folder, base = site

    def build(html=PAGE):
        name = request.node.name.replace('_', '-').replace('[', '-').replace(']', '') + '.html'
        (folder / name).write_bytes(html.encode('utf-8'))
        p = Page(tab, '%s/%s' % (base, name))
        p.path, p.base, p.slug = folder / name, base, name[:-5]
        return p.open(clear=True)
    return build


def stored(p):
    return json.loads(request(p.base, 'GET', '/__ac/api/comments?slug=%s' % p.slug)[2])['comments']


def test_pin_reply_done_reopen(make):
    p = make()
    cid = p.pin('#budget', 'Is forty enough?', name='Mira')
    p.see('[...r.querySelectorAll(".pin")].some(n => n.style.display !== "none")')
    p.open()
    p.see('q(".count").textContent === "1"')
    p.click('.pin')
    p.see('!q(".bubble").hidden && q(".bubble .msgs").textContent.includes("Is forty enough?")')
    p.fill('.bubble textarea', 'Yes, with the old pots.')
    p.click('.bubble button[type=submit]')
    p.saved('Yes, with the old pots.')
    p.click('.bubble .mark')
    p.see('q(".count").textContent === "0" && q(".bubble .mark").textContent === "Reopen"')
    p.wait('window.__artifactComments.threads()[0].replies.every(c => !/^tmp-/.test(c.id))')
    assert [c.get('mark') for c in stored(p)][-1] == 'done'
    p.click('.bubble .mark')
    p.see('q(".count").textContent === "1" && q(".bubble .mark").textContent === "Mark as done"')
    p.wait('window.__artifactComments.threads()[0].replies.every(c => !/^tmp-/.test(c.id))')
    assert [c.get('mark') for c in stored(p)][-1] == 'open'
    assert cid in [c['id'] for c in stored(p)]


def test_filter_and_count(make):
    p = make()
    p.pin('#intro', 'First one', name='Mira')
    p.click('.bubble .x')
    p.pin('#budget', 'Second one')
    p.click('.bubble .mark')
    p.see('q(".count").textContent === "1"')
    p.click('.bubble .x')
    p.click('.fab-list')
    rows = '[...r.querySelectorAll(".panel .row .txt")].map(n => n.textContent).join("|")'
    assert p.see(rows) == 'First one'
    assert p.ui('[...r.querySelectorAll(".filter")].map(b => b.textContent)') == ['Open 1', 'Done 1', 'All 2']
    p.click('[data-f=done]')
    assert p.see(rows) == 'Second one'
    p.click('[data-f=all]')
    assert p.see(rows) == 'First one|Second one'


def test_words_highlight_moved_and_gone(make):
    p = make()
    p.select('#budget', 'forty coins')
    p.click('.selbtn')
    p.see('!q(".compose").hidden && q(".compose .quote").textContent.includes("forty coins")')
    p.fill('.compose input.name', 'Mira')
    p.fill('.compose textarea.text', 'Check this number')
    p.click('.compose button[type=submit]')
    cid = p.saved('Check this number')
    assert p.wait('[...CSS.highlights.keys()].length') and p.highlighted() == ['forty coins']

    p.path.write_text(PAGE.replace('The soil and seeds cost about', 'As before, soil plus seeds come to about'),
                      encoding='utf-8')
    p.open()
    p.wait('[...CSS.highlights.keys()].length')
    assert p.highlighted() == ['forty coins']
    p.click('.fab-list')
    assert 'place changed' not in p.see('q(".panel .row").textContent')

    p.path.write_text(PAGE.replace('cost about forty coins for the whole season', 'are paid for by the club'),
                      encoding='utf-8')
    p.open()
    p.click('.fab-list')
    p.see('(q(".panel .row .meta") || {}).textContent?.includes("place changed")')
    assert p.highlighted() == []
    p.click('.panel .row')
    p.see('!q(".bubble").hidden && q(".bubble .note").textContent.includes("The page changed here")')
    assert cid


def test_suggest_new_text(make):
    p = make()
    p.select('#intro', 'early spring')
    p.click('.selbtn')
    p.fill('.compose input.name', 'Mira')
    p.click('.compose .switch input')
    p.see('!q(".suggest-to").hidden')
    p.type('late spring')                      # the old words are selected, typing replaces them
    p.click('.compose button[type=submit]')
    p.saved('Suggested a change')
    assert stored(p)[0]['suggest'] == {'from': 'early spring', 'to': 'late spring'}
    p.see('q(".bubble .sug del").textContent === "early spring" && q(".bubble .sug ins").textContent === "late spring"')


def test_deep_link(make):
    p = make()
    cid = p.pin('#low', 'Pond first?', name='Mira')
    p.click('.bubble .mark')                   # a link must also open a thread that the filter hides
    p.wait('window.__artifactComments.threads()[0].replies.every(c => !/^tmp-/.test(c.id))')
    p.tab.goto('about:blank')
    p.open(p.url + '#ac-' + cid)
    p.see('!q(".bubble").hidden && q(".bubble .msgs").textContent.includes("Pond first?")')
    p.wait('scrollY > 500')
    p.click('.bubble .x')
    p.js('location.hash = ""')
    p.js('location.hash = "ac-%s"' % cid)
    p.see('!q(".bubble").hidden')


def test_copy_link(make):
    p = make()
    cid = p.pin('#intro', 'Link me', name='Mira')
    p.js('navigator.clipboard.writeText = t => { window.copied = t; return Promise.resolve(); }')
    p.click('.bubble .copy-link')
    assert p.wait('window.copied') == p.url + '#ac-' + cid


def cli(*args, cwd):
    r = subprocess.run([sys.executable, str(SCRIPTS / 'comments.py')] + [str(a) for a in args], cwd=str(cwd),
                       capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def capture(p):
    """Keep what Copy all and Save file would hand to the reader."""
    p.js('navigator.clipboard.writeText = t => { window.copied = t; return Promise.resolve(); };'
         'URL.createObjectURL = b => { b.text().then(t => window.savedText = t); return "blob:x"; };'
         'HTMLAnchorElement.prototype.click = function () { window.savedName = this.download; }')


def test_file_mode(tab, tmp_path):
    page = tmp_path / 'plan.html'
    page.write_text(PAGE, encoding='utf-8')
    cli('add', page, '--inline', cwd=tmp_path)
    p = Page(tab, page.as_uri()).open(clear=True)
    cid = p.pin('#budget', 'From a file, with café and 2 < 3 </script>', name='Mira')
    p.click('.bubble .x')
    p.select('#intro', 'south wall')
    p.click('.selbtn')
    p.fill('.compose textarea.text', 'Which wall?')
    p.click('.compose button[type=submit]')
    p.saved('Which wall?')
    p.fill('.bubble textarea', 'The long one')
    p.click('.bubble button[type=submit]')
    p.saved('The long one')

    p.open()                                   # kept in this browser
    p.see('q(".count").textContent === "2"')
    assert p.highlighted() == ['south wall']
    capture(p)
    p.click('.fab-list')
    p.see('q(".panel .share p").textContent.startsWith("Only you can see these")')
    p.click('[data-k=copyAll]')
    text = p.wait('window.copied')
    assert 'Which wall?' in text and 'ac-data:1:' in text
    p.see('q(".share-status").textContent === "Copied."')
    p.click('[data-k=saveData]')
    data = p.wait('window.savedText')
    assert p.js('window.savedName') == 'plan-comments.json' and len(json.loads(data)['comments']) == 3
    p.js('window.savedText = ""')
    p.click('[data-k=saveFile]')
    html = p.wait('window.savedText')
    assert p.js('window.savedName') == 'plan-comments.html'

    copy = tmp_path / 'plan-comments.html'
    copy.write_text(html, encoding='utf-8')
    q = Page(tab, copy.as_uri()).open(clear=True)  # nothing in the browser: all comes from the file
    q.see('q(".count").textContent === "2"')
    assert q.js('document.querySelectorAll("artifact-comments").length') == 1
    assert q.highlighted() == ['south wall']
    q.click('.pin')
    q.see('!q(".bubble").hidden')
    q.open(copy.as_uri() + '#ac-' + cid)
    q.see('q(".bubble .msgs")?.textContent.includes("café and 2 < 3 </script>")')

    (tmp_path / 'chat.txt').write_text('Here you go:\n' + text, encoding='utf-8')
    (tmp_path / 'data.json').write_text(data, encoding='utf-8')
    for source in ('chat.txt', 'plan-comments.html', 'data.json'):
        db = tmp_path / (source + '.db')
        cli('import', source, '--db', db, cwd=tmp_path)
        todo = cli('todo', '--db', db, '--all', '--full', cwd=tmp_path)
        assert 'Which wall?' in todo and 'The long one' in todo and 'café' in todo, todo


def test_delete_in_file_mode(tab, tmp_path):
    page = tmp_path / 'del.html'
    page.write_text(PAGE, encoding='utf-8')
    cli('add', page, '--inline', cwd=tmp_path)
    p = Page(tab, page.as_uri()).open(clear=True)
    p.pin('#intro', 'Remove me', name='Mira')
    p.js('window.confirm = () => true')
    p.click('.bubble .del')
    p.see('q(".count").textContent === "0" && q(".bubble").hidden')
    p.open()
    p.see('q(".count").textContent === "0"')


def test_api_does_not_answer(tab, tmp_path):
    page = tmp_path / 'off.html'
    page.write_text(PAGE, encoding='utf-8')
    cli('add', page, '--inline', '--api', 'http://127.0.0.1:%d/api' % free_port(), cwd=tmp_path)
    p = Page(tab, page.as_uri()).open(clear=True)
    p.click('.fab-list')
    p.see('q(".panel .share p")?.textContent.startsWith("The comment server does not answer")')
    p.click('.panel .x')
    p.click('.fab-add')
    p.click_page('#intro')
    p.fill('.compose input.name', 'Mira')
    p.fill('.compose textarea.text', 'Still here')
    p.click('.compose button[type=submit]')
    p.see('q(".bubble .status.failed")?.textContent.startsWith("Not sent")')
    capture(p)
    p.click('.bubble .x')
    p.click('.fab-list')
    p.click('[data-k=copyAll]')
    assert 'Still here' in p.wait('window.copied')


WORDS = '[q(".fab-list span").textContent, q(".fab-add span").textContent]'


@pytest.mark.parametrize('html_lang,attr,browser_lang,want', [
    ('', '', 'en-US', 'en'), ('', '', 'id-ID', 'id'), ('id', '', 'en-US', 'id'),
    ('en', '', 'id-ID', 'en'), ('en', 'id', 'en-US', 'id'), ('id', 'en', 'id-ID', 'en'), ('fr', '', 'id-ID', 'fr'), ('nl', '', 'id-ID', 'en'), ('', '', 'ar-EG', 'ar')])
def test_language(tab, tmp_path, html_lang, attr, browser_lang, want):
    page = tmp_path / 'lang.html'
    html = PAGE.replace('<html>', '<html lang="%s">' % html_lang) if html_lang else PAGE
    page.write_text(html, encoding='utf-8')
    cli('add', page, '--inline', cwd=tmp_path)
    if attr:
        text = page.read_text(encoding='utf-8')
        page.write_text(text.replace('data-artifact-comments-client', 'data-artifact-comments-client data-ac-lang="%s"' % attr, 1),
                        encoding='utf-8')
    tab.call('Page.addScriptToEvaluateOnNewDocument',
             source='Object.defineProperty(navigator, "language", {get: () => "%s"})' % browser_lang)
    p = Page(tab, page.as_uri()).open(clear=True)
    assert p.ui(WORDS) == {'id': ['Komentar', 'Komentari'], 'en': ['Comments', 'Comment'],
                           'fr': ['Commentaires', 'Commenter'], 'ar': ['التعليقات', 'تعليق']}[want]
    assert p.ui('getComputedStyle(q(".layer")).direction') == ('rtl' if want == 'ar' else 'ltr')


def test_indonesian_flow(make):
    p = make(PAGE.replace('<html>', '<html lang="id">'))
    p.pin('#budget', 'Cukup?', name='Mira')
    p.fill('.bubble textarea', 'Cukup')
    p.click('.bubble button[type=submit]')
    p.saved('Cukup')
    p.see('q(".bubble .mark").textContent === "Tandai beres" && q(".bubble .when").textContent === "baru saja"')
    p.click('.fab-list')
    p.see('q(".panel-head b").textContent === "Komentar (1)" && q(".row .meta").textContent === "1 balasan"')
    left = p.ui('[...r.querySelectorAll(".layer button, .layer .hint, .layer a")].map(n => n.textContent).join(" | ")')
    for english in ('Comment', 'Reply', 'Delete', 'Close', "What's new", 'Hide pins', 'Ctrl + Enter to'):
        assert english not in left.replace('Komentar', ''), left


def active(p):
    """What has the focus inside the comment UI, as 'class' or data-k."""
    return p.ui('r.activeElement ? r.activeElement.getAttribute("data-k") || r.activeElement.className : ""')


KEYS_PAGE = PAGE.replace('</body>', '<input id="field"><div id="edit" contenteditable="true">x</div>'
                         '<script>window.keys = []; addEventListener("keydown", e => keys.push(e.key))</script></body>')


def press_c(p):
    p.key('c', 'KeyC', 67, text='c')


def test_c_key(make):
    p = make(KEYS_PAGE)
    for field in ('#field', '#edit'):
        p.js('document.querySelector("%s").focus()' % field)
        press_c(p)
        assert p.ui('q(".banner").hidden')
    assert p.js('field.value') == 'c'
    p.js('document.activeElement.blur(); window.keys = []')
    p.key('x', 'KeyX', 88, text='x')
    p.key('ArrowRight', 'ArrowRight', 39)
    press_c(p)
    p.see('!q(".banner").hidden')
    assert p.js('window.keys') == ['x', 'ArrowRight', 'c']  # the page still gets its keys
    p.js('btn.addEventListener("click", () => window.pressed = 1); btn.focus({preventScroll: true})')
    p.key('Enter', 'Enter', 13, text='\r')
    p.see('!q(".compose").hidden && q(".compose").getAttribute("role") === "dialog"')
    assert not p.js('window.pressed')
    p.type('c')
    assert p.ui('q(".compose input.name").value') == 'c'


def test_arrows_reach_the_page_once_a_thread_is_closed(make):
    p = make(KEYS_PAGE)
    p.pin('#budget', 'Is forty enough?', name='Mira')
    p.click('.pin')
    p.see('!q(".bubble").hidden && r.activeElement')
    p.js('window.keys = []')
    p.key('ArrowRight', 'ArrowRight', 39)
    assert p.js('window.keys') == []                # the thread is open: its keys stay in it
    p.key('Escape', 'Escape', 27)
    p.see('q(".bubble").hidden')
    p.key('ArrowRight', 'ArrowRight', 39)
    p.key(' ', 'Space', 32, text=' ')
    p.see('!q(".bubble").hidden')                   # a space still presses the pin that has the focus
    assert p.js('window.keys') == ['ArrowRight']


def test_c_key_off_and_on_selection(make, tab, tmp_path):
    p = make()
    p.select('#budget', 'forty coins')
    press_c(p)
    p.see('!q(".compose").hidden && q(".compose .quote").textContent.includes("forty coins")')
    assert p.ui('q(".compose textarea.text").value + q(".compose input.name").value') == ''
    page = tmp_path / 'off.html'
    page.write_text(PAGE, encoding='utf-8')
    cli('add', page, '--inline', cwd=tmp_path)
    text = page.read_text(encoding='utf-8')
    page.write_text(text.replace('data-artifact-comments-client', 'data-artifact-comments-client data-keys="off"', 1),
                    encoding='utf-8')
    q = Page(tab, page.as_uri()).open(clear=True)
    press_c(q)
    assert q.ui('q(".banner").hidden')


def test_dialogs_and_focus(make):
    p = make()
    p.pin('#budget', 'Is forty enough?', name='Mira')
    assert p.ui('[q(".bubble").getAttribute("role"), q(".bubble").getAttribute("aria-label"),'
                ' q(".pin").getAttribute("aria-label")]') == ['dialog', 'Comment thread 1', 'Comment 1']
    p.click('.bubble .x')
    p.click('.pin')
    assert active(p) == 'bubble'
    p.click('.bubble .x')
    assert active(p).startswith('pin')
    p.click('.fab-list')
    assert active(p) == 'panel'
    assert p.ui('[q(".fab-list").getAttribute("aria-expanded"), q(".panel").getAttribute("role")]') == ['true', 'dialog']
    row = p.ui('q(".row").getAttribute("data-k")')
    p.click('.row')
    assert active(p) == 'bubble'
    p.key('Escape', 'Escape', 27)
    assert active(p) == row
    p.click('.panel .x')
    assert active(p) == 'fab-list'
    assert p.ui('q(".fab-list").getAttribute("aria-expanded")') == 'false'


def test_bubble_is_placed_before_it_shows(make):
    p = make()
    p.pin('#budget', 'Hello', name='Mira')
    p.click('.bubble .x')
    got = p.ui('(q(".pin").click(), [q(".bubble").hidden, q(".bubble").style.left, q(".bubble").style.top,'
               ' q(".pin").getBoundingClientRect().right])')
    assert not got[0] and got[1] and got[2]
    assert abs(float(got[1][:-2]) - got[3]) < 40


def test_phone_bottom_sheet(make, tab):
    tab.size(390, 844, mobile=True)
    p = make(PAGE.replace('<meta charset="utf-8">', '<meta charset="utf-8">'
                          '<meta name="viewport" content="width=device-width,initial-scale=1">'))
    p.pin('#budget', 'Small screen', name='Mira')
    box = p.ui('(b => [b.left, Math.round(b.width), Math.round(innerHeight - b.bottom), b.height <= innerHeight * .6 + 1])'
               '(q(".bubble").getBoundingClientRect())')
    assert box == [0, 390, 0, True]
    assert p.ui('getComputedStyle(q(".bubble textarea")).fontSize') == '16px'


def test_bubble_keeps_clear_of_the_words(make, tab):
    tab.size(1000, 800)
    p = make()
    p.pin('#budget', 'Is this enough?', name='Mira')
    p.click('.bubble .x')
    p.click('.fab-list')
    p.click('.panel .row')
    p.see('!q(".bubble").hidden && q(".pin").style.display !== "none"')
    p.js('new Promise(done => setTimeout(done, 700))')
    top, bottom = p.ui('(b => [b.top, b.bottom])(q(".bubble").getBoundingClientRect())')
    words = p.js('(b => [b.top, b.bottom])(document.querySelector("#budget").getBoundingClientRect())')
    left, pin = p.ui('[q(".bubble").getBoundingClientRect().left, q(".pin").getBoundingClientRect().left]')
    assert left > pin or top >= words[1] - 2 or bottom <= words[0] + 2, (left, pin, top, bottom, words)


def test_phone_sheet_leaves_the_words_in_view(make, tab):
    tab.size(390, 844, mobile=True)
    p = make(PAGE.replace('<meta charset="utf-8">', '<meta charset="utf-8">'
                          '<meta name="viewport" content="width=device-width,initial-scale=1">')
             .replace('<p id="budget"', '<div style="height:420px"></div><p id="budget"')
             .replace('</body>', '<div style="height:900px"></div></body>'))
    p.pin('#budget', 'Low on the page', name='Mira')
    p.click('.bubble .x')
    p.js('scrollTo(0, 0)')
    p.see('q(".pin").getBoundingClientRect().top > innerHeight * .4')
    p.click('.pin')
    p.wait('document.querySelector("#budget").getBoundingClientRect().bottom < innerHeight * .4')
    assert p.js('document.querySelector("#budget").getBoundingClientRect().top') >= -1


def test_reduced_motion_and_page_untouched(make, tab):
    tab.media(reduced=True)
    p = make()
    before = p.js('[scrollY, document.documentElement.scrollHeight]')
    p.open()
    assert p.js('[scrollY, document.documentElement.scrollHeight]') == before == [0, before[1]]
    p.pin('#budget', 'Calm', name='Mira')
    assert p.ui('[...r.querySelectorAll(".layer *")].every(n => { const s = getComputedStyle(n);'
                ' return s.animationName === "none" && /^0s/.test(s.transitionDuration); })')


def test_every_language_has_every_key():
    src = (SCRIPTS.parent / 'assets' / 'artifact-comments.js').read_text(encoding='utf-8')
    keys = ''.join(re.findall(r"'([^']*)'", re.search(r"var KEYS = \((.*?)\)\.split", src, re.S)[1])).split()
    table = dict(re.findall(r'^\s*(\w\w): "(.*)",?$', re.search(r'var STR = \{(.*?)\n\t\};', src, re.S)[1], re.M))
    assert sorted(table) == ['ar', 'de', 'en', 'es', 'fr', 'id', 'ja', 'pt']
    for lang, line in table.items():
        values = line.split('|')
        assert len(values) == len(keys) and all(values), lang
    assert set(re.findall(r"\bT\('(\w+)'[,)]", src)) <= set(keys)
    assert len(src.encode('utf-8')) < 96 * 1024
