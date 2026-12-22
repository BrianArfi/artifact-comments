# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""apply: exact single matches only, never scripts, tags or attributes."""
import codecs
import json

from test_loop import make, post, run

import store

PAGE = '''<!doctype html>
<title>Pilot price</title>
<style>p::after{content:"old price"}</style>
<script>var s = "old price"; if (1 < 2) {}</script>
<!-- old price -->
<p title="old price" data-x='a > old price'>The old&nbsp;price is
   $4 &amp; up.</p>
<p>Ship it in <b>two</b> weeks.</p>
<p>again again</p>
'''


def suggest(s, old, new, **more):
    return post(s, 'change', suggest={'from': old, 'to': new}, **more)


def project(tmp_path, *pairs, name='plan.html', body=PAGE):
    s = make(tmp_path)
    ids = [suggest(s, a, b)['id'] for a, b in pairs]
    s.close()
    (tmp_path / name).write_bytes(codecs.BOM_UTF8 + body.replace('\n', '\r\n').encode('utf-8'))
    return ids


def open_left(tmp_path):
    return run(tmp_path, 'todo').splitlines()[0]


def test_only_the_visible_text(tmp_path):
    project(tmp_path, ('old price is $4 & up.', 'new price is $5 <now>'), ('two weeks', 'a month'),
            ('again', 'once'), ('nowhere', 'x'))
    before = (tmp_path / 'plan.html').read_bytes()
    out = run(tmp_path, 'apply', 'plan.html', '--dry-run', code=1)
    assert 'would change 1 of 4' in out and '+<p title="old price"' in out
    assert (tmp_path / 'plan.html').read_bytes() == before and '4 open' in open_left(tmp_path)

    out = run(tmp_path, 'apply', 'plan.html', code=1)
    assert 'changed 1 of 4' in out and '1 line 6' in out and 'marked done: 1' in out
    assert '2 not changed (crosses a tag)' in out
    assert '3 not changed (found 2 times)' in out
    assert '4 not changed (not found)' in out
    after = (tmp_path / 'plan.html').read_bytes()
    expected = before.replace(b'old&nbsp;price is\r\n   $4 &amp; up.', b'new price is $5 &lt;now&gt;')
    assert after == expected  # BOM, CRLF, script, style, comment and attributes untouched
    assert '3 open, 1 done' in open_left(tmp_path)


def test_suggestion_cannot_reach_code(tmp_path):
    project(tmp_path, ('var s = "old', 'x'), ('p::after', 'x'), ('Pilot price', 'x'), ("a > old", 'x'))
    before = (tmp_path / 'plan.html').read_bytes()
    out = run(tmp_path, 'apply', 'plan.html', code=1)
    assert 'changed 0 of 4' in out
    assert (tmp_path / 'plan.html').read_bytes() == before


def test_judged_against_the_file_as_it_was(tmp_path):
    body = '<p>red car</p><p>red bike</p>'
    project(tmp_path, ('red car', 'blue car'), ('red', 'green'), body=body)
    out = run(tmp_path, 'apply', 'plan.html', code=1)
    assert 'found 2 times' in out  # even though only one "red" is left after the first change
    assert b'<p>blue car</p><p>red bike</p>' in (tmp_path / 'plan.html').read_bytes()


def test_markdown_and_json(tmp_path):
    ids = project(tmp_path, ('Say "hi"', 'Say "hello"\\now'), name='doc.json',
                  body=json.dumps({'Say "hi"': 1, 'line': 'Say "hi" to them'}))
    assert 'changed 1 of 1' in run(tmp_path, 'apply', 'doc.json')
    data = json.loads((tmp_path / 'doc.json').read_text('utf-8-sig'))
    assert data == {'Say "hi"': 1, 'line': 'Say "hello"\\now to them'} and len(ids) == 1
    assert 'no open suggestions' in run(tmp_path, 'apply', 'doc.json')

    s = store.Store(tmp_path / '.artifact-comments' / 'comments.db')
    suggest(s, 'fast *and* small', 'small')
    s.close()
    (tmp_path / 'note.md').write_bytes(b'It is fast *and*\nsmall.\n')
    assert 'changed 1 of 1' in run(tmp_path, 'apply', 'note.md')
    assert (tmp_path / 'note.md').read_bytes() == b'It is small.\n'
    (tmp_path / 'app.js').write_text('let a = 1', 'utf-8')
    assert 'needs an .html' in run(tmp_path, 'apply', 'app.js', code=1)


def test_several_pages_need_a_slug(tmp_path):
    s = make(tmp_path)
    suggest(s, 'a', 'b', slug='one')
    suggest(s, 'c', 'd', slug='two')
    s.close()
    (tmp_path / 'x.html').write_text('<p>c</p>', 'utf-8')
    assert 'Add --slug' in run(tmp_path, 'apply', 'x.html', code=1)
    assert 'changed 1 of 1' in run(tmp_path, 'apply', 'x.html', '--slug', 'two')
