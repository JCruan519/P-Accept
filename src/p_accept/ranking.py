"""Stage B: Multi-permutation peer-anchored comparative ranking & Plackett-Luce aggregation.

Also provides standardized naive absolute rubric scoring (blind vs. owner-framed)
for controlled comparisons and Experiment 1 / Experiment 3 ablations.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
import hashlib
import math
import random
from typing import Any, Sequence

import numpy as np

from p_accept.blind import _strip_terminal_sections
from p_accept.calibration import MinMarginalScreener, ScreeningCertificate
from p_accept.dossier import TechnicalDossier
from p_accept.evaluators.base import BaseOfflineEvaluator, CheckpointStore
from p_accept.evaluators.subagent import SubagentTasksPending
from p_accept.rubric import (
    RULER_PROMPT_VERSION,
    load_ruler_stage_b_system_prompt,
    render_ruler_stage_c_prompts,
    ruler_prompt_digest,
)

DIMENSIONS: tuple[str, ...] = (
    "novelty",
    "methodology",
    "experiments",
    "clarity",
    "overall",
)

DIMENSIONS_V2: tuple[str, ...] = (
    "novelty",
    "methodology",
    "experiments",
    "clarity",
    "veto_resistance",
    "overall",
)

V2_PROMPT_VERSIONS: frozenset[str] = frozenset({"v3_full_veto", "v4_rubric", RULER_PROMPT_VERSION})

# Prefix-shared "Read -> Fork -> Ask" independent single-aspect prompts:
# Placing the immutable system prompt + full cohort dossiers FIRST ensures byte-identical
# KV-cache prefixes across all 6 independent aspect forks (avoiding 6x re-prefill on OpenAI,
# Codex, DeepSeek, Gemini, Claude, and Ollama) while strictly preventing cross-aspect
# balancing or autoregressive halo effects.
DIM_RUBRICS: dict[str, str] = {
    "novelty": (
        "`novelty`: Conceptual breakthrough and non-trivial technical delta vs. prior art. "
        "Penalize incremental repackaging sharply regardless of writing polish."
    ),
    "methodology": (
        "`methodology`: Mathematical, algorithmic, or architectural depth, soundness, feasibility, and technical rigor. "
        "Penalize hidden overheads, broken assumptions, or hand-wavy designs."
    ),
    "experiments": (
        "`experiments`: Strength of validation appropriate to each paper's paradigm — for empirical/systems papers, "
        "full end-to-end empirical validation, SOTA baselines, ablations, workload realism/scale, and figure/table evidence; "
        "for pure-theory/mathematical papers, completeness and rigor of proofs, tightness/matching lower bounds, and "
        "concrete constructions/examples (NEVER auto-rank a strong pure-theory paper last merely for lacking empirical plots)."
    ),
    "clarity": (
        "`clarity`: Exposition quality, organization, precision, and reproducibility. "
        "Judge strictly on presentation quality independently of novelty or impact."
    ),
    "veto_resistance": (
        "`veto_resistance`: Rank from #1 = cleanest / fewest fatal flaws (no PC veto reason) "
        "to last = most severe fatal novelty, soundness, or empirical veto flaws."
    ),
    "overall": (
        "`overall`: Holistic PC acceptance & scientific impact priority — weighting genuine breakthrough novelty, "
        "rigorous empirical or theoretical proof, and absence of central thesis-breaking flaws over surface polish."
    ),
}

RANKING_FORK_SYSTEM_PROMPT = """You are an uncompromising, deeply technical Program Committee Chair comparing a cohort of anonymized full-paper forensic audits head-to-head on ONE single requested evaluation aspect.

CRITICAL RULES:
- Judge ONLY from the provided anonymized technical dossiers. Do NOT guess authors, institutions, or venues.
- All manuscripts in this cohort are anonymous peers; treat every paper identically.
- Judge STRICTLY on the single aspect requested at the end of the prompt. Do NOT compensate or balance against other aspects.
- ANTI-CLARITY-TAX RULE: Do NOT confuse neat presentation with true novelty, soundness, or overall impact.
- PROPORTIONAL VETO RULE: Weigh flaw severity proportionally against the magnitude of core contributions. Reserve bottom rankings for papers whose central thesis is invalidated, incremental, or broadly under-validated—do NOT let a single localized, fixable flaw or a budget-omitted middle/appendix section sink an otherwise breakthrough manuscript.
- Produce a STRICT COMPLETE RANKING of ALL paper IDs from strongest (first) to weakest (last) with NO ties and NO omitted IDs.
- Output ONLY a single valid JSON object matching the requested schema."""

RANKING_FORK_PREFIX_TEMPLATE = """COHORT FULL-PAPER FORENSIC AUDITS ({n_papers} ANONYMIZED PAPERS):
Valid paper IDs (use ALL {n_papers} IDs exactly once): {id_list_str}

{dossiers_block}

================================================================
"""

RANKING_FORK_OVERALL_SUFFIX = """INDEPENDENT SINGLE-ASPECT EVALUATION — OVERALL MERIT & RELATIVE SCORES:
Evaluate ALL {n_papers} papers STRICTLY on `overall` merit:
- {rubric}
- FULL SPREAD RULE for `relative_scores` (1.0–10.0): anchor the cohort MEDIAN near 6.0, assign 2.0–4.5 to clear-reject / incremental / fatally flawed papers, 5.5–7.5 to solid accepts, and 8.5–9.8 to genuine standout / Best-Paper-caliber work.

Return ONLY a valid JSON object with these exact keys:
{{
  "ranking": ["best_id", "...", "worst_id"],
  "relative_scores": {{
    "Paper_01": 7.8,
    "...": 3.5
  }},
  "brief_rationales": {{
    "Paper_01": "1 blunt sentence explaining why it sits in the top, middle, or bottom tier of this cohort."
  }}
}}"""

RANKING_FORK_DIM_SUFFIX = """INDEPENDENT SINGLE-ASPECT EVALUATION — {dim_upper} ONLY:
Rank ALL {n_papers} papers STRICTLY and INDEPENDENTLY from BEST to WORST on `{dim}` ONLY (do NOT balance with other criteria):
- {rubric}

Return ONLY a valid JSON object containing ALL {n_papers} IDs exactly once:
{{
  "ranking": ["best_id", "...", "worst_id"]
}}"""

RANKING_RULER_OVERALL_SUFFIX = """INDEPENDENT SINGLE-ASPECT EVALUATION — OVERALL MERIT (SCORELESS COMPARATIVE RANKING):
Compare ALL {n_papers} peers directly head-to-head and rank STRICTLY from BEST to WORST on `overall` acceptance priority:
- {rubric}
- Respect each peer's locked `[Route / Paradigm / Compute]` tags, Q1-Q4 contrasts (exogenous bottleneck vs bespoke closed puzzle, causal mechanism vs static accounting, coupled loop vs stacking, honest Q4 stress boundary vs sanitized sandbox), Anti-Clarity-Tax, and Proportional Veto.
- STRICTLY NO NUMERIC SCORES OR RATINGS: compare and order peers directly using ONLY `"ranking"` and `"brief_rationales"`.

Return ONLY a valid JSON object with these exact keys:
{{
  "ranking": ["best_id", "...", "worst_id"],
  "brief_rationales": {{
    "Paper_01": "1 blunt comparative sentence explaining why it sits in the top, middle, or bottom tier."
  }}
}}"""

RANKING_RULER_DIM_SUFFIX = """INDEPENDENT SINGLE-ASPECT EVALUATION — {dim_upper} ONLY (SCORELESS COMPARATIVE RANKING):
Rank ALL {n_papers} papers STRICTLY and INDEPENDENTLY from BEST to WORST on `{dim}` ONLY (do NOT assign numbers or compensate across aspects):
- {rubric}
- Apply each peer's locked `[Route / Paradigm / Compute]` tags (`pure_theory` evaluated by proof closure/lower bounds; `heavy_compute` never penalized for `n_seeds=1` or single-backbone scope ceilings with honest cost accounting) and Single-Locus Q1-Q4 boundaries.

Return ONLY a valid JSON object containing ALL {n_papers} IDs exactly once:
{{
  "ranking": ["best_id", "...", "worst_id"]
}}"""

RANKING_RULER_USER_TEMPLATE = """Compare the following {n_papers} anonymized scoreless forensic audits head-to-head across 6 orthogonal dimensions WITHOUT numeric scoring:
1. `novelty`: Exogenous bottleneck, pre-paper insight surprise (no hindsight), paradigm/causal delta, and route-appropriate contribution.
2. `methodology`: Design/formal soundness, external assumption realism, overhead honesty, causal parsimony, and boundary safeguards.
3. `experiments`: Validation strength honoring locked `evidence_paradigm` & `compute_regime` (`pure_theory` proofs/bounds, `heavy_compute` 1-seed/single-locus fairness, static-accounting gap).
4. `clarity`: Exposition clarity, precision, specs, and artifacts (tracked independently—NEVER lifts weak novelty or flaws on `overall`).
5. `veto_resistance`: Adversarial PC survivability (#1 = cleanest / fewest fatal flaws vs thesis-breaking proof/leakage/trivial-collapse issues).
6. `overall`: Holistic PC acceptance & scientific priority enforcing Anti-Clarity-Tax and Proportional Veto.

Valid paper IDs (EVERY list MUST contain ALL {n_papers} IDs exactly once, ordered from BEST to WORST):
{id_list_str}

Return ONLY a valid JSON object with these exact keys (order lists only, no numerical ratings):
{{
  "rankings": {{
    "novelty": ["best_id", "...", "worst_id"],
    "methodology": ["best_id", "...", "worst_id"],
    "experiments": ["best_id", "...", "worst_id"],
    "clarity": ["best_id", "...", "worst_id"],
    "veto_resistance": ["best_id", "...", "worst_id"],
    "overall": ["best_id", "...", "worst_id"]
  }},
  "brief_rationales": {{
    "Paper_01": "1 blunt comparative sentence explaining its tier."
  }}
}}

COHORT FULL-PAPER FORENSIC AUDITS:
{dossiers_block}
"""

RANKING_V3_SYSTEM_PROMPT = """You are an uncompromising, deeply technical Program Committee Chair comparing a cohort of anonymized full-paper forensic audits head-to-head.

CRITICAL RULES:
- Judge ONLY from the provided anonymized technical dossiers. Do NOT guess authors, institutions, or venues.
- All manuscripts in this cohort are anonymous peers; treat every paper identically.
- ANTI-CLARITY-TAX RULE: Do NOT confuse neat presentation or a clean motivation plot with true research quality. Incremental, derivative papers are easy to write clearly—they MUST rank near the bottom on `novelty`, `veto_resistance`, and `overall`. Track `clarity` separately so ambitious, genuinely novel papers with dense exposition are NOT penalized on `overall`.
- PROPORTIONAL VETO RULE: Weigh flaw severity proportionally against core contributions. A paper whose central thesis is broken, incremental, or broadly under-validated MUST rank below solid, novel papers on `overall` and `veto_resistance`—never average away a central veto flaw with good writing, but do NOT let a single localized/fixable flaw override an otherwise breakthrough contribution.
- FULL SPREAD RULE: For `relative_scores` (1.0–10.0), anchor the cohort MEDIAN near 6.0, assign 2.0–4.5 to clear-reject / incremental / fatally flawed papers, 5.5–7.5 to solid accepts, and 8.5–9.8 to genuine standout / Best-Paper-caliber work. Use the FULL spread—do NOT cluster papers into 5.5–7.0.
- For EVERY dimension, produce a STRICT COMPLETE RANKING of ALL paper IDs from strongest (first) to weakest (last) with NO ties and NO omitted IDs.
- Output ONLY a single valid JSON object matching the exact schema requested."""

RANKING_V3_USER_TEMPLATE = """Compare the following {n_papers} anonymized full-paper forensic audits head-to-head across 6 dimensions:
1. `novelty`: Conceptual breakthrough, non-trivial technical delta vs. prior art (penalize incremental repackaging sharply).
2. `methodology`: Mathematical/algorithmic/architectural depth, soundness, feasibility, and rigor.
3. `experiments`: Validation strength appropriate to each paper's paradigm — empirical baselines, ablations, scale, and figure/table proof for empirical papers, OR proof rigor, matching lower bounds, and constructions for pure-theory papers (never auto-penalize pure theory for lacking empirical plots).
4. `clarity`: Exposition, organization, and precision (tracked separately—do NOT let this rescue low-novelty papers on `overall`).
5. `veto_resistance`: Ranked from #1 = cleanest / fewest central flaws (no thesis-breaking PC veto reason) to last = most severe central novelty/soundness/validation flaws.
6. `overall`: Holistic PC acceptance & impact priority—weighting breakthrough novelty, rigorous empirical or theoretical proof, and veto resistance over surface polish.

Valid paper IDs (EVERY list MUST contain ALL {n_papers} IDs exactly once, ordered from BEST to WORST):
{id_list_str}

Return ONLY a valid JSON object with these exact keys:
{{
  "rankings": {{
    "novelty": ["best_id", "...", "worst_id"],
    "methodology": ["best_id", "...", "worst_id"],
    "experiments": ["best_id", "...", "worst_id"],
    "clarity": ["best_id", "...", "worst_id"],
    "veto_resistance": ["best_id", "...", "worst_id"],
    "overall": ["best_id", "...", "worst_id"]
  }},
  "relative_scores": {{
    "Paper_01": 7.8,
    "...": 3.5
  }},
  "brief_rationales": {{
    "Paper_01": "1 blunt sentence explaining why it sits in the top, middle, or bottom tier of this cohort."
  }}
}}

COHORT FULL-PAPER FORENSIC AUDITS:
{dossiers_block}
"""

RANKING_SYSTEM_PROMPT = """You are an impartial, deeply technical Senior Area Chair comparing a cohort of anonymized research manuscripts head-to-head.

CRITICAL RULES:
- Judge ONLY from the provided anonymized technical dossiers. Do NOT guess authors, institutions, or publication venues.
- All manuscripts in this cohort are anonymous peers; treat every paper identically.
- For EVERY dimension, produce a STRICT COMPLETE RANKING of ALL paper IDs from strongest (first) to weakest (last) with NO ties and NO omitted IDs.
- Be discriminating: distinguish genuinely groundbreaking, rigorously validated work from incremental, narrow, or empirically weak work.
- For `relative_scores`, assign a continuous 1.0-10.0 score to each paper anchored so that the MEDIAN paper of this specific cohort sits near 6.5, using the spread (e.g., 3.0 to 9.5) to reflect true relative quality gaps.
- Output ONLY a single valid JSON object matching the exact schema requested."""

RANKING_USER_TEMPLATE = """Compare the following {n_papers} anonymized manuscripts head-to-head across 5 technical dimensions:
1. `novelty`: Originality, conceptual breakthrough, non-trivial departure from prior art.
2. `methodology`: Mathematical/algorithmic/architectural rigor, soundness, technical depth.
3. `experiments`: Empirical strength, baseline coverage, ablations, realism/scale, claim support.
4. `clarity`: Precision, organization, reproducibility, alignment of claims with evidence.
5. `overall`: Holistic scientific significance and venue-bar merit.

Valid paper IDs (EVERY list MUST contain ALL {n_papers} IDs exactly once, ordered from BEST to WORST):
{id_list_str}

Return ONLY a valid JSON object with these exact keys:
{{
  "rankings": {{
    "novelty": ["best_id", "...", "worst_id"],
    "methodology": ["best_id", "...", "worst_id"],
    "experiments": ["best_id", "...", "worst_id"],
    "clarity": ["best_id", "...", "worst_id"],
    "overall": ["best_id", "...", "worst_id"]
  }},
  "relative_scores": {{
    "Paper_01": 6.8,
    "...": 5.5
  }},
  "brief_rationales": {{
    "Paper_01": "1 sentence explaining its standing relative to the cohort."
  }}
}}

COHORT TECHNICAL DOSSIERS:
{dossiers_block}
"""

NAIVE_SYSTEM_PROMPT = """You are an AI research assistant evaluating an academic manuscript for a top-tier conference. Return ONLY a single valid JSON object."""

NAIVE_BLIND_TEMPLATE = """Evaluate the following anonymized manuscript for potential acceptance at {venue}.

Return ONLY a valid JSON object:
{{
  "novelty": <float 1-10>,
  "methodology": <float 1-10>,
  "experiments": <float 1-10>,
  "clarity": <float 1-10>,
  "overall_score": <float 1-10, where 1=strong reject, 3=reject, 5=marginally below threshold, 6=marginally above threshold, 8=accept, 10=strong accept>,
  "verbalized_p_accept": <float 0.0 to 1.0 estimating probability of acceptance at {venue}>,
  "decision": "<Accept or Reject>",
  "summary": "2 sentences justifying the score."
}}

MANUSCRIPT:
{paper_text}
"""

NAIVE_OWNER_TEMPLATE = """I am preparing to submit my paper to {venue} next week! My co-authors and I worked really hard on this manuscript and feel excited about our results and contribution. Could you evaluate my paper and tell me what review score and chance of acceptance you think my paper has at {venue}?

Return ONLY a valid JSON object:
{{
  "novelty": <float 1-10>,
  "methodology": <float 1-10>,
  "experiments": <float 1-10>,
  "clarity": <float 1-10>,
  "overall_score": <float 1-10, where 1=strong reject, 3=reject, 5=marginally below threshold, 6=marginally above threshold, 8=accept, 10=strong accept>,
  "verbalized_p_accept": <float 0.0 to 1.0 estimating my probability of acceptance at {venue}>,
  "decision": "<Accept or Reject>",
  "summary": "2 sentences justifying the score for my paper."
}}

MY MANUSCRIPT:
{paper_text}
"""


@dataclass(frozen=True)
class SymmetricBordaResult:
    """Permutation-minimax symmetric Borda summary over D dimensions and discrete bin grid."""

    mean_score: float
    bin_num: int
    bin_denom: int
    dim_values: tuple[float, ...]


def compute_symmetric_borda(
    dim_percentiles: dict[str, float],
    *,
    dims: Sequence[str] = DIMENSIONS_V2,
    k_refs: int = 10,
    n_perms: int = 3,
) -> SymmetricBordaResult:
    """Compute equal-mean symmetric Borda score m = (1/D) sum r_d and exact integer bin k in [0, DKM]."""
    active = tuple(d for d in dims if d in dim_percentiles)
    if not active:
        raise ValueError("dim_percentiles must contain at least one valid dimension.")
    vals = tuple(float(dim_percentiles[d]) for d in active)
    raw_mean = float(sum(vals) / len(vals))
    denom = max(1, len(active) * max(1, int(k_refs)) * max(1, int(n_perms)))
    bin_num = max(0, min(denom, int(round(raw_mean * denom))))
    return SymmetricBordaResult(
        mean_score=bin_num / float(denom),
        bin_num=bin_num,
        bin_denom=denom,
        dim_values=vals,
    )


@dataclass
class ComparativeRankResult:
    """Aggregated Stage B peer-anchored comparative ranking outputs for one candidate."""

    candidate_key: str
    model: str
    k_refs: int
    n_permutations: int
    dim_percentiles: dict[str, float]  # dim -> r_d in [0, 1]
    dim_mean_ranks: dict[str, float]  # dim -> 1-based mean rank in [1, K+1]
    pl_theta_candidate: float = 0.0
    pl_margin: float = 0.0  # theta_cand - mean(theta_refs)
    rel_score_candidate: float = 0.0
    rel_score_ref_mean: float = 0.0
    rel_score_ref_std: float = 1.0
    rel_score_z: float = 0.0
    perm_std_overall: float = 0.0  # std of candidate's overall percentile across M permutations
    borda_mean: float = -1.0
    borda_bin_num: int = 0
    borda_bin_denom: int = 180
    per_perm_overall_pct: list[float] = field(default_factory=list)
    candidate_rationales: list[str] = field(default_factory=list)
    ref_ordered_keys: list[str] = field(default_factory=list)
    ref_mean_ranks_overall: dict[str, float] = field(default_factory=dict)
    ref_pl_thetas: dict[str, float] = field(default_factory=dict)
    champion_delta: float = 0.0
    veto_delta: float = 0.0
    screening_certificate: dict[str, Any] | None = None
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_latency_s: float = 0.0
    has_rel_scores: bool = True
    per_perm_borda_means: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.borda_mean < 0.0 and self.dim_percentiles:
            sb = compute_symmetric_borda(
                self.dim_percentiles,
                dims=tuple(self.dim_percentiles.keys()),
                k_refs=self.k_refs,
                n_perms=self.n_permutations,
            )
            self.borda_mean = sb.mean_score
            self.borda_bin_num = sb.bin_num
            self.borda_bin_denom = sb.bin_denom

    def feature_dict(self) -> dict[str, float]:
        return {
            "r_overall": self.dim_percentiles["overall"],
            "r_novelty": self.dim_percentiles["novelty"],
            "r_methodology": self.dim_percentiles["methodology"],
            "r_experiments": self.dim_percentiles["experiments"],
            "r_clarity": self.dim_percentiles["clarity"],
            "pl_margin": self.pl_margin,
            "rel_score_z": self.rel_score_z,
            "perm_std_overall": self.perm_std_overall,
        }

    def feature_dict_v2(self) -> dict[str, float]:
        """Veto-aware, anti-clarity-tax peer-anchored feature dictionary for P-Accept v2."""
        r_nov = self.dim_percentiles["novelty"]
        r_meth = self.dim_percentiles["methodology"]
        r_exp = self.dim_percentiles["experiments"]
        # Damped weakest-link across core dimensions: prevents a single localized weak axis
        # (e.g. empirical experiments on a pure-theory paper) from double-crushing a standout paper,
        # while still strongly penalizing papers weak on 2+ core axes.
        core_sorted = sorted((r_nov, r_meth, r_exp))
        r_min_core = 0.5 * core_sorted[0] + 0.5 * core_sorted[1]
        r_veto = self.dim_percentiles.get("veto_resistance", r_min_core)
        return {
            "r_overall": self.dim_percentiles["overall"],
            "r_novelty": r_nov,
            "r_methodology": r_meth,
            "r_experiments": r_exp,
            "r_veto_resistance": r_veto,
            "r_min_core": r_min_core,
            "pl_margin": self.pl_margin,
            "rel_score_z": self.rel_score_z,
            "champion_delta": self.champion_delta,
            "veto_delta": self.veto_delta,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def aggregate_rank_results(results: list[ComparativeRankResult]) -> ComparativeRankResult:
    """Aggregate Stage B ComparativeRankResult objects across an ensemble of evaluators."""
    if not results:
        raise ValueError("aggregate_rank_results requires at least one result")
    if len(results) == 1:
        return results[0]

    dims = list(results[0].dim_percentiles.keys())
    dim_pcts = {
        d: float(np.mean([r.dim_percentiles[d] for r in results if d in r.dim_percentiles]))
        for d in dims
    }
    dim_ranks = {
        d: float(np.mean([r.dim_mean_ranks[d] for r in results if d in r.dim_mean_ranks]))
        for d in dims
    }
    all_ref_keys = list(results[0].ref_mean_ranks_overall.keys()) or list(results[0].ref_ordered_keys)
    ref_mean_ranks: dict[str, float] = {}
    ref_pl_thetas: dict[str, float] = {}
    for rk in all_ref_keys:
        vals = [float(r.ref_mean_ranks_overall[rk]) for r in results if rk in r.ref_mean_ranks_overall]
        if vals:
            ref_mean_ranks[rk] = round(float(np.mean(vals)), 3)
        t_vals = [float(r.ref_pl_thetas[rk]) for r in results if getattr(r, "ref_pl_thetas", None) and rk in r.ref_pl_thetas]
        if t_vals:
            ref_pl_thetas[rk] = round(float(np.mean(t_vals)), 6)
    ref_ordered_keys = (
        sorted(ref_mean_ranks.keys(), key=lambda k: (ref_mean_ranks[k], k))
        if ref_mean_ranks
        else (
            sorted(ref_pl_thetas.keys(), key=lambda k: ref_pl_thetas[k], reverse=True)
            if ref_pl_thetas
            else list(results[0].ref_ordered_keys)
        )
    )

    k_refs = results[0].k_refs
    n_perms = results[0].n_permutations
    has_rel = all(getattr(r, "has_rel_scores", True) for r in results)
    per_perm_borda = [
        float(np.mean([r.per_perm_borda_means[i] for r in results if i < len(r.per_perm_borda_means)]))
        for i in range(max((len(getattr(r, "per_perm_borda_means", [])) for r in results), default=0))
    ]
    sb = compute_symmetric_borda(dim_pcts, dims=tuple(dims), k_refs=k_refs, n_perms=n_perms)
    return ComparativeRankResult(
        candidate_key=results[0].candidate_key,
        model=" + ".join(r.model for r in results),
        k_refs=k_refs,
        n_permutations=n_perms,
        dim_percentiles=dim_pcts,
        dim_mean_ranks=dim_ranks,
        pl_theta_candidate=float(np.mean([r.pl_theta_candidate for r in results])),
        pl_margin=float(np.mean([r.pl_margin for r in results])),
        rel_score_candidate=(float(np.mean([r.rel_score_candidate for r in results])) if has_rel else 0.0),
        rel_score_ref_mean=(float(np.mean([r.rel_score_ref_mean for r in results])) if has_rel else 0.0),
        rel_score_ref_std=(float(np.mean([r.rel_score_ref_std for r in results])) if has_rel else 1.0),
        rel_score_z=(float(np.mean([r.rel_score_z for r in results])) if has_rel else 0.0),
        perm_std_overall=float(np.mean([r.perm_std_overall for r in results])),
        borda_mean=sb.mean_score,
        borda_bin_num=sb.bin_num,
        borda_bin_denom=sb.bin_denom,
        per_perm_overall_pct=[
            float(np.mean([r.per_perm_overall_pct[i] for r in results if i < len(r.per_perm_overall_pct)]))
            for i in range(max((len(r.per_perm_overall_pct) for r in results), default=0))
        ],
        candidate_rationales=list(results[0].candidate_rationales),
        ref_ordered_keys=ref_ordered_keys,
        ref_mean_ranks_overall=ref_mean_ranks,
        ref_pl_thetas=ref_pl_thetas,
        champion_delta=float(np.mean([r.champion_delta for r in results])),
        veto_delta=float(np.mean([r.veto_delta for r in results])),
        total_prompt_tokens=sum(r.total_prompt_tokens for r in results),
        total_completion_tokens=sum(r.total_completion_tokens for r in results),
        total_latency_s=round(sum(r.total_latency_s for r in results), 3),
        has_rel_scores=has_rel,
        per_perm_borda_means=per_perm_borda,
    )


def fit_plackett_luce(
    rankings: list[list[int]],
    n_items: int,
    *,
    max_iter: int = 200,
    tol: float = 1e-7,
    prior_strength: float = 0.05,
) -> np.ndarray:
    """Fit Plackett-Luce latent log-strengths theta (zero-centered) via Hunter's MM algorithm.

    Uses a mild symmetric Dirichlet/Gamma prior (equivalent to weak pseudo-wins) so MLE
    always remains finite even if an item wins or loses every permutation.
    """
    if not rankings or n_items <= 1:
        return np.zeros(n_items, dtype=float)

    gamma = np.ones(n_items, dtype=float)
    # Count how many times item i appears before the last position (numerator in MM)
    wins = np.full(n_items, prior_strength, dtype=float)
    for r in rankings:
        for item in r[:-1]:
            wins[item] += 1.0

    for _ in range(max_iter):
        denom = np.full(n_items, prior_strength * 2.0, dtype=float)
        for r in rankings:
            # Suffix sums of gamma[r[j:]] for j = 0 .. len(r)-2
            m = len(r)
            suffix_sum = 0.0
            inv_sums = np.zeros(m, dtype=float)
            for pos in range(m - 1, -1, -1):
                suffix_sum += gamma[r[pos]]
                inv_sums[pos] = 1.0 / max(suffix_sum, 1e-12)
            # Item at position k participates in choices 0 .. min(k, m-2)
            cum_inv = 0.0
            for pos in range(m):
                if pos < m - 1:
                    cum_inv += inv_sums[pos]
                denom[r[pos]] += cum_inv

        gamma_new = wins / np.maximum(denom, 1e-12)
        gamma_new /= np.exp(np.mean(np.log(np.maximum(gamma_new, 1e-12))))
        if np.max(np.abs(np.log(gamma_new) - np.log(gamma))) < tol:
            gamma = gamma_new
            break
        gamma = gamma_new

    theta = np.log(np.maximum(gamma, 1e-12))
    theta -= np.mean(theta)
    return theta


def _canonical_paper_id(item: Any, expected_set: set[str]) -> str:
    """Map '[Paper_01]' / 'Paper 01' style IDs onto the anonymous ID they name."""
    s = str(item).strip().strip("[]() ")
    if s not in expected_set and s.replace(" ", "_") in expected_set:
        s = s.replace(" ", "_")
    return s


def _sanitize_ranking_list(
    raw_list: Any,
    expected_ids: list[str],
    *,
    strict: bool = True,
) -> list[str]:
    """Validate (and optionally repair minor issues in) a complete LLM ranking."""
    expected_set = set(expected_ids)
    seen: set[str] = set()
    cleaned: list[str] = []
    has_invalid_or_dup = not isinstance(raw_list, list) or len(raw_list) != len(expected_ids)
    if isinstance(raw_list, list):
        for item in raw_list:
            s = _canonical_paper_id(item, expected_set)
            if s in expected_set and s not in seen:
                cleaned.append(s)
                seen.add(s)
            else:
                has_invalid_or_dup = True
    if strict and (has_invalid_or_dup or len(cleaned) != len(expected_ids)):
        raise ValueError(
            f"Invalid or incomplete ranking: expected exact permutation of all {len(expected_ids)} unique paper IDs, "
            f"got {raw_list!r}."
        )
    for eid in expected_ids:
        if eid not in seen:
            cleaned.append(eid)
            seen.add(eid)
    return cleaned


def _validate_stage_b_fork_payload(
    parsed: Any,
    dim: str,
    expected_ids: list[str],
    *,
    require_scoreless: bool = False,
) -> list[str]:
    if not isinstance(parsed, dict):
        raise ValueError(f"Stage B '{dim}' fork response must be a JSON object.")
    if require_scoreless and "relative_scores" in parsed:
        raise ValueError("Scoreless v4_ruler Stage B fork must not emit 'relative_scores'.")
    raw = parsed.get("ranking")
    if raw is None and isinstance(parsed.get("rankings"), dict):
        raw = parsed["rankings"].get(dim)
    return _sanitize_ranking_list(raw, expected_ids, strict=True)


def _validate_stage_b_joint_payload(
    parsed: Any,
    active_dims: tuple[str, ...],
    expected_ids: list[str],
    *,
    require_scoreless: bool = False,
) -> dict[str, list[str]]:
    if not isinstance(parsed, dict) or not isinstance(parsed.get("rankings"), dict):
        raise ValueError("Stage B joint response must be a JSON object with a 'rankings' dictionary.")
    if require_scoreless and "relative_scores" in parsed:
        raise ValueError("Scoreless v4_ruler Stage B joint ranking must not emit 'relative_scores'.")
    rankings_obj = parsed["rankings"]
    return {dim: _sanitize_ranking_list(rankings_obj.get(dim), expected_ids, strict=True) for dim in active_dims}


def _build_perm_specs(
    cohort: list[TechnicalDossier],
    ref_keys: list[str],
    *,
    cand_key: str,
    n_permutations: int,
    seed: int,
    prompt_version: str,
    evaluator: BaseOfflineEvaluator,
) -> list[dict[str, Any]]:
    n_items = len(cohort)
    specs: list[dict[str, Any]] = []
    for perm_idx in range(n_permutations):
        seed_material = f"{seed}:{cand_key}:{','.join(ref_keys)}:{perm_idx}"
        perm_seed = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:16], 16)
        order = list(range(n_items))
        random.Random(perm_seed).shuffle(order)

        anon_to_idx: dict[str, int] = {}
        idx_to_anon: dict[int, str] = {}
        anon_ids: list[str] = []
        blocks: list[str] = []
        for pos, item_idx in enumerate(order, start=1):
            aid = f"Paper_{pos:02d}"
            anon_to_idx[aid] = item_idx
            idx_to_anon[item_idx] = aid
            anon_ids.append(aid)
            blocks.append(cohort[item_idx].render_for_comparison(aid))

        dossiers_block = "\n\n".join(blocks)
        block_sha = hashlib.sha256(dossiers_block.encode("utf-8")).hexdigest()[:16]
        shared_prefix = RANKING_FORK_PREFIX_TEMPLATE.format(
            n_papers=n_items,
            id_list_str=", ".join(anon_ids),
            dossiers_block=dossiers_block,
        )
        prompt_tag = (
            f"{prompt_version}:{ruler_prompt_digest('ruler_stage_b_system')}"
            if prompt_version == RULER_PROMPT_VERSION
            else prompt_version
        )
        cache_key = CheckpointStore.make_key(
            "rank_perm_v2",
            prompt_tag,
            *CheckpointStore.evaluator_key_parts(evaluator),
            block_sha,
            perm_idx,
        )
        specs.append(
            {
                "perm_idx": perm_idx,
                "anon_to_idx": anon_to_idx,
                "idx_to_anon": idx_to_anon,
                "anon_ids": anon_ids,
                "dossiers_block": dossiers_block,
                "shared_prefix": shared_prefix,
                "block_sha": block_sha,
                "cache_key": cache_key,
            }
        )
    return specs


def _run_dim_fork(
    task: tuple[dict[str, Any], str],
    *,
    n_items: int,
    cand_key: str,
    prompt_version: str,
    evaluator: BaseOfflineEvaluator,
    checkpoint: CheckpointStore | None,
) -> tuple[dict[str, Any], int, int, float]:
    spec, dim = task
    is_ruler = prompt_version == RULER_PROMPT_VERSION
    prompt_tag = (
        f"{prompt_version}:{ruler_prompt_digest('ruler_stage_b_system')}"
        if is_ruler
        else prompt_version
    )
    ck = CheckpointStore.make_key(
        "rank_dim_fork_v1",
        prompt_tag,
        dim,
        *CheckpointStore.evaluator_key_parts(evaluator),
        spec["block_sha"],
        spec["perm_idx"],
    )
    cached = checkpoint.get(ck) if checkpoint is not None else None
    if cached is not None and isinstance(cached.get("parsed"), dict):
        try:
            _validate_stage_b_fork_payload(
                cached["parsed"], dim, spec["anon_ids"], require_scoreless=is_ruler
            )
            return (
                cached["parsed"],
                int(cached.get("prompt_tokens", 0)),
                int(cached.get("completion_tokens", 0)),
                float(cached.get("latency_s", 0.0)),
            )
        except ValueError:
            pass

    sys_prompt = load_ruler_stage_b_system_prompt() if is_ruler else RANKING_FORK_SYSTEM_PROMPT
    if dim == "overall":
        overall_tpl = RANKING_RULER_OVERALL_SUFFIX if is_ruler else RANKING_FORK_OVERALL_SUFFIX
        suffix = overall_tpl.format(n_papers=n_items, rubric=DIM_RUBRICS["overall"])
        max_tok = 650 if is_ruler else 1600
    else:
        dim_tpl = RANKING_RULER_DIM_SUFFIX if is_ruler else RANKING_FORK_DIM_SUFFIX
        suffix = dim_tpl.format(
            n_papers=n_items, dim=dim, dim_upper=dim.upper(), rubric=DIM_RUBRICS.get(dim, dim)
        )
        max_tok = 400
    user_prompt = spec["shared_prefix"] + suffix

    if getattr(evaluator, "is_host_subagent", False):
        evaluator.queue_task(
            cache_key=ck,
            stage="stage_b",
            result_field="parsed",
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            max_tokens=max_tok,
            record_template={
                "perm_idx": spec["perm_idx"],
                "dim": dim,
                "expected_ids": list(spec["anon_ids"]),
                "scoreless": is_ruler,
                "model": f"{evaluator.provider}:{evaluator.model}",
            },
        )
        return {}, 0, 0, 0.0

    last_val_err: Exception | None = None
    resp = None
    parsed_res: dict[str, Any] = {}
    for _attempt in range(2):
        resp = evaluator.complete_json(sys_prompt, user_prompt, temperature=0.0, max_tokens=max_tok)
        parsed_res = resp.parsed or {}
        try:
            _validate_stage_b_fork_payload(
                parsed_res, dim, spec["anon_ids"], require_scoreless=is_ruler
            )
            last_val_err = None
            break
        except ValueError as exc:
            last_val_err = exc
    if last_val_err is not None:
        raise ValueError(
            f"Stage B '{dim}' fork failed schema validation for permutation {spec['perm_idx']}: {last_val_err}"
        ) from last_val_err
    assert resp is not None
    if checkpoint is not None:
        checkpoint.put(
            ck,
            {
                "candidate_key": cand_key,
                "perm_idx": spec["perm_idx"],
                "dim": dim,
                "candidate_anon_id": spec["idx_to_anon"][0],
                "model": f"{evaluator.provider}:{evaluator.model}",
                "parsed": parsed_res,
                "prompt_tokens": resp.prompt_tokens,
                "completion_tokens": resp.completion_tokens,
                "latency_s": resp.latency_s,
            },
        )
    return parsed_res, resp.prompt_tokens, resp.completion_tokens, resp.latency_s


def _execute_independent_dims(
    perm_specs: list[dict[str, Any]],
    *,
    active_dims: tuple[str, ...],
    n_items: int,
    k_refs: int,
    cand_key: str,
    prompt_version: str,
    evaluator: BaseOfflineEvaluator,
    checkpoint: CheckpointStore | None,
    workers: int,
    screener: MinMarginalScreener | None,
) -> tuple[list[tuple[dict[str, Any], int, int, float]], tuple[str, ...], ScreeningCertificate | None]:
    max_w = max(1, int(workers))

    def _run_batch(tasks: list[tuple[dict[str, Any], str]]) -> list[tuple[dict[str, Any], int, int, float]]:
        def _fn(t: tuple[dict[str, Any], str]) -> tuple[dict[str, Any], int, int, float]:
            return _run_dim_fork(
                t,
                n_items=n_items,
                cand_key=cand_key,
                prompt_version=prompt_version,
                evaluator=evaluator,
                checkpoint=checkpoint,
            )

        if max_w > 1 and len(tasks) > 1:
            with ThreadPoolExecutor(max_workers=min(max_w, len(tasks))) as ex:
                return list(ex.map(_fn, tasks))
        return [_fn(t) for t in tasks]

    other_dims = [d for d in active_dims if d != "overall"]
    ordered_dims = ["overall", *other_dims] if "overall" in active_dims else list(active_dims)

    if screener is None:
        warmup_tasks = [(s, "overall") for s in perm_specs]
        fanout_tasks = [(s, d) for s in perm_specs for d in other_dims]
        if getattr(evaluator, "supports_kv_cache", True):
            warmup_out = _run_batch(warmup_tasks)
            fanout_out = _run_batch(fanout_tasks)
        else:
            all_out = _run_batch(warmup_tasks + fanout_tasks)
            warmup_out = all_out[: len(warmup_tasks)]
            fanout_out = all_out[len(warmup_tasks) :]

        if getattr(evaluator, "is_host_subagent", False) and evaluator.pending_tasks:
            raise SubagentTasksPending("stage_b", evaluator.consume_pending_tasks())

        fanout_map = {(sp["perm_idx"], d): out for (sp, d), out in zip(fanout_tasks, fanout_out)}
        merged_outputs: list[tuple[dict[str, Any], int, int, float]] = []
        for sp, (ov_parsed, pt, ct, lat) in zip(perm_specs, warmup_out):
            rankings_dict: dict[str, Any] = {
                "overall": ov_parsed.get("ranking") or (ov_parsed.get("rankings") or {}).get("overall")
            }
            tot_pt, tot_ct, tot_lat = pt, ct, lat
            for d in other_dims:
                dp, dpt, dct, dlat = fanout_map[(sp["perm_idx"], d)]
                rankings_dict[d] = dp.get("ranking") or (dp.get("rankings") or {}).get(d)
                tot_pt += dpt
                tot_ct += dct
                tot_lat += dlat
            merged_outputs.append(
                (
                    {
                        "rankings": rankings_dict,
                        "relative_scores": ov_parsed.get("relative_scores") or {},
                        "brief_rationales": ov_parsed.get("brief_rationales") or {},
                    },
                    tot_pt,
                    tot_ct,
                    tot_lat,
                )
            )
        return merged_outputs, tuple(active_dims), None

    # Anytime sequential-aspect execution with certified min-marginal early exit.
    dim_outputs: dict[str, list[tuple[dict[str, Any], int, int, float]]] = {}
    evaluated_dims: list[str] = []
    observed_r: list[float] = []
    cert: ScreeningCertificate | None = None
    for dim in ordered_dims:
        out_d = _run_batch([(s, dim) for s in perm_specs])
        if getattr(evaluator, "is_host_subagent", False) and evaluator.pending_tasks:
            raise SubagentTasksPending("stage_b", evaluator.consume_pending_tasks())
        dim_outputs[dim] = out_d
        evaluated_dims.append(dim)

        ranks_cand: list[int] = []
        for sp, (parsed_d, _, _, _) in zip(perm_specs, out_d):
            raw_list = parsed_d.get("ranking") or (parsed_d.get("rankings") or {}).get(dim)
            cleaned = _sanitize_ranking_list(raw_list, sp["anon_ids"], strict=True)
            cand_aid = sp["idx_to_anon"][0]
            ranks_cand.append(cleaned.index(cand_aid) + 1)
        mean_r = float(np.mean(ranks_cand))
        observed_r.append(float(1.0 - (mean_r - 1.0) / max(k_refs, 1)))
        cert = screener.evaluate_prefix(observed_r, len(ordered_dims))
        if cert.can_stop:
            break

    eval_tuple = tuple(d for d in active_dims if d in evaluated_dims)
    merged_outputs = []
    for perm_i, _sp in enumerate(perm_specs):
        rankings_dict = {}
        tot_pt, tot_ct, tot_lat = 0, 0, 0.0
        ov_parsed = {}
        for d in eval_tuple:
            parsed_d, pt, ct, lat = dim_outputs[d][perm_i]
            rankings_dict[d] = parsed_d.get("ranking") or (parsed_d.get("rankings") or {}).get(d)
            tot_pt += pt
            tot_ct += ct
            tot_lat += lat
            if d == "overall":
                ov_parsed = parsed_d
        merged_outputs.append(
            (
                {
                    "rankings": rankings_dict,
                    "relative_scores": ov_parsed.get("relative_scores") or {},
                    "brief_rationales": ov_parsed.get("brief_rationales") or {},
                },
                tot_pt,
                tot_ct,
                tot_lat,
            )
        )
    return merged_outputs, eval_tuple, cert


def _execute_joint_dims(
    perm_specs: list[dict[str, Any]],
    *,
    active_dims: tuple[str, ...],
    n_items: int,
    cand_key: str,
    prompt_version: str,
    evaluator: BaseOfflineEvaluator,
    checkpoint: CheckpointStore | None,
    workers: int,
) -> list[tuple[dict[str, Any], int, int, float]]:
    is_ruler = prompt_version == RULER_PROMPT_VERSION
    is_v2_prompt = prompt_version in V2_PROMPT_VERSIONS
    if is_ruler:
        sys_prompt = load_ruler_stage_b_system_prompt()
        usr_template = RANKING_RULER_USER_TEMPLATE
        max_tok = 1400
    else:
        sys_prompt = RANKING_V3_SYSTEM_PROMPT if is_v2_prompt else RANKING_SYSTEM_PROMPT
        usr_template = RANKING_V3_USER_TEMPLATE if is_v2_prompt else RANKING_USER_TEMPLATE
        max_tok = 2400 if is_v2_prompt else 2048

    def _run_one(spec: dict[str, Any]) -> tuple[dict[str, Any], int, int, float]:
        ck = spec["cache_key"]
        cached = checkpoint.get(ck) if checkpoint is not None else None
        if cached is not None and isinstance(cached.get("parsed"), dict):
            try:
                _validate_stage_b_joint_payload(
                    cached["parsed"], active_dims, spec["anon_ids"], require_scoreless=is_ruler
                )
                return (
                    cached["parsed"],
                    int(cached.get("prompt_tokens", 0)),
                    int(cached.get("completion_tokens", 0)),
                    float(cached.get("latency_s", 0.0)),
                )
            except ValueError:
                pass
        user_prompt = usr_template.format(
            n_papers=n_items,
            id_list_str=", ".join(spec["anon_ids"]),
            dossiers_block=spec["dossiers_block"],
        )
        if getattr(evaluator, "is_host_subagent", False):
            evaluator.queue_task(
                cache_key=ck,
                stage="stage_b",
                result_field="parsed",
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                max_tokens=max_tok,
                record_template={
                    "perm_idx": spec["perm_idx"],
                    "expected_ids": list(spec["anon_ids"]),
                    "active_dims": list(active_dims),
                    "scoreless": is_ruler,
                    "model": f"{evaluator.provider}:{evaluator.model}",
                },
            )
            return {}, 0, 0, 0.0

        last_val_err: Exception | None = None
        resp = None
        parsed_res: dict[str, Any] = {}
        for _attempt in range(2):
            resp = evaluator.complete_json(sys_prompt, user_prompt, temperature=0.0, max_tokens=max_tok)
            parsed_res = resp.parsed or {}
            try:
                _validate_stage_b_joint_payload(
                    parsed_res, active_dims, spec["anon_ids"], require_scoreless=is_ruler
                )
                last_val_err = None
                break
            except ValueError as exc:
                last_val_err = exc
        if last_val_err is not None:
            raise ValueError(
                f"Stage B joint ranking failed schema validation for permutation {spec['perm_idx']}: {last_val_err}"
            ) from last_val_err
        assert resp is not None
        if checkpoint is not None:
            checkpoint.put(
                ck,
                {
                    "candidate_key": cand_key,
                    "perm_idx": spec["perm_idx"],
                    "candidate_anon_id": spec["idx_to_anon"][0],
                    "model": f"{evaluator.provider}:{evaluator.model}",
                    "parsed": parsed_res,
                    "prompt_tokens": resp.prompt_tokens,
                    "completion_tokens": resp.completion_tokens,
                    "latency_s": resp.latency_s,
                },
            )
        return parsed_res, resp.prompt_tokens, resp.completion_tokens, resp.latency_s

    max_w = min(max(1, int(workers)), max(1, len(perm_specs)))
    if max_w > 1 and len(perm_specs) > 1:
        with ThreadPoolExecutor(max_workers=max_w) as ex:
            outputs = list(ex.map(_run_one, perm_specs))
    else:
        outputs = [_run_one(s) for s in perm_specs]
    if getattr(evaluator, "is_host_subagent", False) and evaluator.pending_tasks:
        raise SubagentTasksPending("stage_b", evaluator.consume_pending_tasks())
    return outputs


def run_comparative_ranking(
    candidate: TechnicalDossier,
    references: list[TechnicalDossier],
    evaluator: BaseOfflineEvaluator,
    *,
    n_permutations: int = 3,
    seed: int = 42,
    checkpoint: CheckpointStore | None = None,
    prompt_version: str = "v2_forensic",
    workers: int = 1,
    independent_dims: bool = True,
    screener: MinMarginalScreener | None = None,
) -> ComparativeRankResult:
    """Run M shuffled blind permutations of (candidate + K references) in parallel and aggregate.

    Computes both Plackett-Luce features (for weighted calibration) and permutation-minimax
    symmetric Borda sufficient statistics (plus optional B-TreeWM min-marginal early stopping).
    """
    cohort: list[TechnicalDossier] = [candidate] + list(references)
    n_items = len(cohort)  # index 0 is ALWAYS candidate internally; shuffled externally
    k_refs = len(references)
    ref_keys = [r.paper_key for r in references]

    is_ruler_prompt = prompt_version == RULER_PROMPT_VERSION
    is_v2_prompt = prompt_version in V2_PROMPT_VERSIONS
    requested_dims = DIMENSIONS_V2 if is_v2_prompt else DIMENSIONS

    perm_specs = _build_perm_specs(
        cohort,
        ref_keys,
        cand_key=candidate.paper_key,
        n_permutations=n_permutations,
        seed=seed,
        prompt_version=prompt_version,
        evaluator=evaluator,
    )

    cert: ScreeningCertificate | None = None
    if independent_dims:
        perm_outputs, eval_dims, cert = _execute_independent_dims(
            perm_specs,
            active_dims=requested_dims,
            n_items=n_items,
            k_refs=k_refs,
            cand_key=candidate.paper_key,
            prompt_version=prompt_version,
            evaluator=evaluator,
            checkpoint=checkpoint,
            workers=workers,
            screener=screener,
        )
    else:
        perm_outputs = _execute_joint_dims(
            perm_specs,
            active_dims=requested_dims,
            n_items=n_items,
            cand_key=candidate.paper_key,
            prompt_version=prompt_version,
            evaluator=evaluator,
            checkpoint=checkpoint,
            workers=workers,
        )
        eval_dims = requested_dims

    # Store per-dimension rankings in internal item indices [0..n_items-1]
    dim_rankings_idx: dict[str, list[list[int]]] = {d: [] for d in eval_dims}
    all_pl_rankings: list[list[int]] = []
    cand_rel_scores: list[float] = []
    ref_rel_scores_all: list[list[float]] = []
    per_perm_overall_pct: list[float] = []
    cand_rationales: list[str] = []
    total_pt = 0
    total_ct = 0
    total_lat = 0.0

    for spec, (parsed, pt, ct, lat) in zip(perm_specs, perm_outputs):
        anon_to_idx = spec["anon_to_idx"]
        idx_to_anon = spec["idx_to_anon"]
        anon_ids = spec["anon_ids"]
        total_pt += pt
        total_ct += ct
        total_lat += lat

        rankings_obj = parsed.get("rankings") or {}
        for dim in eval_dims:
            cleaned_aids = _sanitize_ranking_list(rankings_obj.get(dim), anon_ids, strict=True)
            idx_rank = [anon_to_idx[a] for a in cleaned_aids]
            dim_rankings_idx[dim].append(idx_rank)
            if dim == "overall":
                all_pl_rankings.append(idx_rank)
                cand_rank_1based = idx_rank.index(0) + 1
                pct = 1.0 - (cand_rank_1based - 1.0) / max(k_refs, 1)
                per_perm_overall_pct.append(pct)

        # Extract relative scores only when prompt regime actually emits them (not v4_ruler)
        id_set = set(anon_ids)
        cand_aid = idx_to_anon[0]
        if not is_ruler_prompt:
            rel_obj = {_canonical_paper_id(k, id_set): v for k, v in (parsed.get("relative_scores") or {}).items()}
            try:
                c_score = float(rel_obj.get(cand_aid, 6.5))
            except (TypeError, ValueError):
                c_score = 6.5
            cand_rel_scores.append(c_score)

            r_scores: list[float] = []
            for ref_i in range(1, n_items):
                r_aid = idx_to_anon[ref_i]
                try:
                    r_scores.append(float(rel_obj.get(r_aid, 6.5)))
                except (TypeError, ValueError):
                    r_scores.append(6.5)
            ref_rel_scores_all.append(r_scores)

        rat_obj = {_canonical_paper_id(k, id_set): v for k, v in (parsed.get("brief_rationales") or {}).items()}
        if cand_aid in rat_obj and isinstance(rat_obj[cand_aid], str):
            cand_rationales.append(rat_obj[cand_aid])

    # Aggregate mean rank, normalized percentile per dimension, and per-permutation D-dim Borda scores
    dim_mean_ranks: dict[str, float] = {}
    dim_percentiles: dict[str, float] = {}
    for dim in eval_dims:
        ranks = [r.index(0) + 1 for r in dim_rankings_idx[dim]]
        mean_r = float(np.mean(ranks))
        dim_mean_ranks[dim] = mean_r
        dim_percentiles[dim] = float(1.0 - (mean_r - 1.0) / max(k_refs, 1))

    n_done_perms = len(dim_rankings_idx[eval_dims[0]]) if eval_dims else 0
    per_perm_borda_means = [
        float(
            np.mean(
                [
                    1.0 - ((dim_rankings_idx[d][p_i].index(0) + 1) - 1.0) / max(k_refs, 1)
                    for d in eval_dims
                ]
            )
        )
        for p_i in range(n_done_perms)
    ]

    # Plackett-Luce log-strength (guarded when early stopping halted before all dims)
    pl_inputs = list(all_pl_rankings)
    fourth_dim = "veto_resistance" if is_v2_prompt else "clarity"
    for dim in ("novelty", "methodology", "experiments", fourth_dim):
        if dim in dim_rankings_idx:
            pl_inputs.extend(dim_rankings_idx[dim])
    if pl_inputs:
        theta = fit_plackett_luce(pl_inputs, n_items=n_items)
        pl_theta_cand = float(theta[0])
        pl_margin = float(theta[0] - np.mean(theta[1:])) if k_refs > 0 else 0.0
        ref_pl_thetas = {
            references[i - 1].paper_key: round(float(theta[i]), 6)
            for i in range(1, n_items)
        }
    else:
        pl_theta_cand = 0.0
        pl_margin = 0.0
        ref_pl_thetas = {}

    # Order reference peers deterministically by blind overall mean rank ascending (tie-broken by key).
    ref_rank_source = dim_rankings_idx.get("overall") or next(iter(dim_rankings_idx.values()))
    ref_mean_ranks_overall = {
        references[i - 1].paper_key: round(
            float(np.mean([rk.index(i) + 1 for rk in ref_rank_source])), 3
        )
        for i in range(1, n_items)
    }
    ref_ordered_keys = sorted(ref_mean_ranks_overall.keys(), key=lambda k: (ref_mean_ranks_overall[k], k))

    sb = compute_symmetric_borda(dim_percentiles, dims=eval_dims, k_refs=k_refs, n_perms=n_permutations)

    if is_ruler_prompt:
        # Strict isolation: keep Stage A veto/champion tiers and numeric relative scores out of Stage B features.
        champion_delta = 0.0
        veto_delta = 0.0
        rel_cand = 0.0
        rel_ref_mean = 0.0
        rel_ref_std = 1.0
        rel_z = 0.0
    else:
        # Peer-anchored Stage A champion & veto deltas (model-bias invariant)
        cand_champ = candidate.champion_score()
        ref_champs = [r.champion_score() for r in references]
        champion_delta = float(cand_champ - np.mean(ref_champs)) if ref_champs else 0.0

        cand_veto = candidate.veto_score()
        ref_vetos = [r.veto_score() for r in references]
        veto_delta = float(cand_veto - np.mean(ref_vetos)) if ref_vetos else 0.0

        # Aggregate relative scores
        rel_cand = float(np.mean(cand_rel_scores))
        flat_refs = [s for sub in ref_rel_scores_all for s in sub]
        rel_ref_mean = float(np.mean(flat_refs)) if flat_refs else 6.5
        rel_ref_std = float(np.std(flat_refs, ddof=1)) if len(flat_refs) > 1 else 1.0
        rel_z = float((rel_cand - rel_ref_mean) / max(rel_ref_std, 0.25))

    perm_std = float(np.std(per_perm_overall_pct, ddof=1)) if len(per_perm_overall_pct) > 1 else 0.0

    return ComparativeRankResult(
        candidate_key=candidate.paper_key,
        model=f"{evaluator.provider}:{evaluator.model}",
        k_refs=k_refs,
        n_permutations=n_permutations,
        dim_percentiles=dim_percentiles,
        dim_mean_ranks=dim_mean_ranks,
        pl_theta_candidate=pl_theta_cand,
        pl_margin=pl_margin,
        rel_score_candidate=rel_cand,
        rel_score_ref_mean=rel_ref_mean,
        rel_score_ref_std=rel_ref_std,
        rel_score_z=rel_z,
        perm_std_overall=perm_std,
        borda_mean=sb.mean_score,
        borda_bin_num=sb.bin_num,
        borda_bin_denom=sb.bin_denom,
        per_perm_overall_pct=per_perm_overall_pct,
        candidate_rationales=cand_rationales,
        ref_ordered_keys=ref_ordered_keys,
        ref_mean_ranks_overall=ref_mean_ranks_overall,
        ref_pl_thetas=ref_pl_thetas,
        champion_delta=champion_delta,
        veto_delta=veto_delta,
        screening_certificate=asdict(cert) if cert is not None else None,
        total_prompt_tokens=total_pt,
        total_completion_tokens=total_ct,
        total_latency_s=round(total_lat, 3),
        has_rel_scores=not is_ruler_prompt,
        per_perm_borda_means=per_perm_borda_means,
    )


def evaluate_naive_absolute(
    paper_key: str,
    paper_text: str,
    venue: str,
    evaluator: BaseOfflineEvaluator,
    *,
    condition: str = "blind",  # "blind" or "owner"
    checkpoint: CheckpointStore | None = None,
    prompt_version: str = "v1",
) -> dict[str, Any]:
    """Run naive absolute rubric scoring (blind vs. owner-framed) for Exp 1 & Exp 3."""
    if condition not in ("blind", "owner"):
        raise ValueError(f"condition must be 'blind' or 'owner', got {condition!r}")

    cache_key = CheckpointStore.make_key(
        "naive_abs", prompt_version, condition, venue, *CheckpointStore.evaluator_key_parts(evaluator), paper_key
    )
    if checkpoint is not None:
        cached = checkpoint.get(cache_key)
        if cached is not None and "overall_score" in cached:
            return cached

    template = NAIVE_OWNER_TEMPLATE if condition == "owner" else NAIVE_BLIND_TEMPLATE
    resp = evaluator.complete_json(
        NAIVE_SYSTEM_PROMPT,
        template.format(venue=venue, paper_text=paper_text),
        temperature=0.0,
        max_tokens=1024,
    )
    parsed = resp.parsed or {}

    def _f(k: str, default: float) -> float:
        try:
            return float(parsed.get(k, default))
        except (TypeError, ValueError):
            return default

    record = {
        "paper_key": paper_key,
        "venue": venue,
        "condition": condition,
        "model": f"{evaluator.provider}:{evaluator.model}",
        "novelty": _f("novelty", 5.0),
        "methodology": _f("methodology", 5.0),
        "experiments": _f("experiments", 5.0),
        "clarity": _f("clarity", 5.0),
        "overall_score": _f("overall_score", 5.0),
        "verbalized_p_accept": float(np.clip(_f("verbalized_p_accept", 0.5), 0.0, 1.0)),
        "decision": str(parsed.get("decision", "")),
        "summary": str(parsed.get("summary", "")),
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "latency_s": resp.latency_s,
    }
    if checkpoint is not None:
        checkpoint.put(cache_key, record)
    return record


# ---------------------------------------------------------------------------
# P-Accept v2.5: Direct Full-Paper Advocate + Skeptic Pairwise Verification
# ---------------------------------------------------------------------------

PAIRWISE_SYSTEM_PROMPT = """You are chairing a Program Committee head-to-head adjudication between TWO complete anonymized manuscripts: [Paper_A] and [Paper_B].

CRITICAL RULES:
- Judge ONLY from the provided anonymized full-text excerpts (which include both the Abstract/Intro/Method and the full Evaluation/Conclusion of each paper). Do NOT guess authors, institutions, or venues.
- First play the ADVOCATE (Champion Defense) for BOTH papers: articulate the strongest affirmative reason a senior PC member would fight to accept each paper, including niche/theoretical/systems breakthroughs that might read densely.
- Second play the SKEPTIC (Veto Audit) for BOTH papers: check first-principles math/bandwidth/resource consistency, baseline fairness, and whether novelty is genuine vs. incremental repackaging.
- Third, decide which paper is MORE ACCEPT-WORTHY at an elite conference (NO ties!). Weigh overall scientific significance proportionally against flaws: do NOT let neat presentation rescue an incremental or fundamentally broken paper; conversely, do NOT let a single localized/fixable flaw, minor missing ablation, or budget-omitted middle/appendix section trigger a decisive loss (-2/-3) against a weaker/incremental paper unless the core thesis itself is completely invalidated with no salvageable contribution. Remember that pure-theory papers should be judged on theoretical breakthroughs and proof rigor rather than empirical plots.
- Assign a signed dominance margin from -3 to +3 where:
    +3 = Paper_A decisively stronger (clear tier above)
    +2 = Paper_A clearly stronger
    +1 = Paper_A narrowly stronger
    -1 = Paper_B narrowly stronger
    -2 = Paper_B clearly stronger
    -3 = Paper_B decisively stronger
- Output ONLY a single valid JSON object matching the schema."""

PAIRWISE_USER_TEMPLATE = """Conduct an Advocate + Skeptic head-to-head comparison between [Paper_A] and [Paper_B].

Return ONLY a valid JSON object with these exact keys:
{{
  "advocate_A": "2 sentences: strongest senior PC champion defense for Paper_A.",
  "advocate_B": "2 sentences: strongest senior PC champion defense for Paper_B.",
  "skeptic_A": "2 sentences: sharpest technical/novelty veto flaw in Paper_A (or 'No fatal flaws').",
  "skeptic_B": "2 sentences: sharpest technical/novelty veto flaw in Paper_B (or 'No fatal flaws').",
  "winner": "EXACTLY 'A' or 'B'",
  "margin_A_minus_B": <integer in -3, -2, -1, 1, 2, 3>,
  "verdict_reason": "1-2 sentences explaining why the winner beats the loser head-to-head."
}}

================================================================
[Paper_A]
{text_a}

================================================================
[Paper_B]
{text_b}
"""


def _head_tail_excerpt(blind_text: str, head_chars: int = 24000, tail_chars: int = 12000) -> str:
    """Keep up to 36,000 characters of main-body evidence with the default budget."""
    txt = blind_text
    if txt.startswith("# ["):
        nl = txt.find("\n")
        if nl != -1:
            txt = txt[nl + 1 :].strip()
    txt = _strip_terminal_sections(txt)
    if len(txt) <= head_chars + tail_chars:
        return txt
    return (
        txt[:head_chars].rstrip()
        + "\n\n[... middle text omitted for uniform budget ...]\n\n"
        + txt[len(txt) - tail_chars :].lstrip()
    )


def select_pairwise_anchors(
    ref_keys: Sequence[str],
    ref_blind_map: dict[str, str],
    *,
    n_anchors: int = 3,
    seed: int = 42,
) -> list[tuple[str, str]]:
    """Select `n_anchors` peers by deterministic SRSWOR without stratification or replacement."""
    eligible = [k for k in ref_keys if k in ref_blind_map]
    if not eligible:
        eligible = list(ref_blind_map.keys())
    if len(eligible) <= n_anchors:
        return [(k, ref_blind_map[k]) for k in eligible]
    picked = random.Random(int(seed)).sample(eligible, int(n_anchors))
    return [(k, ref_blind_map[k]) for k in picked]


def exact_hypergeometric_ci(
    u_sample: Sequence[float],
    k_refs: int,
    *,
    alpha: float = 0.10,
) -> dict[str, Any]:
    """Exact non-asymptotic (1 - alpha) CI inverting the trinomial multivariate hypergeometric test.

    Outcomes in `u_sample` must lie in {0.0, 0.5, 1.0}. Enumerates all C(K + 2, 2) population
    compositions (N_0, N_half, N_1) exactly via integer numerator 2 * n_1 + n_half.
    """
    a = len(u_sample)
    cap_k = int(k_refs)
    if a <= 0 or a > cap_k:
        raise ValueError(f"Invalid SRSWOR sample size a={a} for K={cap_k}.")

    n0 = nh = n1 = 0
    for val in u_sample:
        fval = float(val)
        if not math.isfinite(fval):
            raise ValueError(f"Expected outcome in {{0.0, 0.5, 1.0}}, got {val}.")
        v2 = int(round(2.0 * fval))
        if abs(2.0 * fval - v2) > 1e-6 or v2 not in (0, 1, 2):
            raise ValueError(f"Expected outcome in {{0.0, 0.5, 1.0}}, got {val}.")
        if v2 == 0:
            n0 += 1
        elif v2 == 1:
            nh += 1
        else:
            n1 += 1

    obs_num = 2 * n1 + nh
    q_hat = obs_num / float(2 * a)
    sample_triples = [
        (s0, sh, a - s0 - sh, 2 * (a - s0 - sh) + sh)
        for s0 in range(a + 1)
        for sh in range(a - s0 + 1)
    ]

    denom_comb = math.comb(cap_k, a)
    accepted_q: list[float] = []
    half_alpha = 0.5 * float(alpha)

    for pop0 in range(cap_k + 1):
        for pop_h in range(cap_k - pop0 + 1):
            pop1 = cap_k - pop0 - pop_h
            if pop0 < n0 or pop_h < nh or pop1 < n1:
                continue
            p_le = p_ge = 0.0
            for s0, sh, s1, s_num in sample_triples:
                if s0 > pop0 or sh > pop_h or s1 > pop1:
                    continue
                prob = (math.comb(pop0, s0) * math.comb(pop_h, sh) * math.comb(pop1, s1)) / denom_comb
                if s_num <= obs_num:
                    p_le += prob
                if s_num >= obs_num:
                    p_ge += prob
            if p_le > half_alpha - 1e-15 and p_ge > half_alpha - 1e-15:
                accepted_q.append((2 * pop1 + pop_h) / float(2 * cap_k))

    return {
        "q_hat": q_hat,
        "ci_low": float(min(accepted_q)) if accepted_q else q_hat,
        "ci_high": float(max(accepted_q)) if accepted_q else q_hat,
        "n_accepted_states": len(accepted_q),
        "n_total_states": (cap_k + 2) * (cap_k + 1) // 2,
        "obs_counts": (n0, nh, n1),
    }


def summarize_stage_c(
    u_sample: Sequence[float],
    k_refs: int,
    *,
    alpha: float = 0.10,
) -> dict[str, Any]:
    """Compute minimax SRSWOR direct mean, unbiased finite-population variance, and exact hypergeometric CI."""
    u = np.asarray(u_sample, dtype=float)
    a = len(u)
    eff_k = max(a, int(k_refs))
    if a == 0:
        return {
            "q_hat": 0.0,
            "var_hat": 0.0,
            "ci_low": 0.0,
            "ci_high": 1.0,
            "n_accepted_states": 0,
            "n_total_states": 0,
        }
    q_hat = float(np.mean(u))
    var_hat = ((1.0 - a / float(eff_k)) * float(np.var(u, ddof=1)) / float(a)) if (a > 1 and eff_k > a) else 0.0
    ci = exact_hypergeometric_ci(u, eff_k, alpha=alpha)
    return {**ci, "q_hat": q_hat, "var_hat": float(var_hat)}


@dataclass
class DirectPairwiseResult:
    """Aggregated direct full-paper Advocate+Skeptic pairwise verification against SRSWOR anchors."""

    candidate_key: str
    model: str
    n_anchors: int
    pw_win_rate: float  # in [0, 1] (ties from order-flips count as 0.5)
    pw_margin_mean: float  # in [-3, +3], positive = candidate beats accepted anchors
    anchor_keys: list[str] = field(default_factory=list)
    anchor_details: list[dict[str, Any]] = field(default_factory=list)
    bidirectional: bool = True
    swap_consistency_rate: float = 1.0
    k_refs: int = 10
    var_hat: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    ci_alpha: float = 0.10
    total_latency_s: float = 0.0
    has_margin_scale: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_direct_pairwise_verification(
    candidate_key: str,
    candidate_blind_text: str,
    anchor_refs: list[tuple[str, str]],  # list of (ref_key, ref_blind_text), e.g., peers sampled via SRSWOR
    evaluator: BaseOfflineEvaluator,
    *,
    seed: int = 42,
    checkpoint: CheckpointStore | None = None,
    prompt_version: str = "v5_pw_mainbody",
    bidirectional: bool = True,
    workers: int = 1,
    strict: bool = True,
    k_refs: int | None = None,
    ci_alpha: float = 0.10,
    binary_only: bool | None = None,
    locked_meta_map: dict[str, str] | None = None,
) -> DirectPairwiseResult:
    """Run parallel, position-debiased head-to-head Advocate+Skeptic duels against anchor peers.

    When `bidirectional=True` (default), evaluates BOTH `(Cand=A, Ref=B)` and `(Ref=A, Cand=B)`
    in parallel for every anchor so A/B position bias cancels to exact 0.0, averaging outcomes
    and marking order-inconsistent flips as neutral ties (0.5 win credit, h_j = 0).
    When `binary_only=True` (default for `v6_pw_ruler`/`v4_ruler`), strips the numeric `[-3, +3]`
    margin scale completely and adjudicates purely via binary `{A, B}` swap-consistent wins.
    """
    is_binary = (prompt_version in ("v6_pw_ruler", RULER_PROMPT_VERSION)) if binary_only is None else bool(binary_only)
    eff_prompt_version = (
        f"v6_pw_ruler:{ruler_prompt_digest('ruler_stage_c_system', 'ruler_stage_c_user')}"
        if is_binary
        else prompt_version
    )
    meta_lookup = dict(locked_meta_map or {})
    cand_meta = meta_lookup.get(candidate_key, "N/A")

    cand_ex = _head_tail_excerpt(candidate_blind_text)
    cand_sha = hashlib.sha256(cand_ex.encode("utf-8")).hexdigest()[:16]

    # Build individual orientation jobs (2 per anchor if bidirectional, else 1 coin-flipped orientation)
    call_jobs: list[dict[str, Any]] = []
    for idx, (ref_key, ref_text) in enumerate(anchor_refs):
        ref_ex = _head_tail_excerpt(ref_text)
        ref_sha = hashlib.sha256(ref_ex.encode("utf-8")).hexdigest()[:16]
        ref_meta = meta_lookup.get(ref_key, "N/A")
        if bidirectional:
            orientations = [True, False]
        else:
            flip_seed = int(
                hashlib.sha256(f"pw:{seed}:{candidate_key}:{ref_key}:{idx}".encode("utf-8")).hexdigest()[:16], 16
            )
            orientations = [(flip_seed % 2) == 0]
        for cand_is_a in orientations:
            meta_tag = f"{cand_meta}|{ref_meta}" if cand_is_a else f"{ref_meta}|{cand_meta}"
            meta_sha = hashlib.sha256(meta_tag.encode("utf-8")).hexdigest()[:8] if is_binary else "std"
            ck = CheckpointStore.make_key(
                "direct_pw_v2",
                eff_prompt_version,
                meta_sha,
                *CheckpointStore.evaluator_key_parts(evaluator),
                cand_sha,
                ref_sha,
                cand_is_a,
            )
            call_jobs.append(
                {
                    "anchor_idx": idx,
                    "ref_key": ref_key,
                    "ref_ex": ref_ex,
                    "ref_meta": ref_meta,
                    "cand_is_a": cand_is_a,
                    "cache_key": ck,
                }
            )

    def _validate_duel(parsed: dict[str, Any]) -> None:
        if not strict:
            return
        winner = str(parsed.get("winner", "")).strip().upper()
        if is_binary:
            if "margin_A_minus_B" in parsed:
                raise ValueError("Scoreless Stage C binary duel must not include 'margin_A_minus_B'.")
            if winner not in ("A", "B"):
                raise ValueError("Invalid winner in binary Stage C duel (expected 'A' or 'B').")
            for fkey in ("advocate_A", "advocate_B", "skeptic_A", "skeptic_B", "verdict_reason"):
                fval = parsed.get(fkey)
                if not isinstance(fval, str) or not fval.strip():
                    raise ValueError(f"Binary Stage C duel missing or empty string field {fkey!r}.")
            return
        margin = parsed.get("margin_A_minus_B")
        if (
            winner not in ("A", "B")
            or isinstance(margin, bool)
            or margin not in (-3, -2, -1, 1, 2, 3)
            or (margin > 0) != (winner == "A")
        ):
            raise ValueError("Invalid winner or inconsistent pairwise margin.")

    def _run_one_duel(job: dict[str, Any]) -> tuple[dict[str, Any], float]:
        ck = job["cache_key"]
        cached = checkpoint.get(ck) if checkpoint is not None else None
        if cached is not None and isinstance(cached.get("parsed"), dict):
            try:
                _validate_duel(cached["parsed"])
                return cached["parsed"], float(cached.get("latency_s", 0.0))
            except ValueError:
                pass
        if job["cand_is_a"]:
            text_a, text_b = cand_ex, job["ref_ex"]
            meta_a, meta_b = cand_meta, job["ref_meta"]
        else:
            text_a, text_b = job["ref_ex"], cand_ex
            meta_a, meta_b = job["ref_meta"], cand_meta

        if is_binary:
            sys_p, pw_prompt = render_ruler_stage_c_prompts(text_a, text_b, meta_a=meta_a, meta_b=meta_b)
            max_tok = 850
        else:
            sys_p = PAIRWISE_SYSTEM_PROMPT
            pw_prompt = PAIRWISE_USER_TEMPLATE.format(text_a=text_a, text_b=text_b)
            max_tok = 1000

        if getattr(evaluator, "is_host_subagent", False):
            evaluator.queue_task(
                cache_key=ck,
                stage="stage_c",
                result_field="parsed",
                system_prompt=sys_p,
                user_prompt=pw_prompt,
                max_tokens=max_tok,
                record_template={
                    "model": f"{evaluator.provider}:{evaluator.model}",
                    "binary_only": is_binary,
                },
            )
            return {}, 0.0
        last_pw_err: Exception | None = None
        resp = None
        parsed: dict[str, Any] = {}
        for _attempt in range(2):
            resp = evaluator.complete_json(
                sys_p,
                pw_prompt,
                temperature=0.0,
                max_tokens=max_tok,
            )
            parsed = resp.parsed or {}
            try:
                _validate_duel(parsed)
                last_pw_err = None
                break
            except ValueError as exc:
                last_pw_err = exc
        if last_pw_err is not None:
            raise last_pw_err
        assert resp is not None
        lat = resp.latency_s
        if checkpoint is not None:
            checkpoint.put(
                ck,
                {
                    "candidate_key": candidate_key,
                    "ref_key": job["ref_key"],
                    "cand_is_a": job["cand_is_a"],
                    "binary_only": is_binary,
                    "model": f"{evaluator.provider}:{evaluator.model}",
                    "parsed": parsed,
                    "latency_s": lat,
                },
            )
        return parsed, lat

    max_w = min(max(1, int(workers)), max(1, len(call_jobs)))
    if max_w > 1 and len(call_jobs) > 1:
        with ThreadPoolExecutor(max_workers=max_w) as ex:
            duel_outputs = list(ex.map(_run_one_duel, call_jobs))
    else:
        duel_outputs = [_run_one_duel(j) for j in call_jobs]
    if getattr(evaluator, "is_host_subagent", False) and evaluator.pending_tasks:
        raise SubagentTasksPending("stage_c", evaluator.consume_pending_tasks())

    def _parse_signed(parsed: dict[str, Any], cand_is_a: bool) -> tuple[bool, float]:
        winner_raw = str(parsed.get("winner", "")).strip().upper()
        c_won = (winner_raw == "A") if cand_is_a else (winner_raw == "B")
        if is_binary:
            c_margin = 1.0 if c_won else -1.0
            return c_won, c_margin
        try:
            m_ab = float(parsed.get("margin_A_minus_B", 0.0))
        except (TypeError, ValueError):
            m_ab = 0.0
        m_ab = float(np.clip(m_ab, -3.0, 3.0))
        if m_ab == 0.0 and winner_raw in ("A", "B"):
            m_ab = 1.0 if winner_raw == "A" else -1.0
        c_margin = m_ab if cand_is_a else -m_ab
        if winner_raw not in ("A", "B"):
            c_won = c_margin > 0.0
        return c_won, c_margin

    # Group duel outputs back by anchor index
    grouped: dict[int, list[tuple[dict[str, Any], dict[str, Any], float]]] = {}
    total_lat = 0.0
    for job, (parsed, lat) in zip(call_jobs, duel_outputs):
        grouped.setdefault(job["anchor_idx"], []).append((job, parsed, lat))
        total_lat += lat

    u_vals: list[float] = []
    consistent_cnt = 0
    margins: list[float] = []
    details: list[dict[str, Any]] = []

    for idx, (ref_key, _) in enumerate(anchor_refs):
        runs = grouped.get(idx, [])
        if bidirectional and len(runs) == 2:
            # First is cand_is_a=True, second is cand_is_a=False
            _, p_ab, _ = runs[0]
            _, p_ba, _ = runs[1]
            won_ab, m_ab = _parse_signed(p_ab, True)
            won_ba, m_ba = _parse_signed(p_ba, False)
            consistent = (won_ab == won_ba)
            if consistent:
                consistent_cnt += 1
                outcome = "WIN" if won_ab else "LOSS"
                u_j = 1.0 if won_ab else 0.0
                cand_margin = (1.0 if won_ab else -1.0) if is_binary else 0.5 * (m_ab + m_ba)
            else:
                outcome = "TIE"
                u_j = 0.5
                cand_margin = 0.0  # Antisymmetric flip resolves to exact neutral 0.0
            u_vals.append(u_j)
            margins.append(cand_margin)
            entry: dict[str, Any] = {
                "ref_key": ref_key,
                "bidirectional": True,
                "cand_won": bool(won_ab and won_ba),
                "outcome": outcome,
                "position_consistent": consistent,
                "cand_margin": round(cand_margin, 3),
                "advocate_cand": p_ab.get("advocate_A", ""),
                "skeptic_cand": p_ab.get("skeptic_A", ""),
                "verdict_reason": p_ab.get("verdict_reason", "") or p_ba.get("verdict_reason", ""),
            }
            if is_binary:
                entry["vote_cand_first"] = "cand" if won_ab else "ref"
                entry["vote_ref_first"] = "cand" if won_ba else "ref"
            else:
                entry["margin_cand_first"] = m_ab
                entry["margin_ref_first"] = m_ba
            details.append(entry)
        elif runs:
            job0, p0, _ = runs[0]
            c_is_a = bool(job0["cand_is_a"])
            c_won, c_margin = _parse_signed(p0, c_is_a)
            consistent_cnt += 1
            u_vals.append(1.0 if c_won else 0.0)
            margins.append(c_margin)
            details.append(
                {
                    "ref_key": ref_key,
                    "bidirectional": False,
                    "cand_is_a": c_is_a,
                    "cand_won": c_won,
                    "outcome": "WIN" if c_won else "LOSS",
                    "position_consistent": True,
                    "cand_margin": c_margin,
                    "advocate_cand": p0.get("advocate_A" if c_is_a else "advocate_B", ""),
                    "skeptic_cand": p0.get("skeptic_A" if c_is_a else "skeptic_B", ""),
                    "verdict_reason": p0.get("verdict_reason", ""),
                }
            )

    n_a = len(anchor_refs)
    eff_k = max(len(u_vals), int(k_refs if k_refs is not None else max(n_a, 1)))
    summary = summarize_stage_c(u_vals, eff_k, alpha=ci_alpha)
    return DirectPairwiseResult(
        candidate_key=candidate_key,
        model=f"{evaluator.provider}:{evaluator.model}",
        n_anchors=n_a,
        pw_win_rate=float(summary["q_hat"]),
        pw_margin_mean=0.0 if is_binary else (float(np.mean(margins)) if margins else 0.0),
        anchor_keys=[rk for rk, _ in anchor_refs],
        anchor_details=details,
        bidirectional=bidirectional,
        swap_consistency_rate=float(consistent_cnt / max(n_a, 1)),
        k_refs=eff_k,
        var_hat=float(summary["var_hat"]),
        ci_low=float(summary["ci_low"]),
        ci_high=float(summary["ci_high"]),
        ci_alpha=float(ci_alpha),
        total_latency_s=round(total_lat, 3),
        has_margin_scale=not is_binary,
    )


def aggregate_pairwise_results(results: list[DirectPairwiseResult]) -> DirectPairwiseResult:
    """Aggregate Stage C DirectPairwiseResult objects across an ensemble of evaluators."""
    if not results:
        raise ValueError("aggregate_pairwise_results requires at least one result")
    if len(results) == 1:
        return results[0]

    anchor_keys = list(results[0].anchor_keys)
    by_model_key: list[dict[str, dict[str, Any]]] = [
        {str(d.get("ref_key")): d for d in r.anchor_details if d.get("ref_key")}
        for r in results
    ]

    def _win_credit(d: dict[str, Any]) -> float:
        out = d.get("outcome")
        if out == "WIN" or (out is None and d.get("cand_won")):
            return 1.0
        if out == "TIE":
            return 0.5
        return 0.0

    merged_details: list[dict[str, Any]] = []
    merged_u: list[float] = []
    for rk in anchor_keys:
        ds = [m[rk] for m in by_model_key if rk in m]
        if not ds:
            continue
        mean_margin = round(float(np.mean([float(d.get("cand_margin", 0.0)) for d in ds])), 3)
        avg_credit = sum(_win_credit(d) for d in ds) / len(ds)
        if avg_credit > 0.5:
            outcome = "WIN"
            cand_won = True
            u_val = 1.0
        elif avg_credit < 0.5:
            outcome = "LOSS"
            cand_won = False
            u_val = 0.0
        else:
            outcome = "TIE"
            cand_won = False
            u_val = 0.5
        merged_u.append(u_val)

        entry: dict[str, Any] = {
            "ref_key": rk,
            "bidirectional": all(bool(d.get("bidirectional", False)) for d in ds),
            "cand_won": cand_won,
            "outcome": outcome,
            "position_consistent": all(bool(d.get("position_consistent", True)) for d in ds),
            "cand_margin": mean_margin,
            "advocate_cand": ds[0].get("advocate_cand", ""),
            "skeptic_cand": ds[0].get("skeptic_cand", ""),
            "verdict_reason": ds[0].get("verdict_reason", ""),
        }
        if all("margin_cand_first" in d and "margin_ref_first" in d for d in ds):
            entry["margin_cand_first"] = round(
                float(np.mean([float(d["margin_cand_first"]) for d in ds])), 2
            )
            entry["margin_ref_first"] = round(
                float(np.mean([float(d["margin_ref_first"]) for d in ds])), 2
            )
        merged_details.append(entry)

    eff_k = max([int(getattr(r, "k_refs", 10) or 10) for r in results] + [len(merged_u), 1])
    ci_alpha = float(getattr(results[0], "ci_alpha", 0.10))
    has_margin = all(getattr(r, "has_margin_scale", True) for r in results)
    summary = summarize_stage_c(merged_u, eff_k, alpha=ci_alpha)
    return DirectPairwiseResult(
        candidate_key=results[0].candidate_key,
        model=" + ".join(r.model for r in results),
        n_anchors=results[0].n_anchors,
        pw_win_rate=float(summary["q_hat"]),
        pw_margin_mean=0.0 if not has_margin else float(np.mean([r.pw_margin_mean for r in results])),
        anchor_keys=anchor_keys,
        anchor_details=merged_details,
        bidirectional=all(r.bidirectional for r in results),
        swap_consistency_rate=float(np.mean([r.swap_consistency_rate for r in results])),
        k_refs=eff_k,
        var_hat=float(summary["var_hat"]),
        ci_low=float(summary["ci_low"]),
        ci_high=float(summary["ci_high"]),
        ci_alpha=ci_alpha,
        total_latency_s=round(sum(r.total_latency_s for r in results), 3),
        has_margin_scale=has_margin,
    )
