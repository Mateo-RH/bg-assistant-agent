#!/usr/bin/env bash
# Builds the Lambda package directory at build/lambda/ (zipped by Terraform).
# Installs Linux wheels for the Lambda runtime regardless of the host OS.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/build/lambda"
ARCH="${LAMBDA_ARCH:-arm64}"   # arm64 | x86_64 — must match var.architecture
PY_VERSION="$(cat "$ROOT/.python-version")"

case "$ARCH" in
  arm64)  PLATFORM="aarch64-manylinux2014" ;;
  x86_64) PLATFORM="x86_64-manylinux2014" ;;
  *) echo "unsupported LAMBDA_ARCH: $ARCH" >&2; exit 1 ;;
esac

rm -rf "$OUT"
mkdir -p "$OUT"

cd "$ROOT"
uv export --frozen --no-dev --no-hashes --no-emit-project -o "$ROOT/build/requirements.txt" >/dev/null
uv pip install \
  --quiet \
  --requirement "$ROOT/build/requirements.txt" \
  --target "$OUT" \
  --python-platform "$PLATFORM" \
  --python-version "$PY_VERSION" \
  --only-binary :all:

cp -R "$ROOT/app" "$OUT/app"
find "$OUT" -type d -name __pycache__ -prune -exec rm -rf {} +

echo "Built $OUT ($(du -sh "$OUT" | cut -f1))"
