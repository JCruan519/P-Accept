---
name: p-accept
description: >-
  Estimate a research paper's calibrated acceptance probability P(Accept) at a
  target academic conference (ICLR, NeurIPS, ICML, ISCA, ASPLOS, MICRO, HPCA,
  CVPR, ACL, OSDI, SOSP, MICCAI, etc.) using blind, offline, peer-anchored comparative
  ranking against ~10 prior-year accepted papers. Trigger whenever the user asks
  to estimate acceptance probability, predict whether a paper will get accepted,
  benchmark a draft against a venue's bar, or run a blind peer-anchored review.
---

# P-Accept v4.1: Calibrated Paper Acceptance Verification

Estimate a manuscript's **calibrated acceptance probability $P(\text{Accept})$** at any target academic venue by eliminating the three failure modes of naive LLM-as-a-Reviewer:
1. **Model Scoring Bias** → neutralized via **Peer-Anchored Comparative Ranking** against **contemporary same-field peers** (10 by default, prioritizing recent accepted papers from the target or sister venues and backfilling with contemporary same-field arXiv preprints when needed) plus **Scoreless Bidirectional Pairwise Verification** (`E[H · ΔV]`) against 3 stratified anchors (with full `C1 Prosecutor → C2 Defender → C3 Judge` isolation).
2. **Ownership & Sycophancy Bias** → eliminated via **Strict Blind Preprocessing** (70k full-paper text + blind-masked interior page montages stripping Page 0, headers/footers, author blocks, venues, copyright, awards, URLs, and terminal sections) + **Strict Offline Isolation** (zero web search / zero external lookups).
3. **Uncalibrated Probability Distributions & Cross-Venue Noise** → grounded via an **OpenReview-Calibrated Bayesian Prior-Odds + Arbuzov et al. (2026) Venue Review-Noise Model** reporting de-noised **Oracle Consensus Merit $P(\text{Accept})$** alongside the noisy Single-Shot Committee Lottery $P_{\text{1-shot}}$.

---

## MANDATORY PROTOCOL — DO NOT MODIFY WITHOUT EXPLICIT USER PERMISSION

Use **Save** unless the user requests another mode. Let the CLI choose the number of peers (`K`) and blind ranking permutations (`M`). Omit `--k` and `--permutations` unless the user requests specific counts.

| Mode | CLI option | K | M | Pairwise checks |
| --- | --- | ---: | ---: | --- |
| Save (default) | `--token-mode save` | 10 | 1 | C1/C2 on the candidate only |
| Standard | `--token-mode standard` | 10 | 3 | C1/C2 on the candidate and three anchors, plus the peer triangle |
| Min | `--token-mode min` | 6 | 1 | Same as Save |

All modes rank all six dimensions and compare the draft with three anchors in both orders. Use `--token-mode standard` for a full three-pass review. Increasing `--permutations` in Save or Min still ranks clarity and veto resistance only once and keeps the same pairwise checks.

**Requirements for every mode**
- Use at least the selected mode’s `K` unique, valid contemporary same-field peer papers (at least 6 pages for full papers under Contemporary Mode, or at least 4 pages under preset mode) and at least its `M` permutations. Exclude the candidate and duplicate PDFs.
- **Same-Field Relevance, Recency & Genre Parity:** **`--ref-selection topic_matched`** — you MUST actively search for and select **contemporary, same-field, same-genre** papers matching the candidate's subfield AND manuscript type (validated by TF-IDF relevance audit and `--expected-genre`), instead of defaulting blindly to stale 1–2 year old built-in presets or mixing incompatible genres. **When evaluating a Survey/Review paper, 100% of the peer pool MUST be same-field Survey/Review papers** (prioritize direct same-topic concurrent surveys, then recent target/sister-venue accepted surveys, then contemporary same-field arXiv surveys); method/system, benchmark/dataset, and theory papers must likewise match same-genre peers.
- Keep `--pipeline v2`, vision for PDF cohorts, independent aspect rankings, bidirectional A/B + B/A verification, venue noise scaling and strict offline blinding enabled.
- **Output Deliverable:** Always generate and present the **Dashboard PDF Review Report** (`<out>.pdf`, created automatically alongside `.md` and `.json`).

**Strictly Forbidden Agent Shortcuts:**
1. Do not switch to a cheaper mode, go below the selected mode’s minimums, or pass `--no-vision`, `--no-pairwise`, `--no-swap-pairwise`, `--joint-dims`, `--ref-selection random` or `--no-noise-scaling` without explicit user approval. Save needs no override. A request for Min authorizes its smaller pool. The CLI records Min as `NON-STANDARD OVERRIDE` automatically.
2. **NEVER** skip searching for same-field same-genre peer papers, **NEVER** mix empirical/method papers into a survey evaluation pool to pad `K`, and **NEVER** fill `--refs-dir` with off-topic papers, short workshop stubs, unverified random drafts, or unrelated arXiv dumps. Under the default Contemporary Same-Field policy, accepted same-genre papers from the latest target/sister venues take priority, and verified contemporary same-field same-genre full-length arXiv preprints (`>= 6` pages) are explicitly permitted to complete the `K`-paper pool provided every entry is transparently tagged in `peer_provenance.json` and passes both `--expected-genre` and the TF-IDF same-field relevance audit.
3. **NEVER** pass `--allow-nonstandard-protocol` or `--allow-weak-model` on your own initiative. Those flags are strictly scoped and require explicit user approval (`--allow-nonstandard-protocol` covers pool/protocol deviations; `--allow-weak-model` covers weak-model or failed runtime sanity overrides), with reasons printed at the top of the report.
4. **NEVER** hand-estimate or fabricate `P(Accept)`, percentiles, or pairwise outcomes outside `p-accept evaluate`.
5. Stop and ask the user how to proceed if the peer pool is too small or the CLI exits with code `2` and `[PROTOCOL GUARD — USER PERMISSION REQUIRED]`. Explain the reason. For a shortfall, report how many verified same-field peers were found and how many are missing. Show `SUGGESTED_PAPERS_TO_DOWNLOAD.md` when available.

---

## Prerequisites

Ensure the `p-accept` Python package is installed in the workspace (or run from the repository root):

```bash
uv pip install -e .
```

Honor the user's evaluator choice. In Claude Code, Gemini/Antigravity, Cursor and other non-Codex hosts, **replace `--model auto` in Step 2 with `--model host`** by default, even if the shell hides agent session markers. Use `--model host:<model>` when you know the isolated subagent's model name. If isolated subagents are unavailable, ask before using another provider's CLI or API quota.

`--model auto` uses isolated host subagents when `P_ACCEPT_HOST_MODEL` is set or a supported non-Codex agent session is detected. Otherwise it tries Codex, configured API keys, Claude CLI and local Ollama in order, then falls back to `host:subagent`.
- **Recommended frontier evaluator models:** **GPT 6.3 Astra**, **GPT 6.2 Sol**, **Gemini 4 Neon**, **Gemini 4 Carbon**, **Opus 5.5**, and **Fable 5.2**.
- `codex:<model>` — Codex CLI with your ChatGPT login (e.g., `codex:gpt-6.3-astra` or `codex:gpt-6.2-sol`). Runs in an empty read-only temp dir with web search disabled, user config ignored and `--codex-reasoning-effort medium` by default.
- `openai:<model>`, `gemini:<model>`, `deepseek:<model>` — set `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `DEEPSEEK_API_KEY`
- `ollama:<model>` — local model
- `host:<model>` — isolated host subagents. Warn the user if the host session uses a lightweight/fast model.

The active `v4_1` calibrators (`references/calibration_weights_v41_lw.json` Core-V×H listwise calibrator with `r_overall, r_V, u_vh_harm, r_experiments, pl_margin` + `references/calibration_weights_v41_pw.json` pairwise calibrator) are fitted on ICLR 2023 out-of-fold splits and transfer zero-shot across models and venues via prior-odds + Arbuzov noise scaling and the $C^1$ Hermite Safe-Toy guard (`PROOF.md`). Legacy routes (`--pipeline v1`, `v3_full_veto`, `v4_rubric`, `v4_ruler`, and `p-accept rubric`) are closed at the CLI entrypoint.

---

## 3-Step Workflow

### Step 1 — Find and verify the comparison papers

The examples below use 10 peers for Save and Standard. For Min, use 6 for the download count (`--k` or `--count`). If the user specifies a larger pool, collect that many peers.

**The user supplies the manuscript (PDF or Markdown), target venue and year. The agent finds the papers.** Infer these inputs from context and ask only for missing ones. Do not ask the user to choose databases, supply peer titles or PDFs, or prepare a manifest. Use Option A unless the user explicitly requests a historical comparison or specifies a local collection.

1. **Option A — Agent-led literature search (default)**
   - Read the draft locally. Identify the research question, manuscript type, closest public work and common terms for the task. Search using public topic terms and synonyms. Keep unpublished titles, text, author details and files out of search requests.
   - Check each candidate's abstract and contribution against the draft. For a survey, look for surveys of the same subject. For a method, look for comparable tasks, goals and constraints. Verify ambiguous cases in the paper itself. A keyword match alone is insufficient.
   - Search recent work available by the evaluation date or the user's earlier cutoff. Check the latest proceedings and follow citations from close matches. Refresh the search for a new evaluation. Reuse the exact pool for a resumed run or a requested replication.
   - **Tier 1 (Target Venue, Latest Edition):** Search the latest published proceedings of the target venue online (e.g., ACL Anthology, OpenReview, CVF, USENIX) for same-field, same-genre accepted papers (tag `provenance: "official_proceedings"` or `"arxiv_venue_verified"`).
   - **Tier 2 (Sister Top Venues, Last ~12–18 Months):** Expand to peer-reviewed same-field, same-genre papers accepted at comparable venues/journals (e.g., NLP/ML: `ACL`, `EMNLP`, `ICLR`, `ICML`, `NeurIPS`, `COLM`, `IJCAI`, `TMLR`).
   - **Tier 3 (Contemporary Same-Field, Same-Genre arXiv Backfill):** If recent peer-reviewed same-genre papers in a narrow frontier subfield are fewer than `K`, backfill remaining slots with representative, full-length (`>= 6` pages) contemporary same-field, **same-genre** arXiv preprints (tag `provenance: "arxiv_preprint"`).
   - Verify publication status, date and track against the proceedings or decision record. Distinguish Findings from the main conference. Merge versions of the same work, prefer the published version, and label unconfirmed arXiv papers as preprints. Save the search date, queries, source links and selection reasons locally.
   - **Generate the manifest yourself** in a fresh run directory. Order eligible peers by the priorities above and include backups for download failures. Each entry needs `paper_id`, `title`, `venue`, `year`, `provenance`, `tier`, `manuscript_type` and `pdf_url` or `local_path`. Set `genre_verified: true` for survey titles without a survey marker only after checking the paper.
   - Run the helper from the installed skill directory with the P-Accept Python environment. Use a new output directory because the helper prunes unselected PDFs. Example for an ACL survey, with `RUN` set to the absolute run directory and `DRAFT` to the manuscript path:
     ```bash
     python scripts/build_contemporary_pool.py \
       --manifest "$RUN/contemporary_manifest.json" \
       --candidate "$DRAFT" \
       --venue ACL --year 2027 --main-page-limit 8 \
       --expected-genre survey \
       --out-dir "$RUN/refs" --k 10 --min-pages 6
     ```
     Use `method`, `benchmark` or `theory` for the corresponding manuscript types. The helper processes the manifest in order and checks declared genre, PDF length, duplicates, self-matches and topic similarity. If the pool falls short, search alternate terms, cited work and other eligible sources yourself and repeat the audit before invoking the shortfall rule. Never relax the matching criteria to fill a slot.
   - Once the audit passes, keep `peer_provenance.json` and `venue_meta.json` with the selected PDFs. Pass that exact directory to Step 2 via `--refs-dir`. Do not let the CLI silently choose a different catalog. Keep the search notes and unblinded metadata out of evaluator prompts.
   - **Step 2 flags for contemporary pools:** Pass `--ref-year <pool_latest_year> --recency-offset 0.0` (removes the stale prior-year drift penalty when peers are contemporary) and pass `--no-oral` when the bundled preset does not yet contain top-tier Award/Oral tags for `<pool_latest_year>` (unless supplying a matching contemporary `--oral-refs-dir`), preventing Stage 2 from silently falling back to an older preset year.

2. **Option B — Strict Single-Venue Historical Preset Mode (Optional for legacy single-venue bar calibration):**
   P-Accept ships a metadata-only **Preset Conference Catalog** (`data/presets/`, **36 conferences / 55,787 verified accepted main-track papers** across `ICLR`, `NeurIPS`, `ICML`, `COLM`, `AAAI`, `CVPR`, `ICCV`, `ECCV`, `ACL`, `EMNLP`, `KDD`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `DAC`, `OSDI`, `SOSP`, `SIGMOD`, `CHI`, `CCS`, `MICCAI`). Use this **only** when the user explicitly prefers strict historical single-venue accepted-paper calibration over recency:
   ```bash
   p-accept presets
   p-accept search-peers --candidate /path/to/my_paper.pdf --venue ICLR --year 2027 --top 15
   p-accept search-peers --candidate /path/to/my_paper.pdf --venue ICLR --year 2027 --download-dir ./refs_ICLR_2026 --k 10
   ```
   Official camera-ready PDFs are fetched first with 4 arXiv version guards when falling back. If short, report the titles/DOIs from `SUGGESTED_PAPERS_TO_DOWNLOAD.md`.

3. **Option C — Local PDF Folder:**
   ```bash
   p-accept fetch-refs --source local --local-dir /path/to/local_pdfs \
     --venue ISCA --year 2026 --count 10 --out-dir ./refs_ISCA_2026
   ```
   *(For any custom venue not in `references/venues.yaml`, pass `--accept-rate <0.XX>` to `p-accept evaluate`!)*

> **Important:** Download/collect all reference papers in Step 1 **before** Step 2 begins. Never access the internet during Step 2. When gathering `<Venue> <Year>` online in Step 1, also check and pin the target year's `main_body_page_limit` via `--main-page-limit <N>` (or `venue_meta.json`); `p-accept evaluate` rejects drafts whose main-body page count is `< main_body_page_limit - 2` before running any LLM calls.

---

### Step 2 — Run the blind evaluation

Run the end-to-end P-Accept pipeline to generate Markdown, JSON and the **Dashboard PDF Review Report**. This example continues Option A with 2026 peers and no matching top-tier catalog:

```bash
p-accept evaluate \
  --candidate "$DRAFT" --refs-dir "$RUN/refs" \
  --venue ACL --year 2027 --main-page-limit 8 \
  --ref-year 2026 --recency-offset 0.0 --no-oral \
  --model auto \
  --out "$RUN/p_accept_report.pdf"
```

For a different mode, add the corresponding `--token-mode` option from the table. Keep the same arguments on every resume. Use `--lang zh` for a Chinese report. The CLI uses `--pipeline v2` with `--prompt-version auto` resolving to `v4_1`. Only add `--ensemble-model` when the user requests a second evaluator.

**If `p-accept evaluate` runs in `host-subagent` mode (exit code `3`):**
1. Never evaluate directly inside the main chat session, and **never** expose candidate filenames, `refs_dir` paths, reference titles, or `sealed_manifest.json` to any subagent.
2. **Branch on `run_workflow` availability:**
   - **When the `run_workflow` tool is available (Antigravity / AGY):** Launch **ONE background `run_workflow` script** (`ScriptPath`: `.agents/skills/p-accept/scripts/host_subagent_workflow.py`, `Args={"evaluate_args": [...], "concurrency": 3}`) using a bounded `asyncio.Semaphore(3~4)` that drives **all waves sequentially (`A -> B -> C1 -> C2 -> C3 -> Stage 2 -> finalize`)** with **Stage A disk-write + schema validation (`_validate_subagent_payload`) to prevent truncation**. **FORBIDDEN** from calling `invoke_subagent` manually in a loop from the main chat turn.
   - **When `run_workflow` is NOT available (e.g., Claude Code, Cursor, or restricted hosts):** If the current conversation already carries substantial context, **first advise the user to open a new conversation or run `/compact`**, then proceed in small batches (`<= 3–4` isolated subagents per batch). For each batch, read `<subagent_dir>/tasks.json` and pass ONLY that task's `system_prompt`, `user_prompt`, and staged masked `image_paths` (zero web search, zero non-task file reads). Have each subagent write pretty-printed multi-line JSON directly cleanly (avoiding minified escaped inline `finish(...)` strings that truncate nested braces), validate and save responses keyed by `cache_key` to `<subagent_dir>/responses.json`, run `p-accept submit-subagent-results --tasks <subagent_dir>/tasks.json --responses <subagent_dir>/responses.json`, and re-run `p-accept evaluate` until exit code `0`.

**What P-Accept enforces automatically:**
- **Protocol guard and peer audit (`protocol.py`)** check the selected mode’s minimums, peer relevance and pipeline settings. The CLI includes a protocol receipt in each PDF, Markdown and JSON report.
- **Evaluator Sanity Check & Peer Alignment (`sanity.py`):** Pre-flight checks block known lightweight, distilled, or `<30B` models (requiring explicit user `--allow-weak-model "<reason>"` to override) and tag uncatalogued/opaque specs `unverified`. Right after Stage B (before Stage C), runtime scoring computes blind concordance $C_{\text{tier}}$, Somers' $D$, and a permutation $p$-value over available `Award > Oral > Spotlight > Poster/Main` pairs while leaving Stage 1 sampling untouched: Stage 1 concordance `<35%` ($\ge 6$ pairs) halts before Stage C, `<55%` warns, single-tier pools report `insufficient_tiers` (`UNVERIFIED`), and Stage 2 alignment is advisory.
- **Zero-Leakage Shuffled Blinding & Cohort Length Equalization (`blind.py`):** Cryptographically shuffles candidate + references into identical opaque `Paper_01..Paper_N` IDs and `doc_01..doc_N/page_m*.jpg` montage paths, automatically caps text & visual page-montage budgets to the target venue's reference format (so a 13-page draft never overwhelms 6-page DAC/ASP-DAC peers), enforces PDF/Markdown modality symmetry, and runs an **automated leakage audit** plus Stage A runtime guards.
- **Strict Offline Isolation & Content-Hashed Cache:** Zero tools, web search disabled, `:online` rejected; unchanged peer dossiers are cached by SHA-256 content hash (`~/.cache/p-accept/eval_cache.jsonl`) while revised drafts auto-invalidate.
- **Four-Stage Comparative Architecture (`v4_1`):**
  - *Stage A (Scoreless Factual Skeleton Extraction):* Full-paper (up to 70k equalized cohort budget with `preserve_technical_appendix=True`) + blind-masked 2×2 interior visual audit extracting soft overridable `routing_hypotheses`, Q1–Q4 epistemic lenses, P1–P3 counterfactuals, and 6-state + orthogonal `impact` evidence gaps with zero numeric evaluator scores.
  - *Stage B (Physically Isolated V/H + Overall KV-Cached Ranking):* The selected mode sets the default number of shuffles. Each permutation warms the KV cache with anonymized skeletons then runs physically separated Value (`novelty`), Credibility (`methodology`, `experiments`, `clarity`, `veto_resistance`), and `overall` aspect forks without numeric scores, aggregated via novelty-weighted Plackett-Luce (`V41_PL_DIM_WEIGHTS`) plus discrete Hodge 3-cycle diagnostics (`hodge_decompose`).
  - **Stage C** selects three stratified anchors. The Prosecutor (C1) raises objections and the Defender (C2) checks them against the manuscript for the papers specified in the mode table. The Judge (C3) compares the draft with each anchor in both orders. Standard also compares the anchors with each other. Unsupported and scope-limited findings cannot trigger a fatal veto.
  - *Stage D (Supermodular $V × H$, $C^1$ Hermite Safe-Toy Guard & Oracle De-Attenuation):* Evaluates `(r_overall, r_V, u_vh_harm, r_experiments, pl_margin)` alongside `pw_win_rate`, attenuates high-rigor low-novelty toys cleanly via the $C^1$ cubic Hermite Safe-Toy guard (`compute_v41_toy_guard`), adjusts LLRs by Arbuzov multiplier $\gamma_v$ across built-in `references/venues.yaml` (or `--accept-rate`) with forward-year recency correction, propagates swap/conflict/finite-$K$/bootstrap uncertainty into a 90% CI, and reports de-noised **Oracle Consensus Merit $P(\text{Accept})$** alongside Single-Shot Lottery $P_{\text{1-shot}}$.
  - **Stage 2** runs for Accept or Strong Accept unless disabled with `--no-oral`. Tell the user that the second comparison is starting and report the actual pool size. It uses a disjoint cohort with the same mode and permutation count. The peer count defaults to the mode’s `K` unless set with `--oral-k`. The default `--oral-awards 3` targets three award papers. Award-only venues can use more. Supply local peers with `--oral-refs-dir`. Stage 2 leaves the acceptance probability unchanged. When scored, an Accepted Score of 50% or lower caps Strong Accept at Accept. If disabled, unavailable or failed, the Stage 1 label stands.

---

### Step 3 — Deliver the Two-Part PDF Report & Actionable Diagnostics

Read the generated `p_accept_report.md` (and `.json`), verify that `p_accept_report.pdf` was generated (or re-render anytime with `p-accept render-pdf p_accept_report.json --lang en|zh --out p_accept_report.pdf`; if the user asked in Chinese, pass `--lang zh` and optionally translate the Part II dossier/pairwise prose into natural Chinese in a localized JSON before rendering; if headless Chrome/Chromium is installed outside default paths—e.g., Playwright's Chrome for Testing or Microsoft Edge—symlink it to a temporary `bin/chromium` and prepend that directory to `PATH` with `--engine chrome --lang zh` to avoid falling back to Matplotlib), and present to the user:
1. **Dashboard PDF Review Report:** Link prominently to the generated `p_accept_report.pdf` (plus `.md` and `.json`), confirm the **Protocol Compliance Receipt** (actual status label, token mode, `K`, `M`, mean same-field similarity, **exact peer-pool year distribution, cross-venue composition, and accepted-vs-arXiv ratio**), and report the **Peer Alignment (Sanity Check)** result (concordance, Somers' $D$, permutation $p$-value, or `UNVERIFIED` when no tier contrast exists, plus any `WARN`/`FAIL` banner).
2. **Positioning Verdict & Calibrated Acceptance Probability:** Present the 5-tier venue-calibrated positioning band (**Reject → Borderline Reject → Borderline Accept → Accept → Strong Accept**), headline Oracle Consensus Merit $P(\text{Accept})$ with 90% CI and base-rate lift ratio (plotted directly on the Page-1 `0% → 100%` number line), alongside the Single-Shot Committee Lottery $P_{\text{1-shot}}$, listwise/pairwise breakdown, and Arbuzov noise multiplier $\gamma_v$. When the pool mixes cross-venue peers or arXiv preprints, explicitly state that absolute $P(\text{Accept})$ reflects competitiveness against that contemporary same-field frontier cohort rather than a pure single-venue historical cutoff calibration. When Stage 2 ran, report its Accepted Score, rank out of the actual cohort size including the draft, peer mix, standing against award papers and actual anchor duels.
3. **Peer-Anchored Dimension Profile:** Mean rank and peer percentile vs. prior-year accepted papers across **Novelty, Methodology, Experiments, Clarity, Veto Resistance, and Overall Merit**.
4. **Direct Head-to-Head Pairwise Verdicts:** Win/tie/loss outcomes and `E[H · ΔV]` verdict summaries against the stratified accepted anchors (plus C1/C2/C3 isolated Prosecutor/Defender findings).
5. **Actionable Revision Priorities:** Concrete strengths where the draft beats accepted peers, the specific technical/empirical gaps hurting its standing, and the **top 3 highest-leverage revisions** before submission.

---

## Honest Limits (tell the user)

- Peer review itself has substantial irreducible noise near the decision cutoff (Arbuzov et al., 2026: even top-10% ICLR papers face ~15–25% single-shot rejection). A strong paper realistically lands in the **45%–75%** range rather than 95%+.
- **Calibration assumption under Contemporary Same-Field pools:** P-Accept's probability calibrator assumes the reference cohort sits near the venue's accepted bar. When a pool mixes accepted papers from sister venues or contemporary arXiv preprints to keep pace with a fast-moving field, relative rankings, pairwise duels, and actionable revision feedback gain temporal validity, while the absolute `P(Accept)` scalar should be read as competitiveness against that contemporary frontier cohort rather than an exact single-venue historical cutoff probability.
- On held-out ICLR 2023 out-of-fold validation (`results/v41/v41_cv_summary.json`), `v4_1` achieves `ROC-AUC = 0.824` (`95% CI [0.743, 0.897]`) fused ($N=120$) and `0.778` listwise ($N=200$, `ECE = 0.042`). On clean held-out ICLR 2025 ($N=60$ ensemble), `v4_1` separates tiers monotonically from `Withdrawn 6.7%` and `Desk-Rej 20.8%` through `Reject 30.4%`, `Poster 33.7%`, `Spotlight 38.4%`, up to `Oral 72.5%` (Spearman rating $\rho = 0.494$, $p = 6.0 \times 10^{-5}$ for `sol_1shot`; inter-model Spearman $\rho = 0.937$), with `0%` inversions (`0/243`) on the Safe-Toy stress test.
- On zero-shot Computer Architecture (`ISCA/ASPLOS/MICRO/HPCA`, $N=45$), `v4_1` separates Best Papers from regular accepted papers at **`ROC-AUC 0.778`** (`95% CI [0.611, 0.912]`, Mann-Whitney $p = 0.00136$; `0.707` on 2026 post-cutoff papers, $n=20$) with zero architecture retraining.
- Treat the output as a calibrated, peer-anchored second opinion with a 90% confidence interval—not an oracle verdict.
