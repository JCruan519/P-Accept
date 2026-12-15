Evaluate the anonymized manuscript below in ONE unified pass (`novelty` FIRST, then `five_dimensions` anchored to `novelty`) following 3-way routing, anti-auto-slop & polish trap checks, shock-value & hot-frontier rules, two-tier pioneer bonuses, novelty penalties, strict inter-dimension orthogonality, compute/paradigm fairness, and anti-clarity-tax rules.

Return ONLY a single valid JSON object with these exact keys:

{
 "novelty": {
  "is_benchmark_paper": <boolean: true ONLY if primary core contribution is creating a new benchmark/dataset/eval suite>,
  "paper_core_claim": "1-2 blunt sentences stating what the paper ACTUALLY does stripped of marketing language.",
  "slop_and_polish_trap_check": {
   "surface_rigor_vs_real_delta": "Does heavy math, 20-page length, dense tables, or clean writing mask a small/routine incremental delta? Explain bluntly.",
   "is_mechanical_ab_or_patchwork": <boolean>,
   "hype_claims_debunked": "List any 'first/novel/surprising' claims failing scrutiny (or 'None')."
  },
  "core_axes_preliminary": {
   "new_problem": {"score": <0|1|2 or null if benchmark>, "evidence": "Concrete bottleneck, false consensus, or failure mode vs prior art."},
   "new_paradigm": {"score": <0|1|2 or null if benchmark>, "evidence": "Where does it intervene or reframe structurally vs field orthodoxy?"},
   "insight": {
    "score": <0|1|2 or null if benchmark>,
    "prior_intuition": "Expected literature/expert intuition (required if score > 0).",
    "why_counter_intuitive_or_clever": "Literature-benchmarked shock value ('how is that possible?!') or 'Routine/predictable' if 0."
   }
  },
  "analytical_channel_gate_check": {
   "gate_a_three_axis_sum": <integer 0-6 equal to new_problem + new_paradigm + insight (null if benchmark)>,
   "gate_a_passed": <boolean: true ONLY if gate_a_three_axis_sum >= 5>,
   "gate_b_is_major_research_problem": <boolean: true ONLY if central problem reshapes a major foundational pillar of the field>,
   "gate_b_justification": "Rigorous justification for foundational vs sub-field significance.",
   "channel_unlocked": <boolean: true ONLY if !is_benchmark_paper AND gate_a_passed AND gate_b_is_major_research_problem AND analytical/diagnostic paradigm>
  },
  "routing_mode": "<'fallback_default' if is_benchmark_paper; else 'analytical_diagnostic_route' if channel_unlocked; else 'strict_novelty_ruler'>",
  "route_specific_axes": {
   "new_scenario": {"score": <0|1|2 ONLY if strict_novelty_ruler, else null>, "evidence": "Compare vs prior settings; note +1 hot-frontier discretion if applicable (or null)."},
   "new_algorithm": {"score": <0|1|2 ONLY if strict_novelty_ruler, else null>, "evidence": "Genuinely new mechanism / grounded simple theory vs reuse/tweak (or null)."},
   "field_impact": {"score": <2|3|4 ONLY if analytical_diagnostic_route, else null>, "evidence": "Field-wide impact (4=epochal shift; 3=track-defining correction; 2=major sub-area/eval impact) (or null)."}
  },
  "pioneer_bonus": {
   "score": <0|1|2 or null if benchmark: 1=cross-subfield pioneer (e.g., machine unlearning x world models, mechanistic interpretability x physics-informed neural PDEs, topological data analysis x machine unlearning, formal verification x MARL); 2=macro-field pioneer; 0=single/crowded subfield>,
   "evidence": "Macro-field or cross-subfield intersection pioneered (or 'Not a cross-domain pioneer' if 0, or null if benchmark)."
  },
  "novelty_penalties": {
   "textbook_assembly_exercise": {"deduction": <0|1|2 or null if benchmark>, "evidence": "Audit whether classical textbook tools are assembled without resolving a real bottleneck (or 'None')."},
   "artificial_closed_assumption_tautology": {"deduction": <0|1|2 or null if benchmark>, "evidence": "Audit whether artificial closed assumptions + definitional-corollary insight apply (or 'None')."},
   "zero_gain_overcomplexity": {"deduction": <0|1|2 or null if benchmark>, "evidence": "Audit exact empirical gap vs trivial/one-line baseline (or 'None')."},
   "total_deduction": <0|1|2 or null if benchmark, strictly equal to min(2, sum of 3 deductions)>
  },
  "fallback_default_assessment": "<null unless fallback_default; else 3-4 sentences scoring benchmark gap, realism, curation rigor, and diagnostic novelty 1-10>",
  "total_novelty_score": <integer 0-10 equal to max(0, min(10, active ruler axes + pioneer_bonus) - novelty_penalties.total_deduction) (or 1-10 if fallback_default)>,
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
    "overhead_honesty": {"score": <0|1|2>, "evidence": "Compute/memory/latency accounting and proportionality to gains."},
    "mechanism_parsimony": {"score": <0|1|2>, "evidence": "Strictly necessary components vs bloated stacking / formal overkill."},
    "boundary_and_failure_handling": {"score": <0|1|2>, "evidence": "Hard invariants, feasibility guarantees, or degenerate/truncation safeguards."}
   },
   "total_score": <integer 0-10 exact sum>,
   "summary": "1-2 blunt sentences summarizing design soundness independently of novelty and empirical tables."
  },
  "experiments": {
   "sub_scores": {
    "claim_evidence_alignment": {"score": <0|1|2>, "evidence": "Do experiments/proofs directly verify headline claims?"},
    "baseline_and_tightness_fairness": {"score": <0|1|2>, "evidence": "Current legal SOTA baselines under matched budgets on MAIN experiment (or matching/tighter bounds for pure theory)."},
    "ablation_and_constructive_rigor": {"score": <0|1|2>, "evidence": "Controlled w/o ablations on MAIN experiment (or tight extremal constructions for pure theory)."},
    "scale_and_realism": {"score": <0|1|2>, "evidence": "Benchmark diversity, sample/model scale, and real-world representativeness."},
    "statistical_rigor_and_honesty": {"score": <0|1|2>, "evidence": "UQ on MAIN experiment (honoring heavy_compute single-seed allowance), runtime, and negative disclosures."}
   },
   "generalization_bonus": {
    "cross_arch_or_scale_bonus": <0|1>,
    "cross_domain_dataset_bonus": <0|1>,
    "evidence": "Cross-architecture, cross-scale, or cross-domain generalization evidence (or 'None' if 0)."
   },
   "total_score": <integer 0-10 equal to min(10, sum + generalization_bonus)>,
   "summary": "1-2 blunt sentences summarizing proof/validation strength."
  },
  "clarity": {
   "sub_scores": {
    "intuition_and_information_density": {"score": <0|1|2>, "evidence": "Intuition before formalism and signal-to-noise prose quality."},
    "structure_and_visual_clarity": {"score": <0|1|2>, "evidence": "Logical progression, schematics, figures, and table density."},
    "precision_and_unambiguity": {"score": <0|1|2>, "evidence": "Exactness of terminology, notation, and definitions."},
    "specification_completeness": {"score": <0|1|2>, "evidence": "Hyperparameters, splits, seeds, and algorithmic details."},
    "code_and_artifact_availability": {"score": <0|1|2>, "evidence": "2=public code/artifact; 1=reconstructible specs/pseudocode without URL; 0=both missing."}
   },
   "total_score": <integer 0-10 exact sum>,
   "summary": "1-2 blunt sentences strictly on readability and reproducibility."
  },
  "veto_resistance": {
   "sub_scores": {
    "premise_and_motivation_validity": {"score": <0|1|2>, "evidence": "Practically/scientifically consequential premise vs moot or artificial."},
    "claim_calibration_and_anti_hype": {"score": <0|1|2>, "evidence": "Alignment between abstract/title claims and proven scope."},
    "fatal_flaw_absence": {"score": <0|1|2>, "evidence": "Presence or absence of unfixable single-point veto flaws."},
    "anti_slop_substance_threshold": {"score": <0|1|2>, "evidence": "Does substantive weight clear conference bar against 'polished incremental / auto-slop' veto?"},
    "practical_viability_and_integrity": {"score": <0|1|2>, "evidence": "Deployment feasibility, safety/legality compliance, and evaluation integrity."}
   },
   "total_score": <integer 0-10 exact sum>,
   "primary_veto_risks": ["1-3 sharpest Reviewer #2 / PC Chair veto triggers ranked most fatal first (or ['None'])"],
   "summary": "1-2 blunt sentences on survivability against outright PC rejection."
  },
  "overall": {
   "sub_scores": {
    "scientific_significance_anchor": {"score": <0|1|2>, "evidence": "Conceptual/practical significance anchored to novelty above, NEVER inflated by clarity."},
    "evidence_to_claim_credibility": {"score": <0|1|2>, "evidence": "Joint credibility of methodology and validation supporting the central thesis."},
    "champion_case_strength": {"score": <0|1|2>, "evidence": "Concrete case a senior PC member would champion Accept / Spotlight / Best Paper."},
    "veto_impact_calibration": {"score": <0|1|2>, "evidence": "Proportional weighing of flaws/veto triggers against contributions."},
    "anti_clarity_tax_discipline": {"score": <0|1|2>, "evidence": "2 if substance matches/exceeds polish; 1 if mild padding; 0 if polish/formalism masks low substance."}
   },
   "total_score": <integer 0-10 exact sum>,
   "positioning_verdict": "<'Reject' | 'Borderline_Reject' | 'Borderline_Accept' | 'Accept' | 'Strong_Accept'>",
   "human_pc_chair_summary": "2 blunt sentences summarizing why a strict human PC Chair would champion or reject this paper."
  }
 }
}

MANUSCRIPT TEXT:
{paper_text}