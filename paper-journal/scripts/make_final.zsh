#!/bin/zsh
# 922 EMSE draft: regenerate every Study 3 number after the final observer/analysis (resume_qwen27b_002.zsh wrote DONE-local,
# observer-test-q5-001, analysis-test-q5-001[-sens]) and rebuild. Usage: zsh scripts/make_final.zsh
set -eu
J="${0:A:h:h}"; R="$J/../v2.0/results"; PY=/opt/homebrew/bin/python3.12
for f in DONE-local DONE-frontier observer-test-q5-001/observer.json analysis-test-q5-001/analysis.json analysis-test-q5-001-sens/analysis.json \
         test-q5-ollama_qwen3.6-27b-coding-002/episodes.jsonl static-q1-final-001/static.json; do
  [[ -e $R/$f ]] || { print "missing $f (final run not finished)"; exit 2; }; done
cd $J
cp -R generated-study3 ../journal-emse-backups/generated-study3-before-final-$(date +%Y%m%d-%H%M)
$PY -I -B scripts/make_study3_numbers.py --out generated-study3 --force --q1-static $R/static-q1-final-001/static.json
$PY -I -B scripts/make_s3_deviation_numbers.py > /dev/null
$PY -I -B scripts/make_s3_continuation_numbers.py > /dev/null
$PY -I -B scripts/make_posthoc_extra_numbers.py > /dev/null
$PY -I -B scripts/make_s3_sensitivity_numbers.py > /dev/null
$PY -I -B scripts/make_s3_funnel_numbers.py > /dev/null
$PY -I -B scripts/make_s3_text.py > /dev/null
$PY -I -B scripts/make_posthoc_newagents_numbers.py   # post hoc GPT-6.2 + native loop (pending until DONE-posthoc-score)
print "pending left: $(cat generated-study3/macros.tex generated-journal/*.tex | grep -c 'pending')"
zsh build.zsh
