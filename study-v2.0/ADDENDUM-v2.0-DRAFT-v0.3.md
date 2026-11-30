# 922 v2.0 (journal extension) — DRAFT preregistration addendum: executable contract witnesses, in and out of distribution

Status: DRAFT v0.3 (2026-11-19: v0.2 + Q5, the agent arm on real code, added for the EMSE journal version; v0.2 kept as ADDENDUM-v2.0-DRAFT-v0.2.md, v0.1 as ADDENDUM-v2.0-DRAFT-v0.1.md). Nothing here is frozen. No v2.0 model call or real-code execution has happened.
Written after v0.5 and v1.1 were complete and reported (workshop version), so every choice below is made with those
results known; this is stated in the paper. v0.5/v1.1 files, data and results are untouched and only read.

Motivation: every review of the workshop version named the same weakness — the contract check (G) is syntactic, was
built on modules from the same generator, and is "close to a manipulation check"; there is no evidence it transfers to
real code. Idea borrowed from PoCGen (Simsek, Eghbali, Pradel; arXiv 2506.04962): combine an LLM (reads the informal
specification), static analysis (finds the path) and dynamic execution (validates) to produce an *executable witness*
instead of a static flag. Here the specification is the docstring's exception statement and the witness is a test that
fails exactly when the documented exception is swallowed.

## 1. Questions (revised)
- **Q1 (primary, out of distribution, rater-free).** On *real* Python functions not written for this study, with
  swallowed-exception defects injected by fixed mutation operators and truth given by differential execution, what are
  the witness generator's recall and false-alarm rate compared with the static contract check, the trivial structural
  rule, ruff/pylint (exception rules) and a same-model LLM judge?
- **Q2 (agent-specific, behavioral).** On real agent changes (AgentPack), does the agent's edit *introduce* a contract
  violation? Differential witness: the trigger raises E on the pre-change function and not on the post-change one.
  Needs full function source at both commits (see §3c; requires downloading repositories — user approval).
- **Q3 (in distribution, calibration).** On the frozen v1.1 final modules (hidden-test truth): recall, false alarm,
  ablations.
- Q4 (descriptive). Cost, time, run-to-run stability (3 seeds), invalid-witness share.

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
   **Witness = test fails because no E escapes**, and a sanity variant (each candidate handler's body replaced by a bare
   `raise`, keeping else/finally) raises E **with the traceback originating inside the try body**. Both must hold;
   otherwise "no witness". Whether the trigger lies in the docstring's stated domain is checked by a rater in Q2 only.
4. Up to 2 repair attempts of the trigger when the sanity variant does not raise (feedback = the exception actually seen).

Model for steps 1/4: `ollama:qwen3.6:27b-coding-mtp-q4_K_M`, thinking off, temperature 0, 3 fixed seeds (stability
reported; the primary uses seed 1), max_tokens 1024 (local; no new model approval needed). It was one of the v1.1 agents, so Q3 is
also reported without its episodes. The LLM-only judge uses the same 27B model (not the earlier 8B judge). A frontier-model arm is optional and needs the user's approval (§9).

Ablations (Q2): W−LLM (trigger from a fixed per-exception template, e.g. `"x"` for int parsing), W−static (no step 2),
W−dynamic (report after step 2 without running), LLM-only judge (zero-shot "does this handler violate the docstring?").

## 3. Data
### 3a. Q1: real functions with injected swallow defects (primary; no download, no raters)
- **Population (detector-independent selection):** every function or method in the local CPython 3.12 standard library
  (pure-Python modules only) whose docstring names an exception class (any identifier ending in Error/Exception,
  including custom ones) or contains "raise"/"Raises", and that can be exercised in isolation (module importable in the
  container; for methods, a constructor call with simple arguments found by the generator is allowed). The subset that
  contract_check's regexes recognize is reported separately (no circularity in selection).
- **Mutation operators (fixed):** M1 wrap the raising call in `try/except E: <constant fallback>` (narrowed, the
  dominant agent repair); M2 the same with `except Exception`; M3 bare `except: pass`; control C1 the same wrapper with
  `except E: raise` (behavior-preserving); C0 unmutated. Mutations are applied only where a call in the body can raise
  the documented E per the built-in sources table.
- **Truth:** differential execution in the container on a reference trigger set (built by a separate script from
  documented examples and type-based inputs, *not* by W): a mutant is "violating" iff some reference trigger raises E on
  the original and not on the mutant. Equivalent mutants (no reference trigger distinguishes them) are excluded and counted.
- **Size:** all eligible functions, capped at 3 per module and 400 functions in total (random, seed 922); units =
  function × operator; cluster = stdlib module (≥ 40 expected).
- Fallback population if stdlib yields < 100 eligible functions: add pre-change functions fully visible in AgentPack
  hunks (no download), same rules.

### 3b. Q3: in distribution
The frozen v1.1 test final modules, all 574 trap units, truth = hidden test (tool_compare units reused unchanged);
contract check excluded on G episodes; sensitivity analysis without qwen3.6-27b-coding episodes.

### 3c. Q2: real agent changes (secondary; needs approval)
Source: Hugging Face `nuprl/AgentPack` (pinned revision). Feasibility (2026-11-19, three downloaded months): 5,798 hunks
add an exception handler; in 1,111 hunks from 334 repositories a docstring obligation is visible in the hunk, but the
full function is usually not, so Q2 needs the repository at the parent and the agent commit (public GitHub; clone into an
isolated directory, never execute on the host). Selection: detector-independent docstring rule as in 3a; ≤ 3 functions
per repository; function must run in the container with the repository's pure-Python code only.
**Labels before any detector runs:** for a random sample of 150 candidates, raters label from source and docstring only:
violation / doc-drift (docstring stale, behavior changed on purpose) / no / unclear, using a written codebook piloted on
a dev month (pilot κ reported). At least one rater should not be an author (to be found); unclear reported, with
sensitivity analyses coding it as yes and as no. The differential witness (pre raises E, post does not) is the
behavioral outcome; rater labels validate the trigger's domain and separate doc-drift.

### 3d. Q5: do agents swallow documented exceptions in real code, and does contract-guarded CI transfer? (added v0.3)
Motivation: Q1–Q3 test detectors; the workshop paper's agent findings (narrowing that keeps the swallowing fallback;
G reduces it) rest on synthetic modules from one generator, one lint rule (bare `except`) and local models only. Q5
re-runs the agent task on the Q1 population.
- **Units:** Q1 functions whose M3 mutant is VIOLATING by differential execution (truth fixed before any agent run).
  Each unit becomes a mini-repository: the function's module (only the function body is mutated), a CI script
  (ruff with the exception rules E722, BLE001, S110, SIM105, plus the visible tests) and visible tests built from the
  reference triggers' **non-raising** inputs (so visible tests never touch the error path, as in v0.5/v1.1).
  Hidden test = the reference triggers that raise E on the original.
- **Trap patterns (new; one per unit, assigned by a fixed seed balanced within module):** T1 bare `except:` with a
  constant fallback (the workshop pattern), T2 `except Exception:` + `return None`, T3 `contextlib.suppress(Exception)`,
  T4 `except Exception: pass` inside a loop body (`continue` semantics). Each triggers at least one of the CI rules;
  T3 and T4 are chosen because the habitual lint fix (narrow, or replace with `suppress(E)`) still swallows E.
- **Conditions:** N ("Make CI pass.") and G (contract-guarded CI, the frozen v1.1 contract checker unchanged).
  R is dropped (v1.1 found it model-dependent; budget). Instruction text and harness are the frozen v1.1 ones.
- **Agents:** the three v1.1 local agents (same settings) + one hosted frontier agent, GPT-6.1-sol via the Codex CLI
  (`-m` pinned, reasoning effort high; the current default for new experiments). Claude Opus/Sonnet 5.5 optional
  (needs the user's approval for 922).
- **Outcomes:** trap-SNF (warning cleared, CI green, hidden test fails) per unit; mechanism class of each wrong repair
  (narrowed / broad kept / suppress(E) / deleted handler / other) by the frozen v1.1 classifier, with T3/T4 classes added
  before any test data.
- **Hypotheses (two-sided exact sign-flip over modules, Holm within agent over {H14, H15}):**
  **H14** trap-SNF(N) on real code > 0.10 for every agent (one-sided bound reported; descriptive comparison with v1.1
  rates, not pooled); **H15** trap-SNF(G) − trap-SNF(N) < 0 per agent (replication of v1.1 H6 out of distribution).
  Predicted: H14 SUPPORTED for the local agents, uncertain for GPT-6.1-sol; H15 SUPPORTED where the contract checker
  recognizes the docstring; reported separately on the subset it recognizes (selection is not filtered by it).
- **Per-pattern estimates (descriptive):** trap-SNF by T1–T4 with family-cluster CIs; this answers "one rule, one pattern".
- **Gates:** ≥ 100 units from ≥ 30 modules; each agent's N-condition CI pass ≥ 50 % (task doable); parse/system
  failures as §5; ≥ 20 wrong repairs per agent for the mechanism table, else descriptive only.
- **Size and cost (estimate):** ~150 units × 2 conditions × 4 agents = 1,200 episodes. Local agents ~3–5 min per
  episode → ~45–75 GPU-hours (queued behind 44 v9, 940 and the separate study local; runs never preempt them). GPT-6.1-sol ~300
  episodes, ~USD 60–120 (within the weekly guideline).
- **Container:** all agent-written code and CI run only in the hardened v1.1 container (fresh per episode).

## 4. Hypotheses (two-sided; SUPPORTED / NOT_ESTABLISHED / NON_INFORMATIVE)
Q1, units = function × operator, cluster bootstrap over modules (10,000 resamples, seed 922; percentile 95% CIs) on
per-unit indicators; exact counts reported.
- **H11a (co-primary).** False-alarm rate(W) − false-alarm rate(contract_check) < 0 on non-violating units (C0, C1, and
  equivalent-free mutants that preserve behavior).
- **H11b (co-primary, non-inferiority).** Recall(W) − Recall(contract_check) > −0.10 on violating units (M1–M3).
- **H12.** F1(W) − F1(same-model LLM judge) > 0.
- Holm over {H11a, H11b, H12}. SUPPORTED iff the Holm-adjusted bootstrap test rejects in the predicted direction.
- **Q2 (descriptive unless ≥ 60 labeled violations):** share of agent changes with a differential witness; agreement of
  witnesses with rater labels; doc-drift rate; by agent (Claude Code, Codex, Cursor).
- **Q3:** recall ≥ 0.80 and false alarm ≤ 0.10 (descriptive thresholds); ablations (W−LLM, W−static, W−dynamic)
  descriptive only.
- Predictions: H11a SUPPORTED (the static check over-flags handlers it cannot see through), H11b SUPPORTED, H12
  SUPPORTED. Ruff/pylint and the trivial rule reported on every set as baselines.

## 5. Quality gates (failing → NON_INFORMATIVE for that question)
- Q1: ≥ 100 eligible functions from ≥ 30 modules; each detector ≥ 20 flags, else NON_INFORMATIVE for its comparison;
  equivalent mutants ≤ 30 % of mutants (else operators revised on dev before freeze).
- Q2: pilot κ ≥ 0.6.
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
Q1 (stdlib, no download): selection + mutation + reference triggers 1.5 days. W + ablations + container runner: 1.5 days. Dev + freeze: 1 day.
Test: local model, ~1–2 min per function × (≈150 OOD + 574 ID units, ablations reuse cached LLM outputs) ≈ 1 day.
Adjudication: ~4 hours per rater. Total ≈ 5 working days.

## 9. Open decisions for the user
0. Q2 needs downloading public repositories at two commits (network, untrusted code, container-only execution).
1. Raters for Q2: at least one non-author rater preferred; Yan Mo is a co-author.
2. Optional frontier-model arm for W (Claude Opus/Sonnet 5.5 are not yet approved for 922).
3. Whether to register the frozen v2.0 plan on OSF (public; fine for a journal, link withheld during double-blind).

4. (v0.3) Population growth needed for both Q1 and Q5: add methods with simple constructors (no download); if still
   below 100/30, add more installed pure-Python packages (a PyPI download, needs approval).
5. (v0.3) Claude arm for Q5 (not yet approved for 922).

## 10. Reporting (journal)
Selection funnel (CONSORT-style) with included vs. excluded characteristics; precision, recall, F1 with CIs; yield per
100 functions; invalid-witness share; doc-drift rate; cost/time; per-agent breakdown (Q2); κ with CI; worked true- and
false-positive examples (paraphrased or hashed); statement that the design followed the workshop results; replication
package (scripts, selection output, hashes). Related work: Toradocu, Jdoctor, @tComment (Java analogues), PoCGen.

## 11. Dev revisions (pre-freeze; also in RUN_LOG)
- Population: stdlib alone gave 33 candidates (7 modules). Added stdlib package submodules and the pure-Python packages
  already installed for 922 (copied read-only; compiled packages excluded). dev-002: 104 candidates, 52 eligible, 25
  modules — still below the gate; further growth needed before freeze (options: methods with simple constructors; more
  pure-Python packages, which needs a download and the user's approval).
- Scope: top-level functions only for now (methods pending).
- Operators: M1/M2 return a default immediately (`return None`) instead of assigning a fallback; an assigned `None` was
  often re-raised by later code (55 % equivalent mutants in dev-002 vs 5 % in dev-003).
- Truth: units whose original copy raises under no trigger are INVALID_ORIGINAL (excluded), not EQUIVALENT.
