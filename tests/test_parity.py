# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The same requests to the Python store, the Node server and the Cloudflare
function: the same status, answer and stored data."""
import json

import pytest
from conftest import Receiver, cf_server, node_server, python_api, request

TOKEN = 'owner-token-for-tests'
ORIGIN = 'https://pages.example'
REFERER = 'https://pages.example/docs/plan?key=private'
API = '/api/comments'


def post(**kw):
    return dict({'slug': 'page', 'name': 'Dina', 'text': 'Lead with the price?'}, **kw)


def anchored(**anchor):
    return post(anchor=dict({'sel': '#p', 'text': 'Price', 'tag': 'P'}, **anchor))


# (name, body). A string is sent as it is. "$top" and "$reply" are earlier ids.
BODIES = [
    ('top', post(where='Slide 4', anchor={'sel': '#p', 'text': '$4', 'tag': 'p', 'fx': 0.25, 'fy': '0.75', 'quote': '$4', 'pre': ' only ', 'post': 'x' * 60},
                 state={'slide': 4, 'ratio': 1.0, 'open': [True, None]})),
    ('reply', post(parent='$top', name='Sam', text='agree', anchor={'sel': 'x'}, state={'a': 1})),
    ('reply to reply', post(parent='$reply', text='me too')),
    ('unknown parent', post(parent='abcdef123456')),
    ('empty parent', post(parent='')),
    ('bad parent', post(parent='x')),
    ('parent number', post(parent=1234567)),
    ('no slug', post(slug=None)),
    ('upper slug', post(slug='Page')),
    ('dash slug', post(slug='-a')),
    ('long slug is cut', post(slug='a' * 90)),
    ('slug with newline', post(slug='page\n')),
    ('no text', post(text=None)),
    ('blank text', post(text=' \u00a0\ufeff\t ')),
    ('no name', post(name='')),
    ('number text', post(text=12.0, name=7)),
    ('bool and list', post(text=True, name=['a', 'b'])),
    ('object name', post(name={'a': 1})),
    ('control characters', post(text='a\x00b\nc\x7f\r', name='D\ni\x01na')),
    ('long text', post(text='x' * 1200, name='n' * 80, where='w' * 250)),
    ('emoji at the cut', post(text='x' * 999 + '\U0001F600tail', name='y' * 59 + '\U0001F600')),
    ('mark done', post(parent='$top', text='Done: fixed', mark='done')),
    ('mark open', post(parent='$top', text='Reopened', mark='open')),
    ('mark null', post(mark=None)),
    ('mark without parent', post(mark='done')),
    ('mark unknown', post(parent='$top', mark='closed')),
    ('mark bool', post(parent='$top', mark=True)),
    ('suggest', post(suggest={'from': 'old\nline', 'to': 'new\x00', 'extra': 1})),
    ('suggest delete words', post(suggest={'from': 'old', 'to': ''})),
    ('suggest blank from', post(suggest={'from': '  ', 'to': 'x'})),
    ('suggest no to', post(suggest={'from': 'a'})),
    ('suggest number', post(suggest={'from': 'a', 'to': 3})),
    ('suggest string', post(suggest='a to b')),
    ('suggest list', post(suggest=['a', 'b'])),
    ('suggest 500', post(suggest={'from': 'f' * 500, 'to': '\U0001F600' * 250})),
    ('suggest 501', post(suggest={'from': 'f' * 501, 'to': ''})),
    ('suggest emoji 502', post(suggest={'from': 'a', 'to': '\U0001F600' * 251})),
    ('anchor list', post(anchor=[1])),
    ('anchor string', post(anchor='#p')),
    ('anchor number', post(anchor=5)),
    ('fractions missing', anchored()),
    ('fractions odd', anchored(fx='abc', fy=None)),
    ('fractions out of range', anchored(fx=-3, fy=2)),
    ('fractions hex and bool', anchored(fx='0x1', fy=True)),
    ('fractions rounding', anchored(fx=0.12345, fy='  0.0005 ')),
    ('quote', anchored(quote=' two\nlines ', at=3.7)),
    ('quote long', anchored(quote='q' * 300, at=-1)),
    ('quote at string', anchored(quote='q', at='3')),
    ('quote at bool', anchored(quote='q', at=True)),
    ('quote at huge', anchored(quote='q', at=1e12)),
    ('at without quote', anchored(at=3)),
    ('state too big', post(state={'a': 'x' * 700})),
    ('state list', post(state=[1])),
    ('state string', post(state='a')),
    ('not json', 'nonsense'),
    ('json number', '5'),
    ('json null', 'null'),
    ('json list', '[]'),
    ('empty body', ''),
    ('NaN', '{"slug":"page","name":"a","text":"b","x":NaN}'),
    ('too large', post(text='x' * 9000)),
]


class Run:
    """One backend: sends requests, and renames its ids and keys so backends compare."""

    def __init__(self, base):
        self.base, self.ids, self.keys, self.log = base, {}, {}, []

    def fill(self, body):
        if isinstance(body, str):
            return body
        text = json.dumps(body)
        for name, value in self.ids.items():
            text = text.replace('"$%s"' % name, json.dumps(value))
        return text

    def norm(self, v):
        if isinstance(v, dict):
            return {k: ('TIME' if k in ('at', 'deleted_at') and isinstance(x, str) else self.norm(x))
                    for k, x in v.items() if k != 'key'}
        if isinstance(v, list):
            return [self.norm(x) for x in v]
        if isinstance(v, str):
            for name, value in self.ids.items():
                v = v.replace(value, '$' + name)
        return v

    def send(self, name, method, path, body=None, headers=None):
        status, got, text = request(self.base, method, path, body, headers)
        try:
            data = json.loads(text) if text else None
        except ValueError:
            data = text
        if method == 'POST' and status == 200 and 'comment' in (data or {}) and 'key' in data:
            self.ids[name] = data['comment']['id']
            self.keys[name] = data['key']
        cors = {k.lower(): v for k, v in got.items() if k.lower().startswith('access-control') or k.lower() == 'vary'}
        self.log.append((name, status, self.norm(data), cors))
        return status, data


def script(run, admin):
    """Every request of the comparison. `admin` adds the owner endpoints."""
    send = run.send
    for name, body in BODIES:
        send(name, 'POST', API, run.fill(body),
             {'content-type': 'application/json', 'referer': REFERER, 'origin': ORIGIN})
    send('list', 'GET', API + '?slug=page')
    send('list other', 'GET', API + '?slug=' + 'a' * 80)
    send('list empty', 'GET', API + '?slug=nothing')
    send('list bad slug', 'GET', API + '?slug=Bad')
    send('list no slug', 'GET', API)
    send('info', 'GET', API + '?info=1')
    send('trailing slash', 'GET', API + '/?slug=nothing')
    send('put', 'PUT', API, '{}')
    for origin in (ORIGIN, 'https://other.example'):
        send('options ' + origin, 'OPTIONS', API, headers={'origin': origin})
        send('get cors ' + origin, 'GET', API + '?slug=nothing', headers={'origin': origin})
        send('error cors ' + origin, 'POST', API, '{}', {'origin': origin})

    key = run.keys['top']
    for name, body, headers in [
        ('delete bad slug', {'slug': 'Bad', 'id': '$top'}, {}),
        ('delete bad id', {'slug': 'page', 'id': 'x'}, {}),
        ('delete no key', {'slug': 'page', 'id': '$top'}, {}),
        ('delete wrong key', {'slug': 'page', 'id': '$top', 'key': 'a' * 48}, {}),
        ('delete wrong token', {'slug': 'page', 'id': '$top'}, {'authorization': 'Bearer nope'}),
        ('delete by author', {'slug': 'page', 'id': '$top', 'key': key}, {}),
        ('delete again', {'slug': 'page', 'id': '$top', 'key': key}, {}),
        ('delete by owner', {'slug': 'page', 'id': '$unknown parent'}, {'authorization': 'Bearer ' + TOKEN}),
        ('owner, no such comment', {'slug': 'page', 'id': 'zzzzzzzzzz'}, {'authorization': 'bearer  ' + TOKEN}),
    ]:
        send(name, 'DELETE', API, run.fill(body), headers)
    send('delete not json', 'DELETE', API, 'x')
    send('list after delete', 'GET', API + '?slug=page')

    if not admin:
        return
    auth = {'authorization': 'Bearer ' + TOKEN}
    send('admin no token', 'GET', API + '/admin')
    send('admin wrong token', 'GET', API + '/admin', headers={'authorization': 'Bearer x'})
    send('admin all', 'GET', API + '/admin', headers=auth)
    send('admin one', 'GET', API + '/admin?slug=page', headers=auth)
    send('admin bad slug', 'GET', API + '/admin?slug=Bad', headers=auth)
    send('admin unknown', 'GET', API + '/admin/nothing', headers=auth)
    for action in ('delete', 'restore'):
        for name, body in [('bad slug', {'slug': 'B', 'id': '$empty parent'}), ('bad id', {'slug': 'page', 'id': 'x'}),
                           ('ok', {'slug': 'page', 'id': '$empty parent'}),
                           ('twice', {'slug': 'page', 'id': '$empty parent'}), ('list body', [])]:
            send('admin %s %s' % (action, name), 'POST', API + '/admin/' + action, run.fill(body), auth)
    send('admin restore the thread', 'POST', API + '/admin/restore', run.fill({'slug': 'page', 'id': '$top'}), auth)
    send('admin after', 'GET', API + '/admin', headers=auth)


def backends(tmp_path, webhooks):
    py = python_api(tmp_path / 'py.db', token=TOKEN, origins=[ORIGIN], webhook=webhooks[0])
    started = [py]
    try:
        started.append(node_server(tmp_path, TOKEN, webhooks[1], ORIGIN))
        started.append(cf_server(tmp_path, TOKEN, webhooks[2], ORIGIN))
    except BaseException:
        for _, stop in started:
            stop()
        raise
    return started


def test_same_answers_stored_data_and_webhooks(tmp_path):
    receivers = [Receiver(), Receiver(), Receiver()]
    started = backends(tmp_path, [r.url for r in receivers])
    try:
        runs = [Run(base) for base, _ in started]
        for i, run in enumerate(runs):
            script(run, admin=i < 2)
        py, node, cf = runs
        for other in (node, cf):
            for mine, theirs in zip(py.log, other.log):
                assert mine == theirs, mine[0]
        assert len(py.log) > len(cf.log)
        assert len(py.log) == len(node.log)

        posted = len(py.ids)
        assert posted > 30
        messages = []
        for run, receiver in zip(runs, receivers):
            got = [run.norm(m) for m in receiver.wait(posted)]
            messages.append(sorted(got, key=lambda m: json.dumps(m, sort_keys=True)))  # webhooks arrive in any order
        assert len(messages[0]) == posted
        assert messages[0] == messages[1] == messages[2]
        first = next(m for m in messages[0] if '#ac-$top' in m['text'])
        assert 'https://pages.example/docs/plan#ac-$top' in first['text']
        assert 'private' not in json.dumps(messages)
    finally:
        for _, stop in started:
            stop()
        for r in receivers:
            r.close()


@pytest.mark.parametrize('origins', ['', '*'])
def test_same_cors(tmp_path, origins):
    started = [python_api(tmp_path / 'py.db', origins=[origins]), node_server(tmp_path, origins=origins),
               cf_server(tmp_path, origins=origins)]
    try:
        logs = []
        for base, _ in started:
            run = Run(base)
            for method in ('OPTIONS', 'GET'):
                run.send(method, method, API + '?slug=page', headers={'origin': ORIGIN})
            run.send('info', 'GET', API + '?info=1')
            run.send('owner off', 'DELETE', API, {'slug': 'page', 'id': 'abcdef123'}, {'authorization': 'Bearer x'})
            logs.append(run.log)
        assert logs[0] == logs[1] == logs[2]
    finally:
        for _, stop in started:
            stop()


def test_same_page_limit(tmp_path):
    started = backends(tmp_path, ['', '', ''])
    try:
        for base, _ in started:
            for n in range(1000):
                assert request(base, 'POST', API, post(text=str(n)))[0] == 200
            status, _, text = request(base, 'POST', API, post())
            assert (status, json.loads(text)) == (429, {'error': 'comment limit reached for this page'})
    finally:
        for _, stop in started:
            stop()
