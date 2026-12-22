# How it works inside

[Back to the README](../README.md)

```mermaid
flowchart LR
  subgraph Browser
    P[Your page] --- C["artifact-comments.js<br/>(UI in a Shadow DOM)"]
  end
  C -- "GET and POST /api/comments" --> S{"One server,<br/>same API"}
  S --> L["comments.py open or serve<br/>Python, one SQLite file"]
  S --> N["server.mjs<br/>Node 22.13+, one SQLite file"]
  S --> F["Pages Function<br/>Cloudflare KV"]
  A["Your agent:<br/>comments.py todo, reply, done"] --> S
```

1. **The client** (`skills/artifact-comments/assets/artifact-comments.js`, one file, no dependencies) draws everything inside a Shadow DOM attached to `<html>`. The page's CSS cannot restyle it, and it never changes the page's own DOM.
2. **An anchor** is saved with every comment: a CSS selector for the element, the first 80 characters of its text, its tag, and the click point as a fraction of the element's box. For selected words, the words and what stands around them are saved too. The text check stops a pin from landing on a different element that happens to match the same selector later.
3. **Page state** is saved when the page has an [adapter](../skills/artifact-comments/references/adapter.md): which tab, slide or screen was showing. The list uses it to bring the part back before it scrolls to it.
4. **The server** is one of three with the same [API](../skills/artifact-comments/references/api.md), and the page does not know which one answers:
   - Python: `comments.py open` for a page on your computer, `comments.py serve` for a server. Standard library only.
   - Node 22.13 or later: `assets/server/server.mjs`, no npm packages.
   - Cloudflare: `assets/functions/api/comments.js`, a Pages Function. Every comment has its own KV key, so two people who post at the same moment never overwrite each other. A summary per page is built after each post, and a page view reads only that one key.
5. **The agent loop** (`todo`, `reply`, `done`, `apply`) uses the same API, or reads the SQLite file when the comments are on this computer.

How to set each one up: [backends](../skills/artifact-comments/references/backends.md).
