#!/usr/bin/env python3
"""Check a round that was prepared without the sources, on the computer that has them (work/).

usage, in the repository, on the round's branch:  python3 build/apply/check_round.py
The branch holds build/late_fixes.json AND the pages (data/) as they should come out. This rebuilds the site for real
and compares: every page must come out letter for letter as on the branch. Then the Citations finder's lists, which only
the real build can make, are committed on the same branch. Nothing is pushed or merged. If a page differs, nothing is
committed, data/ is put back, and the differences are written to ~/round-check.txt for Claude."""
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
os.chdir(paths.REPO)
def git(*a): return subprocess.run(("git",) + a, capture_output=True, text=True).stdout
if git("branch", "--show-current").strip() in ("main", ""): sys.exit("switch to the round's branch first")
if git("status", "--porcelain", "--untracked-files=no").strip(): sys.exit("there are uncommitted changes here: commit or stash them first")
r = subprocess.run([sys.executable, "build/rebuild.py"], capture_output=True, text=True)
out = os.path.expanduser("~/round-check.txt")
if r.returncode:
    open(out, "w").write(r.stdout + r.stderr); git("checkout", "--", "data")
    sys.exit("The rebuild stopped; nothing was changed. Send Claude the file round-check.txt from your home folder.\n" + r.stderr[-600:])
print(r.stdout.strip())
pages = [f for f in git("diff", "--name-only").split() if re.fullmatch(r"data/(c\d+|pages|hw)\.json", f)]
if pages:
    open(out, "w").write(git("diff", "--unified=0", "--", *pages)); git("checkout", "--", "data")
    sys.exit("%d files came out differently from what Claude prepared (%s ...). Nothing was committed. Send Claude the file round-check.txt from your home folder." % (len(pages), ", ".join(pages[:4])))
print("Every page came out exactly as prepared.")
if git("status", "--porcelain", "data").strip():
    git("add", "data"); git("commit", "-q", "-m", "Citations finder's lists after the round of corrections"); print("The Citations finder's lists are committed on this branch.")
print("Ready. To look at it: python3 -m http.server 8000, then http://localhost:8000. Nothing is live yet.")
