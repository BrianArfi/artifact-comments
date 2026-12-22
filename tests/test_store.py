# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The Python store, the webhook rules and the API, without Node."""
import json
import time

import pytest
from conftest import Receiver, python_api, request

import webhook
from store import Bad, Store


def post(**kw):
    return dict({'slug': 'page', 'name': 'Dina', 'text': 'Hello'}, **kw)


def test_post_get_delete_merge(tmp_path):
    store = Store(tmp_path / 'c.db')
    _, top, key = store.post(post())
    _, reply, _ = store.post(post(parent=top['id'], mark='done', text='Done'))
    assert [c['id'] for c in store.get('page')] == [top['id'], reply['id']]
    assert reply['mark'] == 'done' and reply['anchor'] is None
    with pytest.raises(Bad) as e:
        store.delete({'slug': 'page', 'id': top['id'], 'key': 'a' * 48})
    assert e.value.status == 403
    records = store.get('page')
    assert store.delete({'slug': 'page', 'id': top['id'], 'key': key}) == [top['id'], reply['id']]
    assert store.merge('page', records) == ([], 2)  # a deleted comment does not come back
    other = Store(tmp_path / 'd.db')
    assert len(other.merge('page', records)[0]) == 2
    assert other.merge('page', records) == ([], 2)
    assert other.get('page') == records
    store.close()
    other.close()


@pytest.mark.parametrize('url,ok', [
    ('https://hooks.example/x', True), ('http://localhost:9/x', True), ('http://127.0.0.1/x', True),
    ('http://[::1]:9/x', True), ('http://hooks.example/x', False), ('ftp://localhost/x', False),
    ('https://', False), ('nonsense', False), ('http://localhost:99999/', False)])
def test_webhook_addresses(url, ok):
    assert webhook.allowed(url) is ok


def test_webhook_page_link_and_length():
    assert webhook.page_url('https://A.example:443/x y?key=s#f', None) == 'https://a.example/x%20y'
    assert webhook.page_url(None, 'http://a.example:8080') == 'http://a.example:8080/'
    assert webhook.page_url('file:///x', 'null') == ''
    m = webhook.message('p', {'id': 'abc', 'parent': None, 'name': '<!channel>', 'text': 'x' * 3000}, '')
    assert len(m['text']) == 1900 and m['text'] == m['content'] and '<' not in m['text']


def test_slow_or_broken_receiver_never_costs_the_comment(tmp_path):
    slow = Receiver(status=500, delay=2)
    for n, hook in enumerate((slow.url, 'http://127.0.0.1:1/closed')):
        base, stop = python_api(tmp_path / ('%d.db' % n), webhook=hook)
        try:
            start = time.time()
            status, _, text = request(base, 'POST', '/api/comments', post())
            assert status == 200 and json.loads(text)['key']
            assert time.time() - start < 1.5
        finally:
            stop()
    assert len(slow.wait(1)) == 1
    slow.close()
