#!/bin/bash
# Start next_pages.sh for the night, checked first and by itself in the background.
# usage: bash build/audit/overnight.sh FIRST LAST [check]      "check" only looks whether everything is ready
# KRAKEN=r7 bash build/audit/overnight.sh ...: with kraken r7 (see next_pages.sh)
# The terminal may be closed afterwards. The computer is kept from going to sleep until it ends.
# How it is getting on: tail ~/next-pages.log      To stop: systemctl --user stop next-pages.scope   (what is done is kept)
set -euo pipefail
cd "$(dirname "$0")/../.."
[ $# -ge 2 ] || { echo "usage: bash build/audit/overnight.sh FIRST LAST [check]"; exit 1; }
first=$1; last=$2; J=${JASTROW_HOME:-$HOME/jastrow}; log=$HOME/next-pages.log
no() { echo "NOT STARTED: $*"; exit 1; }
if systemctl --user is-active --quiet next-pages.scope; then no "it is running already. See: tail $log"; fi
[ -z "$(git status --porcelain --untracked-files=no)" ] || no "there are uncommitted changes in $PWD"
[ "$(git branch --show-current)" = line-ends ] || git switch -q line-ends || no "could not switch to the branch line-ends"
[ "$(df --output=avail -BG "$J" | tail -1 | tr -dc 0-9)" -ge 10 ] || no "less than 10 GB free on the disk"
git ls-remote --heads origin main >/dev/null 2>&1 || no "GitHub does not answer: check the internet connection"
git -C "$J/Jastrow-Notes" push -q --dry-run origin main >/dev/null 2>&1 || echo "note: could not try sending to Jastrow-Notes; if the last step fails, run this again"
for a in /sys/class/power_supply/A*/online; do [ -e "$a" ] && [ "$(cat "$a")" = 0 ] && no "the computer is not plugged in"; done
K=${KRAKEN:-r6}; if [ "$K" != r6 ]; then
  W=$(python3 -c "import sys; sys.path.insert(0,'build'); import paths; print(paths.WORK)")
  for h in even odd; do ls "$W/kraken/$K/model_$h"/best_*.safetensors >/dev/null 2>&1 || no "kraken $K is not trained yet ($h)"; done; fi
if systemctl --user is-active --quiet train-r7.scope; then no "the training is still running. Let it finish first: tail ~/train-r7.log"; fi
[ "${3:-}" = check ] && { echo "Ready: pp. $first-$last."; exit 0; }
# at low priority, and capped as the November runs were
nohup setsid systemd-inhibit --what=idle:sleep:handle-lid-switch --who=Jastrow --why="reading pp. $first-$last" \
  systemd-run --user --scope -q --unit=next-pages -p CPUQuota=1200% -p MemoryHigh=9G -p MemoryMax=10G -p MemorySwapMax=0 \
  nice -n 19 bash build/audit/next_pages.sh "$first" "$last" > "$log" 2>&1 < /dev/null &
for _ in $(seq 30); do sleep 1; grep -q "1. cutting" "$log" && break; done
if grep -q "1. cutting" "$log" && systemctl --user is-active --quiet next-pages.scope; then
  echo "Started: pp. $first-$last. You can close this window; leave the computer on and plugged in."
else echo "It did NOT start properly. The log says:"; tail -5 "$log"; exit 1; fi
