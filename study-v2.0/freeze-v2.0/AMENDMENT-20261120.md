# Freeze amendment 2026-11-20 (infrastructure only; before any agent test episode)
Original manifest: ../freeze-v2.0-original-20261120/SHA256SUMS (sha256 d0ca8fc6cac585e44d835a1c5a86cb10425286eac83d095d1cc7572eb750ee82), kept read-only.
Cause: post-freeze W run results/witness-q5-final-001 aborted at 03:22:55 on a single transient Ollama HTTP 500
(the frozen client had no retry); 405 calls done; the partial run is STOPPED and was never inspected or analysed.
Changes (only these 4 files; all other 2,046 hashes identical):
- src/witness.py call_model: retry the identical request on HTTP 5xx / connection errors / timeouts (up to 6 tries, 30 s backoff).
  Prompts, settings (temperature 0, seed), parsing and logging unchanged.
- run-scripts/p922-v20/{queue_witness,start_frontier,start_local}.zsh: witness run id 001 -> 002.
No design, hypothesis, unit, prompt or analysis change.

## Amendment 2 (2026-11-20 04:2x)
witness-q5-final-002 aborted at the same call (405): one repair prompt deterministically makes the local Ollama server
return HTTP 500 after ~40 s, so retries cannot help. Changes: src/witness.py retries 3 (was 6); src/q5_witness.py wraps
both model calls in safe_call: a call still failing after retries is recorded as a system failure for that unit (empty
response -> no obligation / unchanged trigger -> no witness, unit GW-uncovered) and counted in summary.systemFailureUnits;
run id 002 -> 003 in the three run scripts. The §5 gate (system failures ≤ 5 %) applies to W as to every model run.

## Amendment 3 (2026-11-20, user approval 10:11; before any agent test episode)
Two frontier agents added: GPT-6.1-terra (Codex CLI, -m openai.gpt-6.1-terra, effort high) and Claude Opus 5.5 (Claude Code
CLI --bare, claude-opus-5-5, effort high, pinned CLI); refusals recorded as refusals (no retry, no fallback). Details and
episode counts / budget in ADDENDUM §19. Re-hashed (only these 8): ADDENDUM-v2.0-DRAFT.md, src/q5_analysis.py,
harness/backends_q5.mjs, harness/q5_run.mjs, observer/score_q5.py, tests/test_backends_q5.mjs, run-lint-922-v20-q5-cli.json,
run-scripts/p922-v20/start_frontier.zsh. Added: freeze-notes/lint-adjudication-q5-cli-amend3.json,
results/lint-run-q5-cli-amend3-001.json. Not touched: the W run (witness-q5-final-003) and its code, c922local, units, splits.
Fake-spawn backend tests 9/9; interface smokes results/smoke-q5-terra-001 and smoke-q5-opus-001 (unit 28-T3, N).

## Amendment 4 (2026-11-21 03:2x; after the main frontier run, before the Claude infrastructure reruns)
The Claude Code CLI was auto-updated by the company tool manager from 2.1.328.1782 to 2.1.329.1783 on 2026-11-20 14:29
while the frontier run was in progress. The frozen backend checked the pinned version only at run start, so ~80 % of the
Claude episodes (per-call `claude_code_version` in the raw events: opus 250+239 on 2.1.328, 969+971 on 2.1.329; sonnet
314+303 on 2.1.328, 904+908 on 2.1.329; 2 episodes spanned both) ran on 2.1.329. Model IDs (claude-sonnet-5-5,
claude-opus-5-5), effort and prompts are unchanged. The infrastructure reruns refused to start under the old pin, so the pin
is updated to 2.1.329.1783 (harness/backends_q5.mjs, only this constant). The CLI version per episode is reported as a
covariate, with a descriptive sensitivity analysis by version.
