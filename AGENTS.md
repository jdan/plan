# Working on plan

This is Jordan's deliberately small Finger publication. Read README.md before
changing behavior. Keep implementation notes and
operational decisions in docs/journal.md and docs/operations.md.

- The publication source is ~/.plan on Jordan's Mac, published on save by a
  Neovim autocmd. It is not in this repository. Never write to it or publish
  on Jordan's behalf, and do not invent personal updates.
- Python standard library only unless a feature truly needs something else.
- Run `python3 -m unittest discover -s tests -v` before code deployment. Tests
  need local TCP listeners. Production uses Ubuntu Python 3.12.
- `git push` only syncs code and docs to GitHub; it publishes and deploys nothing.
- Server code deployments are explicit administrative actions; follow
  docs/operations.md. Publishing never executes new code.
- Root SSH is `root@hetzner` (the `hetzner` alias alone logs in as `jdan`). plan-git@hetzner is a forced
  command that can only replace the live plan from stdin. Never copy private keys
  or credentials into this project or public output.
- Leave apex jordanscales.com and all unrelated hosted services alone. Only
  plan.jordanscales.com points to this service: Finger on TCP 79 and HTTPS
  through the shared kamal-proxy (`plan-web`). Don't change other proxy routes.
- Preferred client command: `finger @plan.jordanscales.com`.
- Preserve the fixed public-profile model: no real user enumeration, account
  details, remote forwarding, dynamic command execution, or unsafe terminal text.
  The web archive maps only `/` and real dates to files; no per-client logging.
- Update Markdown docs when decisions or operations change. Separate future
  ideas from implemented behavior and record verification honestly.
