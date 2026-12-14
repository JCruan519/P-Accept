Evaluate the anonymized manuscript below in ONE unified pass (`novelty` FIRST, then `five_dimensions` anchored to `novelty`) following the routing gates, shock-value & hot-frontier rules, novelty penalties, compute/paradigm fairness, and anti-clarity-tax rules.

Return ONLY a single valid JSON object with these exact keys:

{
  "novelty": {
    "is_benchmark_paper": <boolean: true ONLY if primary contribution creates a new benchmark/dataset/eval suite>,
    "paper_core_claim": "1-2 blunt sentences stating what the paper ACTUALLY does stripped of hype.",
    "slop_and_polish_trap_check": {
      "surface_rigor_vs_real_delta": "Does heavy math/tables/polish mask a tiny incremental delta? Explain bluntly.",
      "is_mechanical_ab_or_patchwork": <boolean>,
      "hype_claims_debunked": "Any overstated 'first/novel/universal' claims failing scrutiny (or 'None')."
    },
    "core_axes_preliminary": {
      "new_problem": {"score": <0|1|2 or null if benchmark>, "evidence": "1 concise sentence vs prior art."},
      "new_paradigm": {"score": <0|1|2 or null if benchmark>, "evidence": "1 concise sentence on structural locus shift."},
      "insight": {
        "score": <0|1|2 or null if benchmark>,
        "prior_intuition": "Expected literature consensus (required if score > 0).",
        "why_counter_intuitive_or_clever": "Literature-benchmarked shock value ('how is that possible?!') or 'Routine/predictable' if 0."
      }
    },
    "analytical_channel_gate_check": {
      "gate_a_three_axis_sum": <integer 0-6 equal to new_problem + new_paradigm + insight (or null if benchmark)>,
      "gate_a_passed": <boolean: true ONLY if gate_a_three_axis_sum >= 5>,
      "gate_b_is_major_research_problem": <boolean: true ONLY if discipline-level foundational pillar>,
      "gate_b_justification": "1 sentence on foundational vs sub-field scope.",
      "channel_unlocked": <boolean: true ONLY if !is_benchmark_paper AND gate_a_passed AND gate_b_is_major_research_problem AND analytical/diagnostic paradigm>
    },
    "routing_mode": "<'fallback_default' | 'analytical_diagnostic_route' | 'strict_novelty_ruler'>",
    "route_specific_axes": {
      "new_scenario": {"score": <0|1|2 ONLY if strict_novelty_ruler, else null>, "evidence": "Compare vs prior settings; note +1 hot-frontier discretion if applicable (or null)."},
      "new_algorithm": {"score": <0|1|2 ONLY if strict_novelty_ruler, else null>, "evidence": "Purpose-built mechanism / co-design / grounded simple theory vs tweak (or null)."},
      "field_impact": {"score": <2|3|4 ONLY if analytical_diagnostic_route, else null>, "evidence": "Field-wide impact justification (or null)."}
    },
    "pioneer_bonus": {
      "score": <0|1|2 or null if benchmark: 1=cross-subfield pioneer (e.g., machine unlearning x world models, mechanistic interpretability x physics-informed neural PDEs, topological data analysis x machine unlearning, formal verification x MARL); 2=macro-field pioneer; 0=single/crowded subfield>,
      "evidence": "Cross-subfield/macro-field intersection pioneered (or 'Not a cross-domain pioneer' if 0, or null if benchmark)."
    },
    "novelty_penalties": {
      "textbook_assembly_exercise": {"deduction": <0|1|2 or null if benchmark>, "evidence": "1 sentence or 'None'."},
      "artificial_closed_assumption_tautology": {"deduction": <0|1|2 or null if benchmark>, "evidence": "1 sentence or 'None'."},
      "zero_gain_overcomplexity": {"deduction": <0|1|2 or null if benchmark>, "evidence": "1 sentence citing gap vs trivial/one-line baseline or 'None'."},
      "total_deduction": <0|1|2 or null if benchmark, strictly min(2, sum of 3 deductions)>
    },
    "fallback_default_assessment": "<null unless fallback_default; else 3-4 sentences scoring benchmark 1-10>",
    "total_novelty_score": <integer 0-10 equal to max(0, min(10, active axes + pioneer_bonus) - total_deduction) (or 1-10 if fallback_default)>,
    "novelty_tier": "<'T0_Zero_or_AutoSlop (0-1)' | 'T1_Incremental_Patch (2-4)' | 'T2_Solid_Research (5-6)' | 'T3_Strong_Breakthrough (7-8)' | 'T4_Paradigm_Leap (9-10)' | 'Benchmark_Default_Route'>",
    "human_reviewer_verdict": "2 blunt sentences on originality."
  },
  "five_dimensions": {
    "routing_and_regime": {
      "evidence_paradigm": "<'empirical' | 'pure_theory' | 'hybrid'>",
      "compute_regime": "<'heavy_compute' | 'light_or_medium_compute'>",
      "compute_regime_justification": "1 sentence on compute footprint / deterministic simulator vs cheap ML runs."
    },
    "forensic_trap_scan": {
      "formula_intimidation_or_fragile_assumptions": "1 sentence.",
      "table_stuffing_or_unfair_baselines": "1 sentence.",
      "auto_slop_polish_illusion": "1 sentence."
    },
    "methodology": {
      "sub_scores": {
        "internal_rigor": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "assumption_realism": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "overhead_honesty": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "mechanism_parsimony": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "boundary_and_failure_handling": {"score": <0|1|2>, "evidence": "1 concise sentence."}
      },
      "total_score": <integer 0-10 exact sum>,
      "summary": "1-2 blunt sentences."
    },
    "experiments": {
      "sub_scores": {
        "claim_evidence_alignment": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "baseline_and_tightness_fairness": {"score": <0|1|2>, "evidence": "1 concise sentence (MAIN experiment)."},
        "ablation_and_constructive_rigor": {"score": <0|1|2>, "evidence": "1 concise sentence (MAIN experiment)."},
        "scale_and_realism": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "statistical_rigor_and_honesty": {"score": <0|1|2>, "evidence": "1 concise sentence (honor heavy_compute 1-seed & deterministic simulators)."}
      },
      "generalization_bonus": {
        "cross_arch_or_scale_bonus": <0|1>,
        "cross_domain_dataset_bonus": <0|1>,
        "evidence": "1 concise sentence or 'None'."
      },
      "total_score": <integer 0-10 equal to min(10, sum + generalization_bonus)>,
      "summary": "1-2 blunt sentences."
    },
    "clarity": {
      "sub_scores": {
        "intuition_and_information_density": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "structure_and_visual_clarity": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "precision_and_unambiguity": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "specification_completeness": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "code_and_artifact_availability": {"score": <0|1|2>, "evidence": "2=public code; 1=reconstructible without URL; 0=both missing."}
      },
      "total_score": <integer 0-10 exact sum>,
      "summary": "1-2 blunt sentences."
    },
    "veto_resistance": {
      "sub_scores": {
        "premise_and_motivation_validity": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "claim_calibration_and_anti_hype": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "fatal_flaw_absence": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "anti_slop_substance_threshold": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "practical_viability_and_integrity": {"score": <0|1|2>, "evidence": "1 concise sentence."}
      },
      "total_score": <integer 0-10 exact sum>,
      "primary_veto_risks": ["1-3 sharpest veto triggers most fatal first (or ['None'])"],
      "summary": "1-2 blunt sentences."
    },
    "overall": {
      "sub_scores": {
        "scientific_significance_anchor": {"score": <0|1|2>, "evidence": "Anchored to novelty above."},
        "evidence_to_claim_credibility": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "champion_case_strength": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "veto_impact_calibration": {"score": <0|1|2>, "evidence": "1 concise sentence."},
        "anti_clarity_tax_discipline": {"score": <0|1|2>, "evidence": "1 concise sentence."}
      },
      "total_score": <integer 0-10 exact sum>,
      "positioning_verdict": "<'Reject' | 'Borderline_Reject' | 'Borderline_Accept' | 'Accept' | 'Strong_Accept'>",
      "human_pc_chair_summary": "2 blunt sentences."
    }
  }
}

MANUSCRIPT TEXT:
{paper_text}