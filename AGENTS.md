# 10and30.xyz

This branch contains the static month-by-month artwork archive. A local Python
pipeline compiles monthly notes into public WebP assets and a manifest. The
browser serves the checked-in bundle from [dist](dist/).

## Before planning

Read the [architecture and change map](docs/architecture.md), the AGENTS.md for
each module you will touch, and run `scripts/doc-staleness.sh`.

- [Pipeline](pipeline/AGENTS.md)
- [Static frontend](site/AGENTS.md)
- [Style templates](styles/AGENTS.md)
- [Design decisions](docs/decisions/)
- [Owner workflow](README.md) for credentialed compilation, curation, and scheduling

## Commands

Use Python 3.11, Node.js, Bash, Git, and Make. The [check workflow](.github/workflows/check.yml)
uses Python 3.11 and Node.js 22. Run commands from the worktree root.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
make check
```

`make check` runs Ruff and browser JavaScript/shell syntax checks, mypy for
Python, an offline pipeline smoke test with synthetic notes, and relative
Markdown link checks. Use `make lint`, `make types`, `make test`, or
`make docs-links` for an individual check. See the
[initial check findings](docs/check-baseline.md) for the existing exceptions.

Serve the checked-in output for frontend work.

```sh
.venv/bin/python -m http.server 8765 --bind 127.0.0.1 --directory dist
```

Open [the local preview](http://127.0.0.1:8765/). For a frontend-only change
that should be published, copy the changed runtime file to its corresponding
path in `dist/`. Use the packer for asset or manifest changes. A pack rebuilds
the manifest and sprites from the worktree's private candidate cache. Smoke-test
a pack in a temporary checkout if you lack the complete cache.

## Hard rules

- Keep raw notes in the external notes repository. Keep credentials and private
  paths in local env files, and keep briefs, candidates, cache, and the review
  sheet out of Git and the deployed bundle.
- Keep the deployed site static. Keep live Gemini calls in the local pipeline.
- Audit publication output with `.venv/bin/python pipeline/pack.py --audit-only`.
  For publishing artwork, configure the notes source so the audit can compare
  against the actual note text. The offline smoke test uses synthetic notes.

## Parallel work

- One agent, one worktree, one branch. Never work in the main checkout.
- Start from the latest remote default branch and refresh from it again before
  handoff. Confirm the intended base with the task owner if the default branch
  lacks the project you are assigned. GitHub's `main` is the older Next.js/Amplify
  project. The Pages archive is on `tyg/new`, so use the latest `origin/tyg/new`
  for work on this archive when that is the assigned base.
- Stay within the paths your task assigns. Coordinate edits to shared files
  before starting them.
- Do not run `git stash`, `git gc`, or `git worktree prune`. Worktrees share
  one Git directory.
- Conflict-prone files include [config.yaml](config.yaml),
  [requirements.txt](requirements.txt), [requirements-dev.txt](requirements-dev.txt),
  [the style registry](pipeline/generate.py) (`DEFAULT_STYLE_ORDER`),
  [the track groups](site/app.js), [the manifest](dist/manifest.json), and
  [the Pages workflow](.github/workflows/deploy-pages.yml). Coordinate
  corresponding `site/` and `dist/` changes and shared sprite updates.

## Documentation rules

- Update docs in the same code change when you change a module boundary, public
  interface, data flow, dependency, or command. Otherwise leave them alone.
- If a doc contradicts code, check the intended behavior. Fix the doc when it
  is stale, and report it if the code appears wrong.
- Edit or delete stale text in place. Git history covers chronological updates.
- Record significant design choices in [docs/decisions](docs/decisions/) using
  the [template](docs/decisions/template.md). Ground statements in code,
  configuration, or history. Mark unverified details as `TODO(verify): ...`.
