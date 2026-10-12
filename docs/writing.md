# Writing and syncing

## The mental model

`plan.txt` is the publication. Git is its memory. Pushing `main` is the publish
button. This is not a private notebook: everything in the live file is public.

Start with a current-status page and occasional dated notes. Rewrite sections
freely rather than keeping an endless transcript. There is no posting schedule
and no requirement to turn a useful thought into a polished essay.

Possible sections (all optional):

- Working on: what has your attention right now.
- Recently: small accomplishments or things you learned.
- Wondering: unresolved questions.
- A dated note when something deserves a longer explanation.

Plain text is intentional. Markdown-style headings and bullets are fine because
they read well without rendering. Keep prose lines around 72–80 columns if you
want it to look comfortable in older terminals. Dates are yours to add; the
server doesn't add misleading publication timestamps on unrelated pushes.

## File rules

- UTF-8; ordinary Unicode text is supported as a practical extension to the
  historical ASCII protocol. Some old clients may filter non-ASCII characters.
- Maximum 64 KiB of source text; keep it small enough to enjoy in a terminal.
- No empty plans, terminal escape sequences, control characters (other than
  newline and tab), or invisible Unicode formatting characters.
- Windows CRLF line endings are normalized. Responses use protocol CRLF endings.
- Exactly one regular file called `plan.txt`; symlinks are rejected.

## Daily workflow

1. Pull with `git pull --ff-only` when switching computers.
2. Edit locally in your favorite editor.
3. Inspect `git diff -- plan.txt` before publishing.
4. Stage only what you intend, commit, and push.
5. Check the public response after an important update.

```sh
git add plan.txt
git commit -m "Update current projects"
git push
finger @plan.jordanscales.com
```

Only `main` is accepted by the publishing remote. Local draft branches are fine
but cannot be pushed there. Pushing another commit on `main`, even one that only
changes documentation, republishes that commit's `plan.txt`.

## Privacy and history

The SSH repository is private, but local drafts committed there are still stored
on the server when reachable from pushed commits. A later edit or revert does
not erase earlier revisions. Never commit credentials or sensitive notes.
The Finger response is public, unencrypted, and can be archived by anyone; do
not treat removal from the current plan as erasure from the internet.

History: `git log -- plan.txt`; previous version: `git show HEAD~1:plan.txt`.
Restore an old plan by making a new commit, not rewriting remote history:

```sh
git restore --source=<commit> -- plan.txt
git add plan.txt
git commit -m "Restore previous plan"
git push
```

There is intentionally no automatic publish-on-save or publish-on-commit hook.
