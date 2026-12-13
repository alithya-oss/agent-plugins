#!/usr/bin/env bash
# sync-aws-toolkit-skills.sh — Refresh the aws-cloud-operator skills from the Agent Toolkit for AWS.
#
# Requirements: AWS CLI >= 2.35.0 (provides `aws agent-toolkit`). The skill catalog is
# public, so no AWS credentials are needed (requests are sent unsigned).
#
# Usage:
#   ./scripts/sync-aws-toolkit-skills.sh            # sync
#   ./scripts/sync-aws-toolkit-skills.sh --dry-run  # install to a scratch dir and report, do not write
#
# Skills are listed in plugins/aws-cloud-operator/aws-toolkit-skills.txt.
# Skills in ./skills that are not in the list are removed.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PLUGIN_DIR="$REPO_ROOT/plugins/aws-cloud-operator"
SKILLS_DIR="$PLUGIN_DIR/skills"
LIST_FILE="$PLUGIN_DIR/aws-toolkit-skills.txt"
DRY_RUN=false
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=true

# Install into a scratch HOME so the runner's or developer's own agent config is untouched.
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
mkdir -p "$SCRATCH/.kiro"
export HOME="$SCRATCH"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

mapfile -t SKILLS < <(grep -v '^[[:space:]]*\(#\|$\)' "$LIST_FILE")

for skill in "${SKILLS[@]}"; do
  aws agent-toolkit add-skill --skill-name "$skill" --agent kiro --no-sign-request
done

STAGE="$SCRATCH/stage"
mkdir -p "$STAGE"
for skill in "${SKILLS[@]}"; do
  cp -R "$SCRATCH/.kiro/skills/$skill" "$STAGE/$skill"
done

if $DRY_RUN; then
  diff -rq "$SKILLS_DIR" "$STAGE" || true
  echo "Dry run: no files written."
  exit 0
fi

mkdir -p "$SKILLS_DIR"
rsync -a --delete "$STAGE/" "$SKILLS_DIR/"
echo "Synced ${#SKILLS[@]} skills into $SKILLS_DIR"
