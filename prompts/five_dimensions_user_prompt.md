Evaluate the **5 Orthogonal Non-Novelty Dimensions** (`methodology`, `experiments`, `clarity`, `veto_resistance`, and holistic `overall`) of the anonymized manuscript below following strict orthogonality, paradigm/compute fairness, and anti-clarity-tax rules.

Return ONLY a single valid JSON object with these exact keys:

{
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
      "scientific_significance_anchor": {"score": <0|1|2>, "evidence": "Anchored to novelty_context if supplied."},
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

OPTIONAL UPSTREAM NOVELTY ASSESSMENT (if evaluated beforehand; otherwise 'N/A'):
{novelty_context}

MANUSCRIPT TEXT:
{paper_text}