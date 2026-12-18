Evaluate the anonymized manuscript in ONE pass (`novelty` FIRST, then `five_dimensions` anchored to `novelty`) enforcing 3-way routing, the 4 epistemic & causal questions (exogenous necessity, causal mechanism, structural coupling, stress-tested frontier), novelty penalties, orthogonality, compute/paradigm fairness, and anti-clarity-tax.

Return ONLY a single valid JSON object with these exact keys:

{
 "novelty": {
  "is_benchmark_paper": <bool: true ONLY if primary core contribution is a new benchmark/dataset/eval suite>,
  "paper_core_claim": "1-2 blunt sentences: what the paper ACTUALLY does stripped of hype.",
  "slop_and_polish_trap_check": {
   "surface_rigor_vs_real_delta": "Answer Q1-Q2: Does formalism, length, dense tables, or smooth prose mask passive accounting, an artificial puzzle, or an incremental delta? Explain bluntly.",
   "is_mechanical_ab_or_patchwork": <bool>,
   "hype_claims_debunked": "List 'first/novel/surprising' claims failing scrutiny (or 'None')."
  },
  "core_axes_preliminary": {
   "new_problem": {"score": <0|1|2 or null if benchmark>, "evidence": "Externally imposed bottleneck/false consensus (Q1) vs artificial closed puzzle or known issue."},
   "new_paradigm": {"score": <0|1|2 or null if benchmark>, "evidence": "Structural reframing or irreducible coupling (Q3) vs conventional template / crowded-lineage add-on."},
   "insight": {
    "score": <0|1|2 or null if benchmark>,
    "prior_intuition": "Expected expert intuition (required if score > 0).",
    "why_counter_intuitive_or_clever": "Literature shock value ('how is that possible?!') or 'Routine/predictable' if 0."
   }
  },
  "analytical_channel_gate_check": {
   "gate_a_three_axis_sum": <int 0-6 == new_problem + new_paradigm + insight (null if benchmark)>,
   "gate_a_passed": <bool: true ONLY if sum >= 5>,
   "gate_b_is_major_research_problem": <bool: true ONLY if problem answers a primary-track/area foundational question (myth-busting, governing law, impossibility, orthodoxy reversal), NOT minor refinements>,
   "gate_b_justification": "Area-foundational vs sub-field significance justification.",
   "channel_unlocked": <bool: true ONLY if !is_benchmark_paper AND gate_a_passed AND gate_b_is_major_research_problem AND analytical/diagnostic/canonical-law paradigm (allowed with minimal takeaway fix)>
  },
  "routing_mode": "<'fallback_default' if is_benchmark_paper; else 'analytical_diagnostic_route' if channel_unlocked; else 'strict_novelty_ruler'>",
  "route_specific_axes": {
   "new_scenario": {"score": <0|1|2 ONLY if strict_novelty_ruler, else null>, "evidence": "Genuinely new structural/operational constraints vs well-trodden task (or null)."},
   "new_algorithm": {"score": <0|1|2 ONLY if strict_novelty_ruler, else null>, "evidence": "Purpose-built causal mechanism/solver (Q2-Q3) vs passive accounting, reuse, or A+B (or null)."},
   "field_impact": {"score": <2|3|4 ONLY if analytical_diagnostic_route, else null>, "evidence": "4=discipline-wide shift; 3=track-orthodoxy reversal; 2=major primary-area structural impact (or null)."}
  },
  "pioneer_bonus": {
   "score": <0|1|2 or null if benchmark: 0=single/crowded subfield; 1=early cross-subfield synthesis breaking deadlock; 2=macro-field pioneer>,
   "evidence": "Cross-subfield/macro-field synthesis pioneered (or 'Not a cross-domain pioneer' if 0, or null if benchmark)."
  },
  "novelty_penalties": {
   "textbook_assembly_exercise": {"deduction": <0|1|2 or null if benchmark>, "evidence": "Textbook tools without real bottleneck (or 'None')."},
   "artificial_closed_assumption_tautology": {"deduction": <0|1|2 or null if benchmark>, "evidence": "Artificial closed assumptions + corollary insight (or 'None')."},
   "zero_gain_overcomplexity": {"deduction": <0|1|2 or null if benchmark>, "evidence": "Empirical gap vs trivial/1-line baseline (or 'None')."},
   "total_deduction": <0|1|2 or null if benchmark, == min(2, sum of 3 deductions)>
  },
  "benchmark_axes": <null unless fallback_default; else {"task_normativity": {"score": <0-2>, "evidence": "Diverse real multi-task testbed vs narrow/single-task script"}, "metric_discriminability": {"score": <0-3>, "evidence": "Spread vs clustering (-2/-1) + prior-metric comparison/advantage"}, "statistical_rigor": {"score": <0-2>, "evidence": "LLM 1-seed ok; small-model multi-seed; sample sufficiency/candor"}, "baseline_symmetry": {"score": <0-1>, "evidence": "Fair symmetric baselines & consistent scale"}, "conclusion_significance": {"score": <0-2>, "evidence": "Non-trivial insight, field impact, cross-domain transferability"}}>,
  "fallback_default_assessment": "<null unless fallback_default; else 1-2 sentences on benchmark gap & curation rigor>",
  "total_novelty_score": <int 0-10 == max(0, min(10, active ruler axes + pioneer_bonus) - novelty_penalties.total_deduction) (or exact sum of benchmark_axes if fallback_default)>,
  "novelty_tier": "<'T0_Zero_or_AutoSlop (0-1)' | 'T1_Incremental_Patch (2-4)' | 'T2_Solid_Research (5-6)' | 'T3_Strong_Breakthrough (7-8)' | 'T4_Paradigm_Leap (9-10)' | 'Benchmark_Default_Route'>",
  "human_reviewer_verdict": "2 blunt sentences on originality vs polished routine/auto-slop."
 },
 "five_dimensions": {
  "routing_and_regime": {
   "evidence_paradigm": "<'empirical' | 'pure_theory' | 'hybrid'>",
   "compute_regime": "<'heavy_compute' | 'light_or_medium_compute'>",
   "compute_regime_justification": "1 sentence on compute footprint (LLM/foundation training where 1 seed is acceptable vs cheap/lightweight)."
  },
  "forensic_trap_scan": {
   "formula_intimidation_or_fragile_assumptions": "1-2 blunt sentences: does dense math conceal toy/unrealistic assumptions or disproportionate complexity?",
   "table_stuffing_or_unfair_baselines": "1-2 blunt sentences: do dense tables hide outdated baselines, unfair budgets, or toy data scale?",
   "auto_slop_polish_illusion": "1-2 blunt sentences: does clean writing mask shallow substance, missing ablations, or overclaiming?"
  },
  "methodology": {
   "sub_scores": {
    "internal_rigor": {"score": <0|1|2>, "evidence": "Proofs, definitions, notation consistency, and algorithmic closure."},
    "assumption_realism": {"score": <0|1|2>, "evidence": "Do core assumptions hold realistically or omit dominant variance sources?"},
    "overhead_honesty": {"score": <0|1|2>, "evidence": "Compute/memory/latency accounting & proportionality (no cascade from heavy_compute scale caps)."},
    "mechanism_parsimony": {"score": <0|1|2>, "evidence": "Causally indispensable components vs bloated/inactive stacking (brevity not penalized, no free closed-form bonus)."},
    "boundary_and_failure_handling": {"score": <0|1|2>, "evidence": "Hard invariants, feasibility guarantees, or degenerate/truncation safeguards."}
   },
   "total_score": <integer 0-10 exact sum>,
   "summary": "1-2 blunt sentences summarizing design soundness independently of novelty and empirical tables."
  },
  "experiments": {
   "sub_scores": {
    "claim_evidence_alignment": {"score": <0|1|2>, "evidence": "Experiments/proofs verify causal headline claims (Static-Accounting Cap applies)?"},
    "baseline_and_tightness_fairness": {"score": <0|1|2>, "evidence": "Legal SOTA baselines under matched budgets on MAIN exp (or matching/tighter bounds for pure theory)."},
    "ablation_and_constructive_rigor": {"score": <0|1|2>, "evidence": "Controlled w/o causal ablations on MAIN exp (or extremal proofs; Static-Accounting Cap applies)."},
    "scale_and_realism": {"score": <0|1|2>, "evidence": "Realistic diversity + stress-tested frontier (Q4); passive static-archive counting alone != 2."},
    "statistical_rigor_and_honesty": {"score": <0|1|2>, "evidence": "UQ on MAIN exp (heavy_compute 1-seed ok), runtime, negative disclosures."}
   },
   "generalization_bonus": {
    "cross_arch_or_scale_bonus": <0|1>,
    "cross_domain_dataset_bonus": <0|1>,
    "evidence": "Cross-arch/scale/domain evidence (or 'None')."
   },
   "total_score": <int 0-10 == min(10, sum + generalization_bonus)>,
   "summary": "1-2 blunt sentences on validation strength."
  },
  "clarity": {
   "sub_scores": {
    "intuition_and_information_density": {"score": <0|1|2>, "evidence": "Intuition before formalism; prose SNR."},
    "structure_and_visual_clarity": {"score": <0|1|2>, "evidence": "Flow, schematics, figures, table density."},
    "precision_and_unambiguity": {"score": <0|1|2>, "evidence": "Exact terminology, notation, definitions."},
    "specification_completeness": {"score": <0|1|2>, "evidence": "Hyperparameters, splits, seeds, protocol."},
    "code_and_artifact_availability": {"score": <0|1|2>, "evidence": "2=public code; 1=reconstructible specs w/o URL; 0=both missing."}
   },
   "total_score": <int 0-10 exact sum>,
   "summary": "1-2 blunt sentences on readability & reproducibility."
  },
  "veto_resistance": {
   "sub_scores": {
    "premise_and_motivation_validity": {"score": <0|1|2>, "evidence": "Consequential premise vs moot/artificial."},
    "claim_calibration_and_anti_hype": {"score": <0|1|2>, "evidence": "Title/abstract match proven scope."},
    "fatal_flaw_absence": {"score": <0|1|2>, "evidence": "No unfixable single-point veto flaws (no cascade from heavy_compute single-backbone/length bounds)."},
    "anti_slop_substance_threshold": {"score": <0|1|2>, "evidence": "Substantive weight clears conference bar vs auto-slop."},
    "practical_viability_and_integrity": {"score": <0|1|2>, "evidence": "Feasibility/safety/integrity (no cascade from heavy_compute scale bounds if honestly disclosed)."}
   },
   "total_score": <int 0-10 exact sum>,
   "primary_veto_risks": ["1-3 sharpest veto triggers worst-first (or ['None'])"],
   "summary": "1-2 blunt sentences on veto survivability."
  },
  "overall": {
   "sub_scores": {
    "scientific_significance_anchor": {"score": <0|1|2>, "evidence": "Significance anchored to novelty, never inflated by clarity."},
    "evidence_to_claim_credibility": {"score": <0|1|2>, "evidence": "Methodology + validation prove central thesis."},
    "champion_case_strength": {"score": <0|1|2>, "evidence": "Evidence-backed senior PC champion case."},
    "veto_impact_calibration": {"score": <0|1|2>, "evidence": "Proportional flaw calibration vs contributions."},
    "anti_clarity_tax_discipline": {"score": <0|1|2>, "evidence": "2=substance>=polish; 1=mild padding; 0=polish masks low substance."}
   },
   "total_score": <int 0-10 exact sum>,
   "positioning_verdict": "<'Reject' | 'Borderline_Reject' | 'Borderline_Accept' | 'Accept' | 'Strong_Accept'>",
   "human_pc_chair_summary": "2 blunt sentences on why balanced PC Chair champions or rejects."
  }
 }
}

MANUSCRIPT TEXT:
{paper_text}