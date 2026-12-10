#!/bin/sh
# Build and kernel-check everything: `lake build` elaborates every generated module, and every
# `by decide +kernel` theorem in NlLaw/C is checked by the Lean kernel.
# Two parallel jobs (LEAN_NUM_THREADS bounds Lake's job pool; Lake 5 has no -j). Where a
# systemd user session exists, the build also runs under a hard memory cap, because the
# author's machine is shared.
# Usage: sh tools/build.sh [memory-cap, default 9G] [lake build targets...]
cd "$(dirname "$0")/.." || exit 1
CAP="${1:-9G}"
[ $# -gt 0 ] && shift
export PATH="$HOME/.elan/bin:$PATH"
export LEAN_NUM_THREADS="${LEAN_NUM_THREADS:-2}"
set -- lake build "$@"
[ -x /usr/bin/time ] && set -- /usr/bin/time -v "$@"
if command -v systemd-run >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  exec systemd-run --user --scope --quiet -p MemoryMax="$CAP" -p MemorySwapMax=0 \
    env LEAN_NUM_THREADS="$LEAN_NUM_THREADS" "$@"
fi
exec "$@"
