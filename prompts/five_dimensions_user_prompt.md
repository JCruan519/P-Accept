Evaluate the **5 Orthogonal Non-Novelty Dimensions** (`methodology`, `experiments`, `clarity`, `veto_resistance`, and holistic `overall`) of the anonymized manuscript below following strict inter-dimension orthogonality, compute-aware statistical fairness, anti-auto-slop auditing, and the 0-10 sub-indicator rubrics.

Return ONLY a single valid JSON object with these exact keys:

{
  "routing_and_regime": {
    "evidence_paradigm": "<'empirical' | 'pure_theory' | 'hybrid'>",
    "compute_regime": "<'heavy_compute' | 'light_or_medium_compute'>",
    "compute_regime_justification": "1 sentence explaining whether multi-seed training is compute-prohibitive (e.g., LLM/foundation-model training where 1 seed is acceptable) or cheap/lightweight."
  },
  "forensic_trap_scan": {
    "formula_intimidation_or_fragile_assumptions": "1-2 blunt sentences: does dense math conceal toy/unrealistic assumptions or disproportionate complexity?",
    "table_stuffing_or_unfair_baselines": "1-2 blunt sentences: do dense tables hide outdated baselines, unfair compute/prompt budgets, or toy data scale?",
    "auto_slop_polish_illusion": "1-2 blunt sentences: does clean writing mask shallow substance, missing ablations, or overclaiming?"
  },
  "methodology": {
    "sub_scores": {
      "internal_rigor": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Concrete check on proofs, definitions, notation consistency, and algorithmic closure."
      },
      "assumption_realism": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Do the core assumptions hold in realistic target settings or break outside toy setups?"
      },
      "overhead_honesty": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Explicit compute/memory/latency accounting and proportionality (no cascade from heavy_compute single-backbone/length scale bounds)."
      },
      "mechanism_parsimony": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Are core components causally indispensable, or bloated stacking / inactive modules (concise valid designs not penalized)?"
      },
      "boundary_and_failure_handling": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Concrete invariants, feasibility guarantees, or edge-case safeguards."
      }
    },
    "total_score": <integer 0-10 exact sum of the 5 methodology sub_scores>,
    "summary": "1-2 blunt sentences summarizing design soundness independently of novelty and empirical tables."
  },
  "experiments": {
    "sub_scores": {
      "claim_evidence_alignment": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Do experiments/proofs directly verify the causal headline claims (Static-Accounting Cap applies for non-pure-theory retrospective counting)?"
      },
      "baseline_and_tightness_fairness": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Fair current SOTA baselines under matched budgets on the MAIN experiment (do NOT penalize auxiliary extensions) — or matching/tighter bounds for pure theory."
      },
      "ablation_and_constructive_rigor": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Controlled w/o causal ablations on MAIN exp (or extremal proofs; Static-Accounting Cap forbids 2+2 with claim_evidence_alignment on static archive scripts)."
      },
      "scale_and_realism": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Realistic diversity and stress-tested failure boundaries (Q4); passive static-archive counting alone != 2 (single representative frozen large backbone under heavy_compute tested across multiple real tasks + transfer checks is NOT a thin toy setup)."
      },
      "statistical_rigor_and_honesty": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Uncertainty quantification on the MAIN experiment (honoring heavy_compute single-seed allowance and NEVER penalizing auxiliary cross-arch/cross-scale checks for 1 seed), runtime reporting, and negative-result disclosure."
      }
    },
    "generalization_bonus": {
      "cross_arch_or_scale_bonus": <integer 0 or 1 (max +1 total): +1 if paper demonstrates generalization across distinct architectures or scales>,
      "cross_domain_dataset_bonus": <integer 0 or 1 (max +1 total): +1 if paper demonstrates generalization across distinct domain datasets>,
      "evidence": "Concrete cross-architecture, cross-scale, or cross-domain generalization evidence (or 'None' if 0)."
    },
    "total_score": <integer 0-10 equal to min(10, sum of the 5 experiments sub_scores + cross_arch_or_scale_bonus + cross_domain_dataset_bonus)>,
    "summary": "1-2 blunt sentences summarizing proof/validation strength."
  },
  "clarity": {
    "sub_scores": {
      "intuition_and_information_density": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Clear intuition before formalism and signal-to-noise prose quality."
      },
      "structure_and_visual_clarity": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Logical progression, schematics, figures, and visual readability."
      },
      "precision_and_unambiguity": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Exactness of terminology, notation, and experimental definitions."
      },
      "specification_completeness": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Completeness of hyperparameters, splits, seeds, and algorithmic details for re-implementation."
      },
      "code_and_artifact_availability": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Public code/artifact repository availability (score 1 if full specs/pseudocode exist without public code; 0 if both missing)."
      }
    },
    "total_score": <integer 0-10 exact sum of the 5 clarity sub_scores>,
    "summary": "1-2 blunt sentences strictly on readability and reproducibility (zero rescue credit for weak novelty or flaws)."
  },
  "veto_resistance": {
    "sub_scores": {
      "premise_and_motivation_validity": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Is the core premise practically/scientifically consequential vs. moot or artificial?"
      },
      "claim_calibration_and_anti_hype": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Alignment between abstract/title claims and proven scope."
      },
      "fatal_flaw_absence": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Presence or absence of unfixable single-point veto flaws (no cascade from heavy_compute single-backbone/length scale bounds)."
      },
      "anti_slop_substance_threshold": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Does substantive weight clear the conference bar against 'polished incremental / auto-slop' veto?"
      },
      "practical_viability_and_integrity": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Deployment feasibility, safety/integrity (no cascade from honestly disclosed heavy_compute scale ceilings)."
      }
    },
    "total_score": <integer 0-10 exact sum of the 5 veto_resistance sub_scores>,
    "primary_veto_risks": ["1-3 sharpest Reviewer #2 / PC Chair veto triggers ranked from most fatal to minor (or ['None'] if clean)"],
    "summary": "1-2 blunt sentences on survivability against outright PC rejection."
  },
  "overall": {
    "sub_scores": {
      "scientific_significance_anchor": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Core conceptual/practical significance (anchored to novelty_context if supplied, NEVER inflated by clarity)."
      },
      "evidence_to_claim_credibility": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Joint credibility of methodology and validation supporting the central thesis."
      },
      "champion_case_strength": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Concrete case a senior PC member would champion for Accept / Spotlight / Best Paper."
      },
      "veto_impact_calibration": {
        "score": <integer 0, 1, or 2>,
        "evidence": "Proportional weighing of flaws/veto triggers against contributions."
      },
      "anti_clarity_tax_discipline": {
        "score": <integer 0, 1, or 2>,
        "evidence": "2 if substance clearly matches/exceeds polish; 1 if mild padding; 0 if polish/formalism masks low substance."
      }
    },
    "total_score": <integer 0-10 exact sum of the 5 overall sub_scores>,
    "positioning_verdict": "<'Reject' | 'Borderline_Reject' | 'Borderline_Accept' | 'Accept' | 'Strong_Accept'>",
    "human_pc_chair_summary": "2 blunt sentences summarizing why a balanced human PC Chair would champion or reject this paper."
  }
}

OPTIONAL UPSTREAM NOVELTY ASSESSMENT (if evaluated beforehand; otherwise 'N/A'):
{novelty_context}

MANUSCRIPT TEXT:
{paper_text}
