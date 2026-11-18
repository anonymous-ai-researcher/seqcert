#!/usr/bin/env bash
# Sanity checks of the statements of the paper on small instances (see README, "Checks of the theory").
set -euo pipefail
cd "$(dirname "$0")/.."
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
echo "== Lemma 2: the D+1 checks for every rule";              $PY scripts/check_rules.py | tail -2
echo "== Lemma 1: unique semantics of guarded circuits";       $PY theory_checks/lemma1_bruteforce.py
echo "== Theorem 1, Proposition 3: models of e-graphs";        $PY theory_checks/thm1_bruteforce.py 3000
echo "== Theorem 2, Proposition 1: all extractions";           $PY theory_checks/thm2_bruteforce.py 1500
echo "== Theorem 3: fuzzing the certificate checker";          $PY theory_checks/thm3_fuzz.py scripts 3000
echo "== Lemma 3: fuzzing the check of resynthesis steps";     $PY theory_checks/lemma3_fuzz.py scripts 1500
echo "THEORY CHECKS: PASS"
