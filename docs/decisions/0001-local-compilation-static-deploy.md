# Compile locally and deploy static output

## Context

The [project plan](../../plan.md) calls for keeping raw notes and intermediate
briefs out of the public repository and for a static, low-maintenance archive.
Commit `e32132c` implements the local compiler and GitHub Pages workflow.

## Decision

Compile from an external private notes directory. Store briefs and candidate
images in the ignored local cache. Publish the compiled web bundle from
[dist](../../dist/) through [GitHub Actions](../../.github/workflows/deploy-pages.yml).

## Consequences

GitHub Pages needs the committed public bundle. Credentialed compilation and
curation happen locally. Changes to the public asset or manifest contract
span the [packer](../../pipeline/pack.py) and the [browser](../../site/app.js).
