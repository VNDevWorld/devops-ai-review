#!/usr/bin/env bash
# Set DEEPSEEK_API_KEY as a repository-level Actions secret for private repos.
#
# GitHub Free does not make organization secrets available to private
# repositories, so each private repository needs its own secret. On GitHub
# Team/Enterprise you can use an organization secret instead.
#
# Usage:
#   export DEEPSEEK_API_KEY="sk-..."   # optional; the script prompts if unset
#   ./scripts/set_repo_secrets.sh VNDevWorld
#   ./scripts/set_repo_secrets.sh VNDevWorld --yes
set -euo pipefail

ORG="${1:-VNDevWorld}"
ASSUME_YES="${2:-}"
SECRET_NAME="DEEPSEEK_API_KEY"

if ! command -v gh >/dev/null 2>&1; then
  echo "GitHub CLI (gh) is not installed. Install it with: brew install gh" >&2
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "Not logged in to GitHub. Run: gh auth login" >&2
  exit 1
fi

if [[ -z "${DEEPSEEK_API_KEY:-}" ]]; then
  read -rsp "${SECRET_NAME}: " DEEPSEEK_API_KEY
  echo
fi

repos="$(
  gh repo list "$ORG" --limit 1000 \
    --json name,isPrivate,isArchived,viewerPermission \
    --jq '.[] | select(.isPrivate and (.isArchived | not) and .viewerPermission == "ADMIN") | .name'
)"

if [[ -z "$repos" ]]; then
  echo "No private repo with ADMIN permission found in $ORG." >&2
  exit 1
fi

repo_count="$(printf '%s\n' "$repos" | wc -l | tr -d ' ')"
echo "Will set secret $SECRET_NAME for $repo_count private repo(s) in $ORG:"
printf '%s\n' "$repos" | sed 's/^/  - /'

if [[ "$ASSUME_YES" != "--yes" ]]; then
  read -rp "Continue? [y/N] " answer
  if [[ "$answer" != "y" && "$answer" != "Y" ]]; then
    echo "Cancelled."
    exit 0
  fi
fi

success=0
failed=0
while IFS= read -r repo; do
  [[ -z "$repo" ]] && continue
  echo "→ $ORG/$repo"
  if printf '%s' "$DEEPSEEK_API_KEY" | gh secret set "$SECRET_NAME" --repo "$ORG/$repo"; then
    success=$((success + 1))
  else
    failed=$((failed + 1))
    echo "  ERROR: could not set it for $ORG/$repo" >&2
  fi
done <<< "$repos"

unset DEEPSEEK_API_KEY
echo "Done: $success succeeded, $failed failed."
if [[ "$failed" -gt 0 ]]; then
  exit 1
fi
