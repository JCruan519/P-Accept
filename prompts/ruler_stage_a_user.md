Conduct a **Scoreless Forensic Technical Audit & Routing Lock** for this anonymized manuscript (and any attached masked page images). Do NOT emit any numeric scores, point scales, percentages, rankings, or Accept/Reject decisions.

Return ONLY a single valid JSON object with these exact keys:

{
 "research_area": "short 3-6 word subfield tag (e.g., 'LLM inference systems', 'learning theory')",
 "paper_core_claim": "1-2 blunt sentences: what the paper ACTUALLY does stripped of hype.",
 "routing": {
  "is_benchmark_paper": <bool: true ONLY if primary core contribution is releasing a new benchmark/dataset/eval suite>,
  "contribution_type": "<'fallback_default' | 'analytical_diagnostic_route' | 'strict_novelty_ruler'>",
  "evidence_paradigm": "<'empirical' | 'pure_theory' | 'hybrid'>",
  "compute_regime": "<'heavy_compute' | 'light_or_medium_compute' | 'not_applicable' | 'unknown'>",
  "routing_rationale": "1-2 crisp sentences justifying the locked route, paradigm, and compute regime before any peer comparison."
 },
 "epistemic_audit": {
  "q1_exogenous_vs_artificial": "Externally imposed bottleneck / canonical falsification testbed vs bespoke closed-world rule dissolving under slight relaxation.",
  "q2_causal_vs_accounting": "Causal/generative mechanism altering dynamics or proving governing law vs passive retrospective accounting over static logs.",
  "q3_coupling_vs_stacking": "Irreducible closed-loop coupling (note Anti-Decomposition) vs interchangeable/inactive crowded-lineage add-on.",
  "q4_stress_vs_sandbox": "Harsh realistic stress boundaries (note Honest-Boundary Protection) vs sanitized sandbox; state whether main-regime gains collapse to trivial bounds/baselines."
 },
 "novelty_audit": "2-3 concrete, evidence-backed sentences calibrated to contribution_type: pre-paper consensus surprise (no hindsight), Q1-Q4 delta or foundational impact (or benchmark diversity/discriminability/symmetry if fallback_default), cross-subfield synthesis if any, and debunked hype.",
 "methodology_audit": "2-3 concrete sentences on design-time/formal soundness BEFORE result tables: logical closure, external assumption realism, overhead proportionality, causal parsimony (Minimal Canonical Protection applies), and edge-case/invariant safeguards.",
 "experiments_audit": "2-3 concrete sentences calibrated to evidence_paradigm & compute_regime: causal headline alignment, SOTA baselines or matching lower bounds, w/o counterfactual ablations or extremal constructions, realistic scale, and UQ (honoring Main-Experiment Scoping, Heavy-Compute 1-seed + Single-Locus guard, and Static-Accounting gap).",
 "clarity_and_reproducibility": {
  "exposition_and_specs": "1-2 blunt sentences on intuition, precision, visual clarity, and implementation/hyperparameter completeness vs auto-slop.",
  "artifact_availability": "<'public_repo' | 'reconstructible_without_url' | 'insufficient_spec'>"
 },
 "key_strengths": ["2-4 concrete, evidence-backed merits (or ['Incremental / limited standout merits'] if weak)"],
 "key_weaknesses_and_gaps": ["2-5 sharp, specific limitations ordered worst-first, clearly distinguishing thesis-breaking flaws from fixable gaps or candid Q4 stress boundaries"],
 "veto_audit": {
  "active_traps": ["non-empty list using ONLY: 'none' | 'textbook_static_accounting' | 'artificial_closed_assumption' | 'zero_gain_or_collapse' | 'broken_core_proof_or_leakage' | 'confounder_unablated' | 'severe_hype_mismatch' | 'crowded_lineage_slop'"],
  "fatal_flaw_severity": "<'none' | 'minor' | 'major' | 'fatal'>",
  "fatal_flaw_reason": "1 blunt sentence on the sharpest thesis-breaking flaw (or 'No fatal flaw identified.').",
  "champion_strength": "<'none' | 'weak' | 'solid' | 'strong_champion' | 'best_paper_caliber'>",
  "champion_reason": "1 blunt sentence articulating the strongest senior PC champion argument."
 }
}

MANUSCRIPT TEXT:
{paper_text}
