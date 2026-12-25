#!/usr/bin/env bash
# Builds EffectCraft's command-line engine from source at the pinned commit, with Saymotion's security updates.
# Usage: scripts/install_engine.sh [--dir ~/.saymotion/engine] [--with-app]
set -euo pipefail
cd "$(dirname "$0")"
source ./engine.env
DIR="${HOME}/.saymotion/engine"; APP=0
while [ $# -gt 0 ]; do case "$1" in --dir) DIR="$2"; shift 2;; --with-app) APP=1; shift;; *) echo "unknown option $1"; exit 2;; esac; done
command -v cargo >/dev/null || { echo "Install Rust first: https://rustup.rs (1.95 or newer)"; exit 1; }
mkdir -p "$DIR"
if [ ! -d "$DIR/effectcraft/.git" ]; then git clone --filter=blob:none "$EFFECTCRAFT_REPO" "$DIR/effectcraft"; fi
cd "$DIR/effectcraft"
git fetch --quiet origin "$EFFECTCRAFT_COMMIT" && git checkout --quiet --force "$EFFECTCRAFT_COMMIT"
for c in $SECURITY_UPDATES; do cargo update --quiet -p "$c"; done
echo "Building effectcraft-cli (the first build takes a while)…"
cargo build --release -p effectcraft-cli
[ "$APP" = 1 ] && cargo build --release -p effectcraft
echo
echo "Done. Engine: $DIR/effectcraft/target/release/effectcraft-cli"
echo "Saymotion finds it there automatically."
