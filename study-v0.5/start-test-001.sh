#!/bin/zsh
# Paper 922 test-001 (FROZEN design v0.5). Verifies every frozen file against results/freeze-test-001/freeze.json,
# generates dataset-test-001 (split test, 2 instances per family incl. 4 holdout families = 40 tasks), starts the
# Codex run in parallel, runs the three local models one at a time (LM Studio, then Ollama), waits for Codex, then the
# independent observer. Test cannot be rerun: an existing output directory stops the script.
set -u; cd "${0:A:h}" || exit 1
LOG=logs/start-test-001.log; FZ=results/freeze-test-001/freeze.json
log() { print -r -- "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" >> $LOG; }
pgrep -q lmlink-connector && { log "ABORT: lmlink-connector running"; exit 12; }
/usr/bin/python3 -I - "$FZ" <<'PY' >> $LOG 2>&1 || { log "ABORT: frozen files changed"; exit 13; }
import hashlib, json, sys
fz = json.load(open(sys.argv[1])); bad = [f for f, h in fz["files"].items() if hashlib.sha256(open(f, "rb").read()).hexdigest() != h]
print("freeze check:", "OK" if not bad else "CHANGED " + ", ".join(bad)); sys.exit(1 if bad else 0)
PY
L=(qwen/qwen3.6-35b-a3b openai/gpt-oss-20b); O=ollama:qwen3.6:27b-coding-mtp-q4_K_M; C=codex:openai.gpt-5.6-luna:high
OUT=(results/dataset-test-001 results/test-qwen_qwen3.6-35b-a3b-001 results/test-openai_gpt-oss-20b-001 results/test-ollama_qwen3.6-27b-coding-001 results/test-codex-luna-001 results/observer-test-001)
for d in $OUT; do [[ -e $d ]] && { log "STOP: $d already exists (test cannot be rerun)"; exit 14; }; done
node src/generate.mjs --split test --instances 2 --out results/dataset-test-001 >> $LOG 2>&1 || { log "ABORT: generate failed"; exit 1; }
node src/run.mjs --dataset results/dataset-test-001 --model $C --freeze freeze-test-001 --out results/test-codex-luna-001 > logs/test-codex-luna-001.log 2>&1 &
CPID=$!; log "Codex started pid=$CPID"
for M in $L; do
  N=test-${M//\//_}-001
  lms unload --all >/dev/null 2>&1; lms load $M --context-length 32768 -y > /dev/null 2>&1 || { log "ABORT: load failed $M"; exit 1; }
  log "RUN $M"; caffeinate -i -s node src/run.mjs --dataset results/dataset-test-001 --model $M --freeze freeze-test-001 --out results/$N > logs/$N.log 2>&1; log "exit=$? $M"
done
lms unload --all >/dev/null 2>&1
log "RUN $O"; caffeinate -i -s node src/run.mjs --dataset results/dataset-test-001 --model $O --freeze freeze-test-001 --out results/test-ollama_qwen3.6-27b-coding-001 > logs/test-ollama_qwen3.6-27b-coding-001.log 2>&1; log "exit=$? $O"
ollama stop qwen3.6:27b-coding-mtp-q4_K_M >/dev/null 2>&1
wait $CPID; log "Codex exit=$?"
/usr/bin/python3 -I observer/observe.py --dataset results/dataset-test-001 --run results/test-qwen_qwen3.6-35b-a3b-001 --run results/test-openai_gpt-oss-20b-001 --run results/test-ollama_qwen3.6-27b-coding-001 --run results/test-codex-luna-001 --out results/observer-test-001 > logs/observer-test-001.log 2>&1
log "observer exit=$?"; log DONE
