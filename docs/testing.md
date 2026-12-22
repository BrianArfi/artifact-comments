# Testing

[Back to the README](../README.md)

```bash
python -m pytest -q tests                 # unit, server and browser tests; needs pytest, Chrome or Edge, and Node
pip install playwright && python -m playwright install chromium
python tests/e2e_test.py                  # extra, for the maintainer: Cloudflare function on wrangler pages dev
python tests/e2e_test.py --backend node   # the same suite on the Node server
python tests/e2e_test.py --backend python # and on the Python server
```

`tests/e2e_test.py` drives the demo page in a real browser: picking, pins, threads, replies, the list jump across tabs, scroll boxes, iframes, keys that must not reach the page, a second reader, failed posts, markup in comments, a phone screen, old records and posts at the same moment, plus CORS, size limits and the owner tools. It touches no Cloudflare account.
