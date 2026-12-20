#!/usr/bin/env bash
# Publish Proof (+ demo repo) to GitHub.
#   usage: scripts/publish.sh [repo-name] [demo-repo-name]
#   defaults: pixelproof  pixelproof-demo-app
set -euo pipefail
REPO="${1:-pixelproof}"
DEMO_REPO="${2:-pixelproof-demo-app}"

say() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }

cd "$(dirname "$0")/.."
PROOF_DIR="$(pwd)"
DEMO_DIR="$(dirname "$PROOF_DIR")/proof-demo-app"

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "not a git repository"; exit 1
fi

say "1/4  Proof → github.com/<you>/$REPO"
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  gh repo create "$REPO" --public --source="$PROOF_DIR" --remote=origin --push
  gh repo edit "$REPO" --description "Proof — the PR reviewer that runs your code and sees it. Nebius Token Factory + Nemotron 3.5 Super VL" || true
else
  cat <<EOF
  gh CLI not available — run manually:
    git remote add origin git@github.com:<you>/$REPO.git
    git push -u origin main
  Then on github.com create a PUBLIC repo named '$REPO' and paste:
    - description: Proof — the PR reviewer that runs your code and sees it
    - topics: ai, code-review, nebius, nemotron, mcp-free, vision
    - About → license: MPL-2.0  (LICENSE file is at the root; GitHub detects it automatically)
EOF
fi

say "2/4  demo app → github.com/<you>/$DEMO_REPO"
if [ -d "$DEMO_DIR/.git" ]; then
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh repo create "$DEMO_REPO" --public --source="$DEMO_DIR" --remote=origin --push
  else
    cat <<EOF
    cd $DEMO_DIR
    git remote add origin git@github.com:<you>/$DEMO_REPO.git
    git push -u origin main
    git push origin fix/mobile-nav
EOF
  fi
else
  echo "  demo repo not found at $DEMO_DIR — clone it first"
fi

say "3/4  open the demo PR (for the posted-review screenshot)"
cat <<EOF
  open https://github.com/<you>/$DEMO_REPO/compare/main...fix/mobile-nav
  → 'Proof review' lands there once $REPO has NEBIUS_API_KEY as a secret
    and .github/workflows/proof.yml is copied into the demo repo
EOF

say "4/4  next steps"
cat <<EOF
  • GitHub Actions deploys landing/ to Pages; set Settings → Pages → Source: GitHub Actions
  • Copy .github/workflows/proof.yml + examples/proof.toml into $DEMO_REPO
  • Add Actions secrets: NEBIUS_API_KEY, TAVILY_API_KEY (optional)
  • Record the demo video from docs/demo-script.md
EOF
