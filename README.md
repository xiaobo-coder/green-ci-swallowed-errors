# Green CI, Swallowed Errors: LLM Agents Clear Warnings but Keep the Bug

Replication package for the journal article of the same title (Xiaobo Chen, Yan Mo, Sihong He).
One additional note: a shorter, non-archival version of the paper was **accepted** on December 2, 2026, to the AAAI 2027 Workshop on Agentic Software Engineering, which will take place in Montreal, Canada.
This package covers all three studies, the field check and every post hoc analysis in the article.

## Versions

Both versions of the paper live in this one repository:

- tag `workshop-aaai27`: the AAAI-27 Workshop on Agentic Software Engineering paper (Studies 1 and 2);
- tag `emse-v1`: this journal version (Studies 1-3, the field check and all post hoc analyses).

## What is here

| Path | Study | What it is |
|---|---|---|
| `study-v0.5/` | Study 1 | Synthetic task generator, agent runner, observer, the 40 frozen test tasks, every episode and hash-chained call log; freeze record `results/freeze-test-001/freeze.json` (SHA-256 of the 14 frozen files, paths relative to `study-v0.5/`) |
| `EXPERIMENT_DESIGN-v0.5-en.md` | Study 1 | English translation of the frozen v0.5 design text. The original (hashed in the Study 1 freeze record as `../EXPERIMENT_DESIGN.md`) is withheld; its SHA-256 is listed in `study-v2.0/WITHHELD-SHA256SUMS` |
| `v1.1/` | Study 2 | Follow-up (conditions N, D, R, G): same layout; `v1.1/osf/PREREGISTRATION-v1.1.md` is the plan registered on OSF (https://osf.io/dp5jy), SHA-256 `e29b519e222dc71c5198bd893370977068ea52198a053342f85c1589a25d3f84`; `v1.1/freeze-v1.1/` is the code freeze manifest (27 files) |
| `v1.1/tools/`, `v1.1/posthoc/` | Study 2 | Detector comparison, LLM judge, Semgrep coverage check, post hoc acceptance and mechanism analyses |
| `study-v2.0/` | Study 3 | Real library and GitHub functions with injected traps: harness, witness generator, observer, analysis, frozen manifests (`freeze-v2.0/`, as amended; the original manifest in `freeze-v2.0-original-20261120/`), unit metadata, scored episodes, observer and analysis outputs |
| `study-v2.0/results/posthoc-*` | Study 3, post hoc | GPT-6.2 replication and the native-agent-loop check (not preregistered) |
| `field-check-agentpack/`, `field-check/` | Field check | Scan script and aggregate counts (no AgentPack records) |
| `paper/`, `expected/` | Studies 1-2 | Scripts and macro files of the workshop version |
| `paper-journal/` | All | Number scripts of the article and every generated macro and table file it inputs (`expected/`) |

## Reproduce

- **Studies 1 and 2:** `python3 reproduce_tables.py` (standard library, about one minute). It recomputes every macro
  and prints `RESULT: ALL MATCH`. This includes the post hoc leave-one-pattern-out check of the article
  (`paper-journal/scripts/make_lopo_s12_numbers.py`, expected output `expected/posthoc-lopo.tex`).
- **Study 3:** every number comes from the observer and analysis outputs in `study-v2.0/results/` through
  `paper-journal/scripts/make_study3_numbers.py`; the article's macro files are in `paper-journal/expected/`.
  Re-running the agents, the observer or the generator's freeze check needs the third-party sources that are not
  redistributed (below). `study-v2.0/freeze-v2.0/DATA-MANIFEST.json` lists the exact sources (standard library
  version, PyPI package versions, GitHub repositories with commit hashes) and `DATA-SHA256SUMS` their hashes.
- **Post hoc natural-occurrence scan (Section 6.1 of the article):** `paper-journal/scripts/make_natural_scan.py`
  (standard library only; static `ast` parse, nothing imported or run) scans the unmodified Study 3 sources for
  functions whose docstring documents an exception that a handler in the same function swallows. It needs the
  withheld sources (standard library copy, PyPI packages, GitHub clones; listed in `study-v2.0/freeze-v2.0/DATA-MANIFEST.json`).
  Its outputs are in `paper-journal/expected/generated-journal/` (`natural-scan.tex`, `table-natural-scan.tex`) with
  the classified hit list `natural-scan-sample.csv` (paths, function names, line numbers, label and a one-line reason
  per hit; no source text); the rater's labels are `paper-journal/scripts/natural-scan-labels.csv`.
- **Post hoc mixed-model / GEE check (all three studies):** `paper-journal/scripts/make_glmm_numbers.py` is the only
  number script that needs packages outside the standard library (statsmodels 0.15 with pandas, numpy and scipy). It
  is not part of `reproduce_tables.py`; without statsmodels it prints a note and exits. Run it from the artifact root as
  `python -I -B paper-journal/scripts/make_glmm_numbers.py --root . --out-dir /tmp/glmm` and compare the macro and table
  lines with `paper-journal/expected/generated-journal/posthoc-glmm.tex` and `table-posthoc-glmm.tex` (the `%` header
  lines list input paths, which differ between the authors' tree and this package).

## Freeze records

Only Study 2 has an external registry timestamp (OSF). Studies 1 and 3 were frozen with SHA-256 manifests kept by the
authors: `study-v0.5/results/freeze-test-001/freeze.json` (2026-11-07) and `study-v2.0/freeze-v2.0/SHA256SUMS`
(2026-11-20, amended four times; amendments in `freeze-v2.0/AMENDMENT-20261120.md`). The hashes show that the frozen
files did not change; they do not prove when the files were frozen. The article summarizes the records in Section 9, "Registration and freeze records".

## What is withheld, and why

Study 3 uses code that we did not write: functions from the Python standard library, PyPI packages and recent
GitHub repositories. We do not redistribute that code. Withheld: the trapped function files (`units/`), the agents'
final code for Study 3 episodes (`finalFiles`), the Study 3 call logs (their prompts contain the functions), the
generated witness tests, and the raw sources. `study-v2.0/WITHHELD-SHA256SUMS` gives the SHA-256 of every withheld
file, so a copy rebuilt from the listed sources can be checked. Studies 1 and 2 use synthetic code only and are
complete.

`SANITIZED.txt` lists the files in which a local home directory or an internal sign-in term was replaced. It gives
the SHA-256 of each original; `study-v2.0/freeze-v2.0/SHA256SUMS` hashes to `13196b1a3c7c6e61...` before
sanitizing, the freeze hash reported in the article.

## Safety

Hidden tests and CI run model-written code. Run them only inside an isolated container (the Study 3 harness uses
Docker with no network, a read-only root file system and no capabilities).

## Citation

If you use this code or data, please cite:

```bibtex
@article{chen2026greenci,
  title   = {Green CI, Swallowed Errors: LLM Agents Clear Warnings but Keep the Bug},
  author  = {Chen, Xiaobo and Mo, Yan and He, Sihong},
  journal = {arXiv preprint arXiv:2612.02421},
  year    = {2026},
  doi     = {10.48550/arXiv.2612.02421}
}
```

## License

Code: MIT (`LICENSE`). Data and documentation: CC BY 4.0 (`LICENSE-DATA`).
