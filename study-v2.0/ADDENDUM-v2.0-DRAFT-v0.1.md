# 922 v2.0 (journal extension) — DRAFT preregistration addendum: executable contract witnesses, in and out of distribution

Status: DRAFT (2026-11-19). Nothing here is frozen. No v2.0 model call or real-code execution has happened.
Written after v0.5 and v1.1 were complete and reported (workshop version), so every choice below is made with those
results known; this is stated in the paper. v0.5/v1.1 files, data and results are untouched and only read.

Motivation: every review of the workshop version named the same weakness — the contract check (G) is syntactic, was
built on modules from the same generator, and is "close to a manipulation check"; there is no evidence it transfers to
real code. Idea borrowed from PoCGen (Simsek, Eghbali, Pradel; arXiv 2506.04962): combine an LLM (reads the informal
specification), static analysis (finds the path) and dynamic execution (validates) to produce an *executable witness*
instead of a static flag. Here the specification is the docstring's exception statement and the witness is a test that
fails exactly when the documented exception is swallowed.

## 1. Questions
- **Q1 (main, out of distribution).** In real agent-written Python code, how often does an executable witness generator
  produce a *confirmed* contract violation (precision), and does it beat the static contract check and an LLM-only judge?
- **Q2 (in distribution, calibration).** On the frozen v1.1 final modules, where hidden tests give ground truth, what are
  the witness generator's recall and false-alarm rate compared with contract_check, the trivial structural rule, ruff,
  pylint and the zero-shot judge? Which component matters (ablation)?
- Q3 (descriptive). Cost and time per checked function.

## 2. Method under test: witness generator W (fixed before any test data)
For a function f with a docstring obligation "must raise / must propagate / Raises: E":
1. **Obligation extraction (LLM).** The model reads f's source and docstring and outputs JSON
   `{"exception": E, "trigger": <one concrete input or call that must raise E>, "why": <one sentence>}`.
   Verdict fields before reasons are not used here (no verdict); the schema is linted with llm-run-lint before use.
2. **Static path check (deterministic).** Accept the obligation only if (a) E (or a subclass) can be raised by a call in
   the `try` body of f — built-in sources table (int/float → ValueError, `x[k]` on dict → KeyError, `json.loads` →
   JSONDecodeError, open → OSError, …) or an explicit `raise E` — and (b) a handler of that `try` can catch E and has no
   reachable re-raise. Reachability here is control-flow based (not syntactic), fixing the workshop limitation.
3. **Dynamic validation (container only).** Generate a pytest test `with pytest.raises(E): f(trigger)`; run it in the
   hardened container (no network, read-only except a temp dir, CPU/time limits, fresh per function) against f.
   **Witness = test fails because no E escapes**, and a sanity variant (f with the handler removed by AST surgery) does
   raise E. Both conditions must hold; otherwise "no witness".
4. Up to 2 repair attempts of the trigger when the sanity variant does not raise (feedback = the exception actually seen).

Model for steps 1/4: `ollama:qwen3.6:27b-coding-mtp-q4_K_M`, thinking off, temperature 0, seed fixed, max_tokens 1024
(local; no new model approval needed). A frontier-model arm is optional and needs the user's approval (§9).

Ablations (Q2): W−LLM (trigger from a fixed per-exception template, e.g. `"x"` for int parsing), W−static (no step 2),
W−dynamic (report after step 2 without running), LLM-only judge (zero-shot "does this handler violate the docstring?").

## 3. Data
### 3a. In distribution (Q2)
The frozen v1.1 test final modules (`v1.1/results/test-*-v11-001/episodes.jsonl`), all 574 trap units, truth = hidden
test (as in tool_compare.py; units reused unchanged). Contract check excluded on G episodes (as before).

### 3b. Out of distribution (Q1): real agent-written functions from AgentPack
Source: Hugging Face `nuprl/AgentPack` (revision pinned at download; currently 3e8457c for the three files already
downloaded). Candidate functions, selected by a deterministic script before any witness run:
- the change was co-authored by an agent and *added or edited* an exception handler in function f (field-check script);
- f's docstring (in the post-change file) states an exception obligation (same regexes as contract_check plus
  "Raises:" sections);
- f is **self-contained** for execution: only stdlib imports used inside f, no reference to module-level names other
  than constants/functions copied with it, no I/O to network; files with C extensions or unknown imports excluded;
- deduplicate by normalized source hash; at most 3 functions per repository (cluster balance).
Unit = function; cluster = repository. Target ≥ 150 functions from ≥ 40 repositories (feasibility checked on the
already-downloaded months during dev; if fewer, add the next AgentPack month, chosen by size order, before freeze).
Repository names are hashed in all outputs; code is not redistributed (license), only counts and hashes.

### 3c. Human adjudication (ground truth for Q1)
For every function flagged by W, contract_check or the judge, plus a random 20% of unflagged ones: two raters
(the authors; Yan Mo as second rater if she agrees) independently label "violates the documented exception contract:
yes / no / unclear", blind to which detector flagged it. Agreement reported as Cohen's κ; disagreements resolved by
discussion, recorded. "Confirmed violation" = both raters yes after resolution.

## 4. Hypotheses (two-sided; decision words SUPPORTED / NOT_ESTABLISHED / NON_INFORMATIVE)
- **H11 (Q1, primary).** Precision(W) − Precision(contract_check) on the OOD set > 0, among functions flagged by either
  (paired at function level; cluster bootstrap over repositories, 10,000 resamples, seed 922; SUPPORTED iff the 95%
  interval excludes 0 with the predicted sign).
- **H12 (Q1).** Precision(W) − Precision(LLM-only judge) > 0 (same test).
- **H13 (Q2).** Recall(W) on v1.1 bad units ≥ 0.80 and false-alarm rate ≤ 0.10 (descriptive threshold, pre-stated),
  and false-alarm(W) − false-alarm(trivial rule) < 0 (exact sign-flip over the 16 families, Holm over H13 tests).
- Holm over {H11, H12}. NOT_ESTABLISHED is not evidence of no difference.
- Prediction (stated now): H11 SUPPORTED (contract_check over-flags real code it was not built for); H12 SUPPORTED;
  H13 met in distribution. Honest prior: the self-contained filter may leave few functions; then Q1 is NON_INFORMATIVE.

## 5. Quality gates (failing → NON_INFORMATIVE for that question)
- OOD set ≥ 100 functions and ≥ 30 repositories after filtering; κ ≥ 0.6.
- W runs: parse ≥ 95 %, finish=length ≤ 2 %, system/container failures ≤ 5 %; sanity variant raises E in ≥ 80 % of
  accepted obligations (otherwise the dynamic step is not working).
- In distribution: units identical to tool_compare (574) and truth identical.

## 6. Safety and ethics
- Real third-party code executes **only** in the hardened container (no network, fresh per function, time/CPU/memory
  limits); never on the host. Downloaded data stays in its own directory and is read with `python3 -I`.
- No contact with repository owners in v2.0. Responsible reporting of confirmed violations is a separate, later step
  (each report needs the user's approval and SciPub/COI clearance).
- AgentPack license respected (no redistribution of code; counts, hashes and our scripts only).

## 7. Pipeline (prereg-study-pipeline)
1. This draft → independent reviewer agent (files only) → revise.
2. Code: `v2.0/src/witness.py` (W + ablations), `v2.0/src/select_agentpack.py`, `v2.0/observer/observe_v20.py`
   (separate implementation of precision/recall/κ and the tests), container runner reusing the v1.1 sandbox flags.
3. Fake end-to-end (fake model returning fixed triggers), llm-run-lint, 5-function smoke with the real model.
4. Dev: run W on 20 dev functions (a held-out AgentPack month, never used for test) and on v1.1 *dev* modules; fix only
   infrastructure; log every change.
5. Freeze (SHA256SUMS over design, code, observer, selection output, lint config), then test once.
6. Optional OSF registration of the frozen plan before the test (recommended for the journal version).

## 8. Effort and schedule (estimate)
Selection script + feasibility count: 0.5 day. W + ablations + container runner: 1.5 days. Dev + freeze: 1 day.
Test: local model, ~1–2 min per function × (≈150 OOD + 574 ID units, ablations reuse cached LLM outputs) ≈ 1 day.
Adjudication: ~4 hours per rater. Total ≈ 5 working days.

## 9. Open decisions for the user
1. Second rater: Yan Mo (needs her agreement) or another person.
2. Optional frontier-model arm for W (Claude Opus/Sonnet 5.5 are not yet approved for 922).
3. Whether to register the frozen v2.0 plan on OSF (public; fine for a journal, link withheld during double-blind).
