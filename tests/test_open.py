# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""`comments.py open`: file, folder, running app, --lan, --share, --allow-host, stopping."""
import contextlib
import gzip
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

from conftest import SCRIPTS, Quiet, free_port, process, request, serve, wait_port

OPEN = [sys.executable, str(SCRIPTS / 'comments.py'), 'open']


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


@contextlib.contextmanager
def opened(target, *flags, env=None):
    """A running `open`. Yields (base URL, stop); stop() ends it by signal and returns what it printed."""
    port = free_port()
    env = dict(env or os.environ, PYTHONUNBUFFERED='1', ARTIFACT_COMMENTS_TOKEN='', ARTIFACT_COMMENTS_WEBHOOK='')
    group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {}
    proc = subprocess.Popen(OPEN + [str(target), '--port', str(port), *flags], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, env=env, encoding='utf-8', **group)
    guard = threading.Timer(90, proc.kill)
    guard.start()
    printed = []
    try:
        for line in proc.stdout:
            printed.append(line)
            if line.startswith('read them:'):
                break
        wait_port(port, proc)

        def stop():
            proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == 'nt' else signal.SIGTERM)
            rest = proc.communicate(timeout=20)[0]
            assert proc.returncode == 0, rest
            return ''.join(printed) + rest

        stop.printed = ''.join(printed)
        yield 'http://127.0.0.1:%d' % port, stop
    finally:
        guard.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=10)


def closed(port):
    for _ in range(40):
        try:
            socket.create_connection(('127.0.0.1', port), 0.5).close()
        except OSError:
            return True
        time.sleep(0.1)
    return False


def test_open_a_folder(tmp_path):
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'more').mkdir()
    (tmp_path / 'docs' / 'index.html').write_text('<p>docs</p>', 'utf-8')
    (tmp_path / 'more' / 'a b.html').write_text('<p>a</p>', 'utf-8')
    (tmp_path / 'plan.html').write_text('<p>plan</p>', 'utf-8')
    (tmp_path / 'data.csv').write_text('1,2', 'utf-8')
    with opened(tmp_path) as (base, stop):
        index = request(base, 'GET', '/')[2]
        assert 'href="plan.html"' in index and 'href="docs/"' in index and '.artifact-comments' not in index
        assert 'data-slug="plan"' in request(base, 'GET', '/plan')[2]
        conn = http.client.HTTPConnection(base[7:], timeout=20)
        conn.request('GET', '/docs?x=1')
        answer = conn.getresponse()
        assert answer.status == 302 and answer.headers['location'] == '/docs/?x=1'
        conn.close()
        assert 'data-slug="docs"' in request(base, 'GET', '/docs/')[2]
        assert 'a%20b.html' in request(base, 'GET', '/more/')[2]
        assert request(base, 'GET', '/data.csv')[2] == '1,2'
        assert request(base, 'POST', '/plan.html', 'x')[0] == 405
        assert 'stopped' in stop()
    assert closed(int(base.rsplit(':', 1)[1]))


def test_an_existing_tag(tmp_path):
    (tmp_path / 'a.html').write_text('<script src="/artifact-comments.js" data-slug="kept" data-position="left">'
                                     '</script>\n<script src="artifact-comments.js"></script>', 'utf-8')
    remote = '<script src="https://x.example/artifact-comments.js" data-api="https://x.example/api/comments"></script>'
    (tmp_path / 'b.html').write_text(remote, 'utf-8')
    with opened(tmp_path) as (base, _):
        text = request(base, 'GET', '/a.html')[2]
        assert text.count('<script') == 1 and 'data-slug="kept"' in text and 'data-position="left"' in text
        assert 'src="/__ac/artifact-comments.js"' in text
        assert request(base, 'GET', '/b.html')[2] == remote


def test_allow_host_origins_and_lan(tmp_path):
    (tmp_path / 'a.html').write_text('<p>a</p>', 'utf-8')
    body = {'slug': 'a', 'name': 'Dina', 'text': 'hi'}
    with opened(tmp_path, '--allow-host', 'box.example', '--lan') as (base, stop):
        port = base.rsplit(':', 1)[1]
        assert 'same Wi-Fi: http://' in stop.printed
        assert request(base, 'GET', '/a.html', headers={'host': 'box.example'})[0] == 200
        assert request(base, 'GET', '/a.html', headers={'host': 'other.example'})[0] == 403
        assert request(base, 'GET', '/a.html', headers={'host': '192.168.7.7:' + port})[0] == 200
        for origin, status in (('http://192.168.7.7:' + port, 403), ('http://203.0.113.9', 403), ('null', 403),
                               ('http://box.example', 200), (base, 200)):
            assert request(base, 'POST', '/api/comments', body, {'origin': origin})[0] == status, origin
        # a phone on the same Wi-Fi: the page's origin is the address it was opened with
        phone = {'host': '192.168.7.7:' + port, 'origin': 'http://192.168.7.7:' + port}
        assert request(base, 'POST', '/api/comments', body, phone)[0] == 200


FAKE = """import os, socket, sys, time
s = socket.socket()
s.bind(('127.0.0.1', 0))
s.listen(5)
open(os.environ['FAKE_PORT_FILE'], 'w').write(str(s.getsockname()[1]))
sys.stderr.write('INF | https://api.trycloudflare.com |\\nINF | https://made-up-words.trycloudflare.com |\\n')
sys.stderr.flush()
time.sleep(60)
"""


def test_share_with_a_fake_tunnel(tmp_path):
    (tmp_path / 'a.html').write_text('<p>a</p>', 'utf-8')
    tools = tmp_path / '.tools'
    tools.mkdir()
    (tools / 'fake.py').write_text(FAKE, 'utf-8')
    if os.name == 'nt':
        (tools / 'cloudflared.cmd').write_text('@"%s" "%s" %%*\n' % (sys.executable, tools / 'fake.py'), 'utf-8')
    else:
        exe = tools / 'cloudflared'
        exe.write_text('#!/bin/sh\n"%s" "%s"\n' % (sys.executable, tools / 'fake.py'), 'utf-8')
        exe.chmod(0o755)
    env = dict(os.environ, FAKE_PORT_FILE=str(tools / 'port'))
    env['PATH'] = str(tools) + os.pathsep + env['PATH']
    assert shutil.which('cloudflared', path=env['PATH']).startswith(str(tools))  # never a real tunnel
    with opened(tmp_path / 'a.html', '--share', env=env) as (base, stop):
        assert 'public: https://made-up-words.trycloudflare.com/a.html' in stop.printed
        assert 'WARNING' in stop.printed
        host = {'host': 'made-up-words.trycloudflare.com'}
        assert request(base, 'GET', '/a.html', headers=host)[0] == 200
        post = dict(host, origin='https://made-up-words.trycloudflare.com')
        assert request(base, 'POST', '/api/comments', {'slug': 'a', 'name': 'D', 'text': 'x'}, post)[0] == 200
        tunnel = int((tools / 'port').read_text())
        stop()
    assert closed(tunnel)  # the whole tunnel process tree is gone


def test_share_without_cloudflared(tmp_path):
    (tmp_path / 'a.html').write_text('<p>a</p>', 'utf-8')
    empty = tmp_path / 'empty'
    empty.mkdir()
    p = subprocess.run(OPEN + [str(tmp_path / 'a.html'), '--share', '--port', str(free_port())], cwd=str(empty),
                       env=dict(os.environ, PATH=str(empty)), capture_output=True, encoding='utf-8', timeout=60)
    assert p.returncode != 0 and 'needs cloudflared' in p.stderr and 'Traceback' not in p.stderr


class App(Quiet):
    """A made-up app behind the proxy."""
    release = threading.Event()
    seen = {}

    def answer(self, status, body, headers):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        App.seen = {k.lower(): v for k, v in self.headers.items()}
        if self.headers.get('Upgrade') == 'websocket':
            self.wfile.write(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            while True:
                data = self.connection.recv(1000)
                if not data or data == b'bye':
                    break
                self.wfile.write(b'echo:' + data)
            self.close_connection = True
        elif self.path == '/events':
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            for n in (1, 2):
                event = b'data: %d\n\n' % n
                self.wfile.write(b'%x\r\n%s\r\n' % (len(event), event))
                self.wfile.flush()
                if n == 1:
                    App.release.wait(20)
            self.wfile.write(b'0\r\n\r\n')
        elif self.path == '/go':
            self.answer(302, b'', [('Location', 'http://localhost:%d/next?a=1' % self.server.server_address[1])])
        else:
            page = gzip.compress(b'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'"><p>app</p>')
            self.answer(200, page, [('Content-Type', 'text/html'), ('Content-Encoding', 'gzip'), ('ETag', '"1"'),
                                    ('Content-Security-Policy', "default-src 'none'"),
                                    ('Set-Cookie', 'id=1; Domain=app.example; Path=/')])

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        App.seen = {k.lower(): v for k, v in self.headers.items()}
        self.answer(201, b'got ' + body, [('Content-Type', 'text/plain')])


def test_proxy_a_running_app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the comments are kept here
    app, address = serve(App)
    netloc = address[7:]
    try:
        with opened(address) as (base, stop):
            mine = base[7:]
            status, headers, text = request(base, 'GET', '/dash', headers={'accept': 'text/html', 'if-none-match': '"1"',
                                                                          'accept-encoding': 'gzip, br'})
            assert status == 200 and '<p>app</p>' in text and 'data-slug="dash"' in text
            assert 'Content-Security-Policy' not in text and not headers['content-security-policy']
            assert not headers['etag'] and not headers['content-encoding']
            assert headers['set-cookie'] == 'id=1; Path=/'
            assert 'if-none-match' not in App.seen and App.seen['accept-encoding'] == 'gzip' and App.seen['host'] == netloc
            status, _, text = request(base, 'POST', '/api/save', b'abc', {'origin': base})
            assert (status, text) == (201, 'got abc') and App.seen['origin'] == address
            conn = http.client.HTTPConnection(mine, timeout=20)
            conn.request('GET', '/go')
            assert conn.getresponse().headers['location'] == '/next?a=1'
            conn.close()

            # server-sent events arrive one by one, not when the stream ends
            conn = http.client.HTTPConnection(mine, timeout=10)
            conn.request('GET', '/events')
            answer = conn.getresponse()
            assert answer.read1(100) == b'data: 1\n\n'
            App.release.set()
            assert answer.read() == b'data: 2\n\n'
            conn.close()

            # a websocket goes through, both ways
            with socket.create_connection(tuple([mine.split(':')[0], int(mine.split(':')[1])]), 10) as ws:
                ws.sendall(('GET /ws HTTP/1.1\r\nHost: %s\r\nOrigin: %s\r\nUpgrade: websocket\r\n'
                            'Connection: Upgrade\r\n\r\n' % (mine, base)).encode())
                got = b''
                while b'\r\n\r\n' not in got:
                    got += ws.recv(1000)
                assert got.startswith(b'HTTP/1.1 101')
                for word in (b'one', b'two'):
                    ws.sendall(word)
                    assert ws.recv(1000) == b'echo:' + word
                ws.sendall(b'bye')
                assert ws.recv(1000) == b''  # the app closed, so the browser hears it
            assert App.seen['host'] == netloc and App.seen['origin'] == address

            body = {'slug': 'dash', 'name': 'Dina', 'text': 'hi'}
            assert request(base, 'POST', '/__ac/api/comments', body, {'origin': base})[0] == 200
            assert len(json.loads(request(base, 'GET', '/__ac/api/comments?slug=dash')[2])['comments']) == 1
            app.shutdown()
            app.server_close()
            status, _, text = request(base, 'GET', '/dash')
            assert status == 502 and 'is not answering' in text
            stop()
    finally:
        App.release.set()
        app.shutdown()
        app.server_close()
