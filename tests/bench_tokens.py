# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""What an agent reads about the comments on one page.

    python tests/bench_tokens.py
    git worktree add ../comments-1.1 v1.1.0
    python tests/bench_tokens.py --old ../comments-1.1

Offline: a made-up page with 12 threads and 6 replies, served on this computer.
Tokens are an estimate: characters / 4, not a model's tokenizer.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TOOL = os.path.join(ROOT, 'skills', 'artifact-comments', 'scripts', 'comments.py')
LINE = 'This is sentence %d about the shared garden and what it costs in week %d.'
PAGE = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Garden plan</title></head><body><main>%s'
        '</main></body></html>') % ''.join('<h2>Part %d</h2><p id="p%d">%s</p>' % (i, i, LINE % (i, i)) for i in range(12))
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post(base, parent, name, text, part):
    anchor = None if parent else {'sel': '#p%d' % part, 'text': LINE % (part, part), 'tag': 'p', 'fx': .4, 'fy': .5}
    body = {'slug': 'plan', 'parent': parent, 'name': name, 'text': text, 'where': 'Part %d' % part,
            'anchor': anchor, 'state': None}
    req = urllib.request.Request(base + '/api/comments', data=json.dumps(body).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    with LOCAL.open(req, timeout=20) as r:
        made = json.loads(r.read().decode('utf-8'))
    return (made.get('comment') or made)['id']


def tokens(*argv):
    done = subprocess.run([sys.executable] + list(argv), capture_output=True, encoding='utf-8', timeout=60,
                          env=dict(os.environ, PYTHONUTF8='1'))
    if done.returncode:
        raise SystemExit('%s: exit %d\n%s' % (' '.join(argv), done.returncode, done.stderr))
    return len(done.stdout) // 4


def serve(folder):
    """(process, address, seconds until the page answers)."""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    start = time.time()
    proc = subprocess.Popen([sys.executable, TOOL, 'open', folder, '--port', str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while time.time() - start < 30:
        try:
            LOCAL.open('http://127.0.0.1:%d/plan.html' % port, timeout=5).close()
            return proc, 'http://127.0.0.1:%d/__ac' % port, time.time() - start
        except OSError:
            time.sleep(.05)
    proc.kill()
    raise SystemExit('the server did not start')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--old', metavar='FOLDER', help='a checkout of an older version, to measure it on the same comments')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) \
            else tempfile.TemporaryDirectory() as folder:
        page = os.path.join(folder, 'plan.html')
        with open(page, 'w', encoding='utf-8') as f:
            f.write(PAGE)
        proc, base, seconds = serve(folder)
        try:
            for i in range(12):
                first = post(base, None, ('Mira', 'Sam', 'Noor')[i % 3],
                             'Could we say which week %d is, and who pays for it? The neighbours will ask.' % i, i)
                if i % 2 == 0:
                    post(base, first, 'Lena', 'I agree, week %d is unclear.' % i, i)
            old = tokens(os.path.join(args.old, 'scripts', 'comments_cli.py'), 'list', '--base', base,
                         '--slug', 'plan') if args.old else None
            rows = [('The agent reads the open comments', old, tokens(TOOL, 'todo', page)),
                    ('The agent looks again, nothing is new', old, tokens(TOOL, 'todo', page, '--new'))]
        finally:
            proc.kill()
            proc.wait(10)
    print('12 threads, 6 replies. Tokens = characters / 4.\n')
    print('%-40s %10s %10s' % ('', 'old', 'now'))
    for name, before, now in rows:
        print('%-40s %10s %10d' % (name, '-' if before is None else before, now))
    print('%-40s %10s %9.1fs' % ('From a file to a page with comments', '-', seconds))


if __name__ == '__main__':
    main()
