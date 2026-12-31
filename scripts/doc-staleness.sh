#!/usr/bin/env bash
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

report() {
  local doc=$1 last commits
  shift
  printf '\n%s\n' "$doc"
  last=$(git log -1 --format=%H HEAD -- "$doc")
  if [[ -z "$last" ]]; then
    printf '  No committed version of this doc on the current branch.\n'
    return
  fi
  commits=$(git log --full-history --simplify-merges --format='  %h %s' "$last..HEAD" -- "$@")
  if [[ -n "$commits" ]]; then
    printf '%s\n' "$commits"
  else
    printf '  No covered code commits since the last doc update.\n'
  fi
}

archive_sources=(pipeline site styles config.yaml requirements.txt .github/workflows/deploy-pages.yml)
check_sources=(scripts tests Makefile pyproject.toml requirements-dev.txt .github/workflows/check.yml)

while IFS= read -r -d '' doc; do
  [[ -f "$doc" ]] || continue
  case "$doc" in
    AGENTS.md)
      report "$doc" "${archive_sources[@]}" "${check_sources[@]}" .gitignore ':(exclude,glob)**/*.md'
      ;;
    docs/architecture.md)
      report "$doc" "${archive_sources[@]}" "${check_sources[@]}" ':(exclude,glob)**/*.md'
      ;;
    pipeline/AGENTS.md)
      report "$doc" pipeline config.yaml requirements.txt ':(exclude,glob)**/*.md'
      ;;
    site/AGENTS.md)
      report "$doc" site pipeline/pack.py ':(exclude,glob)**/*.md'
      ;;
    styles/AGENTS.md)
      report "$doc" styles config.yaml pipeline/generate.py pipeline/pack.py site/app.js ':(exclude,glob)**/*.md'
      ;;
    */AGENTS.md)
      report "$doc" "${doc%/*}" ':(exclude,glob)**/*.md'
      ;;
  esac
done < <(git ls-files -z --cached --others --exclude-standard --deduplicate -- ':(glob)**/AGENTS.md' docs/architecture.md)
