# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""add, remove, doctor."""
import codecs
import json
import shutil
import subprocess

import pytest

from conftest import ASSETS, Quiet, serve
from test_loop import run

import page

PAGE = '<!doctype html>\n<body>\n<p>Héllo</p>\n</body>\n'


def write(path, text):
    path.write_bytes(codecs.BOM_UTF8 + text.replace('\n', '\r\n').encode('utf-8'))
    return path.read_bytes()


def test_add_twice_then_remove(tmp_path):
    (tmp_path / 'docs').mkdir()
    f = tmp_path / 'docs' / 'Plan v2.html'
    original = write(f, PAGE)
    assert 'slug docs-plan-v2' in run(tmp_path, 'add', 'docs/Plan v2.html')
    assert b'<script data-artifact-comments-client src="/artifact-comments.js" data-slug="docs-plan-v2" defer></script>\r\n</body>' in f.read_bytes()
    assert 'already there' in run(tmp_path, 'add', 'docs/Plan v2.html')
    out = run(tmp_path, 'add', 'docs/Plan v2.html', '--api', 'https://api.example/api/comments', '--src', 'c.js')
    assert out.startswith('updated')
    (_, _, attrs), = page.client_tags(f.read_bytes().decode('utf-8'))  # found even with another file name
    assert dict(attrs)['src'] == 'c.js'
    run(tmp_path, 'remove', 'docs/Plan v2.html')
    assert f.read_bytes() == original


def test_the_next_step_fits_where_the_script_is(tmp_path):
    f = tmp_path / 'plan.html'
    f.write_text('<html><body><p>Hi</p></body></html>', encoding='utf-8')
    away = run(tmp_path, 'add', 'plan.html', '--src', 'https://cdn.example/artifact-comments.js')
    assert 'next: publish the page, then: comments.py doctor' in away
    assert 'artifact-comments.js next to it, then' in run(tmp_path, 'add', 'plan.html', '--src', '/artifact-comments.js')


def test_inline_replaces_and_keeps_data(tmp_path):
    f = tmp_path / 'p.html'
    data = '<script type="application/json" id="artifact-comments-data">{"a":1}</script>\n'
    write(f, PAGE.replace('</body>', data + '<script src="x/artifact-comments.js" data-slug="kept" data-position="left"></script>\n</body>'))
    assert 'file mode' in run(tmp_path, 'add', 'p.html', '--inline')
    text = f.read_bytes().decode('utf-8')
    run(tmp_path, 'add', 'p.html', '--inline')
    assert f.read_bytes().decode('utf-8') == text
    (start, end, attrs), = page.client_tags(text)
    d = dict(attrs)
    assert d['data-slug'] == 'kept' and d['data-api'] == 'off' and d['data-position'] == 'left' and 'src' not in d
    body = text[text.index('>', start) + 1:end - len('</script>')]
    assert '</script' not in body.lower() and '<!--' not in body and '\n' not in body.replace('\r\n', '')
    if shutil.which('node'):
        js = tmp_path / 'inline.js'
        js.write_text(body, 'utf-8')
        assert subprocess.run(['node', '--check', str(js)], timeout=60).returncode == 0
    run(tmp_path, 'remove', 'p.html')
    left = f.read_bytes().decode('utf-8-sig')
    assert 'artifact-comments-data' in left and not page.client_tags(left)


class Site(Quiet):
    pages = {}

    def answer(self, status, body, headers=()):
        body = body.encode('utf-8')
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition('?')
        if path == '/artifact-comments.js':
            return self.answer(200, (ASSETS / 'artifact-comments.js').read_text('utf-8'))
        if path == '/api/comments':
            if query == 'info=1':
                return self.answer(200, json.dumps({'info': {'version': '2.0.0', 'owner': False}}))
            return self.answer(200, '{"comments":[]}')
        body = self.pages.get(path)
        return self.answer(200 if body else 404, body or '{}')

    def do_OPTIONS(self):
        self.answer(204, '')


@pytest.fixture
def site():
    srv, base = serve(Site)
    yield base
    srv.shutdown()
    srv.server_close()


def test_doctor(tmp_path, site):
    other = site.replace('127.0.0.1', 'localhost')
    tag = '<script src="/artifact-comments.js" data-slug="p"%s></script>'
    Site.pages = {'/ok': tag % '', '/none': '<p>x</p>', '/noscript': tag.replace('/art', '/gone/art') % '',
                  '/noapi': tag % ' data-api="/nope"', '/cross': tag % (' data-api="%s/api/comments"' % other),
                  '/file': '<script data-artifact-comments-client data-slug="p" data-api="off">1</script>'}
    assert 'ok: page, script and API work. slug p, 0 comments, no owner key' in run(tmp_path, 'doctor', '--base', site + '/ok')
    assert 'ok: file mode' in run(tmp_path, 'doctor', '--base', site + '/file')
    for path, words in [('/missing', 'page answers 404'), ('/none', 'no comment tag'),
                        ('/noscript', 'the script'), ('/noapi', 'the API'), ('/cross', 'CORS')]:
        out = run(tmp_path, 'doctor', '--base', site + path, code=1)
        assert words in out and '\nnext: ' in out and len(out.splitlines()) == 2, (path, out)
    assert json.loads(run(tmp_path, 'doctor', '--base', site + '/ok', '--json'))['ok'] is True
    assert 'full address' in run(tmp_path, 'doctor', '--base', 'x', code=1)
