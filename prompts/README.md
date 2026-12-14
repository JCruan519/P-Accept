# Built-In Calibrated Forensic Rubric Prompts (`v4_rubric`)

This directory stores the four canonical prompt templates powering P-Accept's **two-step decomposed forensic rubric** (`v4_rubric`):

| File | Role |
| :--- | :--- |
| [`novelty_system_prompt.md`](novelty_system_prompt.md) | Step-1 system specification: 3-way novelty router (`fallback_default`, `analytical_diagnostic_route` with Gates A & B, `strict_novelty_ruler`), anti-auto-slop & anti-polish traps, and 20+ tier-calibrated specimens (`T0`–`T4`). |
| [`novelty_user_prompt.md`](novelty_user_prompt.md) | Step-1 JSON output schema and `{paper_text}` template. |
| [`five_dimensions_system_prompt.md`](five_dimensions_system_prompt.md) | Step-2 system specification: 5 orthogonal non-novelty dimensions (`methodology`, `experiments`, `clarity`, `veto_resistance`, `overall`), 25 `{0, 1, 2}` integer sub-indicators, pure-theory paradigm protection, compute-aware single-seed fairness, missing-code cap, and anti-clarity-tax calibration specimens. |
| [`five_dimensions_user_prompt.md`](five_dimensions_user_prompt.md) | Step-2 JSON output schema receiving `{novelty_context}` and `{paper_text}`. |

## Why This Matters (and Auto-Pipeline Readiness)

Standard LLM-as-a-Reviewer prompts often fail on three systematic traps:
1. **Auto-slop / high-polish illusions:** 20-page derivations, bloated A+B modules, and dense tables inflate raw reviewer impressions even when scientific novelty or baseline rigor is weak.
2. **Paradigm & compute blind spots:** Pure-theory papers get unfairly penalized for lacking GPU benchmarks, while heavy-compute LLM pretraining/post-training runs get dinged for single-seed evaluation.
3. **Cross-dimension halo leakage:** Fluent prose (`clarity`) rescues weak methodology or fatal veto flaws in `overall`.

`v4_rubric` enforces strict inter-dimension orthogonality, explicit integer sub-indicator arithmetic, and deterministic schema/gate validation in [`src/p_accept/rubric.py`](../src/p_accept/rubric.py), providing both:
- **Higher-precision Stage A extraction** in full peer-anchored calibration:
  ```bash
  p-accept evaluate --candidate draft.pdf --venue ICLR --year 2027 --prompt-version v4_rubric --out report.pdf
  ```
- **Standalone machine-validated scoring for automated research pipelines** (`auto pipeline` / Best-of-$N$ / iterative revision loops):
  ```bash
  p-accept rubric --candidate draft.pdf --model codex:gpt-6.2-sol --json --out rubric_score.json
  ```

## Call for Community Specimens (Positive & Negative Examples)

Calibration accuracy depends directly on hard edge-case specimens! If you encounter:
- **False-negative breakthroughs** (e.g., dense pure-theory papers, single-seed heavy-compute LLM papers, or track-defining diagnostic discoveries mis-scored by automated reviewers), or
- **False-positive "auto-slop" traps** (e.g., polished incremental A+B papers, formula intimidation, or table-stuffing papers that fooled naive rubrics),

please **open a GitHub Issue** with the anonymized paper metadata/venue outcome (plus positive or negative specimen notes) so we can cross-validate, expand calibration coverage, and keep improving `P-Accept` together.
