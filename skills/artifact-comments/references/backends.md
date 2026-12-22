# Backends: Cloudflare, Node, Docker

## Choose your backend

The client talks to one URL, set with `data-api` (default `/api/comments`). All servers implement the same [API](api.md) with the same rules, so the choice is about where you want to run it. `add` can write the script tag for you: `python SKILL_DIR/scripts/comments.py add page.html --slug my-page --api URL --src URL`. Check a published page with `python SKILL_DIR/scripts/comments.py doctor --base URL`.

Publishing makes the page and its comments visible to everyone who can reach it. Ask the user first. Paths below are inside the skill folder (`SKILL_DIR`).

### Python (nothing to install)

```bash
python SKILL_DIR/scripts/comments.py open ./site --host 0.0.0.0 --allow-host pages.example.com --token CHANGE-ME
```

Serves the folder and the API from one process, with a SQLite file in `./site/.artifact-comments/`. Python 3.9 or later. Without `--allow-host`, a request under a public host name is refused. It speaks plain HTTP: put an HTTPS proxy in front of it for a public page.

| | Cloudflare Pages + KV | Self-hosted Node + SQLite | Docker |
| :--- | :--- | :--- | :--- |
| Best for | Pages you already deploy on Cloudflare Pages | Any server or laptop, pages on any host | A container platform |
| You run | Nothing: the function runs on Cloudflare | `node SKILL_DIR/assets/server/server.mjs` | The image from `assets/server/Dockerfile` |
| Storage | Workers KV, one key per comment | One SQLite file | One SQLite file in the `/data` volume |
| Cost | Free plan covers about 500 comments a day | Your server | Your server |
| Consistency | Eventual, up to about 60 seconds between regions | Immediate | Immediate |
| 1,000-comment cap | Soft | Exact | Exact |
| Moderation | `comments.py` owner tools through the Cloudflare API | `comments.py --backend node` owner tools | Same as Node |

### Cloudflare Pages + KV

You need a Cloudflare account and a Pages project that serves your HTML.

**1. Copy two files into the project you deploy.**

```
your-site/                        <- the directory you deploy
  artifact-comments.js            <- from SKILL_DIR/assets/
  my-page.html
functions/api/comments.js         <- from SKILL_DIR/assets/functions/api/, next to (not inside) your-site
```

`functions/` sits in the directory you run `wrangler pages deploy` from.

**2. Add the script to each page**, just before `</body>`:

```html
<script src="/artifact-comments.js" data-slug="my-page" defer></script>
```

`data-slug` names the page's comment list: lowercase letters, digits and dashes, up to 80 characters. Leave it out to use the file name.

**3. Create an API token** at <https://dash.cloudflare.com/profile/api-tokens>, custom token, with:

- Account > Workers KV Storage > Edit
- Account > Cloudflare Pages > Edit

**4. Create the store and connect it to the project:**

```bash
export CF_API_TOKEN=...  CF_ACCOUNT_ID=...
python SKILL_DIR/scripts/comments.py --namespace-title my-site-comments setup --project my-pages-project
```

This creates the KV namespace if it does not exist and binds it to the project as `COMMENTS`, for production and preview. It keeps any other KV bindings the project already has.

**5. Deploy** as usual, for example `npx wrangler pages deploy your-site --project-name my-pages-project`. Open the page. The two buttons are at the bottom right.

**Pages on another origin.** To let pages on other origins call this endpoint, set the Pages environment variable `ALLOWED_ORIGINS` to a comma-separated list of origins (for example `https://docs.example.com,https://review.example.com`), or `*` for any origin. Unset, the endpoint serves same-origin pages only.

### Self-hosted Node + SQLite

`SKILL_DIR/assets/server/server.mjs` serves the same API from one file. It needs Node 22.13 or later and nothing from npm.

```bash
node SKILL_DIR/assets/server/server.mjs --static ./site      # then open http://127.0.0.1:8787/my-page
```

| Flag | Default | Meaning |
| :--- | :--- | :--- |
| `--port` | `8787` (or `$PORT`) | Listen port |
| `--host` | `127.0.0.1` (or `$HOST`) | Listen address. Use `0.0.0.0` in a container |
| `--db` | `comments.db` | The SQLite file. Created on first start |
| `--static DIR` | none | Also serve a folder of pages, with clean URLs (`/demo` serves `demo.html`). `/artifact-comments.js` is served from `assets/` when the folder does not have it |
| `--allow-origin O` | none | Let pages on origin `O` call the API through CORS. Repeat it, give a comma list, or `*`. `ALLOWED_ORIGINS` works too |
| `--token T` | none | Turn on the owner endpoints. `ARTIFACT_COMMENTS_TOKEN` works too |
| `--webhook URL` | none | Post one message per new comment (`https:`, or `http:` on localhost). `ARTIFACT_COMMENTS_WEBHOOK` works too. On Cloudflare set the `WEBHOOK_URL` variable |

Node prints an `ExperimentalWarning` for `node:sqlite`. `npm start` in `assets/server/` passes `--no-warnings=ExperimentalWarning`, and `npm run demo` (in a clone of the repository) starts the server on the example page.

When the pages live on another host, run the server with `--allow-origin https://your.site` and point each page at it:

```html
<script src="https://comments.your.site/artifact-comments.js"
        data-api="https://comments.your.site/api/comments" data-slug="my-page" defer></script>
```

**Owner endpoints**, only when a token is set, called with `Authorization: Bearer <token>`. Without a token they answer `403`; with a wrong token, `401`.

| Request | Does |
| :--- | :--- |
| `GET /api/comments/admin?slug=S` | `{"pages": {slug: {"comments": [...], "deleted": [...]}}}` for one page, or every page when `slug` is left out |
| `POST /api/comments/admin/delete {slug, id}` | Soft delete a comment and its replies. They stay in the file, marked deleted |
| `POST /api/comments/admin/restore {slug, id}` | Undo that delete, with the replies |

`comments.py --backend node` calls these for you (see [Owner CLI](owner.md)).

### Docker

Build from the skill folder, so the client script is in the image:

```bash
cd SKILL_DIR
docker build -f assets/server/Dockerfile -t artifact-comments .
docker run -p 8787:8787 -v ac-data:/data -e ARTIFACT_COMMENTS_TOKEN=change-me artifact-comments
```


The image runs the Node server on `0.0.0.0:8787` and keeps the database in the `/data` volume. Add `-e ALLOWED_ORIGINS=https://your.site` when the pages are served from another origin, and point each page at the server with `data-api="https://comments.your.site/api/comments"`. To serve pages from the container too, mount them at `/site` and add `--static /site` after the image name.

## Script tag options

| Attribute | Does |
| :--- | :--- |
| `data-slug` | Names the page's comment list |
| `data-api` | Address of the API (default `/api/comments`); `off` keeps comments in the reader's browser (file mode) |
| `data-position="left"` | Puts the buttons at the bottom left |
| `data-ac-lang` | `en id es pt fr de ja ar`. Without it: the page's `<html lang>`, then the browser, else English |
| `data-keys="off"` | Turns off the `c` key, which starts a comment |
| `data-changelog` | Where the "What's new" link points |

To change single labels, set `window.ArtifactComments = { strings: { post: 'Send' } }` before the script.

## Keeping the copies in step

`assets/functions/api/comments.js` must stay one self-contained file: publishers copy it alone. Update the copied script and function together with the skill, and edit the skill, not the copies.
