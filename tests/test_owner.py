# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""list, delete and restore on the comments that `open` keeps on this computer: no server, no key."""
import os

import pytest

from test_loop import make, post, run, seed


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for k in ('CF_API_TOKEN', 'CF_ACCOUNT_ID', 'ARTIFACT_COMMENTS_TOKEN'):
        monkeypatch.delenv(k, raising=False)


def test_list_delete_restore_without_a_server(tmp_path):
    a, b = seed(tmp_path)
    out = run(tmp_path, 'list')
    assert 'Lead with the price?' in out and a['id'] in out and '4 comments across 1 pages' in out
    gone = run(tmp_path, 'delete', '--slug', 'plan', '--id', a['id'])
    assert 'deleted 2 comment(s) from plan: "Lead with the price?" and 1 reply' in gone
    left = run(tmp_path, 'list', '--slug', 'plan')
    assert 'Typo' in left and 'Lead with the price?' not in left
    assert 'restored 2 comment(s)' in run(tmp_path, 'restore', '--slug', 'plan', '--id', a['id'])
    assert '4 comments' in run(tmp_path, 'list')
    assert 'no comment nothere12 on plan' in run(tmp_path, 'delete', '--slug', 'plan', '--id', 'nothere12', code=1)


def test_a_named_server_wins_over_the_folder(tmp_path):
    seed(tmp_path)
    assert 'needs --base' in run(tmp_path, '--backend', 'python', 'list', code=1)
    assert 'Missing credentials' in run(tmp_path, '--backend', 'cloudflare', 'list', code=1)
    assert 'pages project' not in run(tmp_path, 'setup', '--project', 'x', code=1).lower()


def test_no_comments_here_means_the_cloud(tmp_path):
    assert 'Missing credentials' in run(tmp_path, 'list', code=1)


def test_two_folders_with_comments_are_not_guessed(tmp_path):
    for name in ('one', 'two'):
        (tmp_path / name).mkdir()
        s = make(tmp_path / name)
        post(s, 'hello')
        s.close()
    out = run(tmp_path, 'list', code=1)
    assert 'several comment stores' in out and 'one' in out and 'two' in out


def test_an_empty_export_says_where_to_look(tmp_path):
    make(tmp_path).close()
    assert 'run this in the folder where you ran `open`' in run(tmp_path, 'export', 'csv')
