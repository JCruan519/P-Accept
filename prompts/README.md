# Built-In Calibrated Forensic Rubric Prompts (`v4_rubric`)

This directory stores the canonical prompt templates powering P-Accept's **calibrated forensic rubric** (`v4_rubric`):

| File | Role |
| :--- | :--- |
| [`rubric_system_prompt.md`](rubric_system_prompt.md) | **Default unified single-call Stage A system spec:** sequentially enforces `novelty` (3-way routing, shock-value insight, hot-frontier scenario, two-tier pioneer bonus, max-2 penalties) followed by the 5 orthogonal non-novelty dimensions (`methodology`, `experiments`, `clarity`, `veto_resistance`, `overall`) with pure-theory/heavy-compute fairness and anti-clarity-tax calibration. |
| [`rubric_user_prompt.md`](rubric_user_prompt.md) | **Default unified single-call Stage A JSON schema** and single `{paper_text}` template. |
| [`novelty_system_prompt.md`](novelty_system_prompt.md) | Full standalone Step-1 reference specification (`novelty` with detailed tier specimens). |
| [`novelty_user_prompt.md`](novelty_user_prompt.md) | Standalone Step-1 JSON output schema (`novelty`). |
| [`five_dimensions_system_prompt.md`](five_dimensions_system_prompt.md) | Full standalone Step-2 reference specification (`five_dimensions`). |
| [`five_dimensions_user_prompt.md`](five_dimensions_user_prompt.md) | Standalone Step-2 JSON output schema receiving `{novelty_context}` and `{paper_text}`. |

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
- **Standalone machine-validated diagnostic scoring for automated research pipelines** (`auto pipeline` / Best-of-$N$ / iterative revision loops — note: standalone `p-accept rubric` outputs uncalibrated diagnostic bands without peer anchoring; use `p-accept evaluate` for venue `P(Accept)`):
  ```bash
  p-accept rubric --candidate draft.pdf --model codex:gpt-6.2-sol --json --out rubric_score.json
  ```

## Call for Community Specimens (Positive & Negative Examples)

Calibration accuracy depends directly on hard edge-case specimens! If you encounter:
- **False-negative breakthroughs** (e.g., dense pure-theory papers, single-seed heavy-compute LLM papers, or track-defining diagnostic discoveries mis-scored by automated reviewers), or
- **False-positive "auto-slop" traps** (e.g., polished incremental A+B papers, formula intimidation, or table-stuffing papers that fooled naive rubrics),

please **open a GitHub Issue** with the anonymized paper metadata/venue outcome (plus positive or negative specimen notes) so we can cross-validate, expand calibration coverage, and keep improving `P-Accept` together.
