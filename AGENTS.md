# Working on plan

This is Jordan's deliberately small Finger publication. Read README.md and
docs/architecture.md before changing behavior. Keep implementation notes and
operational decisions in docs/journal.md and docs/operations.md.

- The publication source is plan.txt. Do not invent personal updates on Jordan's
  behalf. The initial public text is a placeholder.
- Python standard library only unless a feature truly needs something else.
- Run `python3 -m unittest discover -s tests -v` before code deployment. Tests
  need local TCP listeners and Git. Production uses Ubuntu Python 3.12.
- `git push` publishes main's plan.txt immediately. It does NOT update running
  server code. Don't push drafts or publish unexpected changes to plan.txt.
- Server code deployments are explicit administrative actions; follow
  docs/operations.md. Never execute code from content pushes.
- Root SSH uses the existing `hetzner` alias. The content-publishing remote uses
  plan-git@hetzner and is restricted to one repository. Never copy private keys
  or credentials into this project or public output.
- Leave apex jordanscales.com and all unrelated hosted services alone. Only
  plan.jordanscales.com points to this service, on TCP 79.
- Preferred client command: `finger @plan.jordanscales.com`.
- Preserve the fixed public-profile model: no real user enumeration, account
  details, remote forwarding, dynamic command execution, or unsafe terminal text.
- Update Markdown docs when decisions or operations change. Separate future
  ideas from implemented behavior and record verification honestly.
