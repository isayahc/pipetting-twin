#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v wasm-pack >/dev/null 2>&1; then
  echo "wasm-pack is required. Install with: cargo install wasm-pack"
  exit 1
fi

wasm-pack build --target web --out-dir www/pkg

cd www
python3 -m http.server 8080
