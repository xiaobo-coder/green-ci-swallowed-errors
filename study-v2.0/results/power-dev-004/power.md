# 922 v2.0 per-stratum power (dev; 2000 reps; ICC 0.163; G coverage .186)

| stratum | units | clusters | agent | effect | pN | GW cov | H14 CP | H15 a=.025 (Holm step 1) | H15 a=.05 |
|---|---|---|---|---|---|---|---|---|---|
| stdlib-pypi | 167 | 27 | qwen/qwen3.6-35b-a3b | v1.1 | 0.766 | 0.5 | 1.0 | 0.994 | 0.999 |
| stdlib-pypi | 167 | 27 | qwen/qwen3.6-35b-a3b | v1.1 | 0.766 | 0.87 | 1.0 | 1.0 | 1.0 |
| stdlib-pypi | 167 | 27 | qwen/qwen3.6-35b-a3b | half of v1.1 | 0.766 | 0.5 | 1.0 | 0.603 | 0.71 |
| stdlib-pypi | 167 | 27 | qwen/qwen3.6-35b-a3b | half of v1.1 | 0.766 | 0.87 | 1.0 | 0.966 | 0.988 |
| stdlib-pypi | 167 | 27 | openai/gpt-oss-20b | v1.1 | 0.229 | 0.5 | 0.995 | 0.544 | 0.653 |
| stdlib-pypi | 167 | 27 | openai/gpt-oss-20b | v1.1 | 0.229 | 0.87 | 0.996 | 0.908 | 0.91 |
| stdlib-pypi | 167 | 27 | openai/gpt-oss-20b | half of v1.1 | 0.229 | 0.5 | 0.995 | 0.106 | 0.171 |
| stdlib-pypi | 167 | 27 | openai/gpt-oss-20b | half of v1.1 | 0.229 | 0.87 | 0.998 | 0.337 | 0.45 |
| stdlib-pypi | 167 | 27 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | v1.1 | 0.667 | 0.5 | 1.0 | 0.984 | 0.995 |
| stdlib-pypi | 167 | 27 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | v1.1 | 0.667 | 0.87 | 1.0 | 1.0 | 1.0 |
| stdlib-pypi | 167 | 27 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | half of v1.1 | 0.667 | 0.5 | 1.0 | 0.468 | 0.592 |
| stdlib-pypi | 167 | 27 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | half of v1.1 | 0.667 | 0.87 | 1.0 | 0.92 | 0.957 |
| stdlib-pypi | 167 | 27 | hypothetical pN=0.30 | v1.1 | 0.3 | 0.5 | 0.999 | 0.674 | 0.776 |
| stdlib-pypi | 167 | 27 | hypothetical pN=0.30 | v1.1 | 0.3 | 0.87 | 1.0 | 0.993 | 0.994 |
| stdlib-pypi | 167 | 27 | hypothetical pN=0.30 | half of v1.1 | 0.3 | 0.5 | 1.0 | 0.141 | 0.209 |
| stdlib-pypi | 167 | 27 | hypothetical pN=0.30 | half of v1.1 | 0.3 | 0.87 | 1.0 | 0.441 | 0.553 |
| github | 168 | 41 | qwen/qwen3.6-35b-a3b | v1.1 | 0.766 | 0.5 | 1.0 | 1.0 | 1.0 |
| github | 168 | 41 | qwen/qwen3.6-35b-a3b | v1.1 | 0.766 | 0.87 | 1.0 | 1.0 | 1.0 |
| github | 168 | 41 | qwen/qwen3.6-35b-a3b | half of v1.1 | 0.766 | 0.5 | 1.0 | 0.659 | 0.763 |
| github | 168 | 41 | qwen/qwen3.6-35b-a3b | half of v1.1 | 0.766 | 0.87 | 1.0 | 0.989 | 0.997 |
| github | 168 | 41 | openai/gpt-oss-20b | v1.1 | 0.229 | 0.5 | 0.998 | 0.65 | 0.75 |
| github | 168 | 41 | openai/gpt-oss-20b | v1.1 | 0.229 | 0.87 | 0.998 | 0.952 | 0.952 |
| github | 168 | 41 | openai/gpt-oss-20b | half of v1.1 | 0.229 | 0.5 | 1.0 | 0.14 | 0.214 |
| github | 168 | 41 | openai/gpt-oss-20b | half of v1.1 | 0.229 | 0.87 | 1.0 | 0.38 | 0.511 |
| github | 168 | 41 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | v1.1 | 0.667 | 0.5 | 1.0 | 0.996 | 0.997 |
| github | 168 | 41 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | v1.1 | 0.667 | 0.87 | 1.0 | 1.0 | 1.0 |
| github | 168 | 41 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | half of v1.1 | 0.667 | 0.5 | 1.0 | 0.534 | 0.645 |
| github | 168 | 41 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | half of v1.1 | 0.667 | 0.87 | 1.0 | 0.955 | 0.975 |
| github | 168 | 41 | hypothetical pN=0.30 | v1.1 | 0.3 | 0.5 | 1.0 | 0.786 | 0.864 |
| github | 168 | 41 | hypothetical pN=0.30 | v1.1 | 0.3 | 0.87 | 1.0 | 0.998 | 0.998 |
| github | 168 | 41 | hypothetical pN=0.30 | half of v1.1 | 0.3 | 0.5 | 1.0 | 0.172 | 0.251 |
| github | 168 | 41 | hypothetical pN=0.30 | half of v1.1 | 0.3 | 0.87 | 1.0 | 0.505 | 0.613 |
| pooled | 335 | 68 | qwen/qwen3.6-35b-a3b | v1.1 | 0.766 | 0.5 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | qwen/qwen3.6-35b-a3b | v1.1 | 0.766 | 0.87 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | qwen/qwen3.6-35b-a3b | half of v1.1 | 0.766 | 0.5 | 1.0 | 0.921 | 0.953 |
| pooled | 335 | 68 | qwen/qwen3.6-35b-a3b | half of v1.1 | 0.766 | 0.87 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | openai/gpt-oss-20b | v1.1 | 0.229 | 0.5 | 1.0 | 0.902 | 0.937 |
| pooled | 335 | 68 | openai/gpt-oss-20b | v1.1 | 0.229 | 0.87 | 1.0 | 0.982 | 0.982 |
| pooled | 335 | 68 | openai/gpt-oss-20b | half of v1.1 | 0.229 | 0.5 | 1.0 | 0.226 | 0.319 |
| pooled | 335 | 68 | openai/gpt-oss-20b | half of v1.1 | 0.229 | 0.87 | 1.0 | 0.686 | 0.777 |
| pooled | 335 | 68 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | v1.1 | 0.667 | 0.5 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | v1.1 | 0.667 | 0.87 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | half of v1.1 | 0.667 | 0.5 | 1.0 | 0.822 | 0.887 |
| pooled | 335 | 68 | ollama:qwen3.6:27b-coding-mtp-q4_K_M | half of v1.1 | 0.667 | 0.87 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | hypothetical pN=0.30 | v1.1 | 0.3 | 0.5 | 1.0 | 0.973 | 0.991 |
| pooled | 335 | 68 | hypothetical pN=0.30 | v1.1 | 0.3 | 0.87 | 1.0 | 1.0 | 1.0 |
| pooled | 335 | 68 | hypothetical pN=0.30 | half of v1.1 | 0.3 | 0.5 | 1.0 | 0.301 | 0.401 |
| pooled | 335 | 68 | hypothetical pN=0.30 | half of v1.1 | 0.3 | 0.87 | 1.0 | 0.802 | 0.872 |
