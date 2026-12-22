# Owner CLI: reading and moderating comments

`SKILL_DIR/scripts/comments.py` (`comments_cli.py` still works), Python 3.9 or later, standard library only. Authors delete their own comments from the page, and the owner can delete any comment from the page in owner mode (`?ac-owner=<owner key>`, see [api.md](api.md)). The command line is the place to list every page, restore from the trash and repair.

**Comments on this computer** (made with `comments.py open`): run the command in that folder, no server and no key needed.

```bash
python SKILL_DIR/scripts/comments.py list
python SKILL_DIR/scripts/comments.py delete --slug my-page --id mg1k2x9fa3
python SKILL_DIR/scripts/comments.py restore --slug my-page --id mg1k2x9fa3
```

**On Cloudflare** (`--backend cloudflare`, the default in a folder with no comments of its own):

```bash
# one page, through the public API, no credentials
python SKILL_DIR/scripts/comments.py list --base https://my-site.pages.dev --slug my-page

# every page, through the Cloudflare API
python SKILL_DIR/scripts/comments.py --namespace-title my-site-comments list

# remove a comment and its replies (the id is printed by list); they go to a trash
python SKILL_DIR/scripts/comments.py --namespace-title my-site-comments delete --slug my-page --id mg1k2x9fa3

# undo that delete
python SKILL_DIR/scripts/comments.py --namespace-title my-site-comments restore --slug my-page --id mg1k2x9fa3

# rebuild page summaries from the per-comment keys
python SKILL_DIR/scripts/comments.py --namespace-title my-site-comments repair
```

Credentials come from `--creds file.json` (`{"api_token", "account_id", "kv_namespace_id"}`) or from `CF_API_TOKEN`, `CF_ACCOUNT_ID` and `CF_KV_NAMESPACE_ID`.

**On a Node, Docker or Python server**, add `--backend node` (or `--backend python`) with the server URL and its owner token (`--token`, or `ARTIFACT_COMMENTS_TOKEN`). `list`, `delete` and `restore` then go through the owner endpoints:

```bash
python SKILL_DIR/scripts/comments.py --backend node --base http://127.0.0.1:8787 --token "$ARTIFACT_COMMENTS_TOKEN" list
python SKILL_DIR/scripts/comments.py --backend node --base http://127.0.0.1:8787 --token "$ARTIFACT_COMMENTS_TOKEN" delete --slug my-page --id mg1k2x9fa3
python SKILL_DIR/scripts/comments.py --backend node --base http://127.0.0.1:8787 --token "$ARTIFACT_COMMENTS_TOKEN" restore --slug my-page --id mg1k2x9fa3
```

`repair` and `setup` manage Workers KV, so they are Cloudflare only and are refused on other backends. Flags that belong to the other backend (`--creds` on node, `--token` on Cloudflare) are refused rather than ignored.

