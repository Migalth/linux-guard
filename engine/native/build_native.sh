#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/liblgfast.so"
CC="${CC:-cc}"
if ! command -v "$CC" >/dev/null 2>&1; then
  echo "Compilador C não encontrado; aceleração nativa ficará desativada." >&2
  exit 0
fi
ARCH="$(uname -m)"
if [[ "$ARCH" == "x86_64" ]] && command -v nasm >/dev/null 2>&1; then
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  nasm -f elf64 "$HERE/fast_scan.asm" -o "$TMP/fast_scan.o"
  "$CC" -O3 -fPIC -shared -DLG_USE_ASM "$HERE/fast_scan.c" "$TMP/fast_scan.o" -o "$OUT"
  echo "Biblioteca nativa compilada com Assembly x86_64: $OUT"
else
  "$CC" -O3 -fPIC -shared "$HERE/fast_scan.c" -o "$OUT"
  echo "Biblioteca nativa compilada com fallback C: $OUT"
fi
