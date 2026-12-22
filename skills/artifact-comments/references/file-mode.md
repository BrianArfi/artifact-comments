# File mode: the formats

File mode is one HTML file that anybody can open, comment on and send back.
The client writes these formats. `comments.py add --inline` and `comments.py import` read and write them.

`add --inline` makes such a file. The reader saves it (or copies the text) and sends it back; `import FILE` reads either.

## The inlined client

`add --inline` puts this before `</body>`:

```html
<script data-artifact-comments-client data-slug="relay-pilot" data-api="off" data-version="2.0.0">
  ...the whole client...
</script>
```

- `data-api="off"` means file mode: no requests, comments stay in this browser.
- Inside the code, `</script` is written `<\/script` and `<!--` is written `<\!--`.
- There is one such tag per page. A second `add` replaces it. `remove` takes it out and keeps the data block.

## The data block (in a saved HTML file)

"Save file" puts this before the client tag, and saves the page as `name-comments.html`:

```html
<script type="application/json" id="artifact-comments-data">{...the object below...}</script>
```

Write every `<` in the JSON as `\u003c`. Replace an existing block, do not add a second one.
On load, the client merges the block into what the browser already holds (same `id` = same comment).

## The object (data block, JSON file, and the data line)

```json
{"format":"artifact-comments","version":1,"slug":"relay-pilot",
 "title":"Page title","page":"relay-pilot.html","exported":"2026-12-22T09:00:00.000Z",
 "comments":[
  {"id":"mf3k2a9x1q7b","parent":null,"name":"Dina","text":"Lead with the price?",
   "where":"Slide 4: Price","anchor":{"sel":"#p","text":"$4 per user","tag":"p","fx":0.5,"fy":0.5,
   "quote":"$4 per user","at":12},"state":null,"at":"2026-12-22T08:59:00.000Z"}
 ]}
```

A comment is the same record the API returns.

- `id`: 6 to 24 characters, `a-z0-9`. The client makes it (time in base 36 plus random).
- `at`: ISO 8601 time. `parent`: `null` for a top comment, else the id of a top comment.
- `mark` (only on a reply): `"done"` or `"open"`, with a readable `text` such as `Done: changed in v2`.
- `suggest`: `{"from": "...", "to": "..."}`, each up to 500 characters. `to` may be empty (delete the words).
- `anchor.quote` (up to 200) and `anchor.at` (offset of the quote in the element's text) are optional. So are `anchor.pre` and `anchor.post` (up to 40 each): the characters before and after the quote, without white space. The client uses them to find the words again when the page changed.

## The text (Copy all)

Readable lines first, then one data line at the end:

```
Comments on relay-pilot (2)
1. Slide 4: Price, on "$4 per user"
   Dina: Lead with the price?
   Sam: agree

ac-data:1:eyJmb3JtYXQiOiJhcnRpZmFjdC1jb21tZW50cyIsLi4ufQ==:end
```

The data line is `ac-data:1:` + base64 of the object as UTF-8 JSON (standard alphabet) + `:end`.
A reader of the line must ignore spaces, line breaks and `>` quote marks inside the base64,
because chat and mail apps add them.
