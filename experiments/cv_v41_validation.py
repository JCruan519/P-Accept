"""Empirical cross-validation and Trial1 validation for P-Accept v4.1."""

from __future__ import annotations

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from scipy.special import expit, logit
from scipy.stats import mannwhitneyu, rankdata, spearmanr
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from p_accept.blind import blind_paper, blind_pdf_file
from p_accept.calibration import (
    CORE6_FEATURE_COLUMNS,
    FEATURE_COLUMNS_V2,
    PW_WINRATE_COLUMNS,
    RANK5_FEATURE_COLUMNS,
    V41_FEATURE_COLUMNS,
    PriorAdjustedCalibrator,
    bootstrap_ci,
    check_calibration_support,
    compute_feature_support,
    compute_vh_contribution_features,
    evaluate_predictions,
    fuse_v41_llrs,
    oracle_merit_probability,
    predict_v41_fused_with_ci,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT = RESULTS / "v41"
SEED = 42
ALPHA_PW = 0.35
ICLR25 = {"venue_accept_rate": 0.317, "venue_noise_ratio": 3.15, "venue_n_reviewers": 3.7}
TRIAL1_ROOT = Path("/Users/admin/Desktop/Research/Unverified/Trial1")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _served_v2(features: dict[str, float]) -> dict[str, float]:
    low, second, _ = sorted(features[k] for k in ("r_novelty", "r_methodology", "r_experiments"))
    return {**features, "r_min_core": 0.5 * low + 0.5 * second}


def _to_matrix(dicts: list[dict[str, float]], cols: tuple[str, ...]) -> np.ndarray:
    return np.array([[float(d[c]) for c in cols] for d in dicts], dtype=float)


def _eval_prob_metrics(rows: list[dict[str, Any]], probs: np.ndarray, *, venue_rate: float | None = None, n_boot: int = 1000) -> dict[str, Any]:
    y = np.array([int(r["y_accept"]) for r in rows], dtype=int)
    ratings = np.array([float(r["avg_rating"]) if r.get("avg_rating") is not None else np.nan for r in rows], dtype=float)
    return evaluate_predictions(y, probs, ratings=ratings, true_venue_rate=venue_rate, n_boot=n_boot)


def _tier_means(rows: list[dict[str, Any]], probs: np.ndarray) -> dict[str, float]:
    out: dict[str, float] = {}
    for tier in sorted({str(r["tier"]) for r in rows}):
        vals = [float(p) for r, p in zip(rows, probs) if str(r["tier"]) == tier]
        if vals:
            out[tier] = round(float(np.mean(vals)), 4)
    return out


def _score_engine_oof_and_transfer(mode: str) -> dict[str, Any]:
    lw_rows = _read_json(RESULTS / "v26" / "v26_iclr23_lw_topic_matched_N200_codex_gpt-6.2-sol.json")["rows"]
    pw_rows = _read_json(RESULTS / "v26" / "v26_iclr23_pw_topic_matched_N120_codex_gpt-6.2-sol.json")["rows"]
    clean_sol = _read_json(RESULTS / "v27" / "v27_iclr25_clean_N60_codex_gpt-6.2-sol.json")["rows"]
    clean_ast = _read_json(RESULTS / "v27" / "v27_iclr25_clean_N60_codex_gpt-6.2-astra.json")["rows"]
    arch_sol = _read_json(RESULTS / "v2" / "v2_arch_val_codex_gpt-6.2-sol.json")["rows"]
    arch_ens = {r["paper_id"]: r for r in _read_json(RESULTS / "v25" / "v25_arch_val.json")["rows"]}

    pw_idx = {r["paper_id"]: r for r in pw_rows}
    has_pw = np.array([r["paper_id"] in pw_idx for r in lw_rows], dtype=bool)
    y23 = np.array([int(r["y_accept"]) for r in lw_rows], dtype=int)

    if mode == "v2.7":
        all_cols, active_cols = FEATURE_COLUMNS_V2, CORE6_FEATURE_COLUMNS
        pw_cols = ("pw_win_rate", "pw_margin_mean")
        feat_fn = _served_v2
    elif mode == "v4_ruler":
        all_cols, active_cols = RANK5_FEATURE_COLUMNS, RANK5_FEATURE_COLUMNS
        pw_cols = PW_WINRATE_COLUMNS
        feat_fn = _served_v2
    elif mode == "v4_1":
        all_cols, active_cols = V41_FEATURE_COLUMNS, V41_FEATURE_COLUMNS
        pw_cols = PW_WINRATE_COLUMNS
        feat_fn = compute_vh_contribution_features
    else:
        raise ValueError(f"Unknown mode: {mode}")

    feats23 = [feat_fn(r["features_v2"]) for r in lw_rows]
    X_lw = _to_matrix(feats23, all_cols)
    X_pw = np.full((len(lw_rows), len(pw_cols)), np.nan)
    X_pw[has_pw] = np.array(
        [[float(pw_idx[lw_rows[i]["paper_id"]][c]) for c in pw_cols] for i in range(len(lw_rows)) if has_pw[i]],
        dtype=float,
    )

    def _fuse_logits(
        ll_lw: np.ndarray,
        ll_pw: np.ndarray,
        pi_prior: float,
        matched_rows: list[dict[str, Any]],
        matched_feats: list[dict[str, float]],
    ) -> np.ndarray:
        out = np.empty(len(ll_lw), dtype=float)
        base_logit = float(logit(np.clip(pi_prior, 1e-4, 1.0 - 1e-4)))
        for idx, (lw_v, pw_v, m_row, mf) in enumerate(zip(ll_lw, ll_pw, matched_rows, matched_feats)):
            if mode == "v4_1":
                sc = float(m_row.get("swap_consistency_rate", 1.0))
                alpha_eff = ALPHA_PW * (0.5 + 0.5 * sc)
                fused_logit, _, _ = fuse_v41_llrs(
                    float(lw_v),
                    float(pw_v),
                    r_V=float(mf["r_V"]),
                    r_H=float(mf["r_H"]),
                    alpha_pw_eff=alpha_eff,
                )
                out[idx] = expit(base_logit + fused_logit)
            else:
                out[idx] = expit(base_logit + (1.0 - ALPHA_PW) * lw_v + ALPHA_PW * pw_v)
        return out

    # 1. Stratified 5-fold OOF CV on ICLR 2023 (N=200 listwise, N=120 fused)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    oof_lw = np.empty(len(y23), dtype=float)
    oof_fused = np.full(len(y23), np.nan, dtype=float)
    for tr, va in skf.split(X_lw, y23):
        cal_l = PriorAdjustedCalibrator.fit_equal_weight(
            X_lw[tr], y23[tr], all_cols, active_features=active_cols, n_boot=0, seed=SEED
        )
        tr_pw = tr[has_pw[tr]]
        cal_p = PriorAdjustedCalibrator.fit_equal_weight(
            X_pw[tr_pw], y23[tr_pw], pw_cols, active_features=pw_cols, n_boot=0, seed=SEED
        )
        oof_lw[va] = cal_l.predict_proba(X_lw[va])
        m_va = va[has_pw[va]]
        ll_l = cal_l.predict_log_likelihood_ratio(X_lw[m_va])
        ll_p = cal_p.predict_log_likelihood_ratio(X_pw[m_va])
        m_rows = [pw_idx[lw_rows[i]["paper_id"]] for i in m_va]
        m_feats = [feats23[i] for i in m_va]
        oof_fused[m_va] = _fuse_logits(ll_l, ll_p, cal_l.train_prevalence, m_rows, m_feats)

    matched_rows_23 = [r for i, r in enumerate(lw_rows) if has_pw[i]]
    oof_metrics = {
        "listwise_N200": _eval_prob_metrics(lw_rows, oof_lw),
        "fused_N120": _eval_prob_metrics(matched_rows_23, oof_fused[has_pw]),
        "tier_means_listwise": _tier_means(lw_rows, oof_lw),
        "tier_means_fused": _tier_means(matched_rows_23, oof_fused[has_pw]),
    }

    # Full-fit calibrators on ICLR 2023 (with support metadata)
    cal_full_lw = PriorAdjustedCalibrator.fit_equal_weight(
        X_lw,
        y23,
        all_cols,
        active_features=active_cols,
        n_boot=200,
        seed=SEED,
        metadata={"feature_support": compute_feature_support(X_lw, all_cols)},
    )
    cal_full_pw = PriorAdjustedCalibrator.fit_equal_weight(
        X_pw[has_pw],
        y23[has_pw],
        pw_cols,
        active_features=pw_cols,
        n_boot=200,
        seed=SEED,
    )

    # 2. Zero-shot ICLR 2025 clean transfer (sol, astra, ensemble, decided)
    def _predict_2025(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, int]:
        f_list = [feat_fn(r["features_v2"]) for r in rows]
        X_l = _to_matrix(f_list, all_cols)
        X_p = np.array([[float(r[c]) for c in pw_cols] for r in rows], dtype=float)
        ll_l = cal_full_lw.predict_log_likelihood_ratio(
            X_l, venue_noise_ratio=ICLR25["venue_noise_ratio"], venue_n_reviewers=ICLR25["venue_n_reviewers"]
        )
        ll_p = cal_full_pw.predict_log_likelihood_ratio(
            X_p, venue_noise_ratio=ICLR25["venue_noise_ratio"], venue_n_reviewers=ICLR25["venue_n_reviewers"]
        )
        p_1s = _fuse_logits(ll_l, ll_p, ICLR25["venue_accept_rate"], rows, f_list)
        p_or = np.array(
            [
                oracle_merit_probability(
                    float(p),
                    ICLR25["venue_accept_rate"],
                    venue_noise_ratio=ICLR25["venue_noise_ratio"],
                    venue_n_reviewers=ICLR25["venue_n_reviewers"],
                    ai_noise_var=cal_full_lw.ai_noise_var,
                )
                for p in p_1s
            ],
            dtype=float,
        )
        sup_meta = (cal_full_lw.metadata or {}).get("feature_support")
        warn_cnt = sum(1 for mf in f_list if check_calibration_support(mf, sup_meta))
        return p_1s, p_or, warn_cnt

    p25_sol_1s, p25_sol_or, w25_sol = _predict_2025(clean_sol)
    p25_ast_1s, p25_ast_or, w25_ast = _predict_2025(clean_ast)
    p25_ens_1s = 0.5 * (p25_sol_1s + p25_ast_1s)
    p25_ens_or = 0.5 * (p25_sol_or + p25_ast_or)
    dec_mask = np.array([r["tier"] not in {"withdrawn", "desk_rejected"} for r in clean_sol], dtype=bool)
    dec_rows = [r for r, m in zip(clean_sol, dec_mask) if m]

    iclr25 = {
        "sol_1shot": _eval_prob_metrics(clean_sol, p25_sol_1s, venue_rate=ICLR25["venue_accept_rate"]),
        "sol_oracle": _eval_prob_metrics(clean_sol, p25_sol_or, venue_rate=ICLR25["venue_accept_rate"]),
        "astra_1shot": _eval_prob_metrics(clean_ast, p25_ast_1s, venue_rate=ICLR25["venue_accept_rate"]),
        "astra_oracle": _eval_prob_metrics(clean_ast, p25_ast_or, venue_rate=ICLR25["venue_accept_rate"]),
        "ens_1shot": _eval_prob_metrics(clean_sol, p25_ens_1s, venue_rate=ICLR25["venue_accept_rate"]),
        "ens_oracle": _eval_prob_metrics(clean_sol, p25_ens_or, venue_rate=ICLR25["venue_accept_rate"]),
        "ens_decided_1shot": _eval_prob_metrics(dec_rows, p25_ens_1s[dec_mask], venue_rate=ICLR25["venue_accept_rate"]),
        "support_warnings_count": {"sol": w25_sol, "astra": w25_ast},
        "inter_model_1shot": {
            "pearson": float(np.corrcoef(p25_sol_1s, p25_ast_1s)[0, 1]),
            "spearman": float(spearmanr(p25_sol_1s, p25_ast_1s).statistic),
            "mae": float(np.mean(np.abs(p25_sol_1s - p25_ast_1s))),
        },
        "tier_means_ens_oracle": _tier_means(clean_sol, p25_ens_or),
    }

    if mode == "v4_1":
        # Anonymous chart data from the same held-out predictions as the reported metrics.
        if [r["paper_id"] for r in clean_sol] != [r["paper_id"] for r in clean_ast]:
            raise ValueError("The two ICLR 2025 paper lists must be aligned")
        iclr25["tier_means_sol_oracle"] = _tier_means(clean_sol, p25_sol_or)
        iclr25["rank_pairs_1shot"] = {
            "sol": rankdata(-p25_sol_1s).tolist(),
            "astra": rankdata(-p25_ast_1s).tolist(),
        }

    # 3. Zero-shot Architecture Award benchmark (N=45, post_cutoff_2026)
    arch_rows_f = [feat_fn(arch_ens[r["paper_id"]]["features_v25_ens"]) for r in arch_sol]
    arch_X_l = _to_matrix(arch_rows_f, all_cols)
    arch_X_p = np.array([[float(arch_ens[r["paper_id"]][c]) for c in pw_cols] for r in arch_sol], dtype=float)
    ll_l_a = cal_full_lw.predict_log_likelihood_ratio(arch_X_l, venue_noise_ratio=2.0, venue_n_reviewers=5.0)
    ll_p_a = cal_full_pw.predict_log_likelihood_ratio(arch_X_p, venue_noise_ratio=2.0, venue_n_reviewers=5.0)
    p_arch = np.array(
        [
            _fuse_logits(
                np.array([ll_l_a[i]]),
                np.array([ll_p_a[i]]),
                float(arch_ens[r["paper_id"]]["pi_v"]),
                [arch_ens[r["paper_id"]]],
                [arch_rows_f[i]],
            )[0]
            for i, r in enumerate(arch_sol)
        ],
        dtype=float,
    )
    y_arch = np.array([int(r["is_award"]) for r in arch_sol], dtype=int)
    yr_arch = np.array([int(r["year"]) for r in arch_sol], dtype=int)
    auc_a, lo_a, hi_a = bootstrap_ci(y_arch, p_arch, roc_auc_score, n_boot=2000)
    m26 = yr_arch == 2026
    auc_26, lo_26, hi_26 = bootstrap_ci(y_arch[m26], p_arch[m26], roc_auc_score, n_boot=2000)
    arch_res = {
        "all_N45": {
            "roc_auc": float(auc_a),
            "roc_auc_ci95": [float(lo_a), float(hi_a)],
            "mann_whitney_p": float(mannwhitneyu(p_arch[y_arch == 1], p_arch[y_arch == 0], alternative="greater").pvalue),
            "mean_lift": float(np.mean(p_arch[y_arch == 1]) - np.mean(p_arch[y_arch == 0])),
        },
        "post_cutoff_2026": {
            "n": int(np.sum(m26)),
            "roc_auc": float(auc_26),
            "roc_auc_ci95": [float(lo_26), float(hi_26)],
            "mann_whitney_p": float(mannwhitneyu(p_arch[m26][y_arch[m26] == 1], p_arch[m26][y_arch[m26] == 0], alternative="greater").pvalue),
            "mean_lift": float(np.mean(p_arch[m26][y_arch[m26] == 1]) - np.mean(p_arch[m26][y_arch[m26] == 0])),
        },
    }

    # 4. Counterfactual Safe-Toy vs Imperfect-Real stress sweep (27 toy scenarios x 9 real scenarios = 243 pairs)
    toy_probs: list[float] = []
    real_probs: list[float] = []
    for rv_t in (0.05, 0.10, 0.20):
        for rh_t in (0.85, 0.95, 1.00):
            for ov_t in (0.65, 0.75, 0.85):
                f_raw = {
                    "r_overall": ov_t, "r_novelty": rv_t, "r_methodology": rh_t,
                    "r_experiments": rh_t, "r_veto_resistance": 1.0, "pl_margin": 0.8, "rel_score_z": 0.6, "champion_delta": 0.0,
                }
                row_pw = {"pw_win_rate": 1.0, "pw_margin_mean": 1.5}
                mf = feat_fn(f_raw)
                ll_l = cal_full_lw.predict_log_likelihood_ratio(_to_matrix([mf], all_cols), venue_noise_ratio=3.15, venue_n_reviewers=3.7)
                ll_p = cal_full_pw.predict_log_likelihood_ratio(np.array([[float(row_pw[c]) for c in pw_cols]]), venue_noise_ratio=3.15, venue_n_reviewers=3.7)
                toy_probs.append(float(_fuse_logits(ll_l, ll_p, 0.317, [row_pw], [mf])[0]))
    for rv_r in (0.70, 0.80, 0.90):
        for rh_r in (0.55, 0.60, 0.65):
            f_raw = {
                "r_overall": 0.65, "r_novelty": rv_r, "r_methodology": rh_r,
                "r_experiments": rh_r, "r_veto_resistance": 0.60, "pl_margin": 0.5, "rel_score_z": 0.3, "champion_delta": 0.05,
            }
            row_pw = {"pw_win_rate": 0.67, "pw_margin_mean": 0.5}
            mf = feat_fn(f_raw)
            ll_l = cal_full_lw.predict_log_likelihood_ratio(_to_matrix([mf], all_cols), venue_noise_ratio=3.15, venue_n_reviewers=3.7)
            ll_p = cal_full_pw.predict_log_likelihood_ratio(np.array([[float(row_pw[c]) for c in pw_cols]]), venue_noise_ratio=3.15, venue_n_reviewers=3.7)
            real_probs.append(float(_fuse_logits(ll_l, ll_p, 0.317, [row_pw], [mf])[0]))
    inversions = sum(1 for pt in toy_probs for pr in real_probs if pt >= pr)
    borderline_toy = compute_vh_contribution_features(
        {
            "r_overall": 0.65,
            "r_novelty": 0.37,
            "r_methodology": 0.93,
            "r_experiments": 1.00,
            "r_veto_resistance": 0.93,
            "pl_margin": 1.80,
            "rel_score_z": 0.6,
            "champion_delta": 0.0,
        }
    )
    bt_ll = cal_full_lw.predict_log_likelihood_ratio(
        _to_matrix([borderline_toy], all_cols), venue_noise_ratio=3.15, venue_n_reviewers=3.7
    )
    bt_lp = cal_full_pw.predict_log_likelihood_ratio(
        np.array([[1.0]], dtype=float), venue_noise_ratio=3.15, venue_n_reviewers=3.7
    )
    bt_p1 = float(_fuse_logits(bt_ll, bt_lp, 0.317, [{"pw_win_rate": 1.0}], [borderline_toy])[0])
    # False-kill check across ICLR 2025 accepted decided papers (accepted flips below 0.317)
    def _acc_guard_stats(rows: list[dict[str, Any]], probs_1s: np.ndarray, pi_v: float) -> dict[str, Any]:
        acc_rows = [(r, float(p)) for r, p in zip(rows, probs_1s) if int(r["y_accept"]) == 1 and str(r.get("tier")) not in {"withdrawn", "desk_rejected"}]
        scissor_acc = [
            (r, p)
            for r, p in acc_rows
            if compute_vh_contribution_features(r["features_v2"])["r_V"] < 0.55
            and (
                compute_vh_contribution_features(r["features_v2"])["r_H"]
                - compute_vh_contribution_features(r["features_v2"])["r_V"]
                > 0.25
            )
        ]
        return {
            "n_accepted": len(acc_rows),
            "n_below_prior": sum(1 for _, p in acc_rows if p < pi_v),
            "n_in_scissor_zone": len(scissor_acc),
            "n_scissor_below_prior": sum(1 for _, p in scissor_acc if p < pi_v),
        }

    stress = {
        "n_pairs": len(toy_probs) * len(real_probs),
        "toy_mean_p1shot": round(float(np.mean(toy_probs)), 4),
        "real_mean_p1shot": round(float(np.mean(real_probs)), 4),
        "mean_separation_real_minus_toy": round(float(np.mean(real_probs) - np.mean(toy_probs)), 4),
        "inversion_count": inversions,
        "inversion_rate": round(inversions / float(len(toy_probs) * len(real_probs)), 4),
        "borderline_rv37_toy_p1shot": round(bt_p1, 4),
        "iclr25_sol_accepted_guard_check": _acc_guard_stats(clean_sol, p25_sol_1s, ICLR25["venue_accept_rate"]),
        "iclr25_astra_accepted_guard_check": _acc_guard_stats(clean_ast, p25_ast_1s, ICLR25["venue_accept_rate"]),
    }

    return {
        "iclr2023_oof": oof_metrics,
        "iclr2025_clean": iclr25,
        "architecture_zero_shot": arch_res,
        "safe_toy_stress_test": stress,
    }


def _audit_trial1_blinding_and_appendices() -> dict[str, Any]:
    """Verify Trial1 candidate PDFs and ICML 2026 peer PDFs under legacy vs v4_1 blinding."""
    results: dict[str, Any] = {}
    if not TRIAL1_ROOT.exists():
        return {"available": False}
    for sub in sorted(TRIAL1_ROOT.iterdir()):
        rep_json = sub / "p_accept_report.json"
        if not rep_json.is_file():
            continue
        rep = _read_json(rep_json)
        cand_p = Path(rep["candidate"])
        if cand_p.is_file():
            raw = blind_pdf_file(cand_p, paper_id=sub.name)
            bp_old = blind_paper(raw, "Paper_01", max_body_chars=70000, preserve_technical_appendix=False)
            bp_new = blind_paper(raw, "Paper_01", max_body_chars=70000, preserve_technical_appendix=True)
            results[sub.name] = {
                "old_body_chars": bp_old.char_count,
                "v41_visibility": bp_new.visibility,
                "audit_passed": bp_new.audit_passed,
                "v4_ruler_baseline": {
                    "p_oracle": rep["calibration"]["p_oracle"],
                    "p_1shot": rep["calibration"]["p_single_shot"],
                    "tier": rep["calibration"]["positioning"]["label"],
                    "dim_percentiles": rep["ranking"]["dim_percentiles"],
                    "pl_margin": rep["ranking"]["pl_margin"],
                    "pw_win_rate": (rep.get("pairwise") or {}).get("pw_win_rate"),
                },
            }
    dum_pdf = TRIAL1_ROOT / "02_AUROC_Certificates" / "refs_ICML_2026" / "ICML2026_DUmWdZetqZ.pdf"
    if dum_pdf.is_file():
        raw_d = blind_pdf_file(dum_pdf, paper_id="ICML2026_DUmWdZetqZ")
        bp_d_old = blind_paper(raw_d, "Peer_01", max_body_chars=70000, preserve_technical_appendix=False)
        bp_d_new = blind_paper(raw_d, "Peer_01", max_body_chars=70000, preserve_technical_appendix=True)
        results["ICML2026_DUmWdZetqZ_regression"] = {
            "old_char_count": bp_d_old.char_count,
            "v41_char_count": bp_d_new.char_count,
            "v41_visibility": bp_d_new.visibility,
        }
    return results


def _run_live_trial1_v41(model_spec: str, *, workers: int = 4) -> dict[str, Any]:
    """Run live blinded v4_1 comparison across Trial1's 4 papers + 6 real ICML 2026 peers."""
    from p_accept.dossier import extract_dossier
    from p_accept.evaluators import CheckpointStore, create_evaluator
    from p_accept.ranking import run_comparative_ranking, run_direct_pairwise_verification, should_escalate_v41_stage_c
    from p_accept.rubric import V41_PROMPT_VERSION

    cal_lw = PriorAdjustedCalibrator.load(ROOT / "configs" / "calibration_weights_v41_lw.json")
    cal_pw = PriorAdjustedCalibrator.load(ROOT / "configs" / "calibration_weights_v41_pw.json")
    ckpt = CheckpointStore(OUT / "trial1_v41_cache.jsonl")
    ev = create_evaluator(model_spec)

    candidates: list[tuple[str, str, Path]] = [
        ("04_ADE", "good_real", TRIAL1_ROOT / "04_ADE"),
        ("01_INTACT", "medium_real", TRIAL1_ROOT / "01_INTACT"),
        ("03_One_Order_Many_Queries", "auto_slop", TRIAL1_ROOT / "03_One_Order_Many_Queries"),
        ("02_AUROC_Certificates", "auto_slop", TRIAL1_ROOT / "02_AUROC_Certificates"),
    ]
    raw_items: list[tuple[str, str, Any]] = []
    peer_paths: list[Path] = []
    seen_names: set[str] = set()
    for name, gt, folder in candidates:
        rep = _read_json(folder / "p_accept_report.json")
        cpath = Path(rep["candidate"])
        raw_items.append((name, gt, blind_pdf_file(cpath, paper_id=name)))
        refs_folder = folder / "refs_ICML_2026"
        pdfs = sorted(refs_folder.glob("ICML2026_*.pdf"))
        picked = 0
        for p in pdfs:
            if p.name not in seen_names:
                seen_names.add(p.name)
                peer_paths.append(p)
                picked += 1
            if picked >= 2:
                break
    for pp in peer_paths[:6]:
        raw_items.append((pp.stem, "icml2026_peer", blind_pdf_file(pp, paper_id=pp.stem)))

    rng = random.Random(SEED)
    rng.shuffle(raw_items)

    blind_map: dict[str, str] = {}
    vis_map: dict[str, dict[str, Any]] = {}
    for idx, (pid, _gt, raw) in enumerate(raw_items, start=1):
        bp = blind_paper(raw, f"Paper_{idx:02d}", max_body_chars=50000, include_title=False, strict=True, preserve_technical_appendix=True)
        blind_map[pid] = bp.blind_text
        vis_map[pid] = bp.visibility

    def _extract_one(pid: str):
        return pid, extract_dossier(
            pid, blind_map[pid], ev, checkpoint=ckpt, prompt_version=V41_PROMPT_VERSION, visibility_override=vis_map[pid]
        )

    with ThreadPoolExecutor(max_workers=min(max(1, workers), len(raw_items))) as ex:
        dossiers = dict(ex.map(_extract_one, [pid for pid, _, _ in raw_items]))

    all_ids = [pid for pid, _, _ in raw_items]
    eval_out: dict[str, Any] = {}
    for name, gt, _ in candidates:
        cand_dos = dossiers[name]
        peer_dos = [dossiers[pid] for pid in all_ids if pid != name]
        rk = run_comparative_ranking(
            cand_dos,
            peer_dos,
            ev,
            n_permutations=3,
            seed=SEED,
            checkpoint=ckpt,
            prompt_version=V41_PROMPT_VERSION,
            workers=workers,
            independent_dims=True,
        )
        # Benchmark against 3 randomly sampled ICML peers (excluding the other Trial1 candidates)
        icml_peers = sorted([pid for pid, gt_p, _ in raw_items if gt_p == "icml2026_peer"])[:3]
        anchors = [(pid, blind_map[pid]) for pid in icml_peers]
        briefs = {pid: dossiers[pid].render_v41_stage_c_brief() for pid in [name, *icml_peers]}
        metas = {pid: dossiers[pid].locked_routing_header() for pid in [name, *icml_peers]}
        pw_init = run_direct_pairwise_verification(
            name,
            blind_map[name],
            anchors,
            ev,
            seed=SEED,
            checkpoint=ckpt,
            prompt_version=V41_PROMPT_VERSION,
            bidirectional=True,
            workers=workers,
            k_refs=len(peer_dos),
            binary_only=True,
            locked_meta_map=metas,
            v41_brief_map=briefs,
        )
        do_esc, esc_reasons = should_escalate_v41_stage_c(
            rk, pw_init, visibilities=[vis_map[name]] + [vis_map[p] for p in all_ids if p != name]
        )
        pw_final = (
            run_direct_pairwise_verification(
                name,
                blind_map[name],
                anchors,
                ev,
                seed=SEED,
                checkpoint=ckpt,
                prompt_version=V41_PROMPT_VERSION,
                bidirectional=True,
                workers=workers,
                k_refs=len(peer_dos),
                binary_only=True,
                locked_meta_map=metas,
                v41_brief_map=briefs,
                isolated_v41_arbitration=True,
                diagnostic_triangle=True,
            )
            if do_esc
            else pw_init
        )
        pw_final.escalation_reasons = esc_reasons
        cal = predict_v41_fused_with_ci(
            cal_lw,
            cal_pw,
            rk.feature_dict_v2(),
            {"pw_win_rate": pw_final.pw_win_rate, "pw_margin_mean": pw_final.pw_margin_mean},
            venue_accept_rate=0.269,
            venue_noise_ratio=2.85,
            venue_n_reviewers=3.5,
            recency_logit_offset=-0.45,
            k_refs=len(peer_dos),
            perm_std_overall=rk.perm_std_overall,
            swap_consistency_rate=pw_final.swap_consistency_rate,
            cycle_diagnostics=rk.cycle_diagnostics,
            escalated=pw_final.escalated,
            escalation_reasons=esc_reasons,
            seed=SEED,
        )
        eval_out[name] = {
            "ground_truth_role": gt,
            "dim_percentiles": rk.dim_percentiles,
            "pl_margin": round(rk.pl_margin, 3),
            "pw_win_rate": pw_final.pw_win_rate,
            "escalated": pw_final.escalated,
            "escalation_reasons": esc_reasons,
            "stage_b_cycles": rk.cycle_diagnostics,
            "p_oracle": round(cal["p_oracle"], 4),
            "p_1shot": round(cal["p_single_shot"], 4),
            "expected_scientific_contribution": cal["expected_scientific_contribution"],
            "toy_guard_factor": cal["toy_guard_factor"],
            "support_warnings": cal["support_warnings"],
            "tier": cal["positioning"]["label"],
            "stage_a_summary": {
                "routing_hypotheses": cand_dos.dossier.get("routing_hypotheses"),
                "internal_counterfactual_comparisons": (cand_dos.dossier.get("internal_counterfactual_comparisons") or [])[:3],
                "assumption_perturbation_audit": cand_dos.dossier.get("assumption_perturbation_audit"),
                "causal_replacement_ablations": (cand_dos.dossier.get("causal_replacement_ablations") or [])[:3],
                "evidence_gaps": (cand_dos.dossier.get("technical_validity_audit") or {}).get("evidence_gaps"),
            },
            "pairwise_details": pw_final.anchor_details,
        }
    return eval_out


def main() -> int:
    parser = argparse.ArgumentParser(description="P-Accept v4.1 empirical CV & Trial1 validation")
    parser.add_argument("--live-trial1", action="store_true", help="Also run live blinded LLM evaluation on Trial1 cohort")
    parser.add_argument("--model", default="codex:gpt-6.3-astra", help="Evaluator model spec for --live-trial1")
    parser.add_argument("--workers", type=int, default=4, help="Parallel workers for --live-trial1")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "engines": {
            m: _score_engine_oof_and_transfer(m) for m in ("v2.7", "v4_ruler", "v4_1")
        },
        "trial1_blinding_and_baseline": _audit_trial1_blinding_and_appendices(),
    }
    if args.live_trial1:
        summary["trial1_live_v41"] = _run_live_trial1_v41(args.model, workers=args.workers)

    out_path = OUT / "v41_cv_summary.json"
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("\n=== Empirical Cross-Validation Summary (v2.7 vs v4_ruler vs v4_1) ===")
    for name, eng in summary["engines"].items():
        oof = eng["iclr2023_oof"]
        i25 = eng["iclr2025_clean"]
        arch = eng["architecture_zero_shot"]
        st = eng["safe_toy_stress_test"]
        print(
            f"{name:10} | ICLR23_OOF lwAUC={oof['listwise_N200']['roc_auc']:.4f} fwAUC={oof['fused_N120']['roc_auc']:.4f} LL={oof['fused_N120']['log_loss']:.4f} "
            f"| ICLR25 ensAUC={i25['ens_1shot']['roc_auc']:.4f} decAUC={i25['ens_decided_1shot']['roc_auc']:.4f} ECE_1s={i25['ens_1shot']['ece']:.4f} ECE_or={i25['ens_oracle']['ece']:.4f} "
            f"| Arch={arch['all_N45']['roc_auc']:.4f} | ToyInv={st['inversion_count']}/{st['n_pairs']} (sep={st['mean_separation_real_minus_toy']:+.3f})"
        )
    dum = summary["trial1_blinding_and_baseline"].get("ICML2026_DUmWdZetqZ_regression")
    if dum:
        print(
            f"\n[Appendix Recovery Regression] ICML2026_DUmWdZetqZ: old={dum['old_char_count']:,} chars -> v4_1={dum['v41_char_count']:,} chars "
            f"(body={dum['v41_visibility']['body_chars_kept']:,}, appendix={dum['v41_visibility']['appendix_chars_kept']:,}, mid_sentence_guard={dum['v41_visibility']['mid_sentence_guard_triggered']})"
        )
    if args.live_trial1:
        print("\n=== Trial1 Live Blind v4_1 Comparison ===")
        for name, row in summary["trial1_live_v41"].items():
            print(
                f"{name:28} [{row['ground_truth_role']:11}] | p_orac={row['p_oracle']:.3f} p_1shot={row['p_1shot']:.3f} tier={row['tier']:17} "
                f"| V={row['dim_percentiles']['novelty']:.2f} H_m={row['dim_percentiles']['methodology']:.2f} H_e={row['dim_percentiles']['experiments']:.2f} ov={row['dim_percentiles']['overall']:.2f} "
                f"| U_harm={row['expected_scientific_contribution']:.3f} pw={row['pw_win_rate']:.2f} esc={row['escalated']}"
            )
    print(f"\nSaved CV summary to: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
