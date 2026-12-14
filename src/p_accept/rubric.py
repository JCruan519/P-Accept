"""Calibrated forensic rubric engine (Unified Single-Call or Optional Two-Step: Novelty + 5 Dimensions).

Loads the built-in prompt specifications from ``prompts/`` via
``p_accept.resources.bundled_path`` and provides:
1. Safe prompt rendering (preserving literal JSON braces and LaTeX braces).
2. Strict schema, routing-gate, penalty, and arithmetic validation for JSON outputs.
3. Seamless conversion into ``TechnicalDossier`` payloads for ``v4_rubric`` Stage A/B.
4. A standalone, machine-validated diagnostic scorer API for automated research pipelines.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import re
from typing import Any

from p_accept.evaluators.base import BaseOfflineEvaluator, CheckpointStore
from p_accept.resources import bundled_path

RUBRIC_PROMPT_VERSION = "v4_rubric"

PROMPT_FILENAMES: dict[str, str] = {
    "rubric_system": "rubric_system_prompt.md",
    "rubric_user": "rubric_user_prompt.md",
    "novelty_system": "novelty_system_prompt.md",
    "novelty_user": "novelty_user_prompt.md",
    "five_dims_system": "five_dimensions_system_prompt.md",
    "five_dims_user": "five_dimensions_user_prompt.md",
}

NOVELTY_ROUTING_MODES: frozenset[str] = frozenset(
    {"fallback_default", "analytical_diagnostic_route", "strict_novelty_ruler"}
)
NOVELTY_PENALTY_KEYS: tuple[str, ...] = (
    "textbook_assembly_exercise",
    "artificial_closed_assumption_tautology",
    "zero_gain_overcomplexity",
)
EVIDENCE_PARADIGMS: frozenset[str] = frozenset({"empirical", "pure_theory", "hybrid"})
COMPUTE_REGIMES: frozenset[str] = frozenset({"heavy_compute", "light_or_medium_compute"})
POSITIONING_VERDICTS: tuple[str, ...] = (
    "Reject",
    "Borderline_Reject",
    "Borderline_Accept",
    "Accept",
    "Strong_Accept",
)
_POSITIONING_LOOKUP: dict[str, str] = {
    v.lower(): v for v in POSITIONING_VERDICTS
} | {v.lower().replace("_", " "): v for v in POSITIONING_VERDICTS}

FIVE_DIM_SUBAXES: dict[str, tuple[str, ...]] = {
    "methodology": (
        "internal_rigor",
        "assumption_realism",
        "overhead_honesty",
        "mechanism_parsimony",
        "boundary_and_failure_handling",
    ),
    "experiments": (
        "claim_evidence_alignment",
        "baseline_and_tightness_fairness",
        "ablation_and_constructive_rigor",
        "scale_and_realism",
        "statistical_rigor_and_honesty",
    ),
    "clarity": (
        "intuition_and_information_density",
        "structure_and_visual_clarity",
        "precision_and_unambiguity",
        "specification_completeness",
        "code_and_artifact_availability",
    ),
    "veto_resistance": (
        "premise_and_motivation_validity",
        "claim_calibration_and_anti_hype",
        "fatal_flaw_absence",
        "anti_slop_substance_threshold",
        "practical_viability_and_integrity",
    ),
    "overall": (
        "scientific_significance_anchor",
        "evidence_to_claim_credibility",
        "champion_case_strength",
        "veto_impact_calibration",
        "anti_clarity_tax_discipline",
    ),
}

_VISION_ADDENDUM = (
    "ATTACHED VISUAL PAGES:\n"
    "Inspect the attached blind-masked interior page images (figures, architecture diagrams, plots, and tables) "
    "directly and cite concrete observed visual evidence alongside the manuscript text.\n\n"
)


def prompt_path(key: str) -> Path:
    """Resolve the bundled path for one of the four built-in rubric prompts."""
    if key not in PROMPT_FILENAMES:
        raise KeyError(f"Unknown prompt key {key!r}; expected one of {sorted(PROMPT_FILENAMES)}")
    return bundled_path("prompts", PROMPT_FILENAMES[key])


def load_prompt_text(key: str) -> str:
    """Read a built-in rubric prompt markdown file verbatim."""
    path = prompt_path(key)
    if not path.is_file():
        raise FileNotFoundError(f"Built-in rubric prompt missing at {path}")
    return path.read_text(encoding="utf-8")


def rubric_prompt_digest(*, two_step: bool = False) -> str:
    """Return a short content hash of the active rubric prompts to bust stale caches on edits."""
    keys = (
        ("novelty_system", "novelty_user", "five_dims_system", "five_dims_user")
        if two_step
        else ("rubric_system", "rubric_user")
    )
    h = hashlib.sha256()
    for k in keys:
        h.update(k.encode("utf-8"))
        h.update(b"\0")
        h.update(load_prompt_text(k).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:12]


def render_unified_rubric_prompts(paper_text: str, *, use_vision: bool = False) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the single-call unified Stage A rubric."""
    sys_p = load_prompt_text("rubric_system")
    usr_tpl = load_prompt_text("rubric_user")
    if use_vision and "MANUSCRIPT TEXT:" in usr_tpl:
        usr_tpl = usr_tpl.replace("MANUSCRIPT TEXT:", f"{_VISION_ADDENDUM}MANUSCRIPT TEXT:", 1)
    usr_p = _substitute_placeholders(usr_tpl, {"paper_text": paper_text})
    return sys_p, usr_p


def _substitute_placeholders(template: str, replacements: dict[str, str]) -> str:
    """Replace named `{key}` placeholders in a single pass without touching JSON/LaTeX braces."""
    keys_pat = "|".join(re.escape(k) for k in replacements)
    pattern = re.compile(rf"\{{({keys_pat})\}}")
    return pattern.sub(lambda m: replacements[m.group(1)], template)


def render_novelty_prompts(paper_text: str, *, use_vision: bool = False) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the Step-1 Novelty rubric call."""
    sys_p = load_prompt_text("novelty_system")
    usr_tpl = load_prompt_text("novelty_user")
    if use_vision and "MANUSCRIPT TEXT:" in usr_tpl:
        usr_tpl = usr_tpl.replace("MANUSCRIPT TEXT:", f"{_VISION_ADDENDUM}MANUSCRIPT TEXT:", 1)
    usr_p = _substitute_placeholders(usr_tpl, {"paper_text": paper_text})
    return sys_p, usr_p


def format_novelty_context(novelty: dict[str, Any] | str | None) -> str:
    """Format upstream Novelty JSON (or `'N/A'`) for injection into Five-Dimensions."""
    if novelty is None:
        return "N/A"
    if isinstance(novelty, str):
        stripped = novelty.strip()
        return stripped or "N/A"
    import json

    return json.dumps(novelty, indent=2, ensure_ascii=False)


def render_five_dimensions_prompts(
    paper_text: str,
    *,
    novelty_context: dict[str, Any] | str | None = None,
    use_vision: bool = False,
) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the Step-2 Five-Dimensions rubric call."""
    sys_p = load_prompt_text("five_dims_system")
    usr_tpl = load_prompt_text("five_dims_user")
    if use_vision and "MANUSCRIPT TEXT:" in usr_tpl:
        usr_tpl = usr_tpl.replace("MANUSCRIPT TEXT:", f"{_VISION_ADDENDUM}MANUSCRIPT TEXT:", 1)
    usr_p = _substitute_placeholders(
        usr_tpl,
        {
            "novelty_context": format_novelty_context(novelty_context),
            "paper_text": paper_text,
        },
    )
    return sys_p, usr_p


def _require_int(val: Any, low: int, high: int, field_name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{field_name} must be an integer in [{low}, {high}], got {val!r}")
    if val < low or val > high:
        raise ValueError(f"{field_name} out of range [{low}, {high}]: {val}")
    return int(val)


def _require_bool(val: Any, field_name: str) -> bool:
    if not isinstance(val, bool):
        raise ValueError(f"{field_name} must be a boolean, got {val!r}")
    return val


def _require_str(val: Any, field_name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(val, str):
        raise ValueError(f"{field_name} must be a string, got {type(val).__name__}")
    text = val.strip()
    if not allow_empty and not text:
        raise ValueError(f"{field_name} must be a non-empty string")
    return text


def canonical_novelty_tier(score: int, routing_mode: str) -> str:
    """Return the canonical novelty tier string corresponding to `(score, routing_mode)`."""
    if routing_mode == "fallback_default":
        return "Benchmark_Default_Route"
    if score <= 1:
        return "T0_Zero_or_AutoSlop (0-1)"
    if score <= 4:
        return "T1_Incremental_Patch (2-4)"
    if score <= 6:
        return "T2_Solid_Research (5-6)"
    if score <= 8:
        return "T3_Strong_Breakthrough (7-8)"
    return "T4_Paradigm_Leap (9-10)"


def validate_novelty_payload(parsed: Any) -> dict[str, Any]:
    """Validate and normalize a Step-1 Novelty rubric JSON payload.

    Enforces 3-way routing invariants, Gate A (`>= 5`) and Gate B (`True`) rules for
    ``analytical_diagnostic_route``, integer axis ranges, and exact sum arithmetic.
    """
    if not isinstance(parsed, dict):
        raise ValueError("Novelty response must be a JSON object.")

    out = copy.deepcopy(parsed)
    is_bench = _require_bool(out.get("is_benchmark_paper"), "is_benchmark_paper")
    _require_str(out.get("paper_core_claim"), "paper_core_claim")
    _require_str(out.get("human_reviewer_verdict"), "human_reviewer_verdict")

    trap = out.get("slop_and_polish_trap_check")
    if not isinstance(trap, dict):
        raise ValueError("slop_and_polish_trap_check must be a JSON object.")
    _require_str(trap.get("surface_rigor_vs_real_delta"), "slop_and_polish_trap_check.surface_rigor_vs_real_delta")
    _require_bool(trap.get("is_mechanical_ab_or_patchwork"), "slop_and_polish_trap_check.is_mechanical_ab_or_patchwork")
    _require_str(trap.get("hype_claims_debunked"), "slop_and_polish_trap_check.hype_claims_debunked")

    routing = _require_str(out.get("routing_mode"), "routing_mode")
    if routing not in NOVELTY_ROUTING_MODES:
        raise ValueError(f"Invalid routing_mode {routing!r}; expected one of {sorted(NOVELTY_ROUTING_MODES)}")

    core_axes = out.get("core_axes_preliminary")
    if not isinstance(core_axes, dict):
        raise ValueError("core_axes_preliminary must be a JSON object.")
    gate_check = out.get("analytical_channel_gate_check")
    if not isinstance(gate_check, dict):
        raise ValueError("analytical_channel_gate_check must be a JSON object.")
    route_axes = out.get("route_specific_axes")
    if not isinstance(route_axes, dict):
        raise ValueError("route_specific_axes must be a JSON object.")

    if is_bench:
        if routing != "fallback_default":
            raise ValueError(f"is_benchmark_paper=True requires routing_mode='fallback_default', got {routing!r}")
        _require_str(out.get("fallback_default_assessment"), "fallback_default_assessment")
        total = _require_int(out.get("total_novelty_score"), 1, 10, "total_novelty_score")
    else:
        if routing == "fallback_default":
            raise ValueError("routing_mode='fallback_default' is only valid when is_benchmark_paper=True")
        pioneer_score = 0
        if "pioneer_bonus" in out:
            pb = out.get("pioneer_bonus")
            if not isinstance(pb, dict):
                raise ValueError("pioneer_bonus must be a JSON object.")
            pioneer_score = _require_int(pb.get("score"), 0, 2, "pioneer_bonus.score")
            _require_str(pb.get("evidence"), "pioneer_bonus.evidence")

        penalty_score = 0
        if "novelty_penalties" in out:
            np_block = out.get("novelty_penalties")
            if not isinstance(np_block, dict):
                raise ValueError("novelty_penalties must be a JSON object.")
            raw_deduction_sum = 0
            for pkey in NOVELTY_PENALTY_KEYS:
                pitem = np_block.get(pkey)
                if not isinstance(pitem, dict):
                    raise ValueError(f"novelty_penalties.{pkey} must be a JSON object.")
                raw_deduction_sum += _require_int(
                    pitem.get("deduction"), 0, 2, f"novelty_penalties.{pkey}.deduction"
                )
                _require_str(pitem.get("evidence"), f"novelty_penalties.{pkey}.evidence")
            penalty_score = _require_int(
                np_block.get("total_deduction"), 0, 2, "novelty_penalties.total_deduction"
            )
            expected_deduction = min(2, raw_deduction_sum)
            if penalty_score != expected_deduction:
                raise ValueError(
                    f"novelty_penalties.total_deduction ({penalty_score}) does not match "
                    f"min(2, sum of deductions) ({expected_deduction})"
                )

        core_scores: dict[str, int] = {}
        for axis in ("new_problem", "new_paradigm", "insight"):
            item = core_axes.get(axis)
            if not isinstance(item, dict):
                raise ValueError(f"core_axes_preliminary.{axis} must be a JSON object.")
            core_scores[axis] = _require_int(item.get("score"), 0, 2, f"core_axes_preliminary.{axis}.score")
            if axis == "insight":
                _require_str(
                    item.get("why_counter_intuitive_or_clever"),
                    "core_axes_preliminary.insight.why_counter_intuitive_or_clever",
                )
            else:
                _require_str(item.get("evidence"), f"core_axes_preliminary.{axis}.evidence")

        core_sum = sum(core_scores.values())
        declared_sum = _require_int(
            gate_check.get("gate_a_three_axis_sum"), 0, 6, "analytical_channel_gate_check.gate_a_three_axis_sum"
        )
        if declared_sum != core_sum:
            raise ValueError(
                f"gate_a_three_axis_sum ({declared_sum}) does not match new_problem+new_paradigm+insight ({core_sum})"
            )
        declared_a = _require_bool(gate_check.get("gate_a_passed"), "analytical_channel_gate_check.gate_a_passed")
        if declared_a != (core_sum >= 5):
            raise ValueError(
                f"gate_a_passed ({declared_a}) contradicts three-axis sum {core_sum} (>=5 required)"
            )
        gate_b = _require_bool(
            gate_check.get("gate_b_is_major_research_problem"),
            "analytical_channel_gate_check.gate_b_is_major_research_problem",
        )
        channel_unlocked = _require_bool(
            gate_check.get("channel_unlocked"),
            "analytical_channel_gate_check.channel_unlocked",
        )

        scen = route_axes.get("new_scenario") or {}
        alg = route_axes.get("new_algorithm") or {}
        f_imp = route_axes.get("field_impact") or {}
        if not isinstance(scen, dict) or not isinstance(alg, dict) or not isinstance(f_imp, dict):
            raise ValueError("route_specific_axes entries must be JSON objects.")

        if routing == "analytical_diagnostic_route":
            if core_sum < 5:
                raise ValueError(
                    f"analytical_diagnostic_route requires Gate A sum >= 5, got {core_sum}"
                )
            if not gate_b:
                raise ValueError("analytical_diagnostic_route requires gate_b_is_major_research_problem=True")
            if not channel_unlocked:
                raise ValueError("analytical_diagnostic_route contradicts channel_unlocked=False")
            if scen.get("score") is not None or alg.get("score") is not None:
                raise ValueError("new_scenario and new_algorithm scores must be null under analytical_diagnostic_route")
            fi_score = _require_int(f_imp.get("score"), 2, 4, "route_specific_axes.field_impact.score")
            _require_str(f_imp.get("evidence"), "route_specific_axes.field_impact.evidence")
            expected_total = core_sum + fi_score
        else:
            if channel_unlocked:
                raise ValueError("strict_novelty_ruler contradicts channel_unlocked=True")
            if f_imp.get("score") is not None:
                raise ValueError("field_impact.score must be null under strict_novelty_ruler")
            scen_score = _require_int(scen.get("score"), 0, 2, "route_specific_axes.new_scenario.score")
            _require_str(scen.get("evidence"), "route_specific_axes.new_scenario.evidence")
            alg_score = _require_int(alg.get("score"), 0, 2, "route_specific_axes.new_algorithm.score")
            _require_str(alg.get("evidence"), "route_specific_axes.new_algorithm.evidence")
            expected_total = core_sum + scen_score + alg_score

        total = _require_int(out.get("total_novelty_score"), 0, 10, "total_novelty_score")
        capped_expected = max(0, min(10, expected_total + pioneer_score) - penalty_score)
        if total != capped_expected:
            raise ValueError(
                f"Novelty total_novelty_score ({total}) does not match "
                f"max(0, min(10, active axes + pioneer_bonus) - novelty_penalties.total_deduction) ({capped_expected})"
            )

    expected_tier = canonical_novelty_tier(total, routing)
    raw_tier = _require_str(out.get("novelty_tier"), "novelty_tier")
    expected_prefix = expected_tier.split(" ", 1)[0].split("_", 1)[0].lower()
    if not raw_tier.lower().startswith(expected_prefix):
        raise ValueError(
            f"novelty_tier {raw_tier!r} does not match total_novelty_score={total} (expected {expected_tier!r})"
        )
    out["novelty_tier"] = expected_tier
    return out


def validate_five_dimensions_payload(parsed: Any) -> dict[str, Any]:
    """Validate and normalize a Step-2 Five-Dimensions rubric JSON payload.

    Enforces paradigm/compute-regime enums, ``{0, 1, 2}`` integer sub-scores across all
    25 sub-indicators, exact sum arithmetic per dimension, and positioning verdict enum.
    """
    if not isinstance(parsed, dict):
        raise ValueError("Five-dimensions response must be a JSON object.")

    out = copy.deepcopy(parsed)
    routing = out.get("routing_and_regime")
    if not isinstance(routing, dict):
        raise ValueError("routing_and_regime must be a JSON object.")
    paradigm = _require_str(routing.get("evidence_paradigm"), "routing_and_regime.evidence_paradigm")
    if paradigm not in EVIDENCE_PARADIGMS:
        raise ValueError(
            f"Invalid evidence_paradigm {paradigm!r}; expected one of {sorted(EVIDENCE_PARADIGMS)}"
        )
    regime = _require_str(routing.get("compute_regime"), "routing_and_regime.compute_regime")
    if regime not in COMPUTE_REGIMES:
        raise ValueError(
            f"Invalid compute_regime {regime!r}; expected one of {sorted(COMPUTE_REGIMES)}"
        )
    _require_str(routing.get("compute_regime_justification"), "routing_and_regime.compute_regime_justification")

    traps = out.get("forensic_trap_scan")
    if not isinstance(traps, dict):
        raise ValueError("forensic_trap_scan must be a JSON object.")
    for key in (
        "formula_intimidation_or_fragile_assumptions",
        "table_stuffing_or_unfair_baselines",
        "auto_slop_polish_illusion",
    ):
        _require_str(traps.get(key), f"forensic_trap_scan.{key}")

    for dim, subkeys in FIVE_DIM_SUBAXES.items():
        block = out.get(dim)
        if not isinstance(block, dict):
            raise ValueError(f"{dim} must be a JSON object.")
        sub_scores = block.get("sub_scores")
        if not isinstance(sub_scores, dict):
            raise ValueError(f"{dim}.sub_scores must be a JSON object.")
        total = 0
        for sk in subkeys:
            entry = sub_scores.get(sk)
            if not isinstance(entry, dict):
                raise ValueError(f"{dim}.sub_scores.{sk} must be a JSON object.")
            val = _require_int(entry.get("score"), 0, 2, f"{dim}.sub_scores.{sk}.score")
            _require_str(entry.get("evidence"), f"{dim}.sub_scores.{sk}.evidence")
            total += val

        declared = _require_int(block.get("total_score"), 0, 10, f"{dim}.total_score")
        bonus_total = 0
        if dim == "experiments" and "generalization_bonus" in block:
            gb = block.get("generalization_bonus")
            if not isinstance(gb, dict):
                raise ValueError("experiments.generalization_bonus must be a JSON object.")
            arch_b = _require_int(
                gb.get("cross_arch_or_scale_bonus"),
                0,
                1,
                "experiments.generalization_bonus.cross_arch_or_scale_bonus",
            )
            dom_b = _require_int(
                gb.get("cross_domain_dataset_bonus"),
                0,
                1,
                "experiments.generalization_bonus.cross_domain_dataset_bonus",
            )
            _require_str(gb.get("evidence"), "experiments.generalization_bonus.evidence")
            bonus_total = arch_b + dom_b
        expected_dim_total = min(10, total + bonus_total)
        if declared != expected_dim_total:
            raise ValueError(
                f"{dim}.total_score ({declared}) does not match expected score ({expected_dim_total})"
            )

        if dim == "veto_resistance":
            risks = block.get("primary_veto_risks")
            if not isinstance(risks, list) or not risks or not all(isinstance(r, str) and r.strip() for r in risks):
                raise ValueError("veto_resistance.primary_veto_risks must be a non-empty list of strings")
            _require_str(block.get("summary"), "veto_resistance.summary")
        elif dim == "overall":
            raw_verdict = _require_str(block.get("positioning_verdict"), "overall.positioning_verdict")
            canon_verdict = _POSITIONING_LOOKUP.get(raw_verdict.lower())
            if canon_verdict is None:
                raise ValueError(
                    f"Invalid overall.positioning_verdict {raw_verdict!r}; expected one of {POSITIONING_VERDICTS}"
                )
            block["positioning_verdict"] = canon_verdict
            _require_str(block.get("human_pc_chair_summary"), "overall.human_pc_chair_summary")
        else:
            _require_str(block.get("summary"), f"{dim}.summary")

    return out


def validate_unified_rubric_payload(parsed: Any) -> dict[str, Any]:
    """Validate and normalize a unified single-call `{"novelty": ..., "five_dimensions": ...}` payload."""
    if not isinstance(parsed, dict):
        raise ValueError("Unified rubric response must be a JSON object.")
    if "novelty" not in parsed or "five_dimensions" not in parsed:
        raise ValueError("Unified rubric response must contain 'novelty' and 'five_dimensions' keys.")
    nov = validate_novelty_payload(parsed["novelty"])
    five = validate_five_dimensions_payload(parsed["five_dimensions"])
    return {"novelty": nov, "five_dimensions": five}


def derive_fatal_flaw_and_champion(
    novelty: dict[str, Any],
    five_dims: dict[str, Any],
) -> tuple[str, str, str, str]:
    """Map validated rubric scores into `(fatal_flaw_severity, fatal_flaw_reason, champion_strength, champion_reason)`."""
    veto = five_dims["veto_resistance"]
    overall = five_dims["overall"]
    veto_subs = veto["sub_scores"]
    overall_subs = overall["sub_scores"]

    veto_total = int(veto["total_score"])
    overall_total = int(overall["total_score"])
    novelty_total = int(novelty["total_novelty_score"])
    fatal_abs = int(veto_subs["fatal_flaw_absence"]["score"])
    viability = int(veto_subs["practical_viability_and_integrity"]["score"])
    substance = int(veto_subs["anti_slop_substance_threshold"]["score"])
    premise = int(veto_subs["premise_and_motivation_validity"]["score"])
    champ_sub = int(overall_subs["champion_case_strength"]["score"])
    verdict = str(overall["positioning_verdict"])

    if fatal_abs == 0 or viability == 0 or veto_total <= 2:
        flaw_sev = "fatal"
    elif veto_total <= 4 or substance == 0 or premise == 0 or overall_total <= 3 or verdict == "Reject":
        flaw_sev = "major"
    elif veto_total <= 7 or fatal_abs == 1:
        flaw_sev = "minor"
    else:
        flaw_sev = "none"

    risks = [str(r).strip() for r in (veto.get("primary_veto_risks") or []) if str(r).strip()]
    non_empty_risks = [r for r in risks if r.lower() != "none"]
    if flaw_sev == "none" and not non_empty_risks:
        flaw_reason = "No major technical or novelty veto flaws observed."
    elif non_empty_risks:
        flaw_reason = f"{'; '.join(non_empty_risks[:2])} ({veto['summary']})"
    else:
        flaw_reason = str(veto["summary"])

    if verdict == "Strong_Accept" and overall_total >= 9 and champ_sub == 2 and novelty_total >= 8 and flaw_sev == "none":
        champ_str = "best_paper_caliber"
    elif verdict in {"Strong_Accept", "Accept"} and overall_total >= 7 and champ_sub == 2 and flaw_sev in {"none", "minor"}:
        champ_str = "strong_champion"
    elif overall_total >= 5 and verdict in {"Borderline_Accept", "Accept", "Strong_Accept"}:
        champ_str = "solid"
    elif overall_total >= 3:
        champ_str = "weak"
    else:
        champ_str = "none"

    champ_reason = str(overall["human_pc_chair_summary"])
    return flaw_sev, flaw_reason, champ_str, champ_reason


def _format_subscore_audit(block: dict[str, Any], label: str) -> str:
    subs = block["sub_scores"]
    parts = [f"{k}={subs[k]['score']}/2" for k in subs]
    deductions = [f"{k}: {subs[k]['evidence']}" for k in subs if subs[k]["score"] < 2]
    detail = f" Gaps: {' | '.join(deductions[:2])}" if deductions else ""
    return f"[{label}: {block['total_score']}/10 | {', '.join(parts)}] {block['summary']}{detail}"


def _extract_strengths_and_gaps(
    novelty: dict[str, Any],
    five_dims: dict[str, Any],
) -> tuple[list[str], list[str]]:
    strengths: list[str] = []
    if int(novelty["total_novelty_score"]) >= 7:
        strengths.append(f"Novelty ({novelty['total_novelty_score']}/10): {novelty['human_reviewer_verdict']}")
    for dim in ("methodology", "experiments", "overall", "clarity"):
        subs = five_dims[dim]["sub_scores"]
        for sk, entry in subs.items():
            if entry["score"] == 2 and len(strengths) < 4:
                strengths.append(f"{dim.title()} ({sk}): {entry['evidence']}")
    if not strengths:
        strengths.append("Limited standout merits beyond incremental engineering")

    gaps: list[str] = []
    for risk in five_dims["veto_resistance"].get("primary_veto_risks") or []:
        r_str = str(risk).strip()
        if r_str and r_str.lower() != "none" and len(gaps) < 5:
            gaps.append(r_str)
    for target_score in (0, 1):
        if int(novelty["total_novelty_score"]) <= (3 if target_score == 0 else 5) and len(gaps) < 5:
            hype = str(novelty["slop_and_polish_trap_check"].get("hype_claims_debunked") or "").strip()
            msg = f"Novelty ({novelty['total_novelty_score']}/10): {novelty['human_reviewer_verdict']}"
            if hype and hype.lower() != "none":
                msg += f" ({hype})"
            if msg not in gaps:
                gaps.append(msg)
        for dim in ("veto_resistance", "overall", "experiments", "methodology", "clarity"):
            subs = five_dims[dim]["sub_scores"]
            for sk, entry in subs.items():
                if entry["score"] == target_score and len(gaps) < 5:
                    item = f"{dim.replace('_', ' ').title()} ({sk}={target_score}/2): {entry['evidence']}"
                    if item not in gaps:
                        gaps.append(item)
    return strengths[:4], gaps[:5]


def build_rubric_scores(novelty: dict[str, Any], five_dims: dict[str, Any]) -> dict[str, Any]:
    """Extract the compact 6-dimension numeric scoreboard from validated rubric outputs."""
    nov = int(novelty["total_novelty_score"])
    meth = int(five_dims["methodology"]["total_score"])
    exp = int(five_dims["experiments"]["total_score"])
    clar = int(five_dims["clarity"]["total_score"])
    veto = int(five_dims["veto_resistance"]["total_score"])
    over = int(five_dims["overall"]["total_score"])
    total = nov + meth + exp + clar + veto + over
    return {
        "novelty": nov,
        "methodology": meth,
        "experiments": exp,
        "clarity": clar,
        "veto_resistance": veto,
        "overall": over,
        "sum_6dim": total,
        "mean_6dim": round(total / 6.0, 3),
    }


def rubric_to_dossier(novelty: dict[str, Any], five_dims: dict[str, Any]) -> dict[str, Any]:
    """Convert validated Novelty + Five-Dimensions outputs into a Stage-B-compatible dossier dict."""
    routing = five_dims["routing_and_regime"]
    paradigm = str(routing["evidence_paradigm"]).replace("_", " ")
    regime = "heavy compute" if routing["compute_regime"] == "heavy_compute" else "light/medium compute"
    area_prefix = "Benchmark / Dataset" if novelty["is_benchmark_paper"] else f"{paradigm} ({regime})"

    traps = novelty["slop_and_polish_trap_check"]
    trap_note = ""
    if traps["is_mechanical_ab_or_patchwork"]:
        trap_note = " Flagged as mechanical A+B / incremental patchwork."
    penalties = novelty.get("novelty_penalties")
    if isinstance(penalties, dict) and isinstance(penalties.get("total_deduction"), int) and penalties["total_deduction"] > 0:
        trap_note += f" Novelty deductions: -{penalties['total_deduction']}."
    nov_audit = (
        f"[Novelty: {novelty['total_novelty_score']}/10 | {novelty['novelty_tier']} | "
        f"route={novelty['routing_mode']}] {novelty['paper_core_claim']} "
        f"{novelty['human_reviewer_verdict']}{trap_note} "
        f"Surface-rigor check: {traps['surface_rigor_vs_real_delta']}"
    )

    flaw_sev, flaw_reason, champ_str, champ_reason = derive_fatal_flaw_and_champion(novelty, five_dims)
    strengths, gaps = _extract_strengths_and_gaps(novelty, five_dims)
    scores = build_rubric_scores(novelty, five_dims)

    return {
        "research_area": area_prefix,
        "novelty_and_delta_audit": nov_audit,
        "methodology_and_soundness_audit": _format_subscore_audit(five_dims["methodology"], "Methodology"),
        "full_evaluation_and_visual_audit": (
            f"[Paradigm={routing['evidence_paradigm']}, Compute={routing['compute_regime']}] "
            + _format_subscore_audit(five_dims["experiments"], "Experiments")
        ),
        "writing_and_presentation_audit": _format_subscore_audit(five_dims["clarity"], "Clarity"),
        "fatal_flaw_severity": flaw_sev,
        "fatal_flaw_reason": flaw_reason,
        "champion_strength": champ_str,
        "champion_reason": champ_reason,
        "key_strengths": strengths,
        "key_weaknesses_and_gaps": gaps,
        "rubric_assessment": {
            "prompt_version": RUBRIC_PROMPT_VERSION,
            "scores": scores,
            "routing": {
                "is_benchmark_paper": novelty["is_benchmark_paper"],
                "novelty_routing_mode": novelty["routing_mode"],
                "evidence_paradigm": routing["evidence_paradigm"],
                "compute_regime": routing["compute_regime"],
            },
            "verdicts": {
                "novelty_tier": novelty["novelty_tier"],
                "positioning_verdict": five_dims["overall"]["positioning_verdict"],
                "primary_veto_risks": list(five_dims["veto_resistance"]["primary_veto_risks"]),
            },
            "novelty": novelty,
            "five_dimensions": five_dims,
        },
    }


def build_rubric_result(
    novelty: dict[str, Any],
    five_dims: dict[str, Any],
    *,
    paper_key: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    latency_s: float = 0.0,
    vision_used: bool = False,
) -> dict[str, Any]:
    """Build the unified standalone JSON result for auto-pipeline consumption."""
    dossier = rubric_to_dossier(novelty, five_dims)
    flaw_sev, flaw_reason, champ_str, champ_reason = derive_fatal_flaw_and_champion(novelty, five_dims)
    return {
        "schema_version": RUBRIC_PROMPT_VERSION,
        "paper_key": paper_key,
        "model": model,
        "calibration_note": (
            "Uncalibrated standalone diagnostic rubric (no peer cohort or OpenReview prior-odds calibration). "
            "Use 'p-accept evaluate' for peer-anchored P(Accept) and calibrated venue positioning."
        ),
        "scores": build_rubric_scores(novelty, five_dims),
        "routing": {
            "is_benchmark_paper": novelty["is_benchmark_paper"],
            "novelty_routing_mode": novelty["routing_mode"],
            "evidence_paradigm": five_dims["routing_and_regime"]["evidence_paradigm"],
            "compute_regime": five_dims["routing_and_regime"]["compute_regime"],
        },
        "verdicts": {
            "novelty_tier": novelty["novelty_tier"],
            "positioning_verdict": five_dims["overall"]["positioning_verdict"],
            "fatal_flaw_severity": flaw_sev,
            "fatal_flaw_reason": flaw_reason,
            "champion_strength": champ_str,
            "champion_reason": champ_reason,
            "primary_veto_risks": list(five_dims["veto_resistance"]["primary_veto_risks"]),
            "human_reviewer_verdict": novelty["human_reviewer_verdict"],
            "human_pc_chair_summary": five_dims["overall"]["human_pc_chair_summary"],
        },
        "novelty": novelty,
        "five_dimensions": five_dims,
        "dossier": dossier,
        "usage": {
            "prompt_tokens": int(prompt_tokens),
            "completion_tokens": int(completion_tokens),
            "latency_s": round(float(latency_s), 3),
            "vision_used": bool(vision_used),
        },
    }


def _run_validated_step(
    evaluator: BaseOfflineEvaluator,
    sys_prompt: str,
    user_prompt: str,
    validator: Any,
    *,
    max_tokens: int,
    image_paths: list[str | Path] | None,
    step_name: str,
) -> tuple[dict[str, Any], int, int, float, bool]:
    last_err: Exception | None = None
    for _attempt in range(2):
        resp = evaluator.complete_json(
            sys_prompt,
            user_prompt,
            temperature=0.0,
            max_tokens=max_tokens,
            image_paths=image_paths,
        )
        try:
            validated = validator(resp.parsed)
            actual_vis = bool(image_paths and resp.metadata.get("vision_used", True))
            return validated, resp.prompt_tokens, resp.completion_tokens, resp.latency_s, actual_vis
        except ValueError as exc:
            last_err = exc
    raise ValueError(f"Rubric {step_name} failed schema validation: {last_err}") from last_err


def _unified_rubric_cache_key(
    image_hashes: list[str] | str,
    evaluator: BaseOfflineEvaluator,
    text_sha: str,
    prompt_digest: str,
) -> str:
    return CheckpointStore.make_key(
        "rubric_unified_v1",
        RUBRIC_PROMPT_VERSION,
        prompt_digest,
        image_hashes,
        *CheckpointStore.evaluator_key_parts(evaluator),
        text_sha,
    )


def _novelty_cache_key(
    image_hashes: list[str] | str,
    evaluator: BaseOfflineEvaluator,
    text_sha: str,
    prompt_digest: str,
) -> str:
    return CheckpointStore.make_key(
        "rubric_novelty_v2",
        RUBRIC_PROMPT_VERSION,
        prompt_digest,
        image_hashes,
        *CheckpointStore.evaluator_key_parts(evaluator),
        text_sha,
    )


def _five_dims_cache_key(
    image_hashes: list[str] | str,
    evaluator: BaseOfflineEvaluator,
    text_sha: str,
    novelty_sha: str,
    prompt_digest: str,
) -> str:
    return CheckpointStore.make_key(
        "rubric_five_dims_v2",
        RUBRIC_PROMPT_VERSION,
        prompt_digest,
        image_hashes,
        *CheckpointStore.evaluator_key_parts(evaluator),
        text_sha,
        novelty_sha,
    )


def evaluate_paper_rubric(
    paper_key: str,
    paper_text: str,
    evaluator: BaseOfflineEvaluator,
    *,
    checkpoint: CheckpointStore | None = None,
    image_paths: list[str | Path] | None = None,
    two_step: bool = False,
) -> dict[str, Any] | None:
    """Run the calibrated rubric evaluation on one anonymized manuscript.

    By default (``two_step=False``), evaluates ``novelty`` followed sequentially by
    ``five_dimensions`` in ONE compact autoregressive call (cutting Stage A token cost
    and API/subagent call count by ~50-65%). Pass ``two_step=True`` for two separate calls.

    Returns ``None`` when ``evaluator.is_host_subagent`` is True and a wave task was queued
    into ``evaluator`` (callers should raise ``SubagentTasksPending`` after queueing all jobs).
    """
    eval_supports_vision = bool(getattr(evaluator, "supports_vision", True))
    eff_images: list[str | Path] | None = (
        [p for p in image_paths if Path(p).exists()]
        if (image_paths and eval_supports_vision)
        else None
    )
    use_vision = bool(eff_images)
    image_hashes: list[str] | str = (
        [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in eff_images] if eff_images else "txt"
    )
    text_sha = hashlib.sha256(paper_text.encode("utf-8")).hexdigest()[:16]
    model_label = f"{evaluator.provider}:{evaluator.model}"
    p_digest = rubric_prompt_digest(two_step=two_step)

    if not two_step:
        uni_ck = _unified_rubric_cache_key(image_hashes, evaluator, text_sha, p_digest)
        uni_cached = checkpoint.get(uni_ck) if checkpoint is not None else None
        uni_data: dict[str, Any] | None = None
        uni_pt = uni_ct = 0
        uni_lat = 0.0
        uni_vis = use_vision

        if uni_cached is not None and isinstance(uni_cached.get("rubric"), dict):
            try:
                uni_data = validate_unified_rubric_payload(uni_cached["rubric"])
                uni_pt = int(uni_cached.get("prompt_tokens", 0))
                uni_ct = int(uni_cached.get("completion_tokens", 0))
                uni_lat = float(uni_cached.get("latency_s", 0.0))
                uni_vis = bool(uni_cached.get("vision_used", use_vision))
            except ValueError:
                uni_data = None

        if uni_data is None:
            uni_sys, uni_usr = render_unified_rubric_prompts(paper_text, use_vision=use_vision)
            if getattr(evaluator, "is_host_subagent", False):
                evaluator.queue_task(
                    cache_key=uni_ck,
                    stage="stage_a_rubric",
                    result_field="rubric",
                    system_prompt=uni_sys,
                    user_prompt=uni_usr,
                    image_paths=eff_images,
                    max_tokens=3400,
                    record_template={"model": model_label, "vision_used": use_vision},
                )
                return None
            uni_data, uni_pt, uni_ct, uni_lat, uni_vis = _run_validated_step(
                evaluator,
                uni_sys,
                uni_usr,
                validate_unified_rubric_payload,
                max_tokens=3400,
                image_paths=eff_images,
                step_name="unified_rubric",
            )
            if checkpoint is not None:
                save_ck = (
                    _unified_rubric_cache_key("txt", evaluator, text_sha, p_digest)
                    if (use_vision and not uni_vis)
                    else uni_ck
                )
                checkpoint.put(
                    save_ck,
                    {
                        "paper_key": paper_key,
                        "model": model_label,
                        "rubric": uni_data,
                        "prompt_tokens": uni_pt,
                        "completion_tokens": uni_ct,
                        "latency_s": uni_lat,
                        "vision_used": uni_vis,
                    },
                )

        return build_rubric_result(
            uni_data["novelty"],
            uni_data["five_dimensions"],
            paper_key=paper_key,
            model=model_label,
            prompt_tokens=uni_pt,
            completion_tokens=uni_ct,
            latency_s=uni_lat,
            vision_used=uni_vis if eff_images else False,
        )

    # Optional Step 1: Novelty assessment
    nov_ck = _novelty_cache_key(image_hashes, evaluator, text_sha, p_digest)
    nov_cached = checkpoint.get(nov_ck) if checkpoint is not None else None
    novelty_data: dict[str, Any] | None = None
    nov_pt = nov_ct = 0
    nov_lat = 0.0
    nov_vis = use_vision

    if nov_cached is not None and isinstance(nov_cached.get("novelty"), dict):
        try:
            novelty_data = validate_novelty_payload(nov_cached["novelty"])
            nov_pt = int(nov_cached.get("prompt_tokens", 0))
            nov_ct = int(nov_cached.get("completion_tokens", 0))
            nov_lat = float(nov_cached.get("latency_s", 0.0))
            nov_vis = bool(nov_cached.get("vision_used", use_vision))
        except ValueError:
            novelty_data = None

    if novelty_data is None:
        nov_sys, nov_usr = render_novelty_prompts(paper_text, use_vision=use_vision)
        if getattr(evaluator, "is_host_subagent", False):
            evaluator.queue_task(
                cache_key=nov_ck,
                stage="stage_a_novelty",
                result_field="novelty",
                system_prompt=nov_sys,
                user_prompt=nov_usr,
                image_paths=eff_images,
                max_tokens=2000,
                record_template={"model": model_label, "vision_used": use_vision},
            )
            return None
        novelty_data, nov_pt, nov_ct, nov_lat, nov_vis = _run_validated_step(
            evaluator,
            nov_sys,
            nov_usr,
            validate_novelty_payload,
            max_tokens=2000,
            image_paths=eff_images,
            step_name="novelty",
        )
        if checkpoint is not None:
            save_ck = (
                _novelty_cache_key("txt", evaluator, text_sha, p_digest)
                if (use_vision and not nov_vis)
                else nov_ck
            )
            checkpoint.put(
                save_ck,
                {
                    "paper_key": paper_key,
                    "model": model_label,
                    "novelty": novelty_data,
                    "prompt_tokens": nov_pt,
                    "completion_tokens": nov_ct,
                    "latency_s": nov_lat,
                    "vision_used": nov_vis,
                },
            )

    # Optional Step 2: Five Orthogonal Non-Novelty Dimensions (conditioned on Step 1 novelty)
    novelty_ctx_str = format_novelty_context(novelty_data)
    novelty_sha = hashlib.sha256(novelty_ctx_str.encode("utf-8")).hexdigest()[:16]
    five_images = eff_images if nov_vis else None
    five_image_hashes: list[str] | str = image_hashes if nov_vis else "txt"
    five_ck = _five_dims_cache_key(five_image_hashes, evaluator, text_sha, novelty_sha, p_digest)
    five_cached = checkpoint.get(five_ck) if checkpoint is not None else None
    five_data: dict[str, Any] | None = None
    five_pt = five_ct = 0
    five_lat = 0.0
    five_vis = bool(five_images)

    if five_cached is not None and isinstance(five_cached.get("five_dimensions"), dict):
        try:
            five_data = validate_five_dimensions_payload(five_cached["five_dimensions"])
            five_pt = int(five_cached.get("prompt_tokens", 0))
            five_ct = int(five_cached.get("completion_tokens", 0))
            five_lat = float(five_cached.get("latency_s", 0.0))
            five_vis = bool(five_cached.get("vision_used", bool(five_images)))
        except ValueError:
            five_data = None

    if five_data is None:
        five_sys, five_usr = render_five_dimensions_prompts(
            paper_text, novelty_context=novelty_ctx_str, use_vision=bool(five_images)
        )
        if getattr(evaluator, "is_host_subagent", False):
            evaluator.queue_task(
                cache_key=five_ck,
                stage="stage_a_five_dims",
                result_field="five_dimensions",
                system_prompt=five_sys,
                user_prompt=five_usr,
                image_paths=five_images,
                max_tokens=2800,
                record_template={"model": model_label, "vision_used": bool(five_images)},
            )
            return None
        five_data, five_pt, five_ct, five_lat, five_vis = _run_validated_step(
            evaluator,
            five_sys,
            five_usr,
            validate_five_dimensions_payload,
            max_tokens=2800,
            image_paths=five_images,
            step_name="five_dimensions",
        )
        if checkpoint is not None:
            save_five_ck = (
                _five_dims_cache_key("txt", evaluator, text_sha, novelty_sha, p_digest)
                if (bool(five_images) and not five_vis)
                else five_ck
            )
            checkpoint.put(
                save_five_ck,
                {
                    "paper_key": paper_key,
                    "model": model_label,
                    "five_dimensions": five_data,
                    "prompt_tokens": five_pt,
                    "completion_tokens": five_ct,
                    "latency_s": five_lat,
                    "vision_used": five_vis,
                },
            )

    return build_rubric_result(
        novelty_data,
        five_data,
        paper_key=paper_key,
        model=model_label,
        prompt_tokens=nov_pt + five_pt,
        completion_tokens=nov_ct + five_ct,
        latency_s=nov_lat + five_lat,
        vision_used=bool(nov_vis and five_vis) if eff_images else False,
    )
