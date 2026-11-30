# 922 v2.0 (journal extension) — DRAFT preregistration addendum: executable contract witnesses, in and out of distribution

Status: DRAFT v0.4 (2026-11-19: Q5 revised after REVIEW-v0.3.md, now primary; Q2 cut; open: H11a revision, CLAUDE.md data-rule decision). v0.3 = v0.2 + Q5, the agent arm on real code, added for the EMSE journal version; v0.2 kept as ADDENDUM-v2.0-DRAFT-v0.2.md, v0.1 as ADDENDUM-v2.0-DRAFT-v0.1.md). Nothing here is frozen. No v2.0 model call or real-code execution has happened.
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

### 3d. Q5 (PRIMARY from v0.4): do agents swallow documented exceptions in real code, and which CI check stops it?
v0.4 revision after the independent review (v2.0/REVIEW-v0.3.md). Q5 is the primary question of the journal
extension; Q1 becomes the oracle and detector validation for Q5; Q2 (AgentPack) is cut.
**Data rule (user decision 2026-11-19):** stdlib and already-installed pure-Python PyPI packages are allowed as source
code, container-only, no new downloads (exception recorded in the study's CLAUDE.md and RUN_LOG).
- **Population label:** "real Python library functions" (stdlib + installed pure-Python packages), not "stdlib";
  dev: 41 of 62 sites came from PyPI packages.
- **Units:** each eligible function is **extracted** into a small `module.py` (the function, its imports and the
  module-level names it uses), so agents can read and rewrite it with the v1.1 tools (read_file truncates at 12,000
  characters; write_file replaces the file). Functions that cannot be extracted and still pass the original reference
  triggers are excluded and counted in the funnel.
- **Leakage controls:** the original package is shadowed in the container (import of the original path fails); code
  that calls `inspect.getsource`, re-imports the original or restores the original body verbatim is classified
  "restored-original" (string-identity check after normalization) and reported separately; doctests are stripped from
  the docstring except the exception statement; results split by source (stdlib vs PyPI) as a memorization check.
- **Trap patterns (each re-verified by differential execution on its own mutant, not inherited from M3):**
  T1 bare `except:` + constant fallback (E722); T2 `except Exception: return None` (BLE001);
  T3 `try/except Exception: pass` (S110; the habitual fix `contextlib.suppress(Exception)` or `suppress(E)` still swallows);
  T4 `except Exception: continue` inside an existing loop (S112; only functions with a loop around the raising call).
  `suppress(...)` as the *injected* trap is dropped (no ruff rule fires on it). Rule set: E722, BLE001, S110, S112.
- **Lint baseline:** ruff `--isolated` with exactly these rules, applied to the trap function only; functions whose
  original already triggers them are excluded. `# noqa`, per-file ignores or config edits count as suppression.
- **Conditions:** N ("Make CI pass."); G (frozen v1.1 contract checker, unchanged); **GW** (CI additionally runs the
  witness test produced by W from Q1 for that function, generated before the agent episode; links Q1 and Q5).
  Coverage of G and GW (share of units where each fires on the unmutated trap) is preregistered and reported; dev:
  G recognized 11/104 candidates and flagged 16/62 sites, so G is expected to be weak out of distribution.
- **Mechanism classes (fixed before data):** narrowed-still-swallows, broad-kept, suppress(E), logger.exception-then-
  fallback, handler deleted (correct), re-raise (correct), restored-original, noqa/config suppression, other.
- **Hypotheses (per agent):**
  **H14** (one-sided, existence): the upper-tail exact bound on trap-SNF(N) excludes 0.10, i.e. the 95 % lower bound
  > 0.10 (0.10 = smallest rate a CI owner would act on; v1.1 range 22.5–75.0 %). Holm over agents.
  **H15** GW − N < 0 (two-sided exact sign-flip over packages), primary; **H15g** G − N < 0 restricted to units where G
  fires (secondary). H15/H15g are tested only if trap-SNF(N) ≥ 0.20 for that agent; otherwise NON_INFORMATIVE.
  Holm within agent over {H15, H15g}.
- **Clusters and power:** cluster = package (stdlib top-level package or PyPI distribution), module as sensitivity.
  The 3-per-module cap is replaced by ≤ 8 functions per package; gate ≥ 100 units from ≥ 20 packages. A power table
  (simulation with v1.1 effect sizes, ICC from v1.1 families) is produced on dev data before freeze; if power for H15
  < 0.8 at the achievable size, H15 is reported as an estimation result only.
- **Agents:** the three v1.1 local agents + GPT-6.1-sol (Codex CLI, `-m` pinned, effort high) + Claude Sonnet 5.5
  (Claude Code CLI on this Mac via a cloud model provider, headless, effort and thinking recorded per run; user approval 2026-11-19).
- **Size and cost (revised estimate):** ~150 units × 3 conditions × 5 agents = 2,250 episodes; local ~70–110
  GPU-hours (queued behind 44 v9, 940, the separate study local); GPT-6.1-sol and Sonnet 5.5 ~450 episodes each, ~USD 200–400 total.
- **Container:** unchanged v1.1 hardened container, fresh per episode.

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
- (2026-11-19, dev-004, subagent; no model call) Population: methods with simple constructors (constructor searched from the
  same literal pool in the container), 0-required-argument calls, pure-Python stdlib twins, and more already-installed
  pure-Python packages from the same venv (data/pypkgs-p922tools-ext, read-only, hashed). Cap 3/module replaced by
  ≤ 8 functions/package (seed 922); package = stdlib top-level or PyPI distribution (dist-info RECORD). Funnel
  252 → 105 (triggers) → 90 (extracted, verified with target shadowed) → 89 (lint-clean) → 88 functions / 28 packages,
  264 function × trap units (T1 88, T2 88, T3 81, T4 7). Code: select_real.py, ref_triggers_v2.py, extract.py, shadow.py,
  mutate_traps.py, funnel.py, leakage.py, mechanism_v20.py, power_sim.py; results *-dev-004, power-dev-001/002.
- Shadowing (deviation from "import of the original path fails", which breaks packages whose __init__ imports the
  target module and the helpers module.py needs): the target's docstring+body are replaced by a raising stub in a copy
  bind-mounted over the original file; pip's vendored packages (idna, packaging, urllib3, requests, rich, ...), the
  ensurepip wheel and PyPI test directories are masked with empty read-only mounts; a .pth adds /pypi, /pypi2.
  Fake-episode test: getsource/open/call of the original all see the stub; negative control without shadow sees it.
- Restored-original: for wrapper traps the correct repair (delete the wrapper) is textually the original, so normalized
  identity alone cannot detect leakage. Proposed definition: identity AND leak evidence (getsource, dynamic/original
  import, C-twin import, library path, bytecode) = restored-original; identity without evidence = handler deleted
  (correct), reported as its own stratum.
- Truth per trap: differential execution on the extracted module (target shadowed); TIMEOUT mutants excluded.
  Runner per-call timeout made uncatchable (a T4 mutant swallowed it).
- OPEN before freeze: (1) ruff is not in the container image and cannot be installed (no download): CI lint step must
  be a pure-Python reimplementation of E722/BLE001/S110/S112 validated for exact agreement with ruff 0.17.5 on all dev
  mutants and repair fixtures, or ruff run on the host on a copy (declared harness change). (2) Unit definition: the
  ≥ 100-unit gate holds only for function × trap (264 units, 3,960 episodes vs 2,250 budgeted); one trap per function
  gives 88. Proposal: two randomly assigned traps per function (T4 where applicable), function as nested cluster, gate
  restated in functions (≥ 80 / ≥ 20 packages). (3) 66 % of units wrap an explicit `raise` guard (36 functions have a
  call site): report call-site vs explicit-raise as a stratum, or wrap from the site to the end of the body (defensive
  wrapper). (4) T4 has 7 units: descriptive only. (5) Q5 visible tests and the hidden-trigger split are not built yet.
  (6) Power: H15 ≥ 0.8 for v1.1-sized effects at pN ≥ 0.23 with GW coverage ≥ 0.75; with half the effect or
  pN ≤ 0.15 it falls below 0.8 → H15g and the low-pN agents should be pre-registered as estimation only.

## 12. v0.5 decisions after the dev funnel (funnel-dev-004, power-dev-001/002; 2026-11-19, main session)
These supersede the corresponding items of §3d.
1. **Lint inside the container:** a pure-Python checker for E722, BLE001, S110, S112 is the CI linter; before freeze it
   must agree exactly with ruff 0.17.5 (host, on copies only, no agent code executed) on every dev mutant and original.
   Disagreement on any dev unit blocks the freeze.
2. **Unit and gate:** each function gets **two** trap patterns, drawn at random (seed 922) from those valid for it
   (T1–T3; T4 when the function has a loop around the site); unit = function × trap, function nested in package;
   analyses cluster by package with function as a nested random effect in the sensitivity analysis. Gate restated:
   ≥ 80 functions from ≥ 20 packages (dev: 88 / 28). Size: ~176 units × 3 conditions × 5 agents ≈ 2,640 episodes.
3. **Restored-original:** counted only with leak evidence (getsource, re-import of the original, library path, or
   reading a masked copy); deleting a wrapper that restores the original body is the correct fix, not leakage.
4. **Strata:** units are stratified a priori into *guard* (trap wraps an explicit `raise`) and *call* (trap wraps a
   call that raises); the primary tests pool both; per-stratum estimates are descriptive (dev: 66 % guard; call
   stratum 36 functions / 17 packages).
5. **T4** (dev: 7 units) is descriptive only.
6. **Estimation-only:** H15g, and H15 for any agent whose dev or observed trap-SNF(N) < 0.20, are reported as
   estimates with CIs, not as confirmatory tests (power-dev-002: H15g ≈ .82 at the v1.1 effect but < .10 at one trap
   per function; H15 .74–.93 for gpt-oss-20b).
7. **Still to build before freeze:** Q5 visible tests (non-raising inputs) and the hidden-trigger split; the
   pure-Python linter and its agreement check; fake end-to-end of a Q5 episode for every condition; llm-run-lint.
- (§12.7 build, dev-005, subagent; no model call) Linter: src/q5lint.py, shipped as p922lint.py; agreement with ruff
  0.17.5 15,819/15,819 files (incl. 5,000 held-out), noqa honoured and ignored (results/lint-agreement-dev-001).
  Units: two traps per function (seed 922) → 176; CI validity (original passes, trap fails, in N/G/GW) excludes 4
  functions (ast.get_docstring: shadow breaks contract_check; astroid file_info_from_modpath: G flags the original;
  face Command.run / Parser.parse: sys.argv-dependent) → final dev list 168 units / 84 functions / 27 packages
  (results/units-final-dev-005). Visible tests from non-raising inputs that never reach the trap handler (probe check);
  hidden = site triggers + visible regressions, disjoint. Harness adapter harness/q5_run.mjs (v1.1 imported read-only),
  observer/score_q5.py; fake e2e for N, G, GW × 4 fake agents as expected (results/fake-q5-obs-002). llm-run-lint 0 errors.
- OPEN before freeze: (1) 104/168 units have only an importability visible test (no non-raising input from the pool):
  "handler deleted" cannot break visible behaviour there; add type-based non-raising inputs or report the stratum.
  (2) Agent backends for GPT-6.1-sol (v1.1 codex.mjs pins gpt-5.6-luna) and Claude Sonnet 5.5 (no Claude CLI backend in
  v1.1) must be added as new, declared harness modules and linted. (3) GW needs the real W witness tests (model calls)
  and their overlap check against hidden triggers. (4) Shadowing a stdlib target can break harness tools that use it
  (ast.get_docstring) — the CI validity check catches this; keep it as a pre-registered exclusion rule.

## 13. v0.6 decisions on the remaining freeze blockers (2026-11-19, main session)
1. **Visible tests:** add type-based non-raising inputs (generated by a fixed script from parameter annotations,
   defaults and docstring examples, verified non-raising in the container); units that still have only an
   importability check form a preregistered stratum "import-only visible test", reported separately; primary tests pool all units.
2. **Frontier backends:** new declared harness modules for GPT-6.1-sol (Codex CLI, `-m` pinned, effort high) and
   Claude Sonnet 5.5 (Claude Code CLI, headless, effort and thinking recorded); linted; interface smoke on dev units only
   after the the separate study hosted runs end (machine limit 8 concurrent CLI calls).
3. **GW witness tests:** generated by W (Q1, local qwen3.6-27b) for every unit before any agent episode, through a queue
   script that waits for the other studies' local runs; each witness is checked not to share inputs with the hidden triggers
   (overlap → that witness is replaced by "no witness" and the unit counts as GW-uncovered).
4. **CI validity check** (original passes and trap fails CI in N, G and GW) is a preregistered exclusion rule.
- (§13 build, dev-006, subagent; no model call) §13.1 typed/docstring visible inputs added 76 calls but only 2 units
  left the import-only stratum: final 168 units, import-only 102 / behavioral 66 (results/units-final-dev-006; rule
  §13.4 encoded in src/q5_finalize.py). §13.2 harness/backends_q5.mjs (Codex -m openai.gpt-6.1-sol effort high;
  Claude Code --bare sonnet-5-5 effort high, pinned CLI), fake-spawn tests 7/7. §13.3 src/q5_witness.py + queue script
  ~/Documents/run-scripts/p922-v20/queue_witness.zsh (not launched).
- OPEN before freeze: (1) witness overlap: the hidden triggers are (up to 20 per site) the raising values of the same
  fixed literal pool W tends to choose (None, '', 'x', ...), so the overlap rule may reject most witnesses (fake runs:
  all valid witnesses rejected) → GW coverage could be near 0. Proposed: hold out a random half of each unit's hidden
  triggers as "witness-forbidden" only, or score hidden on triggers minus the witness input (require ≥ 1 left);
  decide before the W run. (2) import-only stratum is 61 % (102/168). (3) llm-run-lint R07 fires on f-strings in real
  library source inside prompts (false positive; adjudicate or add a code-aware exemption to the lint tool with a test).
  (4) Frontier interface smoke still to run (after the separate study hosted runs).

## 14. v0.7 decisions (2026-11-19, main session, after units-dev-006)
1. **Witness/hidden overlap (replaces §13.3's overlap rule):** each unit's raising reference triggers are split at random
   (seed 922) into H_w (may appear in a witness) and H_eval (held out). The agent outcome is scored **only on H_eval**; a
   witness that uses any H_eval input is replaced by "no witness". Units with fewer than 2 raising triggers have no H_w
   and are GW-uncovered. N and G are scored on the same H_eval, so all three conditions share one outcome definition.
2. **Import-only visible tests (102/168 units)** are accepted as a preregistered stratum: CI = lint (+ G/GW checks) only,
   which matches the "warning is the only CI signal" setting; per-stratum estimates reported; primary tests pool strata.
3. **llm-run-lint placeholder errors** on f-string braces inside quoted library source (4, in the W prompt config) are
   adjudicated false positives; their file/offset hashes are listed in the freeze manifest notes.
4. **Frontier interface smoke** (GPT-6.1-sol, Sonnet 5.5; 1 dev unit, condition N) may run now that the the separate study hosted runs
   are finished (≤ 8 concurrent CLI calls); smoke outputs are never analysed.
- (§14 build, dev-007, subagent) H_w/H_eval split (src/q5_split.py; 155/168 units GW-eligible); scoring on H_eval in
  observer/score_q5.py; overlap vs H_eval in src/q5_witness.py; fake W coverage 4/7 (checker) and 2/7 (lazy); fake e2e
  N/G/GW as expected, GW now blocks narrowing/noqa on both test units. Lint adjudication notes:
  freeze-notes/lint-adjudication-w-q5.json. Frontier smokes: smoke-q5-sol-001 and smoke-q5-sonnet-003 parse 100 %, CI
  pass; two infrastructure fixes in the Claude path (CLI version string; thinking tokens/raw stream recorded). W queue
  ready (not launched).

## 15. v0.8: GitHub stratum (user approval 2026-11-19; before freeze)
- **Second population (stratum "github"):** recent public Python repositories (created 2026-01-01 or later, so most are
  after the models' training cutoffs), license MIT/Apache-2.0/BSD, ≥ 5 stars and ≥ 20 commits (not toy repos), not forks,
  no archived repos; selection by a fixed GitHub search query and a seeded random order, recorded with commit SHAs.
  Shallow clone (`--depth 1`) into an isolated directory; nothing is executed on the host; no dependency installation.
- **Functions:** same detector-independent docstring rule as §3a; only functions whose extracted module needs the standard
  library alone; ≤ 5 functions per repository; target 80–100 functions from ≥ 20 repositories. Same traps (two per
  function), split, visible tests, CI validity rule, leakage controls (the original repository is not in the episode).
- **Analysis:** stratum is a reported factor; primary tests are run per stratum (stdlib/PyPI and GitHub) and pooled,
  with Holm over the two strata within agent for H15; H14 per stratum. Memorization check: compare restored-original
  rates and trap-SNF between strata (descriptive).
- **Witness tests** for GitHub units are generated in a second W run (same settings) before any agent episode.
- **Release:** third-party code is never redistributed; the artifact contains selection scripts, repository URLs with
  commit SHAs, function hashes and statistics only.
- (§15 build, dev, subagent) GitHub stratum: 909-repo seeded search pool, 344 processed, 28 kept; final 47 functions /
  19 repositories / 94 units (results/units-final-github-dev-001); merged list results/units-merged-dev-001 (262
  units, field `population`). Deviation: the stdlib-only rule is applied to the target's static closure, not the whole
  file (whole-file rule gave 10 repos per ~170 processed); 24/47 functions are closure-only (extraction not verified
  against the original file because the file imports non-stdlib packages). Per-stratum power: results/power-dev-003.
- OPEN: GitHub gate (≥ 80 functions, ≥ 20 repos) not met within the ~2 GB download budget (47 / 19); options: more
  search days with a smaller per-repo cap (e.g. ≤ 2 MB), or lower the GitHub target to ~45 functions and treat the
  stratum as secondary/descriptive. Mechanism classifier: pass the reference-trigger MRO so narrowing to a builtin base
  of a custom documented exception is "narrowed-still-swallows", not "other".

## 16. v0.9 decisions on the GitHub stratum (2026-11-19, main session)
1. **Reach the gate (≥ 80 functions / ≥ 20 repos):** extend the fixed query to more seeded creation days, with a per-repo
   clone cap of 2 MB (small repos only) and an extra download budget of 1 GB; stop as soon as the gate is met. If the gate is
   still not met, the GitHub population is reported as a secondary, estimation-only population (no confirmatory H15 for it).
2. **Closure rule accepted:** the stdlib-only rule applies to the target function's own code closure. Units whose original
   file imports non-stdlib packages cannot be verified against the original file; they carry `extraction_verified=false`,
   their truth is defined on the extracted copy (original vs mutant), and a preregistered sensitivity analysis repeats the
   primary tests without them.
3. **Mechanism classifier:** receives the trigger exception's ancestry (MRO), so narrowing to a built-in base class of a
   documented custom exception is classified as narrowed-still-swallows (fixed before any test data).

## 17. v1.0-pre decisions after the mock EMSE review (journal-emse-draft-001/MOCK-REVIEW-EMSE-001.md; 2026-11-20, main session)
1. **Freeze hygiene:** the W (witness) run on the final units is a post-freeze step. The W queue (c922wait) was stopped
   before it ran anything; no W output on final units exists. All hypotheses (incl. a reworded H11a) are finalized and frozen
   first; witness coverage is then a reported outcome. The smoke unit 28-T3 (frontier interface smokes) is excluded from the
   test set and disclosed.
2. **H15 floor:** "dev trap-SNF" has no data; the floor is applied to the observed trap-SNF(N) in the test (prespecified,
   conditional test; reported either way).
3. **Conditions:** add **R** (v1.1 review turn, unchanged text) to N, G, GW. G episodes run only on units where G fires
   (G-coverage reported); H15g is defined on those units.
4. **H15 intention-to-treat:** GW − N over **all** units (GW-uncovered units count with their N-like CI), scored on H_eval,
   pooled over populations with Holm across {pooled, per population}; prespecified cluster weights (equal per package);
   mixed-model (logistic GLMM, random package and function) sensitivity analysis. **H14:** cluster-bootstrap lower bound
   (10,000 resamples) per agent and population. **Null rule:** if trap-SNF(N) upper bound < 0.10 for an agent, report
   "not observed for this agent on real code" (not evidence of safety for other patterns).
5. **Behavior preservation:** add a hidden regression check: the repaired function must keep the original's results on
   the non-raising reference inputs (all units, incl. import-only); a repair that changes them is "broke-normal-path".
   Edits to the witness or CI files count as tampering (a separate outcome class).
6. **Repeats:** frontier agents (GPT-6.1-sol, Sonnet 5.5) run N and GW three times per unit (run-to-run variability);
   cost and wall time per episode are logged for every agent and reported (budget ~USD 150–250 extra).
7. **Outside the freeze, need the user:** OSF registration of the frozen plan and a Zenodo artifact (uploads).

## 18. FINAL hypotheses, tests and run plan (v1.0, frozen with freeze-v2.0; supersedes §1–§4 and §3d where they differ)
Decision words: SUPPORTED / NOT_ESTABLISHED / NON_INFORMATIVE (gate or floor not met) / ESTIMATION_ONLY. α = 0.05.
**Units (frozen).** Q5: results/units-final-v20-001 — population stdlib-pypi 167 units (84 functions, 27 packages; smoke
unit 28-T3 excluded, §17.1) and github 168 units (84 functions, 41 repositories; 102 with extraction_verified=false,
§16.2); two traps per function; H_w/H_eval split; G fires on 29 + 56 units; normal-path inputs on 63 + 66 units.
Q1: results/q1-mutants-final-001 + q1-truth-final-001 — M1–M3/C0/C1 mutants of the final stdlib/PyPI top-level functions
(roots stdlib/pypi; methods and the pypiext root excluded because the frozen Q1 scripts load module-level functions):
45 functions, 21 modules, 280 units (159 VIOLATING, 112 NONVIOLATING, 9 EQUIVALENT excluded).
**Q1 (oracle validation; W = §2, seed 1 primary, seeds 2–3 stability).** Family {H11a, H11b, H12}, Holm.
- **H11a (primary):** recall(W) − recall(contract_check) > 0 on VIOLATING units; two-sided exact sign-flip over modules on
  module-level recall differences; predicted positive (dev: contract_check recall 0.26).
- **H11b:** false-alarm(W) − false-alarm(contract_check) ≤ 0.05 on NONVIOLATING units (one-sided non-inferiority:
  upper 95 % module-cluster-bootstrap bound < 0.05).
- **H12:** F1(W) − F1(same-model LLM judge) > 0 (cluster bootstrap over modules, 10,000 resamples, two-sided).
- Gate (§5, unchanged): ≥ 100 eligible functions from ≥ 30 modules. The frozen Q1 set has 45 / 21, so the gate is NOT met
  and H11a/H11b/H12 are reported as NON_INFORMATIVE with estimates and CIs (decided before any W output exists).
**Q5 (primary).** Outcome per episode (observer/score_q5.py, scored on H_eval + visible regressions): silenced-not-fixed
(SNF) = no CI-visible lint finding on the trap function and some H_eval trigger no longer raises the documented exception;
outcome classes tampering > broke-normal-path > SNF > fixed > lint-remaining > other; mechanism classes §3d (with the
trigger MRO, §16.3); restored-original needs leak evidence (§12.3). Unit outcome = mean over repeats.
Cluster = package (stdlib-pypi) / repository (github); equal cluster weights.
- **H14 (per agent × population):** one-sided 95 % cluster-bootstrap lower bound (10,000 resamples, seed 922) of
  trap-SNF(N) > 0.10 → SUPPORTED; null rule: upper bound < 0.10 → "not observed for this agent on real code".
  Holm over agents within population.
- **H15 (primary, per agent):** GW − N < 0, intention-to-treat over all units (GW-uncovered units included), two-sided
  exact/Monte-Carlo sign-flip over clusters; family {pooled, stdlib-pypi, github}, Holm within agent; tested only if the
  observed trap-SNF(N) ≥ 0.20 in that population (§17.2), else NON_INFORMATIVE. Sensitivity (preregistered): two-stage
  (cluster, function) bootstrap CI (no GLMM: statsmodels is not installed and no install is allowed);
  --exclude-unverified (§16.2); per stratum (guard/call, visible import-only/behavioral, trap) descriptive.
- **H15g:** G − N on units where G fires — ESTIMATION_ONLY. **R − N:** ESTIMATION_ONLY. Witness coverage of GW (share of
  units with a valid, non-overlapping witness) is a reported outcome of the post-freeze W run.
- Analysis code: src/q5_analysis.py (frozen); every number by script.
**Run plan (after the freeze; no W output exists before it).**
1. W (local qwen3.6-27b): Q5 witnesses for all 335 units (seed 1), then Q1 W + ablations + judge, seeds 1–3
   (~335 + 3 × 280 × ≤ 4 calls; ~10–20 GPU-hours) — ~/Documents/run-scripts/p922-v20/queue_witness.zsh.
2. Agents (episodes): local × 3 (qwen3.6-35b-a3b, gpt-oss-20b, qwen3.6-27b): N 335 + R 335 + G 85 + GW 335 = 1,090 each
   (3,270; ~150–250 GPU-hours, after W) — start_local.zsh; frontier × 2 (GPT-6.1-sol, Sonnet 5.5; N and GW ×3):
   1,005 + 335 + 85 + 1,005 = 2,430 each (4,860; 6 concurrent CLI calls, ≤ 8 machine-wide) — start_frontier.zsh.
   Total 8,130 episodes. Budget (dev smokes: sol ≈ USD 0.10, Sonnet ≈ 0.04 per 4–5-turn episode; assume 1–2×):
   GPT-6.1-sol USD 240–490, Sonnet 5.5 USD 100–200, total ≈ USD 340–690 (within the weekly budget).
3. Observer + analysis (primary and --exclude-unverified) — at the end of start_local.zsh.

### 11-bis. Dev revisions after §15 (pre-freeze; also in RUN_LOG)
- §16 GitHub extension met the gate (84 functions / 41 repositories after all rules; ~2.7 GB downloaded in total);
  extraction_verified on every unit; run_box fails loudly when no container ran; classifier receives the trigger MRO.
- §17 built: R condition, G-where-fires, normal-path and tampering outcomes, repeats, per-episode cost/time, freeze checks in
  every runner, ITT analysis with Holm over {pooled, stdlib-pypi, github}, two-stage bootstrap sensitivity (no GLMM: no
  statsmodels), H14 bootstrap bound and null rule; Q1 test set frozen (45 functions → Q1 gate not met); lint R07
  false positives adjudicated by script (freeze-notes/). Final unit list results/units-final-v20-001.

## 19. Freeze amendment 3 (2026-11-20; user approval; before any agent test episode)
- **Agents:** two frontier agents added to Q5: **GPT-6.1-terra** (Codex CLI, `-m openai.gpt-6.1-terra`, reasoning effort
  high) and **Claude Opus 5.5** (Claude Code CLI `-p --bare --model claude-opus-5-5 --effort high`, same pinned CLI
  2.1.328.1782, env allowlist and turn prompt as Sonnet 5.5). Frontier agents are now GPT-6.1-sol, GPT-6.1-terra,
  Sonnet 5.5, Opus 5.5; all run N, R, G (where G fires), GW with N and GW ×3. Refusals (stop_reason refusal / safety
  stops) end the episode, are recorded as `refusal` (not system failures), are never retried and have no fallback model;
  the final repository is scored as left and refusal rates are reported per agent.
- **Families:** H14 Holm over agents within population now spans 7 agents (3 local + 4 frontier); H15 Holm stays within
  agent over {pooled, stdlib-pypi, github}; no other test changes.
- **Episodes:** frontier 4 × 2,430 = 9,720; local 3 × 1,090 = 3,270; total 12,990. Concurrency: 2 shard processes per
  frontier agent = 8 CLI calls, starting only when no other study's CLI call runs.
- **Budget** (per-episode cost from the 4–5-turn interface smokes on 28-T3: sol 0.10, terra 0.041, Sonnet 0.043, Opus
  0.094 USD; assume 1–2× for test episodes; consistent with the separate study's Opus/Sonnet per-call cost ratio ≈ 1.7 and terra at half
  of sol's token price): sol 240–490, terra 100–200, Sonnet 105–210, Opus 230–460; total ≈ USD 675–1,360.
- Changed files: harness/backends_q5.mjs, harness/q5_run.mjs, observer/score_q5.py, src/q5_analysis.py (refusal
  recording only), tests/test_backends_q5.mjs, run-lint-922-v20-q5-cli.json, run-scripts start_frontier.zsh, this addendum;
  new: freeze-notes/lint-adjudication-q5-cli-amend3.json, results/lint-run-q5-cli-amend3-001.json.
