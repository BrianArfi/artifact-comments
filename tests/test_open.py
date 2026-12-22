# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""`comments.py open` on one file: injection, API, and what is never served."""
import json
import sys

from conftest import SCRIPTS, free_port, process, request


def test_open_a_file(tmp_path):
    (tmp_path / 'demo.html').write_text('<html><body><p>Price</p></body></html>', encoding='utf-8')
    (tmp_path / '.hidden').write_text('x', encoding='utf-8')
    (tmp_path / 'notes.txt').write_text('private', encoding='utf-8')
    port = free_port()
    base, stop = process([sys.executable, str(SCRIPTS / 'comments.py'), 'open', str(tmp_path / 'demo.html'),
                          '--port', str(port)], port)
    try:
        status, _, text = request(base, 'GET', '/demo.html')
        assert status == 200 and 'data-api="/__ac/api/comments" data-slug="demo"' in text
        assert request(base, 'GET', '/__ac/artifact-comments.js')[0] == 200
        for path in ('/.hidden', '/notes.txt', '/.artifact-comments/comments.db', '/%2e%2e/x', '/..%5c.hidden'):
            assert request(base, 'GET', path)[0] == 404, path
        assert request(base, 'GET', '/demo.html', headers={'host': 'evil.example'})[0] == 403
        body = {'slug': 'demo', 'name': 'Dina', 'text': 'hi'}
        assert request(base, 'POST', '/__ac/api/comments', body, {'origin': 'https://evil.example'})[0] == 403
        assert request(base, 'POST', '/__ac/api/comments', body, {'origin': base})[0] == 200
        assert len(json.loads(request(base, 'GET', '/api/comments?slug=demo')[2])['comments']) == 1
        assert (tmp_path / '.artifact-comments' / '.gitignore').read_text() == '*\n'
    finally:
        stop()
