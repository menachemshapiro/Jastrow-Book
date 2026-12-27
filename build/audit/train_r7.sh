#!/bin/bash
# r7: kraken trained on from r6, with labels from the corrected pages 1-300, and after it a trial with the nekudos.
#
#   bash build/audit/train_r7.sh check             only looks whether all is ready
#   bash build/audit/train_r7.sh start             letters (r7), then the nekudos trial; by itself in the background
#   bash build/audit/train_r7.sh start points      only the nekudos trial (r7 must be there)
#
# How it is getting on: tail ~/train-r7.log     To stop: systemctl --user stop train-r7.scope
# The terminal may be closed; the computer is kept from going to sleep. r6 and the pages' own files are not touched:
# everything new is in work/kraken/r7, r7p and r7_cut (and kraken_r7p_in.xml on pp. 151-160). Nothing is deleted: an unfinished run is moved aside.
#
# What is new against r6 (Jastrow-Notes, line-ends/HANDOFF_LINE_ENDS.md, 6 D):
#   - labels.py: the text of each line from the site with the approved corrections, in the order the letters stand in
#     the book, with the book's number of dots; the book's own misprints and all open places left out
#     (again when the training files are made: misprints.py, the one list Jastrow-Notes/line-ends/book_misprints.json)
#   - the 764 lines whose headword was cut off on the left are made whole
#   - lines where r6 or Tesseract took a letter for its look-alike (dalet / resh above all) stand twice
# Each half learns from its own pages (even / odd) and is tested on the other's. Pp. 151-160 and the Greek test are kept out.
# Time, by r6's (about 1 h 50 min a pass for 22,000 lines; an estimate): some 2 1/2 hours a pass, 2 to 5 passes: 5 to 13
# hours. The nekudos trial after it: up to 3 passes, up to 8 hours more.
set -uo pipefail
cd "$(dirname "$0")/../.."
J=${JASTROW_HOME:-$HOME/jastrow}; log=$HOME/train-r7.log; what=${1:-check}; part=${2:-all}
LAB=${LABELS:-$J/Jastrow-Notes/line-ends/labels_r7.json.gz}
source "$J/kraken-venv/bin/activate" || exit 1
W=$(python3 -c "import sys; sys.path.insert(0,'build'); import paths; print(paths.WORK)") || exit 1
R=$W/kraken/r7; RP=$W/kraken/r7p; HOLD=$W/kraken/r6_greek_test.json; NOW=$(date +%m%d-%H%M)
no() { echo "NOT STARTED: $*"; exit 1; }
one() { set -- $(ls $1 2>/dev/null); [ $# = 1 ] && echo "$1"; }          # the one file of that name, or nothing
E6=$(one "$W/kraken/r6/model_even/best_*.safetensors"); O6=$(one "$W/kraken/r6/model_odd/best_*.safetensors")

if [ "$what" != run ]; then
  for u in next-pages train-r7 kraken-r6 tess-r6; do systemctl --user is-active --quiet $u.scope && no "$u is running. Let it finish first."; done
  [ -n "$E6" ] && [ -n "$O6" ] || no "r6's two models are not where they should be: $W/kraken/r6/model_even and model_odd"
  [ -e "$LAB" ] || no "the labels are not there: $LAB  (cd $J/Jastrow-Notes && git pull)"
  python3 build/audit/misprints.py "$LAB" || no "the list of the book's misprints is missing; it must be there"
  [ -e "$HOLD" ] || no "the list of the Greek test is missing: $HOLD"
  python3 -c "import kraken, scipy, numpy" || no "kraken's environment is not complete"
  python3 - "$W" "$LAB" <<'PY' || no "page images or line cuts are missing"
import gzip, json, os, sys
w, f = sys.argv[1:]; L = json.load(gzip.open(f, "rt", encoding="utf-8"))
miss = [p for p in L if int(p) <= 300 and not all(os.path.exists(os.path.join(w, "audit", "pages", "p%04d" % int(p), x)) for x in ("page.png", "kraken_mccatmus.xml"))]
print("%d labels on %d pages; pages missing: %d %s" % (sum(map(len, L.values())), len(L), len(miss), miss[:10])); sys.exit(bool(miss))
PY
  [ "$(df --output=avail -BG "$W" | tail -1 | tr -dc 0-9)" -ge 8 ] || no "less than 8 GB free on the disk"
  FREE=$(awk '/MemAvailable/ {print int($2/1048576)}' /proc/meminfo); [ "$FREE" -ge 10 ] || no "only $FREE GB of memory free, 10 are needed: close Chrome"
  for a in /sys/class/power_supply/A*/online; do [ -e "$a" ] && [ "$(cat "$a")" = 0 ] && no "the computer is not plugged in"; done
  [ "$part" = points ] && { [ -n "$(one "$R/model_even/best_*.safetensors")" ] || no "r7 is not there yet"; }
  [ "$what" = check ] && { echo "Ready."; exit 0; }
  [ "$what" = start ] || no "usage: train_r7.sh check | start [points]"
  nohup setsid systemd-inhibit --what=idle:sleep:handle-lid-switch --who=Jastrow --why="training r7" \
    systemd-run --user --scope -q --unit=train-r7 -p CPUQuota=1000% -p MemoryHigh=9G -p MemoryMax=10G -p MemorySwapMax=0 \
    nice -n 19 ionice -c 3 bash "$PWD/build/audit/train_r7.sh" run "$part" > "$log" 2>&1 < /dev/null &
  for i in $(seq 60); do
    sleep 2; grep -q "=== training" "$log" && break
    [ "$i" -gt 5 ] && ! systemctl --user is-active --quiet train-r7.scope && break
  done
  sleep 5
  if systemctl --user is-active --quiet train-r7.scope; then echo "Started. You can close this window; leave the computer on and plugged in. To look in: tail $log"
  else echo "It did NOT start properly. The log says:"; tail -8 "$log"; exit 1; fi
  exit 0
fi

say() { echo "=== $1 ($(date '+%d %b %H:%M'))"; }
aside() { [ -e "$1" ] && mv "$1" "$1-before-$NOW" && echo "an earlier, unfinished run is now $1-before-$NOW"; return 0; }
export OMP_NUM_THREADS=5 MKL_NUM_THREADS=5
# ketos, with its worker processes started by "fork". Since Python 3.14 the usual way on Linux is "forkserver", which hands
# the worker one open file for every training line (about 14,800); systemd-inhibit lowers the limit to 1,024, and the
# training died within seconds: "OSError: [Errno 24] Too many open files" (27 Dec 2026, 22:38). A higher limit is no cure:
# forkserver can pass only some 250 files. r6 was trained on an older Python (fork).
ketos() { python3 -c 'import multiprocessing, sys; multiprocessing.set_start_method("fork"); sys.argv[0] = "ketos"; from kraken.ketos import cli; cli()' "$@"; }
# $1: folder  $2, $3: the models to start from  $4: learning rate  $5: most passes
train() {
  ls "$1"/even/*.xml > "$1/even.lst"; ls "$1"/odd/*.xml > "$1/odd.lst"
  ls "$1"/val_even/*.xml | awk 'NR % 5 == 0' > "$1/even_val.lst"; ls "$1"/val_odd/*.xml | awk 'NR % 5 == 0' > "$1/odd_val.lst"
  ketos -d cpu --workers 1 --threads 5 train -f page --no-reorder -u NFD -i "$2" --resize union \
    -t "$1/even.lst" -e "$1/odd_val.lst" -r "$4" -o "$1/model_even" --min-epochs 2 --lag 2 -N "$5" > "$1/even.log" 2>&1 &
  ketos -d cpu --workers 1 --threads 5 train -f page --no-reorder -u NFD -i "$3" --resize union \
    -t "$1/odd.lst" -e "$1/even_val.lst" -r "$4" -o "$1/model_odd" --min-epochs 2 --lag 2 -N "$5" > "$1/odd.log" 2>&1 &
  wait
  if [ -z "$(one "$1/model_even/best_*.safetensors")" ] || [ -z "$(one "$1/model_odd/best_*.safetensors")" ]; then
    echo "!!! no finished model in $1. The logs end:"; tail -c 900 "$1/even.log"; echo; tail -c 900 "$1/odd.log"; return 1; fi
}
# $1: model  $2: name  $3: pages  $4: the line cuts to read, if not the pages' usual ones
rd() { python3 build/audit/kraken_eval.py read --model "$1" --name "$2" --pages "$3" --threads 8 ${4:+--xml "$4"} > /dev/null || echo "!!! $2 did not read pp. $3"; }
EV=$W/kraken/eval
if [ "$part" != points ]; then
  if [ -n "$(one "$R/model_even/best_*.safetensors")" ] && [ -n "$(one "$R/model_odd/best_*.safetensors")" ]; then say "r7 is there already: not trained again"
  else
    say "the training files"; aside "$R"; mkdir -p "$R"
    python3 build/audit/r7_sets.py sets --labels "$LAB" --out "$R" --weight 2 --hold "$HOLD" || exit 1
    say "training r7"; train "$R" "$E6" "$O6" 0.0001 5 || exit 1
  fi
  E7=$(one "$R/model_even/best_*.safetensors"); O7=$(one "$R/model_odd/best_*.safetensors"); echo "r7: $E7  $O7"
  say "test on the gold lines (pp. 151, 155) and the Greek lines"
  GK=103,146,178,294
  for h in even odd; do m=$E7; [ $h = odd ] && m=$O7; rd "$m" r7_$h 151,155; rd "$m" r7_$h $GK; done
  python3 build/audit/kraken_eval.py score --names r6_even,r6_odd,r7_even,r7_odd | tail -6
  python3 build/audit/kraken_eval.py score --names r6_even,r6_odd,r7_even,r7_odd --pages $GK --pilot work/audit/lines/b4/lines.json --gold "$W/kraken/r6/greek_test_gold.json" | tail -6
  say "test on pages the model has not learned from: r6 and r7 side by side"
  T=$(python3 build/audit/r7_sets.py pages --labels "$LAB" --n 12); ev=$(echo $T | tr , '\n' | awk '$1%2==0' | paste -sd,); od=$(echo $T | tr , '\n' | awk '$1%2==1' | paste -sd,)
  rd "$E6" r6_t_even_$NOW "$od"; rd "$O6" r6_t_odd_$NOW "$ev"; rd "$E7" r7_t_even_$NOW "$od"; rd "$O7" r7_t_odd_$NOW "$ev"
  python3 build/audit/r7_sets.py letters --labels "$LAB" --read r6="$EV/r6_t_even_$NOW,$EV/r6_t_odd_$NOW" --read r7="$EV/r7_t_even_$NOW,$EV/r7_t_odd_$NOW"
fi
E7=$(one "$R/model_even/best_*.safetensors"); O7=$(one "$R/model_odd/best_*.safetensors")
say "the nekudos trial: the training files"; aside "$RP"; mkdir -p "$RP"
python3 build/audit/r7_sets.py sets --labels "$LAB" --out "$RP" --points --weight 1 --hold "$HOLD" || exit 1
say "training with nekudos"; train "$RP" "$E7" "$O7" 0.0003 3 || exit 1
say "test of the nekudos on pp. 151-160"
G=$(seq -s, 151 160)
rd "$(one "$RP/model_even/best_*.safetensors")" r7p_even_$NOW "$G" kraken_r7p_in.xml; rd "$(one "$RP/model_odd/best_*.safetensors")" r7p_odd_$NOW "$G" kraken_r7p_in.xml
python3 build/audit/r7_sets.py points --labels "$LAB" --read even="$EV/r7p_even_$NOW" --read odd="$EV/r7p_odd_$NOW"
say "end"
echo "Send this log to Claude: $log"
