#!/bin/bash
# The next pages, from the scan to every line's readings, then sent to Jastrow-Notes (send_to_notes.sh).
#   1. kraken cuts each page into lines            kraken_mccatmus.xml
#      and lines cut off on the left are made whole  widen_lines.py (the first cut is kept: kraken_mccatmus.cut.xml)
#   2. kraken r6 reads them                        kraken_r6.xml       (odd pages by the even model and the reverse)
#   3. Tesseract r6 reads them                     tess_line_r6.json
#   4. the site's text is laid beside each line    work/audit/lines/bFIRST-LAST/  (a hundred pages in each)
#   5. everything is sent
# usage: bash build/audit/next_pages.sh FIRST LAST
# What is done is kept: if it stops, run the same command again and it goes on from there.
# KRAKEN=r7 bash build/audit/next_pages.sh ... : kraken r7 reads them instead (train_r7.sh), once its scores are better than
# r6's. The files and the reader keep the name kraken_r6, for all that comes after; the page's kraken_r6.model says which it was.
# If it can't tell which files the r6 models are, give them: K_EVEN=/path K_ODD=/path bash build/audit/next_pages.sh ...
set -euo pipefail
cd "$(dirname "$0")/../.."
[ $# = 2 ] || { echo "usage: bash build/audit/next_pages.sh FIRST LAST"; exit 1; }
first=$1; last=$2; jobs=${JOBS:-3}
J=${JASTROW_HOME:-$HOME/jastrow}
W=$(python3 -c "import sys; sys.path.insert(0,'build'); import paths; print(paths.WORK)")
P=$W/audit/pages
SEG=${SEG_MODEL:-$HOME/.local/share/htrmopo/78d7d26e-50b3-55f8-b839-c7a882ea2053/McCATMuS_nfd_nofix_V1.mlmodel}
say() { echo "=== $(date '+%H:%M')  $*"; }

# which files are the r6 models: as kraken_eval.py noted them when it read or scored with them
find_model() { python3 - "$W" "$1" <<'PY'
import glob, json, os, sys
w, half = sys.argv[1:]
got = set()
for f in glob.glob(os.path.join(w, "kraken", "eval", "*", "model.json")):
    m = json.load(open(f))["model"]
    # by the model's own folder (model_even, model_odd): the names under eval/ can say which PAGES were read instead
    if "/r6/" in m and os.path.basename(os.path.dirname(m)) == "model_" + half and os.path.exists(m): got.add(os.path.realpath(m))
if len(got) != 1:
    sys.stderr.write("r6 %s model: %s\n" % (half, "not found" if not got else "more than one:\n  " + "\n  ".join(sorted(got))))
    sys.exit(1)
print(got.pop())
PY
}
KRAKEN=${KRAKEN:-r6}
if [ "$KRAKEN" != r6 ]; then                                         # a later training: its folder holds one finished model a half
  for h in even odd; do set -- "$W/kraken/$KRAKEN/model_$h"/best_*.safetensors
    [ $# = 1 ] && [ -e "$1" ] || { echo "kraken $KRAKEN: no finished model, or more than one, in $W/kraken/$KRAKEN/model_$h"; exit 1; }
    if [ $h = even ]; then K_EVEN=${K_EVEN:-$1}; else K_ODD=${K_ODD:-$1}; fi; done; set -- "$first" "$last"; fi
K_EVEN=${K_EVEN:-$(find_model even)} || { echo "Give the model: K_EVEN=/path bash $0 $first $last"; exit 1; }
K_ODD=${K_ODD:-$(find_model odd)} || { echo "Give the model: K_ODD=/path bash $0 $first $last"; exit 1; }
for f in "$K_EVEN" "$K_ODD" "$SEG" "$W/ocrtrain/models/jline_even_eng_r6.traineddata" "$W/ocrtrain/models/jline_odd_eng_r6.traineddata"; do
  [ -e "$f" ] || { echo "Not found: $f"; exit 1; }; done
say "kraken $KRAKEN even: $K_EVEN"; say "kraken $KRAKEN odd:  $K_ODD"

pages=(); skipped=()
for p in $(seq "$first" "$last"); do d=$(printf '%s/p%04d' "$P" "$p")
  if [ -e "$d/page.png" ] && [ -e "$d/scan.json" ]; then pages+=("$p"); else skipped+=("$p"); fi; done
[ ${#pages[@]} -gt 0 ] || { echo "No page images for pp. $first-$last in $P (audit.py makes them)."; exit 1; }
[ ${#skipped[@]} = 0 ] || say "no image from the audit, left out: ${skipped[*]}"

source "$J/kraken-venv/bin/activate"
say "1. cutting ${#pages[@]} pages into lines"
seg() { d=$(printf '%s/p%04d' "$1" "$3"); [ -e "$d/kraken_mccatmus.xml" ] && exit 0
  kraken --threads 3 -x -i "$d/page.png" "$d/seg.part" segment -bl ocr -m "$2" > "$d/seg.log" 2>&1 \
    && mv "$d/seg.part" "$d/kraken_mccatmus.xml" && rm -f "$d/seg.log" && echo "p. $3 cut" || echo "p. $3 FAILED, see $d/seg.log"; }
export -f seg
printf '%s\n' "${pages[@]}" | nice xargs -P "$jobs" -I{} bash -c 'seg "$@"' _ "$P" "$SEG" {}

# a headword that hangs out to the left loses its last letters in the cutting; a page this fails on goes on as it was cut
say "1b. lines cut off on the left made whole"
nice python3 build/audit/widen_lines.py --pages "$first-$last" || say "NOT widened: the pages go on as they were cut"

say "2. kraken $KRAKEN reads them"
rd() { d=$(printf '%s/p%04d' "$1" "$4"); [ -e "$d/kraken_mccatmus.xml" ] || exit 0; [ -e "$d/kraken_r6.xml" ] && exit 0
  if [ $(($4 % 2)) = 1 ]; then m=$2; h=even; else m=$3; h=odd; fi
  python3 build/audit/kraken_eval.py read --model "$m" --name "r6_next_$h" --pages "$4" --into kraken_r6.part.xml --threads 3 \
    && mv "$d/kraken_r6.part.xml" "$d/kraken_r6.xml" && echo "$m" > "$d/kraken_r6.model" || echo "p. $4 FAILED"; }
export -f rd
printf '%s\n' "${pages[@]}" | nice xargs -P "$jobs" -I{} bash -c 'rd "$@"' _ "$P" "$K_EVEN" "$K_ODD" {}

say "3. Tesseract r6 reads them"
nice python3 build/audit/tess_lines.py read --pages "$first-$last" --tag _r6 --threads 8

ready=(); bad=()
for p in "${pages[@]}"; do d=$(printf '%s/p%04d' "$P" "$p")
  if [ -e "$d/kraken_r6.xml" ] && [ -e "$d/tess_line_r6.json" ]; then ready+=("$p"); else bad+=("$p"); fi; done
[ ${#bad[@]} = 0 ] || say "not read (run the same command again): ${bad[*]}"
[ ${#ready[@]} -gt 0 ] || { echo "No page was read."; exit 1; }

say "4. the site's text beside each line"; parts=()
S=$J/site-main                                                       # the live site's text, a folder of its own
git fetch -q origin main
if [ -e "$S/.git" ]; then git -C "$S" checkout -q --detach origin/main; else git worktree add -q --detach "$S" origin/main; fi
deactivate 2>/dev/null || true
source "$J/venv/bin/activate"
# a page whose columns the audit could not find has no OCR to lay the text beside: left out, or it would stop all the others
noocr=(); pids=(); bad4=0
for p in "${ready[@]}"; do
  if grep -q '"ocr": {' "$(printf '%s/p%04d/scan.json' "$P" "$p")"; then parts[$(((p - first) / 100))]+="${parts[$(((p - first) / 100))]:+,}$p"; else noocr+=("$p"); fi; done
[ ${#noocr[@]} = 0 ] || say "no columns found by the audit, not sent (see COLUMNS in scan.py): ${noocr[*]}"
for i in "${!parts[@]}"; do a=$((first + i * 100)); b=$((a + 99)); [ "$b" -le "$last" ] || b=$last
  nice python3 build/audit/linereview.py --pages "${parts[$i]}" --site "$S" --name "b$a-$b" & pids+=($!)
  [ ${#pids[@]} -lt "$jobs" ] || { for q in "${pids[@]}"; do wait "$q" || bad4=1; done; pids=(); }; done
for q in ${pids[@]+"${pids[@]}"}; do wait "$q" || bad4=1; done
[ "$bad4" = 0 ] || { say "step 4 stopped on an error, above; nothing sent. What was read is kept"; exit 1; }
deactivate 2>/dev/null || true

say "5. sending"
bash build/audit/send_to_notes.sh "$first" "$last"
say "done: ${#ready[@]} pages"
