#!/usr/bin/env bash
# Invite 1–2 people to edit only this course-project repo (not your other GitHub repos).
#
# Usage:
#   ./tools/invite_editors.sh githubuser1 githubuser2
#
# GitHub's API needs usernames. If you only have emails, either:
#   1) Ask them for their GitHub username, then re-run this script, or
#   2) Open the link printed below and invite by email in the web UI.
#
# Repo defaults to the private mirror you control:
#   bigenvironmentguy/CE-397_Course_Project

set -euo pipefail

REPO="${DEMO_REPO:-bigenvironmentguy/CE-397_Course_Project}"
SETTINGS_URL="https://github.com/${REPO}/settings/access"

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 <github-username> [second-github-username]"
  echo "Optional: DEMO_REPO=owner/name $0 ..."
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI is not logged in. Run: gh auth login"
  exit 1
fi

echo "Target repo: $REPO"
echo "Web invite-by-email (if needed): $SETTINGS_URL"
echo

for who in "$@"; do
  if [[ "$who" == *@* ]]; then
    echo "Email given ($who): API cannot invite by email."
    echo "  → Open $SETTINGS_URL → Add people → paste $who"
    continue
  fi
  echo "Inviting @$who (push)..."
  gh api --method PUT "repos/${REPO}/collaborators/${who}" -f permission=push >/dev/null
  echo "  invited @$who (they get an email from GitHub)"
done

echo
echo "They can edit the demo with:"
echo "  git clone git@github.com:${REPO}.git"
echo "  # HTML/map: web/grid_map/  + rebuild: npm run build && python source/inject_demo_page.py"
echo "  # Simulation: ERCOT-24h-Optimization/"
echo
echo "Or on the Oracle server (SSH): /home/ubuntu/CE-397_Course_Project"
echo "Access is only this repository — not your whole GitHub account or the whole server."
