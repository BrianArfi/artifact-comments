# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Shared helpers. Everything runs on 127.0.0.1; nothing here uses the network."""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'artifact-comments'
SCRIPTS = SKILL / 'scripts'
ASSETS = SKILL / 'assets'
sys.path.insert(0, str(SCRIPTS))

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def request(base, method, path, body=None, headers=None):
    """(status, headers, text). `body` is bytes, str, or an object sent as JSON."""
    if body is not None and not isinstance(body, (bytes, str)):
        body = json.dumps(body)
    if isinstance(body, str):
        body = body.encode('utf-8')
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers or {})
    try:
        with OPENER.open(req, timeout=20) as r:
            return r.status, r.headers, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode('utf-8', 'replace')


def wait_port(port, proc, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if proc.poll() is not None:
            break
        try:
            socket.create_connection(('127.0.0.1', port), 0.5).close()
            return
        except OSError:
            time.sleep(0.05)
    proc.kill()
    raise RuntimeError('server did not start: %s' % (proc.communicate(timeout=5),))


def serve(handler):
    """A threading HTTP server in a thread. Returns (server, base URL)."""
    srv = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d' % srv.server_address[1]


class Quiet(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 30

    def log_message(self, *args):
        pass


class Receiver:
    """A local webhook receiver."""

    def __init__(self, status=200, delay=0):
        got = self.got = []

        class H(Quiet):
            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers['content-length']))))
                time.sleep(delay)
                self.send_response(status)
                self.send_header('content-length', '0')
                self.end_headers()

        self.srv, base = serve(H)
        self.url = base + '/hook'

    def wait(self, n, seconds=10):
        end = time.time() + seconds
        while len(self.got) < n and time.time() < end:
            time.sleep(0.05)
        return self.got

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def python_api(db, **options):
    """api.py over a Store, in this process. Returns (base URL, stop)."""
    import api
    from store import Store
    store = Store(db)
    the_api = api.Api(store, **options)

    class H(Quiet):
        def _any(self):
            path, _, query = self.path.partition('?')
            if not api.handle(self, the_api, path, query):
                api.send(self, 404, {'error': 'not found'})

        do_GET = do_POST = do_DELETE = do_PUT = do_OPTIONS = _any

    srv, base = serve(H)

    def stop():
        srv.shutdown()
        srv.server_close()
        store.close()

    return base, stop


def node_exe():
    node = shutil.which('node')
    if not node:
        return None
    ok = subprocess.run([node, '-e', "require('node:sqlite')"], capture_output=True, timeout=20).returncode == 0
    return node if ok else None


def process(args, port, env=None):
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(os.environ, **(env or {})))
    wait_port(port, proc)

    def stop():
        proc.kill()
        proc.communicate(timeout=10)

    return 'http://127.0.0.1:%d' % port, stop


# The Cloudflare function, run in Node behind a tiny HTTP server with a fake KV.
CF_SHIM = r"""
import fs from 'node:fs';
import http from 'node:http';
const src = fs.readFileSync(process.argv[2]);
const { onRequest } = await import('data:text/javascript;base64,' + src.toString('base64'));
const kv = new Map();
const COMMENTS = {
  async get(k) { return kv.has(k) ? kv.get(k) : null; },
  async put(k, v) { kv.set(k, String(v)); },
  async delete(k) { kv.delete(k); },
  async list({ prefix }) { return { keys: [...kv.keys()].filter((k) => k.startsWith(prefix)).map((name) => ({ name })) }; },
};
const env = { COMMENTS, OWNER_KEY: process.env.OWNER_KEY, WEBHOOK_URL: process.env.WEBHOOK_URL,
  ALLOWED_ORIGINS: process.env.ALLOWED_ORIGINS };
http.createServer((req, res) => {
  const chunks = [];
  req.on('data', (c) => chunks.push(c));
  req.on('end', async () => {
    const body = ['GET', 'HEAD', 'OPTIONS'].includes(req.method) ? undefined : Buffer.concat(chunks);
    const request = new Request('http://127.0.0.1' + req.url, { method: req.method, headers: req.headers, body });
    const out = await onRequest({ request, env, waitUntil() {} });
    res.writeHead(out.status, Object.fromEntries(out.headers));
    res.end(Buffer.from(await out.arrayBuffer()));
  });
}).listen(Number(process.argv[3]), '127.0.0.1');
"""


def node_server(tmp, token='', webhook='', origins=''):
    node = node_exe()
    if not node:
        pytest.skip('Node with node:sqlite is not installed')
    port = free_port()
    args = [node, str(ASSETS / 'server' / 'server.mjs'), '--port', str(port), '--db', str(tmp / 'node.db')]
    for flag, value in (('--token', token), ('--webhook', webhook), ('--allow-origin', origins)):
        if value:
            args += [flag, value]
    return process(args, port)


def cf_server(tmp, token='', webhook='', origins=''):
    node = node_exe()
    if not node:
        pytest.skip('Node is not installed')
    shim = tmp / 'cf_shim.mjs'
    shim.write_text(CF_SHIM, encoding='utf-8')
    port = free_port()
    return process([node, str(shim), str(ASSETS / 'functions' / 'api' / 'comments.js'), str(port)], port,
                   {'OWNER_KEY': token, 'WEBHOOK_URL': webhook, 'ALLOWED_ORIGINS': origins})
