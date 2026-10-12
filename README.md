# plan

A tiny public workbench for Jordan Scales. One text file, private Git history,
explicit push-to-publish. Python standard library only: no dependencies, database,
CMS, or build step.

```text
finger @plan.jordanscales.com
```

Named queries `plan` and `me` also work. A blank query returns the same public
plan, not a list of system accounts. This is a dedicated publishing service, not
the operating system's fingerd.

## Write and publish

Edit `plan.txt` in this repository, then:

```sh
git add plan.txt
git commit -m "Update plan"
git push
```

Saving or committing alone does **not** publish. A successful push of `main` to
the `publish` remote validates the committed file and replaces the live copy
atomically. Readers see the new text immediately; the service doesn't restart.
Look for `Published plan.txt` in the push output. A push can be accepted even if
the subsequent publish step fails: see [operations](docs/operations.md) for repair.

The initial text is intentionally a placeholder; replace it when you're ready.
The repository is not on GitHub and is accessible only with the publishing SSH
key. Only `plan.txt` is served; docs and Git history are not public endpoints.

## Another computer

With the authorized SSH key and your `hetzner` SSH alias configured:

```sh
git clone ssh://plan-git@hetzner/srv/plan/repo.git plan
cd plan
git pull --ff-only
```

Pull before editing on a different machine. Clones call the remote `origin`, so
plain `git push` still works. This machine calls it `publish`.

## Develop locally

Requires Python 3.10+ and Git; macOS or Linux.

```sh
python3 -m unittest discover -s tests -v
python3 server.py
# In another terminal (local development uses port 7979):
printf 'plan\r\n' | nc 127.0.0.1 7979
```

Content pushes **never deploy executable code**. Server changes need a separate,
deliberate administrative deployment; see [operations](docs/operations.md).

## Notes

- [Writing and publishing](docs/writing.md)
- [Architecture and security](docs/architecture.md)
- [Deployment, recovery, and removal](docs/operations.md)
- [Implementation journal and future ideas](docs/journal.md)
