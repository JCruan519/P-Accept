Evaluate the **Novelty & Intellectual Insight** of the anonymized manuscript below following 3-way routing, the 4 epistemic & causal questions (exogenous necessity, causal mechanism, structural coupling, stress-tested frontier), novelty penalties, and the 0-10 Innovation Ruler.

Return ONLY a single valid JSON object with these exact keys:

{
  "is_benchmark_paper": <boolean: true ONLY if primary core contribution is creating a new benchmark/dataset/evaluation suite; false for method/theory/analysis papers even if they test on public benchmarks, optimize benchmark subsampling, or only standardize a software engineering API>,
  "paper_core_claim": "1-2 blunt sentences stating what the paper ACTUALLY does stripped of marketing language.",
  "slop_and_polish_trap_check": {
    "surface_rigor_vs_real_delta": "Answer Q1-Q2: Does formalism, length, dense tables, or smooth prose mask passive accounting, an artificial puzzle, or an incremental delta? Explain bluntly.",
    "is_mechanical_ab_or_patchwork": <boolean>,
    "hype_claims_debunked": "List any 'first/novel/surprising' claims by the authors that do NOT survive scrutiny (or 'None' if claims hold up)."
  },
  "core_axes_preliminary": {
    "new_problem": {
      "score": <integer 0, 1, or 2 (null if is_benchmark_paper is true)>,
      "evidence": "Externally imposed bottleneck or false consensus (Q1) vs artificial closed puzzle or known issue."
    },
    "new_paradigm": {
      "score": <integer 0, 1, or 2 (null if is_benchmark_paper is true)>,
      "evidence": "Structural reframing or irreducible coupling (Q3) vs conventional template / crowded-lineage add-on."
    },
    "insight": {
      "score": <integer 0, 1, or 2 (null if is_benchmark_paper is true)>,
      "prior_intuition": "What would an expert normally expect? (required if score > 0)",
      "why_counter_intuitive_or_clever": "How does the paper subvert that expectation or deliver an 'aha!' moment? (or state 'Routine/predictable' if 0)"
    }
  },
  "analytical_channel_gate_check": {
    "gate_a_three_axis_sum": <integer 0-6 equal to new_problem + new_paradigm + insight (null if is_benchmark_paper is true)>,
    "gate_a_passed": <boolean: true ONLY if gate_a_three_axis_sum >= 5>,
    "gate_b_is_major_research_problem": <boolean: true ONLY if after deep reflection the central problem reshapes a major foundational pillar of the field, NOT a narrow sub-problem or routine refinement>,
    "gate_b_justification": "Rigorous justification for why the problem does or does not reach field-foundational significance.",
    "channel_unlocked": <boolean: true ONLY if !is_benchmark_paper AND gate_a_passed AND gate_b_is_major_research_problem AND paper primarily operates as an analytical/diagnostic/structural paradigm shift lacking traditional new_scenario+new_algorithm>
  },
  "routing_mode": "<'fallback_default' if is_benchmark_paper is true; else 'analytical_diagnostic_route' if channel_unlocked is true; else 'strict_novelty_ruler'>",
  "route_specific_axes": {
    "new_scenario": {
      "score": <integer 0, 1, or 2 ONLY if routing_mode == 'strict_novelty_ruler', else null>,
      "evidence": "Genuinely new structural/operational constraints vs well-trodden task (or null)."
    },
    "new_algorithm": {
      "score": <integer 0, 1, or 2 ONLY if routing_mode == 'strict_novelty_ruler', else null>,
      "evidence": "Purpose-built causal mechanism/solver (Q2-Q3) vs passive accounting, reuse, or A+B (or null)."
    },
    "field_impact": {
      "score": <integer 2, 3, or 4 ONLY if routing_mode == 'analytical_diagnostic_route', else null (if impact < 2, Gate B failed—do not open this route)>,
      "evidence": "Field-wide/area impact justification (4=discipline-wide shift; 3=track-orthodoxy reversal; 2=major primary-area structural impact) (or null)."
    }
  },
  "pioneer_bonus": {
    "score": <integer 0, 1, or 2 (null if is_benchmark_paper is true): 1=early cross-subfield synthesis coupling independent toolkits to break a deadlock; 2=macro-field pioneer opening a new cross-pillar paradigm; 0=single established subfield, crowded intersection, or applying standard tools to a new dataset>,
    "evidence": "Macro-field or cross-subfield synthesis pioneered (or 'Not a cross-domain pioneer' if 0, or null if benchmark)."
  },
  "novelty_penalties": {
    "textbook_assembly_exercise": {
      "deduction": <integer 0, 1, or 2 (null if is_benchmark_paper is true): deduct 1-2 if classical textbook tools are assembled into a tidy exercise without solving a real high-friction bottleneck>,
      "evidence": "Concrete audit citing whether this is a textbook assembly exercise without real pain-point resolution (or 'None', or null if benchmark)."
    },
    "artificial_closed_assumption_tautology": {
      "deduction": <integer 0, 1, or 2 (null if is_benchmark_paper is true): deduct 1-2 if unrealistic, isolated artificial assumptions manufacture a closed loop whose insight reduces to mere definitional corollaries>,
      "evidence": "Concrete audit citing whether artificial closed assumptions + definitional-corollary insight apply (or 'None', or null if benchmark)."
    },
    "zero_gain_overcomplexity": {
      "deduction": <integer 0, 1, or 2 (null if is_benchmark_paper is true): deduct 1-2 if elaborate proposed machinery performs nearly identically to a trivial one-line or naive baseline>,
      "evidence": "Concrete audit citing exact empirical gap vs. trivial/one-line baseline (or 'None', or null if benchmark)."
    },
    "total_deduction": <integer 0, 1, or 2 (null if is_benchmark_paper is true), strictly equal to min(2, textbook_assembly_exercise.deduction + artificial_closed_assumption_tautology.deduction + zero_gain_overcomplexity.deduction)>
  },
  "benchmark_axes": {
    "task_normativity": {
      "score": <integer 0, 1, or 2 ONLY if routing_mode == 'fallback_default' (or set entire benchmark_axes to null if !is_benchmark_paper)>,
      "evidence": "Diverse real multi-task testbed vs narrow or single-task hypothesis script."
    },
    "metric_discriminability": {
      "score": <integer 0-3 ONLY if routing_mode == 'fallback_default'>,
      "evidence": "Result spread vs clustering (-2 severe / -1 moderate) + benchmarks prior metrics and resolves their flaws."
    },
    "statistical_rigor": {
      "score": <integer 0-2 ONLY if routing_mode == 'fallback_default'>,
      "evidence": "Compute-aware rigor (LLM 1-seed ok; small-model multi-seed); sample sufficiency; candid fragility reporting."
    },
    "baseline_symmetry": {
      "score": <integer 0 or 1 ONLY if routing_mode == 'fallback_default'>,
      "evidence": "Fair baselines, symmetric evaluation conditions, and consistent comparison scales."
    },
    "conclusion_significance": {
      "score": <integer 0-2 ONLY if routing_mode == 'fallback_default'>,
      "evidence": "Non-trivial insights, major field impact, and cross-domain transferability of the metric/construction method."
    }
  },
  "fallback_default_assessment": "<null unless routing_mode == 'fallback_default'; otherwise 1-2 sentences synthesizing benchmark gap and curation rigor>",
  "total_novelty_score": <integer 0-10 equal to max(0, min(10, active ruler axes + pioneer_bonus) - novelty_penalties.total_deduction) (or exact sum of the 5 benchmark_axes if fallback_default)>,
  "novelty_tier": "<'T0_Zero_or_AutoSlop (0-1)' | 'T1_Incremental_Patch (2-4)' | 'T2_Solid_Research (5-6)' | 'T3_Strong_Breakthrough (7-8)' | 'T4_Paradigm_Leap (9-10)' | 'Benchmark_Default_Route'>",
  "human_reviewer_verdict": "2 blunt sentences summarizing whether a picky human researcher would find this genuinely refreshing/inspiring or dismiss it as polished routine/auto-slop."
}

MANUSCRIPT TEXT:
{paper_text}
