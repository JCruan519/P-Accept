# P-Accept Blinding Rules & Evaluation Prompt Specification

## 1. Strict Zero-Leakage Blinding Rules (`src/p_accept/blind.py`)
Every manuscript (candidate and all $K$ prior-year accepted references) passes through identical sanitization before reaching any LLM:
- **Geometry-Aware PDF Extraction:** Removes page-1 proceedings banners and copyright boxes, plus top running headers (`y1 < 0.088 * height`) and bottom footers (`y0 > 0.915 * height`) on pages 2+, plus lines repeated across 3+ pages.
- **Identity & Metadata Stripping:** Strips PDF document metadata, title/author/affiliation/email preamble before `Abstract`, `Acknowledgments`, `Funding`, `Author Contributions`, `References`, and `Appendix`. Scrubs verbatim titles and extracted author names.
- **Venue & Award Redaction:** Redacts conference names/acronyms (`ICLR`, `NeurIPS`, `ICML`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, etc.), `Published as / Under review as`, `Best Paper`, `Oral`, `Spotlight`, `Artifact Evaluated`, `arXiv:XXXX.XXXXX`, DOIs, ISBNs, emails, and URLs (including line-wrapped URLs).
- **Length Equalization:** Truncates every manuscript cleanly on a sentence/paragraph boundary to the same 16,000-character body budget.
- **Automated Leakage Audit:** Programmatically verifies zero regex matches for any leakage cue before allowing evaluation to proceed.

## 2. Two-Stage Strict-Offline Comparative Architecture
All LLM calls execute with **zero tools, zero web search plugins, and `:online` models rejected**.

### Stage A: Independent Blind Technical Dossier
Each anonymized manuscript is distilled independently into a factual JSON dossier:
- **Default (`v3_full_veto`):** `research_area`, `novelty_and_delta_audit`, `methodology_and_soundness_audit`, `full_evaluation_and_visual_audit`, `writing_and_presentation_audit`, `fatal_flaw_severity`, `fatal_flaw_reason`, `champion_strength`, `champion_reason`, `key_strengths`, `key_weaknesses_and_gaps`.
- **Calibrated Rubric (`v4_rubric`, `prompts/`):** Compact single-call sequential audit (`prompts/rubric_*.md`, matching `v3_full_veto` Stage A call count; optional `--two-step` via `prompts/novelty_*.md` + `prompts/five_dimensions_*.md`) with 3-way novelty routing, 25 integer `{0, 1, 2}` sub-indicators, pure-theory / deterministic-simulator / heavy-compute single-seed fairness, and anti-auto-slop checks (`src/p_accept/rubric.py`), mapped cleanly into `TechnicalDossier` + `rubric_assessment` (also exposed standalone as an uncalibrated diagnostic scorer via `p-accept rubric`).

### Stage B: Multi-Permutation Peer-Anchored Ranking
All $K+1$ dossiers are cryptographically shuffled $M=3$ times with fresh anonymous IDs (`Paper_01` ... `Paper_{K+1}`) in each permutation. The offline evaluator produces:
- Strict complete rankings (no ties) across `novelty`, `methodology`, `experiments`, `clarity`, and `overall`.
- Cohort-anchored `relative_scores` (1.0–10.0, cohort median anchored near 6.5).
- Aggregated into dimension percentiles $r_d$, Plackett-Luce latent margin $\Delta_{\text{PL}}$ (Hunter MM MLE), relative score z-score $z_{\text{rel}}$, and permutation std $\sigma_{\text{perm}}$.

## 3. OpenReview Bayesian Prior-Odds Calibration
$$\operatorname{logit} P_{\text{cal}}(Y=1 \mid \mathbf{x}; \pi_v) = \operatorname{logit}(\pi_v) - \operatorname{logit}(\pi_{\text{train}}) + f_\theta(\mathbf{x})$$
where $f_\theta(\mathbf{x})$ is fitted on held-out OpenReview ICLR calibration data and transfers zero-shot to any venue $v$ via its historical acceptance rate $\pi_v$.
