#!/bin/bash
# Send what a Claude chat needs from this computer to Jastrow-Notes (private), branch "scans", kept apart from main:
#   scans/        the pages as black-and-white images (pack_pages.py)
#   readings/     every line's readings (pack_lines.py)
#   from-work/    the training scripts, the models' names and scores (no models)
# usage: bash build/audit/send_to_notes.sh FIRST LAST          safe to run again; changes nothing in work/
set -euo pipefail
cd "$(dirname "$0")/../.."
[ $# = 2 ] || { echo "usage: bash build/audit/send_to_notes.sh FIRST LAST"; exit 1; }
first=$1; last=$2
J=${JASTROW_HOME:-$HOME/jastrow}
W=$(python3 -c "import sys; sys.path.insert(0,'build'); import paths; print(paths.WORK)")
url=$(git -C "$J/Jastrow-Notes" remote get-url origin)
S=$J/notes-scans
if [ ! -d "$S/.git" ]; then
  if git ls-remote --exit-code --heads "$url" scans >/dev/null; then git clone -q --single-branch -b scans "$url" "$S"
  else rc=$?; [ $rc = 2 ] || { echo "GitHub did not answer; try again."; exit 1; }
       git init -q "$S"; git -C "$S" symbolic-ref HEAD refs/heads/scans; git -C "$S" remote add origin "$url"; fi
elif git ls-remote --exit-code --heads "$url" scans >/dev/null; then git -C "$S" pull -q --rebase origin scans; fi
source "$J/kraken-venv/bin/activate"
mkdir -p "$S/readings" "$S/from-work"
python3 build/audit/pack_pages.py --pages "$first-$last" --out "$S/scans"
python3 build/audit/pack_lines.py --pages "$first-$last" --out "$S/readings/lines-$first-$last.json.gz"
# the scripts that trained and read with r6 (never in the repository), and which model is which
cp "$W"/kraken/*.sh "$W"/kraken/*.py "$S/from-work/" 2>/dev/null || true
cp "$W"/kraken/r6_*.json "$S/from-work/" 2>/dev/null || true
{ for m in "$W"/kraken/eval/*/model.json; do [ -e "$m" ] && echo "$(basename "$(dirname "$m")"): $(cat "$m")"; done
  echo; ls -d "$W"/audit/lines/*/ ; echo; ls "$W/ocrtrain/models" 2>/dev/null; echo; kraken --version 2>/dev/null; } > "$S/from-work/models.txt" || true
for l in "$W"/kraken/*.log; do [ -e "$l" ] && tail -n 60 "$l" > "$S/from-work/$(basename "$l").tail.txt"; done
cd "$S"
git add -A
if git diff --cached --quiet; then echo "Nothing new to send."
else git -c user.name="${GIT_NAME:-$(git -C "$J/Jastrow-Notes" config user.name || echo jastrow)}" \
         -c user.email="${GIT_EMAIL:-$(git -C "$J/Jastrow-Notes" config user.email || echo jastrow@localhost)}" \
         commit -qm "From the computer: pp. $first-$last"; fi
# fifty pages at a time would still be one push; it can take a few minutes
git push -q origin scans && echo "Sent: pp. $first-$last (branch scans of Jastrow-Notes)."
