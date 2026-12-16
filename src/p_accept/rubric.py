"""Calibrated forensic rubric engine (Unified Single-Call: Novelty -> 5 Orthogonal Dimensions).

Loads the built-in prompt specifications from ``prompts/`` via
``p_accept.resources.bundled_path`` and provides:
1. Safe prompt rendering (preserving literal JSON braces and LaTeX braces).
2. Strict schema, routing-gate, penalty, and arithmetic validation for JSON outputs.
3. Seamless conversion into ``TechnicalDossier`` payloads for ``v4_rubric`` Stage A/B.
4. A standalone, machine-validated diagnostic scorer API for automated research pipelines.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable

from p_accept.evaluators.base import BaseOfflineEvaluator, CheckpointStore
from p_accept.resources import bundled_path

RUBRIC_PROMPT_VERSION = "v4_rubric"
RULER_PROMPT_VERSION = "v4_ruler"

PROMPT_FILENAMES: dict[str, str] = {
    "rubric_system": "rubric_system_prompt.md",
    "rubric_user": "rubric_user_prompt.md",
    "novelty_system": "novelty_system_prompt.md",
    "novelty_user": "novelty_user_prompt.md",
    "five_dims_system": "five_dimensions_system_prompt.md",
    "five_dims_user": "five_dimensions_user_prompt.md",
}

RULER_PROMPT_FILENAMES: dict[str, str] = {
    "ruler_stage_a_system": "ruler_stage_a_system.md",
    "ruler_stage_a_user": "ruler_stage_a_user.md",
    "ruler_stage_b_system": "ruler_stage_b_system.md",
    "ruler_stage_c_system": "ruler_stage_c_system.md",
    "ruler_stage_c_user": "ruler_stage_c_user.md",
}

RULER_COMPUTE_REGIMES: frozenset[str] = frozenset(
    {"heavy_compute", "light_or_medium_compute", "not_applicable", "unknown"}
)
RULER_ARTIFACT_AVAILABILITIES: frozenset[str] = frozenset(
    {"public_repo", "reconstructible_without_url", "insufficient_spec"}
)
RULER_ACTIVE_TRAPS: frozenset[str] = frozenset(
    {
        "none",
        "textbook_static_accounting",
        "artificial_closed_assumption",
        "zero_gain_or_collapse",
        "broken_core_proof_or_leakage",
        "confounder_unablated",
        "severe_hype_mismatch",
        "crowded_lineage_slop",
    }
)
RULER_FLAW_SEVERITIES: frozenset[str] = frozenset({"none", "minor", "major", "fatal"})
RULER_CHAMPION_STRENGTHS: frozenset[str] = frozenset(
    {"none", "weak", "solid", "strong_champion", "best_paper_caliber"}
)

NOVELTY_ROUTING_MODES: frozenset[str] = frozenset(
    {"fallback_default", "analytical_diagnostic_route", "strict_novelty_ruler"}
)
BENCHMARK_NOVELTY_AXIS_MAX: dict[str, int] = {
    "task_normativity": 2,
    "metric_discriminability": 3,
    "statistical_rigor": 2,
    "baseline_symmetry": 1,
    "conclusion_significance": 2,
}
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


@dataclass(frozen=True)
class _RubricPromptRequest:
    sys_prompt: str
    user_prompt: str
    image_paths: list[str | Path] | None
    max_tokens: int


@dataclass(frozen=True)
class RubricCallMeta:
    """Call identity and usage telemetry attached to standalone rubric outputs."""

    paper_key: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    vision_used: bool = False


@dataclass(frozen=True)
class _RubricCacheContext:
    eff_images: list[str | Path] | None
    use_vision: bool
    cache_key: str
    txt_cache_key: str


def prompt_path(key: str) -> Path:
    """Resolve the bundled path for one of the built-in rubric prompts."""
    if key not in PROMPT_FILENAMES:
        raise KeyError(f"Unknown prompt key {key!r}; expected one of {sorted(PROMPT_FILENAMES)}")
    return bundled_path("prompts", PROMPT_FILENAMES[key])


def load_prompt_text(key: str) -> str:
    """Read a built-in rubric prompt markdown file verbatim."""
    path = prompt_path(key)
    if not path.is_file():
        raise FileNotFoundError(f"Built-in rubric prompt missing at {path}")
    return path.read_text(encoding="utf-8")


def rubric_prompt_digest() -> str:
    """Return a short content hash of the active unified rubric prompts to bust stale caches on edits."""
    hasher = hashlib.sha256()
    for key in ("rubric_system", "rubric_user"):
        hasher.update(key.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(load_prompt_text(key).encode("utf-8"))
        hasher.update(b"\0")
    return hasher.hexdigest()[:12]


def ruler_prompt_path(key: str) -> Path:
    """Resolve the bundled path for one of the built-in scoreless v4_ruler prompts."""
    if key not in RULER_PROMPT_FILENAMES:
        raise KeyError(f"Unknown ruler prompt key {key!r}; expected one of {sorted(RULER_PROMPT_FILENAMES)}")
    return bundled_path("prompts", RULER_PROMPT_FILENAMES[key])


def load_ruler_prompt_text(key: str) -> str:
    """Read a built-in scoreless v4_ruler prompt markdown file verbatim."""
    path = ruler_prompt_path(key)
    if not path.is_file():
        raise FileNotFoundError(f"Built-in v4_ruler prompt missing at {path}")
    return path.read_text(encoding="utf-8")


def ruler_prompt_digest(*keys: str) -> str:
    """Return a content hash of selected v4_ruler prompts to bust stale caches safely."""
    target_keys = keys if keys else ("ruler_stage_a_system", "ruler_stage_a_user")
    hasher = hashlib.sha256()
    for key in target_keys:
        hasher.update(key.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(load_ruler_prompt_text(key).encode("utf-8"))
        hasher.update(b"\0")
    return hasher.hexdigest()[:12]


def _substitute_placeholders(template: str, replacements: dict[str, str]) -> str:
    """Replace named `{key}` placeholders in a single pass without touching JSON/LaTeX braces."""
    keys_pat = "|".join(re.escape(k) for k in replacements)
    pattern = re.compile(rf"\{{({keys_pat})\}}")
    return pattern.sub(lambda m: replacements[m.group(1)], template)


def _inject_vision_addendum(user_template: str, *, use_vision: bool) -> str:
    if use_vision and "MANUSCRIPT TEXT:" in user_template:
        return user_template.replace("MANUSCRIPT TEXT:", f"{_VISION_ADDENDUM}MANUSCRIPT TEXT:", 1)
    return user_template


def render_unified_rubric_prompts(paper_text: str, *, use_vision: bool = False) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the single-call unified Stage A rubric."""
    sys_prompt = load_prompt_text("rubric_system")
    usr_tpl = _inject_vision_addendum(load_prompt_text("rubric_user"), use_vision=use_vision)
    return sys_prompt, _substitute_placeholders(usr_tpl, {"paper_text": paper_text})


def render_ruler_stage_a_prompts(paper_text: str, *, use_vision: bool = False) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the scoreless v4_ruler Stage A audit."""
    sys_prompt = load_ruler_prompt_text("ruler_stage_a_system")
    usr_tpl = _inject_vision_addendum(load_ruler_prompt_text("ruler_stage_a_user"), use_vision=use_vision)
    return sys_prompt, _substitute_placeholders(usr_tpl, {"paper_text": paper_text})


def load_ruler_stage_b_system_prompt() -> str:
    """Return the scoreless comparative-ruler Stage B system prompt."""
    return load_ruler_prompt_text("ruler_stage_b_system")


def render_ruler_stage_c_prompts(
    text_a: str,
    text_b: str,
    *,
    meta_a: str = "N/A",
    meta_b: str = "N/A",
) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the scoreless binary v4_ruler Stage C duel."""
    sys_prompt = load_ruler_prompt_text("ruler_stage_c_system")
    usr_tpl = load_ruler_prompt_text("ruler_stage_c_user")
    return sys_prompt, _substitute_placeholders(
        usr_tpl,
        {
            "meta_a": meta_a.strip() or "N/A",
            "text_a": text_a,
            "meta_b": meta_b.strip() or "N/A",
            "text_b": text_b,
        },
    )


def render_novelty_prompts(paper_text: str, *, use_vision: bool = False) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the standalone Novelty rubric specification."""
    sys_prompt = load_prompt_text("novelty_system")
    usr_tpl = _inject_vision_addendum(load_prompt_text("novelty_user"), use_vision=use_vision)
    return sys_prompt, _substitute_placeholders(usr_tpl, {"paper_text": paper_text})


def format_novelty_context(novelty: dict[str, Any] | str | None) -> str:
    """Format upstream Novelty JSON (or `'N/A'`) for injection into Five-Dimensions."""
    if novelty is None:
        return "N/A"
    if isinstance(novelty, str):
        stripped = novelty.strip()
        return stripped or "N/A"
    return json.dumps(novelty, indent=2, ensure_ascii=False)


def render_five_dimensions_prompts(
    paper_text: str,
    *,
    novelty_context: dict[str, Any] | str | None = None,
    use_vision: bool = False,
) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for the standalone Five-Dimensions rubric specification."""
    sys_prompt = load_prompt_text("five_dims_system")
    usr_tpl = _inject_vision_addendum(load_prompt_text("five_dims_user"), use_vision=use_vision)
    usr_prompt = _substitute_placeholders(
        usr_tpl,
        {
            "novelty_context": format_novelty_context(novelty_context),
            "paper_text": paper_text,
        },
    )
    return sys_prompt, usr_prompt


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


def _require_dict(val: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(val, dict):
        raise ValueError(f"{field_name} must be a JSON object.")
    return val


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


def _validate_novelty_penalties(out: dict[str, Any]) -> int:
    if "novelty_penalties" not in out:
        return 0
    penalties_block = _require_dict(out.get("novelty_penalties"), "novelty_penalties")
    raw_deduction_sum = 0
    for penalty_key in NOVELTY_PENALTY_KEYS:
        penalty_entry = _require_dict(penalties_block.get(penalty_key), f"novelty_penalties.{penalty_key}")
        raw_deduction_sum += _require_int(
            penalty_entry.get("deduction"), 0, 2, f"novelty_penalties.{penalty_key}.deduction"
        )
        _require_str(penalty_entry.get("evidence"), f"novelty_penalties.{penalty_key}.evidence")
    total_deduction = _require_int(
        penalties_block.get("total_deduction"), 0, 2, "novelty_penalties.total_deduction"
    )
    expected_deduction = min(2, raw_deduction_sum)
    if total_deduction != expected_deduction:
        raise ValueError(
            f"novelty_penalties.total_deduction ({total_deduction}) does not match "
            f"min(2, sum of deductions) ({expected_deduction})"
        )
    return total_deduction


def _validate_core_axes_and_gates(
    core_axes: dict[str, Any], gate_check: dict[str, Any]
) -> tuple[int, bool, bool]:
    core_sum = 0
    for axis in ("new_problem", "new_paradigm", "insight"):
        axis_entry = _require_dict(core_axes.get(axis), f"core_axes_preliminary.{axis}")
        core_sum += _require_int(axis_entry.get("score"), 0, 2, f"core_axes_preliminary.{axis}.score")
        ev_field = "why_counter_intuitive_or_clever" if axis == "insight" else "evidence"
        _require_str(axis_entry.get(ev_field), f"core_axes_preliminary.{axis}.{ev_field}")

    declared_sum = _require_int(
        gate_check.get("gate_a_three_axis_sum"), 0, 6, "analytical_channel_gate_check.gate_a_three_axis_sum"
    )
    if declared_sum != core_sum:
        raise ValueError(
            f"gate_a_three_axis_sum ({declared_sum}) does not match new_problem+new_paradigm+insight ({core_sum})"
        )
    declared_a = _require_bool(gate_check.get("gate_a_passed"), "analytical_channel_gate_check.gate_a_passed")
    if declared_a != (core_sum >= 5):
        raise ValueError(f"gate_a_passed ({declared_a}) contradicts three-axis sum {core_sum} (>=5 required)")
    gate_b = _require_bool(
        gate_check.get("gate_b_is_major_research_problem"),
        "analytical_channel_gate_check.gate_b_is_major_research_problem",
    )
    channel_unlocked = _require_bool(
        gate_check.get("channel_unlocked"),
        "analytical_channel_gate_check.channel_unlocked",
    )
    return core_sum, gate_b, channel_unlocked


def _validate_route_axes(
    routing: str, route_axes: dict[str, Any], gate_state: tuple[int, bool, bool]
) -> int:
    core_sum, gate_b, channel_unlocked = gate_state
    scen = _require_dict(route_axes.get("new_scenario"), "route_specific_axes.new_scenario")
    alg = _require_dict(route_axes.get("new_algorithm"), "route_specific_axes.new_algorithm")
    f_imp = _require_dict(route_axes.get("field_impact"), "route_specific_axes.field_impact")

    if routing == "analytical_diagnostic_route":
        if core_sum < 5:
            raise ValueError(f"analytical_diagnostic_route requires Gate A sum >= 5, got {core_sum}")
        if not gate_b:
            raise ValueError("analytical_diagnostic_route requires gate_b_is_major_research_problem=True")
        if not channel_unlocked:
            raise ValueError("analytical_diagnostic_route contradicts channel_unlocked=False")
        if scen.get("score") is not None or alg.get("score") is not None:
            raise ValueError("new_scenario and new_algorithm scores must be null under analytical_diagnostic_route")
        fi_score = _require_int(f_imp.get("score"), 2, 4, "route_specific_axes.field_impact.score")
        _require_str(f_imp.get("evidence"), "route_specific_axes.field_impact.evidence")
        return core_sum + fi_score

    if channel_unlocked:
        raise ValueError("strict_novelty_ruler contradicts channel_unlocked=True")
    if f_imp.get("score") is not None:
        raise ValueError("field_impact.score must be null under strict_novelty_ruler")
    scen_score = _require_int(scen.get("score"), 0, 2, "route_specific_axes.new_scenario.score")
    _require_str(scen.get("evidence"), "route_specific_axes.new_scenario.evidence")
    alg_score = _require_int(alg.get("score"), 0, 2, "route_specific_axes.new_algorithm.score")
    _require_str(alg.get("evidence"), "route_specific_axes.new_algorithm.evidence")
    return core_sum + scen_score + alg_score


def _validate_non_benchmark_novelty(out: dict[str, Any], routing: str) -> int:
    if routing == "fallback_default":
        raise ValueError("routing_mode='fallback_default' is only valid when is_benchmark_paper=True")
    pioneer_score = 0
    if "pioneer_bonus" in out:
        pb = _require_dict(out.get("pioneer_bonus"), "pioneer_bonus")
        pioneer_score = _require_int(pb.get("score"), 0, 2, "pioneer_bonus.score")
        _require_str(pb.get("evidence"), "pioneer_bonus.evidence")
    penalty_score = _validate_novelty_penalties(out)
    gate_state = _validate_core_axes_and_gates(
        _require_dict(out.get("core_axes_preliminary"), "core_axes_preliminary"),
        _require_dict(out.get("analytical_channel_gate_check"), "analytical_channel_gate_check"),
    )
    expected_total = _validate_route_axes(
        routing,
        _require_dict(out.get("route_specific_axes"), "route_specific_axes"),
        gate_state,
    )
    total = _require_int(out.get("total_novelty_score"), 0, 10, "total_novelty_score")
    capped_expected = max(0, min(10, expected_total + pioneer_score) - penalty_score)
    if total != capped_expected:
        raise ValueError(
            f"Novelty total_novelty_score ({total}) does not match "
            f"max(0, min(10, active axes + pioneer_bonus) - novelty_penalties.total_deduction) ({capped_expected})"
        )
    return total


def _validate_benchmark_novelty(out: dict[str, Any]) -> int:
    _require_str(out.get("fallback_default_assessment"), "fallback_default_assessment")
    bench_axes = _require_dict(out.get("benchmark_axes"), "benchmark_axes")
    bench_sum = 0
    for axis, max_score in BENCHMARK_NOVELTY_AXIS_MAX.items():
        entry = _require_dict(bench_axes.get(axis), f"benchmark_axes.{axis}")
        bench_sum += _require_int(entry.get("score"), 0, max_score, f"benchmark_axes.{axis}.score")
        _require_str(entry.get("evidence"), f"benchmark_axes.{axis}.evidence")
    total = _require_int(out.get("total_novelty_score"), 0, 10, "total_novelty_score")
    if total != bench_sum:
        raise ValueError(f"Benchmark total_novelty_score ({total}) does not match benchmark_axes sum ({bench_sum})")
    return total


def validate_novelty_payload(parsed: Any) -> dict[str, Any]:
    """Validate and normalize a Novelty rubric JSON payload."""
    out = copy.deepcopy(_require_dict(parsed, "Novelty response"))
    is_bench = _require_bool(out.get("is_benchmark_paper"), "is_benchmark_paper")
    _require_str(out.get("paper_core_claim"), "paper_core_claim")
    _require_str(out.get("human_reviewer_verdict"), "human_reviewer_verdict")

    trap = _require_dict(out.get("slop_and_polish_trap_check"), "slop_and_polish_trap_check")
    _require_str(trap.get("surface_rigor_vs_real_delta"), "slop_and_polish_trap_check.surface_rigor_vs_real_delta")
    _require_bool(trap.get("is_mechanical_ab_or_patchwork"), "slop_and_polish_trap_check.is_mechanical_ab_or_patchwork")
    _require_str(trap.get("hype_claims_debunked"), "slop_and_polish_trap_check.hype_claims_debunked")

    routing = _require_str(out.get("routing_mode"), "routing_mode")
    if routing not in NOVELTY_ROUTING_MODES:
        raise ValueError(f"Invalid routing_mode {routing!r}; expected one of {sorted(NOVELTY_ROUTING_MODES)}")

    if is_bench:
        if routing != "fallback_default":
            raise ValueError(f"is_benchmark_paper=True requires routing_mode='fallback_default', got {routing!r}")
        _require_dict(out.get("core_axes_preliminary"), "core_axes_preliminary")
        _require_dict(out.get("analytical_channel_gate_check"), "analytical_channel_gate_check")
        _require_dict(out.get("route_specific_axes"), "route_specific_axes")
        total = _validate_benchmark_novelty(out)
    else:
        total = _validate_non_benchmark_novelty(out, routing)

    expected_tier = canonical_novelty_tier(total, routing)
    raw_tier = _require_str(out.get("novelty_tier"), "novelty_tier")
    expected_prefix = expected_tier.split(" ", 1)[0].split("_", 1)[0].lower()
    if not raw_tier.lower().startswith(expected_prefix):
        raise ValueError(
            f"novelty_tier {raw_tier!r} does not match total_novelty_score={total} (expected {expected_tier!r})"
        )
    out["novelty_tier"] = expected_tier
    return out


def _validate_generalization_bonus(block: dict[str, Any]) -> int:
    if "generalization_bonus" not in block:
        return 0
    gen_bonus = _require_dict(block.get("generalization_bonus"), "experiments.generalization_bonus")
    arch_b = _require_int(
        gen_bonus.get("cross_arch_or_scale_bonus"),
        0,
        1,
        "experiments.generalization_bonus.cross_arch_or_scale_bonus",
    )
    dom_b = _require_int(
        gen_bonus.get("cross_domain_dataset_bonus"),
        0,
        1,
        "experiments.generalization_bonus.cross_domain_dataset_bonus",
    )
    _require_str(gen_bonus.get("evidence"), "experiments.generalization_bonus.evidence")
    return arch_b + dom_b


def _validate_dimension_tail(block: dict[str, Any], dim: str) -> None:
    if dim == "veto_resistance":
        risks = block.get("primary_veto_risks")
        if not isinstance(risks, list) or not risks or not all(isinstance(r, str) and r.strip() for r in risks):
            raise ValueError("veto_resistance.primary_veto_risks must be a non-empty list of strings")
        _require_str(block.get("summary"), "veto_resistance.summary")
        return
    if dim == "overall":
        raw_verdict = _require_str(block.get("positioning_verdict"), "overall.positioning_verdict")
        canon_verdict = _POSITIONING_LOOKUP.get(raw_verdict.lower())
        if canon_verdict is None:
            raise ValueError(
                f"Invalid overall.positioning_verdict {raw_verdict!r}; expected one of {POSITIONING_VERDICTS}"
            )
        block["positioning_verdict"] = canon_verdict
        _require_str(block.get("human_pc_chair_summary"), "overall.human_pc_chair_summary")
        return
    _require_str(block.get("summary"), f"{dim}.summary")


def _validate_single_dimension(block: dict[str, Any], dim: str, subkeys: tuple[str, ...]) -> None:
    sub_scores = _require_dict(block.get("sub_scores"), f"{dim}.sub_scores")
    sub_sum = 0
    for subkey in subkeys:
        entry = _require_dict(sub_scores.get(subkey), f"{dim}.sub_scores.{subkey}")
        sub_sum += _require_int(entry.get("score"), 0, 2, f"{dim}.sub_scores.{subkey}.score")
        _require_str(entry.get("evidence"), f"{dim}.sub_scores.{subkey}.evidence")

    declared = _require_int(block.get("total_score"), 0, 10, f"{dim}.total_score")
    bonus_total = _validate_generalization_bonus(block) if dim == "experiments" else 0
    expected_total = min(10, sub_sum + bonus_total)
    if declared != expected_total:
        raise ValueError(f"{dim}.total_score ({declared}) does not match expected score ({expected_total})")
    _validate_dimension_tail(block, dim)


def validate_five_dimensions_payload(parsed: Any) -> dict[str, Any]:
    """Validate and normalize a Five-Dimensions rubric JSON payload."""
    out = copy.deepcopy(_require_dict(parsed, "Five-dimensions response"))
    routing = _require_dict(out.get("routing_and_regime"), "routing_and_regime")
    paradigm = _require_str(routing.get("evidence_paradigm"), "routing_and_regime.evidence_paradigm")
    if paradigm not in EVIDENCE_PARADIGMS:
        raise ValueError(f"Invalid evidence_paradigm {paradigm!r}; expected one of {sorted(EVIDENCE_PARADIGMS)}")
    regime = _require_str(routing.get("compute_regime"), "routing_and_regime.compute_regime")
    if regime not in COMPUTE_REGIMES:
        raise ValueError(f"Invalid compute_regime {regime!r}; expected one of {sorted(COMPUTE_REGIMES)}")
    _require_str(routing.get("compute_regime_justification"), "routing_and_regime.compute_regime_justification")

    traps = _require_dict(out.get("forensic_trap_scan"), "forensic_trap_scan")
    for trap_key in (
        "formula_intimidation_or_fragile_assumptions",
        "table_stuffing_or_unfair_baselines",
        "auto_slop_polish_illusion",
    ):
        _require_str(traps.get(trap_key), f"forensic_trap_scan.{trap_key}")

    for dim, subkeys in FIVE_DIM_SUBAXES.items():
        block = _require_dict(out.get(dim), dim)
        _validate_single_dimension(block, dim, subkeys)
    return out


def validate_unified_rubric_payload(parsed: Any) -> dict[str, Any]:
    """Validate and normalize a unified single-call `{"novelty": ..., "five_dimensions": ...}` payload."""
    root = _require_dict(parsed, "Unified rubric response")
    if "novelty" not in root or "five_dimensions" not in root:
        raise ValueError("Unified rubric response must contain 'novelty' and 'five_dimensions' keys.")
    return {
        "novelty": validate_novelty_payload(root["novelty"]),
        "five_dimensions": validate_five_dimensions_payload(root["five_dimensions"]),
    }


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

    return flaw_sev, flaw_reason, champ_str, str(overall["human_pc_chair_summary"])


def _format_subscore_audit(block: dict[str, Any], label: str) -> str:
    subs = block["sub_scores"]
    parts = [f"{k}={subs[k]['score']}/2" for k in subs]
    deductions = [f"{k}: {subs[k]['evidence']}" for k in subs if subs[k]["score"] < 2]
    detail = f" Gaps: {' | '.join(deductions[:3])}" if deductions else ""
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


def _format_benchmark_axes(novelty: dict[str, Any]) -> str:
    bench_axes = novelty.get("benchmark_axes")
    if novelty.get("routing_mode") != "fallback_default" or not isinstance(bench_axes, dict):
        return ""
    parts = [
        f"{axis}={bench_axes[axis]['score']}/{max_sc}"
        for axis, max_sc in BENCHMARK_NOVELTY_AXIS_MAX.items()
        if isinstance(bench_axes.get(axis), dict) and "score" in bench_axes[axis]
    ]
    return f" Benchmark axes: [{', '.join(parts)}]." if parts else ""


def _build_novelty_audit(novelty: dict[str, Any]) -> str:
    traps = novelty["slop_and_polish_trap_check"]
    trap_note = " Flagged as mechanical A+B / incremental patchwork." if traps["is_mechanical_ab_or_patchwork"] else ""
    penalties = novelty.get("novelty_penalties")
    if isinstance(penalties, dict) and isinstance(penalties.get("total_deduction"), int) and penalties["total_deduction"] > 0:
        trap_note += f" Novelty deductions: -{penalties['total_deduction']}."
    return (
        f"[Novelty: {novelty['total_novelty_score']}/10 | {novelty['novelty_tier']} | "
        f"route={novelty['routing_mode']}] {novelty['paper_core_claim']} "
        f"{novelty['human_reviewer_verdict']}{trap_note}{_format_benchmark_axes(novelty)} "
        f"Surface-rigor check: {traps['surface_rigor_vs_real_delta']}"
    )


def rubric_to_dossier(novelty: dict[str, Any], five_dims: dict[str, Any]) -> dict[str, Any]:
    """Convert validated Novelty + Five-Dimensions outputs into a Stage-B-compatible dossier dict."""
    routing = five_dims["routing_and_regime"]
    paradigm = str(routing["evidence_paradigm"]).replace("_", " ")
    regime = "heavy compute" if routing["compute_regime"] == "heavy_compute" else "light/medium compute"
    area_prefix = "Benchmark / Dataset" if novelty["is_benchmark_paper"] else f"{paradigm} ({regime})"

    flaw_sev, flaw_reason, champ_str, champ_reason = derive_fatal_flaw_and_champion(novelty, five_dims)
    strengths, gaps = _extract_strengths_and_gaps(novelty, five_dims)

    return {
        "research_area": area_prefix,
        "novelty_and_delta_audit": _build_novelty_audit(novelty),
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
            "scores": build_rubric_scores(novelty, five_dims),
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
    meta: RubricCallMeta,
) -> dict[str, Any]:
    """Build the unified standalone JSON result for auto-pipeline consumption."""
    dossier = rubric_to_dossier(novelty, five_dims)
    assessment = dossier["rubric_assessment"]
    return {
        "schema_version": RUBRIC_PROMPT_VERSION,
        "paper_key": meta.paper_key,
        "model": meta.model,
        "calibration_note": (
            "Uncalibrated standalone diagnostic rubric (no peer cohort or OpenReview prior-odds calibration). "
            "Use 'p-accept evaluate' for peer-anchored P(Accept) and calibrated venue positioning."
        ),
        "scores": dict(assessment["scores"]),
        "routing": dict(assessment["routing"]),
        "verdicts": {
            "novelty_tier": novelty["novelty_tier"],
            "positioning_verdict": five_dims["overall"]["positioning_verdict"],
            "fatal_flaw_severity": dossier["fatal_flaw_severity"],
            "fatal_flaw_reason": dossier["fatal_flaw_reason"],
            "champion_strength": dossier["champion_strength"],
            "champion_reason": dossier["champion_reason"],
            "primary_veto_risks": list(five_dims["veto_resistance"]["primary_veto_risks"]),
            "human_reviewer_verdict": novelty["human_reviewer_verdict"],
            "human_pc_chair_summary": five_dims["overall"]["human_pc_chair_summary"],
        },
        "novelty": novelty,
        "five_dimensions": five_dims,
        "dossier": dossier,
        "usage": {
            "prompt_tokens": int(meta.prompt_tokens),
            "completion_tokens": int(meta.completion_tokens),
            "latency_s": round(float(meta.latency_s), 3),
            "vision_used": bool(meta.vision_used),
        },
    }


def _run_validated_step(
    request: _RubricPromptRequest,
    evaluator: BaseOfflineEvaluator,
    validator: Callable[[Any], dict[str, Any]],
    step_name: str,
) -> tuple[dict[str, Any], int, int, float, bool]:
    last_err: Exception | None = None
    for _attempt in range(2):
        resp = evaluator.complete_json(
            request.sys_prompt,
            request.user_prompt,
            temperature=0.0,
            max_tokens=request.max_tokens,
            image_paths=request.image_paths,
        )
        try:
            validated = validator(resp.parsed)
            actual_vis = bool(request.image_paths and resp.metadata.get("vision_used", True))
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


def _load_cached_unified_rubric(
    checkpoint: CheckpointStore | None, cache_key: str, default_vision: bool
) -> tuple[dict[str, Any], int, int, float, bool] | None:
    if checkpoint is None:
        return None
    cached = checkpoint.get(cache_key)
    if not isinstance(cached, dict) or not isinstance(cached.get("rubric"), dict):
        return None
    try:
        validated = validate_unified_rubric_payload(cached["rubric"])
    except ValueError:
        return None
    return (
        validated,
        int(cached.get("prompt_tokens", 0)),
        int(cached.get("completion_tokens", 0)),
        float(cached.get("latency_s", 0.0)),
        bool(cached.get("vision_used", default_vision)),
    )


def _prepare_rubric_cache_context(
    paper_text: str,
    evaluator: BaseOfflineEvaluator,
    image_paths: list[str | Path] | None,
) -> _RubricCacheContext:
    eval_supports_vision = bool(getattr(evaluator, "supports_vision", True))
    eff_images: list[str | Path] | None = (
        [p for p in image_paths if Path(p).exists()] if (image_paths and eval_supports_vision) else None
    )
    use_vision = bool(eff_images)
    image_hashes: list[str] | str = (
        [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in eff_images] if eff_images else "txt"
    )
    text_sha = hashlib.sha256(paper_text.encode("utf-8")).hexdigest()[:16]
    prompt_digest = rubric_prompt_digest()
    cache_key = _unified_rubric_cache_key(image_hashes, evaluator, text_sha, prompt_digest)
    txt_cache_key = (
        _unified_rubric_cache_key("txt", evaluator, text_sha, prompt_digest) if use_vision else cache_key
    )
    return _RubricCacheContext(eff_images, use_vision, cache_key, txt_cache_key)


def _store_cached_unified_rubric(
    checkpoint: CheckpointStore,
    ctx: _RubricCacheContext,
    meta: RubricCallMeta,
    rubric_data: dict[str, Any],
) -> None:
    save_ck = ctx.txt_cache_key if (ctx.use_vision and not meta.vision_used) else ctx.cache_key
    checkpoint.put(
        save_ck,
        {
            "paper_key": meta.paper_key,
            "model": meta.model,
            "rubric": rubric_data,
            "prompt_tokens": meta.prompt_tokens,
            "completion_tokens": meta.completion_tokens,
            "latency_s": meta.latency_s,
            "vision_used": meta.vision_used,
        },
    )


def evaluate_paper_rubric(
    paper_key: str,
    paper_text: str,
    evaluator: BaseOfflineEvaluator,
    *,
    checkpoint: CheckpointStore | None = None,
    image_paths: list[str | Path] | None = None,
) -> dict[str, Any] | None:
    """Run the unified single-call Novelty -> Five-Dimensions rubric evaluation on one blind manuscript.

    Returns ``None`` when ``evaluator.is_host_subagent`` is True and a wave task was queued
    into ``evaluator`` (callers should raise ``SubagentTasksPending`` after queueing all jobs).
    """
    ctx = _prepare_rubric_cache_context(paper_text, evaluator, image_paths)
    model_label = f"{evaluator.provider}:{evaluator.model}"
    loaded = _load_cached_unified_rubric(checkpoint, ctx.cache_key, ctx.use_vision)
    if loaded is None:
        sys_prompt, user_prompt = render_unified_rubric_prompts(paper_text, use_vision=ctx.use_vision)
        if getattr(evaluator, "is_host_subagent", False):
            evaluator.queue_task(
                cache_key=ctx.cache_key,
                stage="stage_a_rubric",
                result_field="rubric",
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                image_paths=ctx.eff_images,
                max_tokens=3400,
                record_template={"model": model_label, "vision_used": ctx.use_vision},
            )
            return None
        req = _RubricPromptRequest(sys_prompt, user_prompt, ctx.eff_images, 3400)
        loaded = _run_validated_step(req, evaluator, validate_unified_rubric_payload, "unified_rubric")
        if checkpoint is not None:
            rubric_data, prompt_tokens, completion_tokens, latency_s, vision_used = loaded
            store_meta = RubricCallMeta(paper_key, model_label, prompt_tokens, completion_tokens, latency_s, vision_used)
            _store_cached_unified_rubric(checkpoint, ctx, store_meta, rubric_data)

    rubric_data, prompt_tokens, completion_tokens, latency_s, vision_used = loaded
    result_meta = RubricCallMeta(
        paper_key,
        model_label,
        prompt_tokens,
        completion_tokens,
        latency_s,
        vision_used if ctx.eff_images else False,
    )
    return build_rubric_result(rubric_data["novelty"], rubric_data["five_dimensions"], result_meta)


def _req_str(obj: dict[str, Any], key: str, *, ctx: str) -> str:
    val = obj.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{ctx} missing or empty required string field {key!r}.")
    return val.strip()


def _req_str_list(obj: dict[str, Any], key: str, *, ctx: str) -> list[str]:
    items = obj.get(key)
    if not isinstance(items, list) or not items or not all(isinstance(x, str) and x.strip() for x in items):
        raise ValueError(f"{ctx} field {key!r} must be a non-empty list of strings.")
    return [x.strip() for x in items]


def _validate_ruler_routing(raw_routing: Any) -> dict[str, Any]:
    if not isinstance(raw_routing, dict):
        raise ValueError("v4_ruler routing must be a JSON object.")
    is_bench = raw_routing.get("is_benchmark_paper")
    if not isinstance(is_bench, bool):
        raise ValueError("v4_ruler routing.is_benchmark_paper must be a boolean.")
    ctype = _req_str(raw_routing, "contribution_type", ctx="v4_ruler routing").lower()
    if ctype not in NOVELTY_ROUTING_MODES:
        raise ValueError(f"v4_ruler invalid routing.contribution_type {ctype!r}.")
    if is_bench and ctype != "fallback_default":
        raise ValueError("v4_ruler benchmark paper must lock contribution_type='fallback_default'.")
    if not is_bench and ctype == "fallback_default":
        raise ValueError("v4_ruler contribution_type='fallback_default' requires is_benchmark_paper=true.")
    paradigm = _req_str(raw_routing, "evidence_paradigm", ctx="v4_ruler routing").lower()
    if paradigm not in EVIDENCE_PARADIGMS:
        raise ValueError(f"v4_ruler invalid routing.evidence_paradigm {paradigm!r}.")
    compute = _req_str(raw_routing, "compute_regime", ctx="v4_ruler routing").lower()
    if compute not in RULER_COMPUTE_REGIMES:
        raise ValueError(f"v4_ruler invalid routing.compute_regime {compute!r}.")
    rationale = _req_str(raw_routing, "routing_rationale", ctx="v4_ruler routing")
    return {
        "is_benchmark_paper": is_bench,
        "contribution_type": ctype,
        "evidence_paradigm": paradigm,
        "compute_regime": compute,
        "routing_rationale": rationale,
    }


def _validate_ruler_veto_audit(raw_veto: Any) -> dict[str, Any]:
    if not isinstance(raw_veto, dict):
        raise ValueError("v4_ruler veto_audit must be a JSON object.")
    raw_traps = _req_str_list(raw_veto, "active_traps", ctx="v4_ruler veto_audit")
    traps: list[str] = []
    for trap in raw_traps:
        t_norm = trap.lower().replace(" ", "_")
        if t_norm not in RULER_ACTIVE_TRAPS:
            raise ValueError(f"v4_ruler invalid veto_audit.active_traps tag {trap!r}.")
        if t_norm not in traps:
            traps.append(t_norm)
    if "none" in traps and len(traps) > 1:
        traps = [t for t in traps if t != "none"]
    sev = _req_str(raw_veto, "fatal_flaw_severity", ctx="v4_ruler veto_audit").lower()
    if sev not in RULER_FLAW_SEVERITIES:
        raise ValueError(f"v4_ruler invalid veto_audit.fatal_flaw_severity {sev!r}.")
    flaw_reason = _req_str(raw_veto, "fatal_flaw_reason", ctx="v4_ruler veto_audit")
    champ = _req_str(raw_veto, "champion_strength", ctx="v4_ruler veto_audit").lower().replace(" ", "_")
    if champ not in RULER_CHAMPION_STRENGTHS:
        raise ValueError(f"v4_ruler invalid veto_audit.champion_strength {champ!r}.")
    champ_reason = _req_str(raw_veto, "champion_reason", ctx="v4_ruler veto_audit")
    return {
        "active_traps": traps,
        "fatal_flaw_severity": sev,
        "fatal_flaw_reason": flaw_reason,
        "champion_strength": champ,
        "champion_reason": champ_reason,
    }


def validate_ruler_stage_a_payload(parsed: Any) -> dict[str, Any]:
    """Strictly validate a scoreless v4_ruler Stage A forensic audit + routing lock JSON payload."""
    if not isinstance(parsed, dict) or not parsed:
        raise ValueError("v4_ruler Stage A payload must be a non-empty JSON object.")
    for forbidden in ("scores", "total_novelty_score", "total_score", "overall_score", "positioning_verdict"):
        if forbidden in parsed:
            raise ValueError(f"v4_ruler Stage A payload must be scoreless; unexpected key {forbidden!r}.")

    routing = _validate_ruler_routing(parsed.get("routing"))
    ep_raw = parsed.get("epistemic_audit")
    if not isinstance(ep_raw, dict):
        raise ValueError("v4_ruler epistemic_audit must be a JSON object.")
    epistemic = {
        key: _req_str(ep_raw, key, ctx="v4_ruler epistemic_audit")
        for key in (
            "q1_exogenous_vs_artificial",
            "q2_causal_vs_accounting",
            "q3_coupling_vs_stacking",
            "q4_stress_vs_sandbox",
        )
    }

    clar_raw = parsed.get("clarity_and_reproducibility")
    if not isinstance(clar_raw, dict):
        raise ValueError("v4_ruler clarity_and_reproducibility must be a JSON object.")
    avail = _req_str(clar_raw, "artifact_availability", ctx="v4_ruler clarity_and_reproducibility").lower()
    if avail not in RULER_ARTIFACT_AVAILABILITIES:
        raise ValueError(f"v4_ruler invalid artifact_availability {avail!r}.")
    clarity = {
        "exposition_and_specs": _req_str(
            clar_raw, "exposition_and_specs", ctx="v4_ruler clarity_and_reproducibility"
        ),
        "artifact_availability": avail,
    }

    return {
        "research_area": _req_str(parsed, "research_area", ctx="v4_ruler Stage A"),
        "paper_core_claim": _req_str(parsed, "paper_core_claim", ctx="v4_ruler Stage A"),
        "routing": routing,
        "epistemic_audit": epistemic,
        "novelty_audit": _req_str(parsed, "novelty_audit", ctx="v4_ruler Stage A"),
        "methodology_audit": _req_str(parsed, "methodology_audit", ctx="v4_ruler Stage A"),
        "experiments_audit": _req_str(parsed, "experiments_audit", ctx="v4_ruler Stage A"),
        "clarity_and_reproducibility": clarity,
        "key_strengths": _req_str_list(parsed, "key_strengths", ctx="v4_ruler Stage A"),
        "key_weaknesses_and_gaps": _req_str_list(parsed, "key_weaknesses_and_gaps", ctx="v4_ruler Stage A"),
        "veto_audit": _validate_ruler_veto_audit(parsed.get("veto_audit")),
    }


def ruler_to_dossier(validated: dict[str, Any]) -> dict[str, Any]:
    """Convert a validated scoreless v4_ruler Stage A JSON dict into a Stage B/D dossier dict."""
    veto = validated["veto_audit"]
    return {
        "prompt_version": RULER_PROMPT_VERSION,
        "research_area": validated["research_area"],
        "paper_core_claim": validated["paper_core_claim"],
        "routing": dict(validated["routing"]),
        "epistemic_audit": dict(validated["epistemic_audit"]),
        "novelty_audit": validated["novelty_audit"],
        "methodology_audit": validated["methodology_audit"],
        "experiments_audit": validated["experiments_audit"],
        "clarity_and_reproducibility": dict(validated["clarity_and_reproducibility"]),
        "key_strengths": list(validated["key_strengths"]),
        "key_weaknesses_and_gaps": list(validated["key_weaknesses_and_gaps"]),
        # Stage D dynamic positioning guard metadata ONLY — withheld from Stage B & Stage C prompts.
        "fatal_flaw_severity": veto["fatal_flaw_severity"],
        "fatal_flaw_reason": veto["fatal_flaw_reason"],
        "champion_strength": veto["champion_strength"],
        "champion_reason": veto["champion_reason"],
        "active_traps": list(veto["active_traps"]),
    }


def validate_ruler_dossier_payload(dossier: Any) -> dict[str, Any]:
    """Validate a cached or constructed v4_ruler dossier dict (as stored in TechnicalDossier)."""
    if not isinstance(dossier, dict) or dossier.get("prompt_version") != RULER_PROMPT_VERSION:
        raise ValueError("Expected a v4_ruler dossier payload with prompt_version='v4_ruler'.")
    reconstructed = {
        "research_area": dossier.get("research_area"),
        "paper_core_claim": dossier.get("paper_core_claim"),
        "routing": dossier.get("routing"),
        "epistemic_audit": dossier.get("epistemic_audit"),
        "novelty_audit": dossier.get("novelty_audit"),
        "methodology_audit": dossier.get("methodology_audit"),
        "experiments_audit": dossier.get("experiments_audit"),
        "clarity_and_reproducibility": dossier.get("clarity_and_reproducibility"),
        "key_strengths": dossier.get("key_strengths"),
        "key_weaknesses_and_gaps": dossier.get("key_weaknesses_and_gaps"),
        "veto_audit": {
            "active_traps": dossier.get("active_traps"),
            "fatal_flaw_severity": dossier.get("fatal_flaw_severity"),
            "fatal_flaw_reason": dossier.get("fatal_flaw_reason"),
            "champion_strength": dossier.get("champion_strength"),
            "champion_reason": dossier.get("champion_reason"),
        },
    }
    return ruler_to_dossier(validate_ruler_stage_a_payload(reconstructed))


def _ruler_cache_key(
    image_hashes: list[str] | str,
    evaluator: BaseOfflineEvaluator,
    text_sha: str,
    prompt_digest: str,
) -> str:
    return CheckpointStore.make_key(
        "ruler_stage_a_v1",
        RULER_PROMPT_VERSION,
        prompt_digest,
        image_hashes,
        *CheckpointStore.evaluator_key_parts(evaluator),
        text_sha,
    )


def evaluate_paper_ruler(
    paper_key: str,
    paper_text: str,
    evaluator: BaseOfflineEvaluator,
    *,
    checkpoint: CheckpointStore | None = None,
    image_paths: list[str | Path] | None = None,
) -> dict[str, Any] | None:
    """Run scoreless v4_ruler Stage A forensic audit + routing lock on one blind manuscript."""
    eval_supports_vision = bool(getattr(evaluator, "supports_vision", True))
    eff_images: list[str | Path] | None = (
        [p for p in image_paths if Path(p).exists()] if (image_paths and eval_supports_vision) else None
    )
    use_vision = bool(eff_images)
    image_hashes: list[str] | str = (
        [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in eff_images] if eff_images else "txt"
    )
    text_sha = hashlib.sha256(paper_text.encode("utf-8")).hexdigest()[:16]
    prompt_digest = ruler_prompt_digest("ruler_stage_a_system", "ruler_stage_a_user")
    cache_key = _ruler_cache_key(image_hashes, evaluator, text_sha, prompt_digest)
    txt_cache_key = _ruler_cache_key("txt", evaluator, text_sha, prompt_digest) if use_vision else cache_key
    model_label = f"{evaluator.provider}:{evaluator.model}"

    loaded: tuple[dict[str, Any], int, int, float, bool] | None = None
    if checkpoint is not None:
        cached = checkpoint.get(cache_key)
        if isinstance(cached, dict) and isinstance(cached.get("ruler"), dict):
            try:
                loaded = (
                    validate_ruler_stage_a_payload(cached["ruler"]),
                    int(cached.get("prompt_tokens", 0)),
                    int(cached.get("completion_tokens", 0)),
                    float(cached.get("latency_s", 0.0)),
                    bool(cached.get("vision_used", use_vision)),
                )
            except ValueError:
                loaded = None

    if loaded is None:
        sys_prompt, user_prompt = render_ruler_stage_a_prompts(paper_text, use_vision=use_vision)
        if getattr(evaluator, "is_host_subagent", False):
            evaluator.queue_task(
                cache_key=cache_key,
                stage="stage_a_ruler",
                result_field="ruler",
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                image_paths=eff_images,
                max_tokens=2000,
                record_template={"model": model_label, "vision_used": use_vision},
            )
            return None
        req = _RubricPromptRequest(sys_prompt, user_prompt, eff_images, 2000)
        loaded = _run_validated_step(req, evaluator, validate_ruler_stage_a_payload, "ruler_stage_a")
        if checkpoint is not None:
            ruler_data, pt, ct, lat, actual_vis = loaded
            save_ck = txt_cache_key if (use_vision and not actual_vis) else cache_key
            checkpoint.put(
                save_ck,
                {
                    "paper_key": paper_key,
                    "model": model_label,
                    "ruler": ruler_data,
                    "prompt_tokens": pt,
                    "completion_tokens": ct,
                    "latency_s": lat,
                    "vision_used": actual_vis,
                },
            )

    ruler_data, pt, ct, lat, actual_vis = loaded
    return {
        "schema_version": RULER_PROMPT_VERSION,
        "paper_key": paper_key,
        "model": model_label,
        "dossier": ruler_to_dossier(ruler_data),
        "usage": {
            "prompt_tokens": int(pt),
            "completion_tokens": int(ct),
            "latency_s": round(float(lat), 3),
            "vision_used": bool(actual_vis if eff_images else False),
        },
    }
