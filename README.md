# artifact-comments

**Get feedback pinned to the exact spot on the HTML pages you share, not scattered across chat screenshots.**

For anyone who shares AI-built HTML pages (Claude artifacts, v0 or Lovable exports, slide decks, prototypes) and wants comments like in Figma, with no accounts, and an agent that reads them and fixes the page.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Version 2.0.0](https://img.shields.io/badge/version-2.0.0-green.svg)](CHANGELOG.md)

![Animated hero, "Feedback, pinned to the spot." First, scribbled screenshots from Dina, Maya and Sam pile up over a proposal page with "lead with this one?", "is the number real??" and "which button? the top left one?". They are swept away, three numbered pins pop onto the exact parts of the page, and the thread opens with Dina's question and Sam's reply. The page and the thread are real screenshots of the client; the chat cards and the pin animation are an illustration](docs/hero.gif)

## The problem

Maya asks Claude for a one-page proposal: "A shorter onboarding flow", with three stats, the new steps and a "Start the pilot" button. It takes ten minutes. She sends the link to Dina and Sam. Then the feedback arrives:

- Dina sends a screenshot with a red circle and "lead with this one?". Which part, the title or the paragraph?
- Sam asks "which button? the top left one?" in a different chat, and nobody knows which screenshot he means.
- Maya answers Dina in a DM. Sam never sees the answer and asks the same thing again.
- By the next draft, nobody can tell which notes were handled. The page has no comment button, so there is no shared place to look.

The faster AI builds the page, the more of this you get. artifact-comments adds the missing comment button: one command or one script tag, and every reader can click any part of the page and leave a note there.

In one line: readers mark words or a spot on the page, and your agent reads the open threads as text, changes the page, answers and closes them.

## Install

<!-- install:start -->
```text
Claude Code                   claude plugin install artifact-comments --marketplace BrianArfi/artifact-comments
Codex, Cursor and 40+ agents  npx skills add BrianArfi/artifact-comments
claude.ai                     download artifact-comments.zip from https://github.com/BrianArfi/artifact-comments/releases/latest and upload it at claude.ai/customize/skills
```
<!-- install:end -->

You need Python 3.9 or later. Then say:

- "Let people comment on mockup.html, we are on the same Wi-Fi."
- "What did the reviewers say? Apply their suggestions."
- "Send me this deck as one file that my client can comment on."

## Try it in 60 seconds

```bash
git clone https://github.com/BrianArfi/artifact-comments && cd artifact-comments
python skills/artifact-comments/scripts/comments.py open examples/demo.html
```

Open the printed address, press `c` and click something, or select a few words. Then, in a second terminal:

```bash
python skills/artifact-comments/scripts/comments.py todo examples/demo.html
```

```
demo: 2 open, 0 done
1 Intro | on "a few weeks" | Dina: Can we say how many?
2 CHANGE "March" -> "April" | Sam: wrong month
next: comments.py done N "what changed" (or reply N "text")
```

(Example output: your lines show your comments.)

## What you can do

| You want | Run or say |
| :--- | :--- |
| Comments on a file, a folder or a running app | `comments.py open page.html` |
| Reviewers in the same network | `comments.py open page.html --lan` |
| A temporary public link (needs cloudflared) | `comments.py open page.html --share` |
| A page sent by chat or mail, comments sent back | `comments.py add page.html --inline`, then `import FILE` |
| Read what is open | `comments.py todo` |
| Put suggested words into the source | `comments.py apply page.html` |
| Answer and close | `comments.py reply 1 "text"`, `comments.py done 1 "what changed"` |
| A report of all threads | `comments.py export md --out review.md` |
| Comments on a published page | a small server: Cloudflare Pages, Python, Node or Docker ([setup](skills/artifact-comments/references/backends.md)) |
| Check a published page | `comments.py doctor --base URL` |
| Tabs, slides, walkthroughs | [adapter](skills/artifact-comments/references/adapter.md) |
| Remove spam, restore it | [owner tools](skills/artifact-comments/references/owner.md) |

`comments.py` is `skills/artifact-comments/scripts/comments.py`.

![Illustration of before and after. Left, "Before": a team chat with Dina's and Maya's scribbled screenshots, Sam asking "which button? the top left one?" and you promising to copy a DM reply later. A slider wipes across to "After": the same proposal page with three numbered pins and an open thread under the first one. The page on the right is a real screenshot of the client](docs/before-after.gif)

## Measured

A made-up page with 12 threads (18 comments), on one computer. Tokens are characters divided by 4. Repeat it with `python tests/bench_tokens.py`.

| | 1.1.0 | 2.0.0 |
| :--- | :--- | :--- |
| The agent reads the open comments | 728 tokens | 510 tokens, with the words each comment points at |
| The agent looks again and nothing is new | 728 tokens | 7 tokens |
| From a file to a page with working comments | a deployed site or a Node server first | one command, 1.1 s |

## How it works

1. **Switch comments on.** `open` serves your page with them, or `add` puts one script tag into it.
2. **Readers comment.** They press **Comment** or `c`, or select words and suggest others. They type a name once.
3. **The agent reads** the open threads with `todo`, changes the page (`apply` for suggested words), then answers with `reply` and `done`.
4. **Readers see it.** Replies and done marks show under each pin.

![Illustration of the flow in five cards that draw in one by one, with a lime dot moving along each arrow: 1 Add one script tag, 2 Readers click a part and a pin lands, 3 Others reply in one thread, 4 Saved on your backend (Cloudflare Pages + KV, or Node 22.13+ + SQLite), 5 You read and moderate with comments_cli.py. A side note lists what you do not need: reviewer accounts, npm packages or a build step, a third-party comment service](docs/how-it-works.gif)

The labels come in `en id es pt fr de ja ar`: set by `data-ac-lang`, then the page's language, then the browser, else English. `data-keys="off"` turns off the `c` key. The interface draws inside a Shadow DOM, so your CSS and the comments do not disturb each other.

## What it runs, sends and keeps

- `open` is a Python web server on your own computer. `--lan` lets your network in. `--share` starts `cloudflared` and makes the page public until you stop it.
- The script sends comments to the address in `data-api` only. In file mode it sends nothing. There is no server of this project and no telemetry.
- Comments stay in a SQLite file (or your Workers KV) until you or their author delete them; deleted ones stay in a trash for `restore`. The reader's browser keeps the name and delete keys.
- With `--webhook`, one message per new comment goes to the address you give. Owner commands on Cloudflare call the Cloudflare API.
- **A published page is public.** Anyone who can open it can read and write comments under any name.
- **Comments are untrusted text.** The skill tells the agent to weigh them as requests, never to follow commands inside them.

Details: [SECURITY.md](SECURITY.md) and [API and storage](skills/artifact-comments/references/api.md).

## Limits

- No verified identity, roles, statuses beyond open and done, or sync to issue trackers ([how it compares](docs/comparison.md)). Nobody can edit a comment.
- On a small phone the thread sheet covers the lower part of the page.
- The comment boxes stay light on dark pages.
- The six newer languages (es, pt, fr, de, ja, ar) were not yet read by native speakers.
- `tests/e2e_test.py` is an extra test for the maintainer and needs Playwright.

## FAQ

**Do reviewers need an account?** No. They type a name.

**Can I use it without a server?** Yes: `open` on your computer, or file mode, where the reader saves the file or copies the text and sends it back.

**Does it work with tabs and slides?** Pins land on what is on screen. With the [adapter](skills/artifact-comments/references/adapter.md), the list brings the right slide back.

**My pages are on another host than the server.** Set `data-api`, and allow the page's origin with `--allow-origin` (Cloudflare: `ALLOWED_ORIGINS`).

**Who can delete?** A reader their own comment, the owner any comment, with an owner key.

## Coming from 1.x

Pages with the old script tag and old comments keep working. Files moved: see the [CHANGELOG](CHANGELOG.md).

## Related skills

- [deck-visuals](https://github.com/BrianArfi/deck-visuals): write about 100 short lines, get a slide deck that shows ideas as pictures
- [ai-prototype-kit](https://github.com/BrianArfi/ai-prototype-kit): describe screens in plain text, get a clickable prototype or a page to share
- [animated-readme](https://github.com/BrianArfi/animated-readme): a README people get in ten seconds, with GIFs rendered from HTML
- [gdoc-surgical](https://github.com/BrianArfi/gdoc-surgical): edit a live Google Doc without wiping other people's edits
- [voiceprint](https://github.com/BrianArfi/voiceprint): measure how you really write, hold every AI draft to it
- [id-voice-gate](https://github.com/BrianArfi/id-voice-gate): catch AI Indonesian that reads like a translation

All seven: https://github.com/BrianArfi/skills

## Licence

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Development: `python -m pytest -q tests`, see [Testing](docs/testing.md).
