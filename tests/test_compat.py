# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""A page set up for 1.1 keeps working: old script path and attributes, comments stored by 1.1, old anchors."""
from conftest import request
from test_client import Page, browser, site, stored, tab  # noqa: F401  (fixtures)

PAGE = '''<!doctype html>
<html><head><meta charset="utf-8"><title>Old page</title></head>
<body style="max-width:700px;margin:40px auto;font:16px/1.5 sans-serif">
<h1>Old page</h1>
<p>A new paragraph, added after the comments were written.</p>
<p id="soil">The soil costs forty coins.</p>
<p>The pond comes last.</p>
<script src="/artifact-comments.js" data-slug="old-garden" data-position="left" defer></script>
</body></html>
'''


def old(name, text, sel, quoted, parent=None):
    """The body the 1.1 client posted: no quote, pre, post or suggestion."""
    return {'slug': 'old-garden', 'parent': parent, 'name': name, 'text': text, 'where': 'Old page',
            'anchor': None if parent else {'sel': sel, 'text': quoted, 'tag': 'p', 'fx': 0.25, 'fy': 0.5},
            'state': None}


def test_1x_page_keeps_working(tab, site):  # noqa: F811
    folder, base = site
    (folder / 'old.html').write_text(PAGE, encoding='utf-8', newline='\n')

    def post(body):
        status, _, text = request(base, 'POST', '/api/comments', body, {'Content-Type': 'application/json'})
        assert status in (200, 201), text

    post(old('Mira', 'By id', '#soil', 'The soil costs forty coins.'))
    # the path 1.1 saved now points at another paragraph: found again by its words
    post(old('Noor', 'By words', 'body > p:nth-of-type(2)', 'The pond comes last.'))
    p = Page(tab, base + '/old.html').open(clear=True)
    p.see('[...r.querySelectorAll(".pin")].filter(n => n.style.display !== "none").length === 2')
    assert p.js('[window.__artifactComments.slug, document.querySelectorAll("artifact-comments").length]') == ['old-garden', 1]
    assert p.ui('q(".fab").classList.contains("left")')
    for n, target in ((1, 'document.getElementById("soil")'), (2, 'document.querySelectorAll("p")[2]')):
        at, box = p.ui('(b => [[b.left, b.bottom], (e => [e.left, e.top, e.right, e.bottom])(%s.getBoundingClientRect())])'
                       '(q(\'.pin[data-n="%d"]\').getBoundingClientRect())' % (target, n))
        assert abs(at[0] - (box[0] + (box[2] - box[0]) * 0.25)) < 3 and box[1] <= at[1] <= box[3]

    p.click('.pin[data-n="1"]')
    p.fill('.bubble input.name', 'Sam')
    p.fill('.bubble textarea', 'Still works')
    p.click('.bubble button[type=submit]')
    p.saved('Still works')

    def kept():
        status, _, text = request(base, 'GET', '/api/comments?slug=old-garden')
        assert status == 200
        return text

    assert 'Still works' in kept()
    p.js('window.confirm = () => true')
    p.click('.bubble .msg:last-child .del')
    p.wait('window.__artifactComments.threads()[0].replies.length === 0')
    p.open()
    p.see('q(".count").textContent === "2"')
    assert 'Still works' not in kept()
