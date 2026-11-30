#!/bin/zsh
# 922 v2.0 Q5 unit pipeline (dev; documents the order, every step create-only). Container steps need colima.
#   select_real -> ref_triggers_v2 -> extract -> mutate_traps -> funnel -> q5_units (two traps, seed 922)
#   -> q5_visible_v2 (§13.1) -> q5_ci_check (§13.4) -> q5_split (§14.1 H_w/H_eval) -> q5_finalize (§13.4 exclusion rule, gate)
# Usage: zsh src/q5_pipeline.zsh <tag> <splittag>   (units-dev-<tag> -> ci-check-dev-<tag> -> units-dev-<splittag> -> units-final-dev-<splittag>)
set -eu
cd ${0:A:h}/..; T=$1; PY=/opt/homebrew/bin/python3.12
$PY -W ignore -I src/q5_visible_v2.py results/units-dev-$T
$PY -W ignore -I src/q5_ci_check.py results/units-dev-$T/units.json results/ci-check-dev-$T
S2=$2
$PY -W ignore -I src/q5_split.py results/units-dev-$T/units.json results/units-dev-$S2
$PY -W ignore -I src/q5_finalize.py results/units-dev-$S2/units.json results/ci-check-dev-$T/ci_check.json results/units-final-dev-$S2
