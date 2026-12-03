#!/usr/bin/env bash
# Pull latest from the private demo remote and refresh the hosted map.
set -euo pipefail

ROOT="/home/ubuntu/CE-397_Course_Project"
LOG_DIR="$ROOT/output"
LOG="$LOG_DIR/deploy.log"
REMOTE="${DEMO_REMOTE:-demo}"
BRANCH="${DEMO_BRANCH:-main}"

mkdir -p "$LOG_DIR"
exec >>"$LOG" 2>&1
echo "===== $(date -u +%Y-%m-%dT%H:%M:%SZ) deploy start ====="

cd "$ROOT"

# Keep local edits from blocking auto-deploy of the hosted demo.
git fetch "$REMOTE" "$BRANCH"
git checkout -B "$BRANCH" "$REMOTE/$BRANCH"

# Refresh interactive pack + single-file page when sources/results exist.
if [[ -f output/grid_map.json ]]; then
  python3 source/build_demo_pack.py || echo "build_demo_pack warning (continuing)"
fi

if [[ -f package.json ]]; then
  if [[ ! -d node_modules ]]; then
    npm ci
  fi
  npm run build
  python3 source/inject_demo_page.py
fi

# Ensure public site symlink stays pointed at the built page.
mkdir -p /home/ubuntu/lucasruda-site/ce397-demo
ln -sfn "$ROOT/output/grid_map.html" /home/ubuntu/lucasruda-site/ce397-demo/index.html

echo "deploy ok → https://lucasruda.works/ce397-demo/"
echo "===== $(date -u +%Y-%m-%dT%H:%M:%SZ) deploy end ====="
