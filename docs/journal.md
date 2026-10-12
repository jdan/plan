# Implementation journal

## 2026-10-12 — first version

### Intent

Inspired by John Carmack's .plan: a small public text surface, kept deliberately
easy to write and publish. Establish the project at `/Users/jdan/Projects/plan`,
keep detailed Markdown notes, and leave room for playful features later.

### Decisions

1. One `plan.txt` source file, not a CMS or daily-post build system.
2. Private Git history; explicit push to main publishes current text.
3. Direct Git-over-SSH to existing Hetzner; GitHub/CI is not required.
4. Separate content publication from executable deployment.
5. A dedicated small Python server rather than the operating system's fingerd.
6. Initially use `plan.jordanscales.com` because the apex is Netlify-hosted.
7. Preferred query: `finger @plan.jordanscales.com`, avoiding the awkward
   repeated `plan@plan`. `plan` and `me` remain optional named aliases.
8. No HTTP/HTTPS endpoint in this first version. Adding one later should reuse
   the same published text rather than create a second writing workflow.
9. Initial public content is a clearly marked placeholder, not invented personal
   projects or statements attributed to Jordan.

### Verification

See the deployment result added below after actual installation and testing.
The test suite covers text validation, malformed and forwarded requests, blank
and named requests, connection close/timeout/concurrency bounds, content refresh,
atomic publication, private-repository Git hooks, rejected invalid pushes,
rejected branch deletion, rejected symlinks, and not executing pushed code.

### Possible later additions (not commitments)

- Mirror current text over HTTPS / a terminal-friendly web page.
- A Raycast "edit plan" or "publish plan" command.
- A private offsite Git mirror.
- A public archive with an explicit opt-in policy separate from private history.
- ASCII art, project links, or an intentionally tiny "now" header.
- A dedicated publishing SSH key, separate from administrative access.
- Per-address connection limits if observed traffic warrants them.

Keep the public text pleasant and the publishing workflow boring.
