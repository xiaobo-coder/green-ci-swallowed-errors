# STOPPED: test-q5-ollama_qwen3.6-27b-coding-001 (2026-11-22 15:37:23 MST)
Deliberate stop by the user (priority given to another local job, another local job). Not an infrastructure or model failure.
- Progress at stop: episodes.jsonl 587 lines (of 1,090 planned), calls.jsonl 3,442 lines. The episode running at the stop was lost (no line written).
- Stop method: start_local.zsh (screen c922local) killed first so it could not write DONE-local or run the observer; then q5_run.mjs (pid 4269; SIGTERM, then SIGKILL after 5 s); model unloaded (keep_alive 0). No containers were left running.
- Files made read-only. sha256: calls.jsonl c4e6f748…13b0e6, episodes.jsonl 2315a139…763c37, config.json dc9c8e90…d17b.
- User decision: rerun qwen3.6-27b **from scratch** as run 002 (same frozen freeze-v2.0, units, conditions and settings) after another study. This 001 run is kept as-is and is **not** pooled with 002. It is reported in the paper as a stopped partial run (deviation note); analyses use 002.
- Restart: ~/Documents/run-scripts/p922-v20/resume_qwen27b_002.zsh (screen c922resume), launched automatically when another study ends.
