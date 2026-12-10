#!/bin/sh
# Full pipeline after the fetch: parse -> textual -> emit -> README -> build. Logs to logs/.
# Stops if free disk is under 20 GB.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
# Optional phone/desktop notification if a `notify` command exists on this machine.
alert() { command -v notify >/dev/null 2>&1 && notify -t "lean-dutch-law" "$@"; true; }
log() { echo "[$(date +%T)] $*"; }
free_gb() { df -BG --output=avail / | tail -1 | tr -dc 0-9; }
check_disk() { if [ "$(free_gb)" -lt 20 ]; then log "STOP: only $(free_gb) GB free"; alert -p high "stopped: disk under 20G"; exit 3; fi; }
while pgrep -f "^python3 -I tools/fetch.py get" >/dev/null; do sleep 60; done
log "fetch done: $(find .cache/xml -mindepth 1 -maxdepth 1 | wc -l) ids cached; $(du -sh .cache/xml | cut -f1); disk free $(free_gb)G"
check_disk
log "parse";   /usr/bin/time -f "parse %e s %M KB"   python3 -I tools/generate.py parse || exit 1
log "textual"; /usr/bin/time -f "textual %e s %M KB" python3 -I tools/textual.py > logs/textual.log || exit 1
log "emit";    /usr/bin/time -f "emit %e s %M KB"    python3 -I tools/generate.py emit > logs/emit.log || exit 1
python3 -I tools/render_readme.py
log "lean sources: $(du -sh NlLaw | cut -f1); disk free $(free_gb)G"
check_disk
log "build"
sh tools/build.sh > logs/build-full.log 2>&1
rc=$?
log "build exit $rc; disk free $(free_gb)G; .lake $(du -sh .lake | cut -f1)"
grep -iE "error|Build completed|Elapsed|Maximum resident" logs/build-full.log | tail -5
alert "full build finished (exit $rc)"
exit $rc
