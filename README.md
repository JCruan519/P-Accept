<div align="center">

# P-Accept v4.1

### Know where your AI paper really stands before waiting 6 months for reviews.

**Blind, peer-anchored acceptance probability & positioning for top AI conferences (`ICLR`, `NeurIPS`, `ICML`, `CVPR`, `ACL`), and transferable to peer-reviewed venues across systems, architecture, HCI, and security (`ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `OSDI`, `SOSP`, `CHI`, `CCS`, or any custom venue).**

[English](README.md) · [简体中文](README_CN.md) · [**Mathematical Proofs (`PROOF.md`)**](PROOF.md) · [**Technical Report (v3.0 PDF)**](docs/P_Accept_Technical_Report.pdf) · [**Example Review Report (v3.0 PDF)**](examples/example_report_ICLR2025_Oral.pdf)

[![Version](https://img.shields.io/badge/version-v4.1-0f172a.svg)](pyproject.toml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-1d4ed8.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0d9488.svg)](LICENSE)
[![Proofs](https://img.shields.io/badge/Proofs-Theorems%201--10-2563eb.svg)](PROOF.md)
[![Technical Report](https://img.shields.io/badge/Technical%20Report-v3.0%20PDF-dc2626.svg)](docs/P_Accept_Technical_Report.pdf)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Codex%20%C2%B7%20Claude%20%C2%B7%20Gemini%20%C2%B7%20Cursor-15803d.svg)](#1-use-directly-with-your-ai-agent-recommended)

</div>

---

![P-Accept At-a-Glance Benchmark Results](figures/hero_summary.png)

> *Formal guarantees for the active `v4_1` decoupled $V/H$ verifier (Theorems 1–10) are in **[`PROOF.md`](PROOF.md)**, and numerical cross-validation tables are in **[`RESULTS.md`](RESULTS.md)**. Earlier `v1`–`v3.0` ablations and Oracle derivations appear in the **[P-Accept v3.0 Technical Report (PDF)](docs/P_Accept_Technical_Report.pdf)**.*

---

## Why Direct LLM Evaluation Fails & How `v4_1` Solves It

Evaluating scientific novelty reliably remains the central bottleneck in literature-grounded acceptance prediction. Existing methods try to encode research taste directly into large language models (LLMs) through prompt engineering. In practice, end-to-end scoring faces a structural trade-off. Guided only by abstract rubrics, LLMs exhibit high variance, score drift, and rank reversals, often favoring polished or automatically generated manuscripts (auto-slop) that lack substantive ideas. Once concrete exemplars are added, models instead collapse into surface pattern matching and misclassify original work that departs from reference templates.

Asking an LLM for a single end-to-end verdict collapses genuine scientific novelty ($V$) and execution polish ($H$) onto one ill-conditioned, non-convex axis. On that axis, polished "safe toys" that execute cleanly on narrow micro-puzzles look indistinguishable from real contributions, while rigid prompt rules trigger over-correction and false rejections. Motivated by convex optimization, **P-Accept `v4_1`** stops trying to correct LLMs in raw manuscript space and instead reformulates evaluation through lifting, smooth relaxation, and dualization:

1. **Atomic Grounding and Dimensional Lifting (Stages A and B):** Rather than letting an LLM act as a global judge, P-Accept strips all numeric ratings from the prompts. Under appendix-preserving equalized blinding, **Stage A** restricts the LLM to extracting a scoreless factual skeleton (core claims, counterfactual baselines, epistemic lenses, and orthogonal evidence gaps). **Stage B** then lifts evaluation into physically isolated prompt channels, ranking **Conditional Value ($V \mid H=1$: assuming claims hold, how large is the scientific delta?)** independently from **Credibility ($H$: methodology, experiments, clarity, and veto resistance)** against $K=10$ same-field, prior-year accepted peers across random permutations. Pure ordinal ranking cancels model-specific harshness curves via monotone scale invariance.
2. **Smooth Relaxation, Symmetry Projection, and Conflict Arbitration (Stages B and C):** To tame discrete ranking noise, P-Accept fits continuous latent strengths via novelty-weighted Plackett-Luce (PL) and applies **discrete Hodge decomposition** to separate consistent gradient ordering from cyclic "rock-paper-scissors" inconsistency (curl energy). **Stage C** samples stratified peer anchors for swapped (`A/B` and `B/A`) binary duels, removes slot-order bias via antisymmetric averaging, and escalates conflicts to an isolated **Prosecutor → Evidence-Bound Defender → Judge** triad. A strict anti-false-kill invariant ensures fatal vetoes require a verified contradiction of a core claim, never missing secondary ablations.
3. **Supermodular Synergy and Convex Log-Odds Dual Calibration (Stage D):** Linear averaging lets high execution polish ($H$) mask weak novelty ($V$). Instead, Stage D couples Value and Credibility through a **supermodular harmonic mean** ($u_{\text{harm}} = \frac{2 r_V r_H}{r_V + r_H}$) and a $C^1$-smooth cubic Hermite **Safe-Toy guard** that softly attenuates high-$H$/low-$V$ scissor gaps while leaving original work untouched ($1.0$). Stage D then solves a globally convex non-negative logistic model in the log-odds (Bayes-factor) dual space, combines venue prior odds $\pi_v$ with calibrated evidence, adjusts for committee review noise via Arbuzov scaling and Gaussian probit deconvolution, and maps outputs to calibrated acceptance probabilities, conflict-aware 90% confidence intervals (CIs), and discrete decision tiers.

![How P-Accept Works](figures/workflow_overview.png)

### Key Capabilities & Guardrails

- **Built-In Preset Conference Catalog (Preset-First Same-Field Fetching):** Ships a compact, metadata-only catalog of **36 top conferences / 55,787 verified accepted main-track papers** (`data/presets/`: `ICLR`, `NeurIPS`, `ICML`, `COLM`, `AAAI`, `CVPR`, `ICCV`, `ECCV`, `ACL`, `EMNLP`, `KDD`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `DAC`, `OSDI`, `SOSP`, `SIGMOD`, `CHI`, `CCS`, `MICCAI`). Pass a target venue and year: P-Accept searches the local catalog first via TF-IDF (excluding self-matches and balancing Poster/Spotlight/Oral tiers), downloads the top-10 verified open-access PDFs (with exact-title arXiv resolution for ACM/IEEE & OpenReview papers, falling back to OpenAlex only for custom venues), and locks into strict offline mode. If fewer than 10 public PDFs exist for a paywalled venue, it prints the closest preset titles and DOIs for `--refs-dir` rather than substituting off-topic papers.
- **Appendix-Preserving Zero-Leak Blinding & Cohort Equalization:** Cryptographically shuffles the candidate and peers into identical opaque slots (`Paper_01..Paper_N`, `doc_01..doc_N/page_m*.jpg`) and equalizes text length and visual page-montage counts to match the target venue format (up to 70k chars while preserving technical appendices and proofs via `preserve_technical_appendix=True`), so a 13-page draft never gets 2× more text than 6-page DAC/ASP-DAC peers.
- **Physically Isolated Channels, Stratified Duels & Fast Caching:** Stage B warms the KV cache once per permutation and forks physically isolated `Value`, `Credibility`, and `Overall` system prompts (`src/p_accept/ranking.py`). Stage C evaluates stratified peer anchors (`select_stratified_pairwise_anchors`) with exact finite-population CIs and conflict-triggered `C1 Prosecutor → C2 Defender → C3 Judge` arbitration. Unchanged peer dossiers are cached by SHA-256 content hash (`~/.cache/p-accept/eval_cache.jsonl`) for fast re-runs after draft edits.
- **Automatic Stage-2 Top-Tier (Best Paper + Oral / Nominees) Standing:** Whenever Stage 1 yields **Accept** or **Strong Accept**, P-Accept automatically runs the same parallel blind cohort protocol against **10 disjoint top-tier peers** (**3 verified official Best / Outstanding / Honorable Mention papers + 7 same-field Oral/Spotlight peers** on AI venues, or **official Best Papers & Best Paper Nominees topped up from nearest sister venues** on architecture/systems venues such as `ISCA`, `MICRO`, `ASPLOS`, `HPCA`, `OSDI`, `SOSP`) with a stronger prior-year bar-inflation penalty. This measures the draft's **Accepted Score** *within* accepted papers without altering Stage 1's headline $P(\text{Accept})$ (pass `--oral-awards` to adjust Best-Paper slots, `--no-oral` to skip, or `--oral-refs-dir` for a local folder).
- **Strict Anti-Shortcut Protocol Lock (`protocol.py`):** Enforces the Standard Protocol in code (`K >= 10` unique valid same-field peers, `M >= 3` permutations, vision ON, independent aspect forks ON, bidirectional `A/B + B/A` pairwise ON), refusing silent degradation by AI agents without explicit user approval (`--allow-nonstandard-protocol`) and stamping a tamper-visible **Protocol Compliance Receipt** onto Page 1 of every report.
- **Evaluator Sanity Check & Peer-Tier Alignment (`sanity.py`):** Pre-flight checks block known lightweight, distilled, or `<30B` models (`*-mini`, `*-nano`, `*-flash`, `*-haiku`, `*-lite`, `*-distill`) unless explicitly authorized via `--allow-weak-model "<reason>"`, while uncatalogued aliases proceed as `unverified`. Right after Stage B, runtime scoring across available `Award > Oral > Spotlight > Poster/Main` peer pairs computes concordance ($C_{\text{tier}}$), Somers' $D$, and a permutation $p$-value: concordance `<35%` ($\ge 6$ pairs) halts before Stage C, `<55%` raises a warning banner, and single-tier pools report `insufficient_tiers` (`UNVERIFIED`).
- **Supports Any Venue:** Works out of the box for **19 built-in conferences** (`configs/venues.yaml`: `ICLR`, `NeurIPS`, `ICML`, `CVPR`, `ACL`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `DAC`, `ASP-DAC`, `DATE`, `ICCAD`, `OSDI`, `SOSP`, `SIGMOD`, `CHI`, `CCS`, `MICCAI`) and any custom conference or journal (`--accept-rate 0.25`), with forward-year recency-drift correction and veto-consistency guards.

### Empirical Validation Highlights (`v4_1`)

- **ICLR 2023 Out-of-Fold (`results/v41/v41_cv_summary.json`):** Achieves `ROC-AUC = 0.824` (`95% CI [0.743, 0.897]`) fused ($N=120$) and `0.778` listwise ($N=200$, `ECE = 0.042`).
- **Clean Held-Out ICLR 2025 ($N=60$ ensemble):** Separates tiers monotonically from `Withdrawn` (`6.7%`) and `Desk-Rejected` (`20.8%`) through `Reject` (`30.4%`), `Poster` (`33.7%`), and `Spotlight` (`38.4%`) up to `Oral` (`72.5%`), with Spearman rating $\rho = 0.494$ ($p = 6.0 \times 10^{-5}$ for `sol_1shot`), inter-model Spearman $\rho = 0.937$, and `0%` inversions (`0/243`) on the Safe-Toy stress test.
- **Zero-Shot Computer Architecture (`ISCA/ASPLOS/MICRO/HPCA`, $N=45$):** Separates Best Papers from regular accepted papers at `ROC-AUC = 0.778` (`95% CI [0.611, 0.912]`, Mann-Whitney $p = 0.00136$; `0.707` on 2026 post-cutoff papers, $n=20$) with zero domain retraining.
- **Blind 8-Paper Mixed Benchmark (4 auto-generated/negative vs. 4 strong accepted papers):** Cleanly separates `4/4` negative manuscripts (`2 Reject`, `2 Borderline Reject`) from `4/4` strong papers (`2 Strong Accept`, `2 Accept`), rejecting polished auto-slop that fooled uncalibrated scoring baselines.

---

## What Your Agent Returns (Editorial Two-Part PDF Review Report — EN & 中文)

Ask your AI agent to evaluate your manuscript PDF. P-Accept automatically outputs a two-part **PDF Review Report** (**Part I: Review Card** featuring a **unified Stage 1 + Stage 2 Positioning S-Curve** (`Paper Quality → P(Accept)`, showing Below Bar → Borderline → Top-Tier Plateau against **3 Best/Award + 7 Oral/Spotlight** peers with a prior-year recency penalty) paired with a **6-Axis Hexagonal Peer Profile**; and **Part II: Review Feedback**, supporting English `--lang en` and Simplified Chinese `--lang zh`, alongside `.md` and `.json`):

![P-Accept Editorial PDF Review Report Preview](figures/report_pdf_preview.png)

| Positioning Tier | What It Means for Your Submission |
| :--- | :--- |
| **Strong Accept** | Well above accepted peers **and**, when Stage 2 is scored, Stage 2 Accepted Score **> 50%** (competitive for Oral / Spotlight / Best Paper; if Stage 2 is unavailable, disabled, or failed, the Stage 1 label is kept and the Stage 2 status is shown) |
| **Accept** | Comfortably above the target venue's typical acceptance bar (also caps Stage 1 Strong Accept drafts whose Stage 2 score is ≤ 50%) |
| **Borderline Accept** | Right around the cutoff; reviewer assignment and rebuttal matter heavily |
| **Borderline Reject** | Below accepted peer median; targeted revisions recommended before submitting |
| **Reject** | Substantially below accepted peers; major technical or empirical rework needed |

*Inspect example v3.0 PDF and Markdown reports: **[ICLR 2025 Oral (`Kinetix` — Strong Accept, 91.3% · Stage 2 Accepted Score 70% PDF)](examples/example_report_ICLR2025_Oral.pdf)** ([中文 PDF](examples/example_report_ICLR2025_Oral_zh.pdf) · [MD](examples/example_report_ICLR2025_Oral.md)) · **[NeurIPS 2026 Best Paper (`Scale-Sensitive Shattering` — Strong Accept, 95.5% · Stage 2 Accepted Score 96% PDF)](examples/example_report_Scale_Sensitive_Shattering_ICLR2027.pdf)** ([MD](examples/example_report_Scale_Sensitive_Shattering_ICLR2027.md)) · **[Language Modeling (`Context Language Models / CLM`, ICLR 2027 — Strong Accept, 86.9% · Stage 2 Accepted Score 56% PDF)](examples/example_report_CLM_ICLR2027.pdf)** ([MD](examples/example_report_CLM_ICLR2027.md)) · **[Cross-Domain Architecture (`RPU` vs. ISCA — Borderline Reject, 17.7% PDF)](examples/example_report_RPU_vs_ISCA2025.pdf)** ([MD](examples/example_report_RPU_vs_ISCA2025.md)).*

---

## Get Started in 30 Seconds

```bash
git clone https://github.com/mikutyan4/P-Accept.git && cd P-Accept
uv venv && uv pip install -e ".[dev]" && source .venv/bin/activate
# Or with pip: python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
```

### 1. Use Directly with Your AI Agent *(Recommended)*

Install P-Accept as a native **Agent Skill** across Codex, Claude Code, Gemini/Antigravity, and Cursor in one command, then ask your agent to review your paper:

```bash
p-accept install-skill --agent all
# Or directly: ./scripts/install_skill.sh all
```

| AI Agent | Example Prompt |
| :--- | :--- |
| **Codex CLI** | *"Use P-Accept to evaluate my draft paper for ICLR 2027."* |
| **Claude Code** | *"Run a blind P-Accept review on `draft.pdf` for NeurIPS 2026."* |
| **Gemini CLI / Antigravity** | *"Benchmark `paper.pdf` for ICML 2026 with P-Accept and list what to fix."* |
| **Cursor** | *"Use the P-Accept workflow to evaluate my manuscript for CVPR 2026."* |

### 2. One-Command CLI or Guided Wizard

```bash
# Interactive step-by-step wizard (no flags to remember)
p-accept wizard

# Browse all 36 bundled preset conferences (55,787 verified accepted papers) or preview same-field peers first:
p-accept presets
p-accept search-peers --candidate ./my_draft.pdf --venue ICLR --year 2027 --top 15

# One-command automatic evaluation (searches presets -> fetches 10 same-field prior-year peers -> runs offline -> outputs .pdf + .md + .json):
p-accept evaluate --candidate ./my_draft.pdf --venue ICLR --year 2027 --out ./p_accept_report.pdf

# Any other venue or custom conference (supply historical acceptance rate pi_v):
p-accept evaluate --candidate ./my_draft.pdf --venue CHI --year 2026 --accept-rate 0.25 --out ./report.pdf

# Optional: use a local folder of accepted PDFs (for paywalled venues) or 2-model ensemble:
p-accept evaluate --candidate ./my_draft.pdf --refs-dir ./refs_ISCA_2025 --venue ISCA --year 2026 \
  --model codex:gpt-6.2-sol --ensemble-model codex:gpt-6.2-astra --out ./report.pdf

# Optional: use the standalone MonotoneBordaCalibrator weights formalized in PROOF.md (Theorems 1-6):
p-accept evaluate --candidate ./my_draft.pdf --venue ICLR --year 2027 \
  --weights configs/calibration_weights_rigorous_borda.json --out ./report.pdf

# Re-render any existing JSON evaluation into an English or Chinese PDF anytime:
p-accept render-pdf ./report.json --lang en --out ./report.pdf
p-accept render-pdf ./report.json --lang zh --out ./report_zh.pdf
```

**Recommended Evaluator Models:** **GPT 6.3 Astra**, **GPT 6.2 Sol**, **Gemini 4 Neon**, **Gemini 4 Carbon**, **Opus 5.5**, and **Fable 5.2**. Known lightweight, distilled, or `<30B` local models (`mini`, `nano`, `flash`, `haiku`, `lite`, `distill`) are blocked pre-flight and require explicit authorization via `--allow-weak-model "<reason>"`.

By default, **`--model auto`** uses isolated host subagents when it detects Claude Code, Gemini CLI, Antigravity, or Cursor. If your host hides its session markers, pass `--model host` or set `P_ACCEPT_HOST_MODEL` to the host model name. Otherwise `auto` tries Codex, configured API keys, Claude CLI, and Ollama, then falls back to host subagents.

An explicit `--model` (`host:*`, `codex:*`, `openai:*`, `gemini:*`, `claude:*`, `deepseek:*`, or `ollama:*`) takes precedence and may use that provider's quota. **Codex CLI** evaluations ignore personal Codex config and default to `medium` reasoning; pass `--codex-reasoning-effort high` to override when supported.

---

## Contributing

Contributions are welcome, especially bug fixes, new venue configurations in [`configs/venues.yaml`](configs/venues.yaml), preset catalog updates, evaluator adapters, and calibration benchmarks. Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) for our **Issue-First Policy**, **Fork & Local Dev Workflow**, **Blinding & Copyright Hygiene**, and **Pre-PR Verification Checklist** before opening a Pull Request.

> **Help Calibrate P-Accept with Positive & Negative Paper Specimens:** If you spot a paper that fools automated reviewers (false-positive *auto-slop*, formula-intimidation, or table-stuffing traps, or false-negative pure-theory or heavy-compute work), please **open a GitHub Issue** with anonymized benchmark examples so we can cross-validate and strengthen [`prompts/`](prompts/README.md) and future calibration benchmarks.

---

## Documentation & License

| Resource | Description |
| :--- | :--- |
| [**`PROOF.md`**](PROOF.md) | Formal mathematical foundations & guarantees for `v4_1` (Theorems 1–10) |
| [**`RESULTS.md`**](RESULTS.md) | Empirical benchmark tables, `v4_1` CV/transfer validation & 95% CIs |
| **[Technical Report (v3.0 PDF)](docs/P_Accept_Technical_Report.pdf)** | 16-page `v1`–`v3.0` report: Oracle analysis, ablations & 3-model results |
| [`prompts/README.md`](prompts/README.md) | Active `v4_1` Stage A/B/C prompt suite specification |
| [`main_idea.md`](main_idea.md) | Core motivation toward calibrated AI-for-Science verification |
| [`DATA_SOURCES.md`](DATA_SOURCES.md) | Public OpenReview & proceedings dataset reconstruction guide |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Issue-first policy, dev workflow, blinding/copyright standards & pre-PR checklist |

Released under the **MIT License** ([`LICENSE`](LICENSE)). Copyrighted paper texts are never redistributed.
