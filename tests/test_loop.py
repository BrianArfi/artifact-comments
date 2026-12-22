# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""todo, reply, done, reopen, export, import."""
import base64
import csv
import io
import json
import subprocess
import sys

import pytest

from conftest import SCRIPTS, Quiet, serve

import store


def run(cwd, *args, code=0):
    p = subprocess.run([sys.executable, str(SCRIPTS / 'comments.py'), *args], cwd=str(cwd),
                       capture_output=True, encoding='utf-8', timeout=60)
    assert p.returncode == code, p.stdout + p.stderr
    assert 'Traceback' not in p.stderr
    return p.stdout if code == 0 else p.stderr + p.stdout


def make(tmp_path):
    (tmp_path / '.artifact-comments').mkdir()
    return store.Store(tmp_path / '.artifact-comments' / 'comments.db')


def post(s, text, name='Dina', slug='plan', **more):
    return s.post(dict(slug=slug, name=name, text=text, **more))[1]


def seed(tmp_path):
    s = make(tmp_path)
    a = post(s, 'Lead with the price?', where='Slide 4: Price',
             anchor={'sel': '#p', 'text': '$4 per user', 'tag': 'p', 'quote': '$4 per user', 'at': 0})
    post(s, 'agree', name='Sam', parent=a['id'])
    b = post(s, 'Typo', anchor={'sel': '#h', 'text': 'Relay', 'tag': 'h1'},
             suggest={'from': 'Relai', 'to': 'Relay'})
    post(s, '=SUM(A1)', name='@Lee')
    s.close()
    return a, b


def test_todo_done_reopen(tmp_path):
    seed(tmp_path)
    out = run(tmp_path, 'todo')
    assert 'plan: 3 open, 0 done' in out
    assert '1 Slide 4: Price | on "$4 per user" | Dina: Lead with the price? (Sam: agree)' in out
    assert '2 CHANGE "Relai" -> "Relay" | Dina: Typo' in out
    assert run(tmp_path, 'done', '1', '2', '--reply', 'fixed in v2') == 'done 1, 2\n'
    out = run(tmp_path, 'todo')
    assert 'plan: 1 open, 2 done' in out and '\n3 ' in out and '\n1 ' not in out
    s = store.Store(tmp_path / '.artifact-comments' / 'comments.db')
    marks = [c for c in s.get('plan') if c.get('mark')]
    s.close()
    assert [(c['name'], c['text'], c['mark']) for c in marks] == [('Assistant', 'Done: fixed in v2', 'done')] * 2
    assert run(tmp_path, 'reopen', '1', 'not yet', '--name', 'Kim') == 'reopened 1\n'
    assert '\n1 Slide 4' in run(tmp_path, 'todo')


def test_numbers_stay_and_new_only(tmp_path):
    seed(tmp_path)
    assert '3 new' in run(tmp_path, 'todo', '--new')
    assert '0 new' in run(tmp_path, 'todo', '--new')
    run(tmp_path, 'reply', '3', 'looking')
    assert '0 new' in run(tmp_path, 'todo', '--new')  # own replies count as seen
    s = store.Store(tmp_path / '.artifact-comments' / 'comments.db')
    top = s.get('plan')[0]
    post(s, 'one more', name='Sam', parent=top['id'])
    post(s, 'a new one', slug='other')
    s.close()
    out = run(tmp_path, 'todo', '--new')
    assert '1 Slide 4' in out and 'other: 1 open, 0 done, 1 new' in out and '\n4 Dina: a new one' in out


def test_bad_number_changes_nothing(tmp_path):
    seed(tmp_path)
    run(tmp_path, 'todo')
    assert 'no comment 9' in run(tmp_path, 'done', '1,9', code=1)
    assert '3 open, 0 done' in run(tmp_path, 'todo')
    assert 'no text' in run(tmp_path, 'reply', '1', code=1)
    assert 'which comment' in run(tmp_path, 'done', code=1)


def test_no_store_says_what_to_do(tmp_path):
    assert 'comments.py open' in run(tmp_path, 'todo', code=1)


def test_store_found_below_and_by_target(tmp_path):
    (tmp_path / 'site').mkdir()
    seed(tmp_path / 'site')
    assert 'plan: 3 open' in run(tmp_path, 'todo')
    assert 'plan: 3 open' in run(tmp_path, 'todo', 'site')


def test_page_named_from_another_folder(tmp_path):
    site, other = tmp_path / 'my site', tmp_path / 'other'
    site.mkdir()
    other.mkdir()
    seed(site)
    (site / 'plan.html').write_text('<h1>Plan</h1>', 'utf-8')
    page = '../my site/plan.html'
    out = run(other, 'todo', page)
    assert 'next: comments.py done N "what changed" "%s" (or' % page in out
    assert run(other, 'done', '1', 'fixed', page) == 'done 1\n'
    assert run(other, 'done', page, '2') == 'done 2\n'
    assert run(other, 'reply', '3', '--reply', 'which cell?', page) == 'replied to 3\n'
    assert '4 comments' not in run(other, 'export', 'json', page, '--out', '-')
    s = store.Store(site / '.artifact-comments' / 'comments.db')
    texts = [c['text'] for c in s.get('plan') if c['name'] == 'Assistant']
    s.close()
    assert texts == ['Done: fixed', 'Done', 'which cell?']  # the page is never part of the text
    assert not (other / '.artifact-comments').exists()
    # in its own folder no hint is needed; a sentence may end with a file name
    assert 'next: comments.py done N "what changed" (or' in run(site, 'todo', 'plan.html')
    assert run(site, 'reply', '3', 'see', 'row', 'four', 'in', 'plan.html') == 'replied to 3\n'
    assert run(site, 'reply', '3', 'the cell in plan.html') == 'replied to 3\n'
    assert run(site, 'reply', '3', 'see notes.md') == 'replied to 3\n'
    s = store.Store(site / '.artifact-comments' / 'comments.db')
    texts = [c['text'] for c in s.get('plan') if c['name'] == 'Assistant'][-3:]
    s.close()
    assert texts == ['see row four in plan.html', 'the cell in plan.html', 'see notes.md']


def test_missing_page_is_said_and_changes_nothing(tmp_path):
    seed(tmp_path)
    run(tmp_path, 'todo')
    for words in (('todo', 'nope.html'), ('apply', 'nope.html'), ('done', '1', 'fixed', 'nope.html'),
                  ('reply', 'nope.html', '1', 'why?')):
        assert 'no such file: nope.html' in run(tmp_path, *words, code=1)
    assert '3 open, 0 done' in run(tmp_path, 'todo')


def test_import_lands_where_todo_looks(tmp_path):
    work, downloads = tmp_path / 'work', tmp_path / 'downloads'
    work.mkdir()
    downloads.mkdir()
    doc = {'format': 'artifact-comments', 'version': 1, 'slug': 'relay', 'comments': [record('aaaaaaaa1', 'one')]}
    (downloads / 'back.json').write_text(json.dumps(doc), 'utf-8')
    assert 'next: comments.py todo\n' in run(work, 'import', '../downloads/back.json')
    assert 'relay: 1 open' in run(work, 'todo')
    assert not (downloads / '.artifact-comments').exists()


def test_twenty_comments_are_cheap(tmp_path):
    s = make(tmp_path)
    for i in range(25):
        post(s, 'The number on this card does not match the table on the next page, please check ' + 'x' * 300,
             where='Section %d: Pricing and plans for small teams' % i,
             anchor={'sel': '#a', 'text': 't', 'tag': 'p', 'quote': 'quoted words from the page ' * 6, 'at': 0})
    s.close()
    out = run(tmp_path, 'todo')
    assert 'and 5 more, --all to see them' in out
    assert len(out) < 6000  # 20 long comments: under 1,500 tokens
    # typical comments: 20 of them stay under 1,500 tokens (about 4 characters each)
    s = store.Store(tmp_path / '.artifact-comments' / 'comments.db')
    for i in range(20):
        post(s, 'Can we say this in one short line?', slug='usual', where='Slide %d: Price' % i,
             anchor={'sel': '#a', 'text': 't', 'tag': 'p', 'quote': '$4 per user per month', 'at': 0})
    s.close()
    usual = run(tmp_path, 'todo', '--slug', 'usual')
    assert len(usual) / 4 < 600
    assert len(json.loads(run(tmp_path, 'todo', '--all', '--json', '--slug', 'plan'))['pages'][0]['items']) == 25


def test_export(tmp_path):
    a, _ = seed(tmp_path)
    out = run(tmp_path, 'export', 'md', '--url', 'https://site.example/plan')
    path = tmp_path / '.artifact-comments' / 'export.md'
    assert '4 comments' in out and str(path.resolve()) in out
    assert 'https://site.example/plan#ac-' + a['id'] in path.read_text('utf-8')
    rows = list(csv.reader(io.StringIO(run(tmp_path, 'export', 'csv', '--out', '-'))))
    cells = [c for r in rows[1:] for c in r]
    assert "'=SUM(A1)" in cells and "'@Lee" in cells
    doc = json.loads(run(tmp_path, 'export', 'json', '--out', '-'))
    assert doc['format'] == 'artifact-comments' and len(doc['comments']) == 4


def record(cid, text, **more):
    return dict(id=cid, parent=None, name='Lee', text=text, where='', anchor=None, state=None,
                at='2026-01-05T09:00:00.000Z', **more)


@pytest.mark.parametrize('kind', ['html', 'json', 'text'])
def test_import(tmp_path, kind):
    doc = {'format': 'artifact-comments', 'version': 1, 'slug': 'relay',
           'comments': [record('aaaaaaaa1', 'Héllo </script> one'), record('aaaaaaaa2', 'two'),
                        {'id': 'bad'}]}
    raw = json.dumps(doc, ensure_ascii=False)
    if kind == 'html':
        body = '<p>x</p><script type="application/json" id="artifact-comments-data">%s</script>' % raw.replace('<', '\\u003c')
    elif kind == 'json':
        body = raw
    else:
        line = 'ac-data:1:' + base64.b64encode(raw.encode('utf-8')).decode() + ':end'
        body = 'Comments on relay (2)\n1. x\n\n' + '\n'.join('> ' + line[i:i + 60] for i in range(0, len(line), 60))
    path = tmp_path / ('back.' + ('txt' if kind == 'text' else kind))
    path.write_bytes(body.encode('utf-8'))
    out = run(tmp_path, 'import', path.name, '--print')
    assert 'imported 2 new, 0 already there, 1 not readable' in out
    assert 'Lee: Héllo </script> one' in out
    assert 'imported 0 new, 2 already there' in run(tmp_path, 'import', path.name)
    s = store.Store(tmp_path / '.artifact-comments' / 'comments.db')
    s.delete({'slug': 'relay', 'id': 'aaaaaaaa1'}, owner=True)
    s.close()
    run(tmp_path, 'import', path.name)
    assert 'relay: 1 open' in run(tmp_path, 'todo')  # deleted stays deleted


def test_import_nothing_there(tmp_path):
    (tmp_path / 'x.txt').write_text('hello', 'utf-8')
    assert 'no comment data' in run(tmp_path, 'import', 'x.txt', code=1)


def test_published_page_over_the_api(tmp_path):
    s = store.Store(tmp_path / 'remote.db')
    post(s, 'from the web')

    class Api(Quiet):
        def answer(self, data):
            body = store.dumps(data).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.answer({'comments': s.get('plan')})

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            self.answer({'comment': s.post(data)[1]})

    srv, base = serve(Api)
    try:
        where = ['--base', base, '--slug', 'plan']
        assert '1 Dina: from the web' in run(tmp_path, 'todo', *where)
        assert run(tmp_path, 'done', '1', 'ok', *where) == 'done 1\n'
        assert '0 open, 1 done' in run(tmp_path, 'todo', *where)
    finally:
        srv.shutdown()
        srv.server_close()
        s.close()
    assert 'cannot read' in run(tmp_path, 'todo', *where, code=1)
    assert '--slug' in run(tmp_path, 'todo', '--base', base, code=1)
