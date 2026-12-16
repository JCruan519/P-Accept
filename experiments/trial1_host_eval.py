"""Multi-wave strict-blind host-subagent harness for P-Accept v4.1 on Trial1."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any

from p_accept.blind import blind_paper, blind_pdf_file, compute_equalized_cohort_budget
from p_accept.calibration import (
    PriorAdjustedCalibrator,
    classify_positioning,
    compute_vh_contribution_features,
    predict_v41_fused_with_ci,
)
from p_accept.cli import lookup_venue_params
from p_accept.dossier import TechnicalDossier
from p_accept.ranking import (
    DIMENSIONS_V2,
    RANKING_FORK_PREFIX_TEMPLATE,
    RANKING_V41_DIM_SUFFIX,
    RANKING_V41_OVERALL_SUFFIX,
    V41_PL_DIM_WEIGHTS,
    _head_tail_excerpt,
    _sanitize_ranking_list,
    _v41_stage_b_rubric_text,
    compute_stage_b_cycle_diagnostics,
    fit_plackett_luce,
    hodge_decompose,
    select_stratified_pairwise_anchors,
    summarize_stage_c,
)
from p_accept.rubric import (
    V41_PROMPT_VERSION,
    load_v41_prompt_text,
    reconcile_v41_fatal_flaw_severity,
    render_v41_stage_a_prompts,
    render_v41_stage_c_prompts,
    validate_v41_defender_payload,
    validate_v41_prosecutor_payload,
    validate_v41_stage_a_payload,
    v41_to_dossier,
)

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "results" / "v41" / "trial1_host_run"
TRIAL1_ROOT = Path("/Users/admin/Desktop/Research/Unverified/Trial1")
SEED = 42


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cmd_prepare_stage_a(*, cohort_mode: str = "per-candidate") -> None:
    candidates = [
        ("04_ADE", "good_real", TRIAL1_ROOT / "04_ADE"),
        ("01_INTACT", "medium_real", TRIAL1_ROOT / "01_INTACT"),
        ("03_One_Order_Many_Queries", "auto_slop", TRIAL1_ROOT / "03_One_Order_Many_Queries"),
        ("02_AUROC_Certificates", "auto_slop", TRIAL1_ROOT / "02_AUROC_Certificates"),
    ]
    if cohort_mode == "per-candidate":
        manifest: dict[str, Any] = {
            "cohort_mode": "per_candidate_k10",
            "slots": {},
            "candidates": {},
            "cohorts": {},
        }
        tasks: list[dict[str, Any]] = []
        for idx_c, (name, role, folder) in enumerate(candidates):
            rep = _read_json(folder / "p_accept_report.json")
            cpath = Path(rep["candidate"])
            ref_pdfs: list[Path] = []
            for r_ref in rep.get("reference_pool") or []:
                rp = Path(r_ref.get("source_path", ""))
                if rp.is_file() and rp not in ref_pdfs:
                    ref_pdfs.append(rp)
            for pdf in sorted((folder / "refs_ICML_2026").glob("ICML2026_*.pdf")):
                if len(ref_pdfs) >= 10:
                    break
                if pdf not in ref_pdfs:
                    ref_pdfs.append(pdf)
            ref_pdfs = ref_pdfs[:10]
            cohort_items = [(name, role, cpath, rep)] + [
                (rp.stem, "icml2026_peer", rp, None) for rp in ref_pdfs
            ]
            random.Random(SEED + idx_c).shuffle(cohort_items)
            raw_slots = [(pid, r_role, blind_pdf_file(path, paper_id=pid), r_rep) for pid, r_role, path, r_rep in cohort_items]
            peer_raws = [raw for _, r_role, raw, _ in raw_slots if r_role == "icml2026_peer"]
            eq_body_chars, _ = compute_equalized_cohort_budget(
                peer_raws, max_body_chars=70000, preserve_technical_appendix=True
            )
            slot_keys: list[str] = []
            cand_sk = ""
            peer_sks: list[str] = []
            for idx_s, (pid, r_role, raw, _r_rep) in enumerate(raw_slots, start=1):
                sk = f"{name}::Paper_{idx_s:02d}"
                local_aid = f"Paper_{idx_s:02d}"
                bp = blind_paper(
                    raw, local_aid, max_body_chars=eq_body_chars, include_title=False, strict=True, preserve_technical_appendix=True
                )
                sys_p, usr_p = render_v41_stage_a_prompts(bp.blind_text)
                manifest["slots"][sk] = {
                    "paper_id": pid,
                    "role": r_role,
                    "cohort_id": name,
                    "visibility": bp.visibility,
                    "blind_text": bp.blind_text,
                }
                slot_keys.append(sk)
                if pid == name:
                    cand_sk = sk
                else:
                    peer_sks.append(sk)
                tasks.append({"task_id": sk, "cohort_id": name, "system_prompt": sys_p, "user_prompt": usr_p})
            manifest["candidates"][name] = {
                "anon_id": cand_sk,
                "role": role,
                "v4_ruler_baseline": {
                    "p_oracle": rep["calibration"]["p_oracle"],
                    "p_1shot": rep["calibration"]["p_single_shot"],
                    "tier": rep["calibration"]["positioning"]["label"],
                    "dim_percentiles": rep["ranking"]["dim_percentiles"],
                    "pl_margin": rep["ranking"]["pl_margin"],
                    "pw_win_rate": (rep.get("pairwise") or {}).get("pw_win_rate"),
                },
            }
            manifest["cohorts"][name] = {
                "cand_slot": cand_sk,
                "peer_slots": peer_sks,
                "all_slots": slot_keys,
                "max_body_chars": eq_body_chars,
            }
        _write_json(WORK / "sealed_manifest.json", manifest)
        _write_json(WORK / "tasks_stage_a.json", tasks)
        print(f"Prepared {len(tasks)} isolated K=10 Stage A tasks ({len(candidates)} cohorts) -> {WORK / 'tasks_stage_a.json'}")
        return

    items: list[tuple[str, str, Path, dict[str, Any]]] = []
    seen_peers: set[str] = set()
    peer_specs: list[tuple[str, str, Path]] = []

    dum = TRIAL1_ROOT / "02_AUROC_Certificates" / "refs_ICML_2026" / "ICML2026_DUmWdZetqZ.pdf"
    if dum.is_file():
        peer_specs.append((dum.stem, "icml2026_peer", dum))
        seen_peers.add(dum.name)

    for name, role, folder in candidates:
        rep = _read_json(folder / "p_accept_report.json")
        cpath = Path(rep["candidate"])
        items.append((name, role, cpath, rep))
        for pdf in sorted((folder / "refs_ICML_2026").glob("ICML2026_*.pdf")):
            if pdf.name not in seen_peers:
                seen_peers.add(pdf.name)
                peer_specs.append((pdf.stem, "icml2026_peer", pdf))
                if len(peer_specs) >= 6:
                    break

    cohort_specs: list[tuple[str, str, Path, dict[str, Any] | None]] = [
        (n, r, p, rep) for n, r, p, rep in items
    ] + [(n, r, p, None) for n, r, p in peer_specs[:6]]

    rng = random.Random(SEED)
    rng.shuffle(cohort_specs)

    raw_slots = [
        (pid, role, blind_pdf_file(path, paper_id=pid), rep)
        for pid, role, path, rep in cohort_specs
    ]
    peer_raws = [raw for _, role, raw, _ in raw_slots if role == "icml2026_peer"]
    eq_body_chars, _ = compute_equalized_cohort_budget(
        peer_raws,
        max_body_chars=70000,
        preserve_technical_appendix=True,
    )

    manifest = {"cohort_mode": "joint_4plus6", "slots": {}, "candidates": {}, "max_body_chars": eq_body_chars}
    tasks: list[dict[str, Any]] = []
    for idx, (pid, role, raw, rep) in enumerate(raw_slots, start=1):
        aid = f"Paper_{idx:02d}"
        bp = blind_paper(
            raw,
            aid,
            max_body_chars=eq_body_chars,
            include_title=False,
            strict=True,
            preserve_technical_appendix=True,
        )
        sys_p, usr_p = render_v41_stage_a_prompts(bp.blind_text)
        manifest["slots"][aid] = {
            "paper_id": pid,
            "role": role,
            "visibility": bp.visibility,
            "blind_text": bp.blind_text,
        }
        if rep is not None:
            manifest["candidates"][pid] = {
                "anon_id": aid,
                "role": role,
                "v4_ruler_baseline": {
                    "p_oracle": rep["calibration"]["p_oracle"],
                    "p_1shot": rep["calibration"]["p_single_shot"],
                    "tier": rep["calibration"]["positioning"]["label"],
                    "dim_percentiles": rep["ranking"]["dim_percentiles"],
                    "pl_margin": rep["ranking"]["pl_margin"],
                    "pw_win_rate": (rep.get("pairwise") or {}).get("pw_win_rate"),
                },
            }
        tasks.append({"task_id": aid, "system_prompt": sys_p, "user_prompt": usr_p})

    _write_json(WORK / "sealed_manifest.json", manifest)
    _write_json(WORK / "tasks_stage_a.json", tasks)
    print(f"Prepared {len(tasks)} strictly blinded Stage A tasks -> {WORK / 'tasks_stage_a.json'}")


def _load_dossiers() -> tuple[dict[str, Any], dict[str, TechnicalDossier]]:
    manifest = _read_json(WORK / "sealed_manifest.json")
    raw_resp = _read_json(WORK / "resp_stage_a.json")
    dossiers: dict[str, TechnicalDossier] = {}
    validated_map: dict[str, dict[str, Any]] = {}
    for aid, slot in manifest["slots"].items():
        val = validate_v41_stage_a_payload(raw_resp[aid])
        dos_dict = v41_to_dossier(val, visibility_override=slot["visibility"])
        validated_map[aid] = dos_dict
        dossiers[aid] = TechnicalDossier(
            paper_key=aid,
            model="host:subagent",
            dossier=dos_dict,
        )
    _write_json(WORK / "validated_stage_a.json", validated_map)
    return manifest, dossiers


def cmd_prepare_stage_b() -> None:
    manifest, dossiers = _load_dossiers()
    if manifest.get("cohort_mode") == "per_candidate_k10" and manifest.get("cohorts"):
        tasks: list[dict[str, Any]] = []
        for cname, ch in manifest["cohorts"].items():
            slot_ids = sorted(ch["all_slots"])
            n_items = len(slot_ids)
            for perm_idx in range(3):
                perm_slots = list(slot_ids)
                random.Random(SEED + perm_idx).shuffle(perm_slots)
                local_ids = [f"Paper_{k:02d}" for k in range(1, n_items + 1)]
                local_to_slot = {lid: sid for lid, sid in zip(local_ids, perm_slots)}
                for dim in DIMENSIONS_V2:
                    if dim == "novelty":
                        sys_p = load_v41_prompt_text("v41_stage_b_value_system")
                    elif dim == "overall":
                        sys_p = load_v41_prompt_text("v41_stage_b_overall_system")
                    else:
                        sys_p = load_v41_prompt_text("v41_stage_b_credibility_system")
                    blocks = [dossiers[local_to_slot[lid]].render_for_comparison(lid, aspect=dim) for lid in local_ids]
                    prefix = RANKING_FORK_PREFIX_TEMPLATE.format(
                        n_papers=n_items, id_list_str=", ".join(local_ids), dossiers_block="\n\n".join(blocks)
                    )
                    dim_upper, v41_rubric_txt = _v41_stage_b_rubric_text(dim)
                    suffix = (
                        RANKING_V41_OVERALL_SUFFIX.format(n_papers=n_items, rubric=v41_rubric_txt)
                        if dim == "overall"
                        else RANKING_V41_DIM_SUFFIX.format(n_papers=n_items, dim=dim, dim_upper=dim_upper, rubric=v41_rubric_txt)
                    )
                    tasks.append(
                        {
                            "task_id": f"{cname}::perm{perm_idx}_{dim}",
                            "cohort_id": cname,
                            "perm_idx": perm_idx,
                            "dim": dim,
                            "local_ids": local_ids,
                            "local_to_slot": local_to_slot,
                            "system_prompt": sys_p,
                            "user_prompt": f"{prefix}{suffix}",
                        }
                    )
        _write_json(WORK / "tasks_stage_b.json", tasks)
        print(f"Prepared {len(tasks)} isolated K=10 Stage B tasks -> {WORK / 'tasks_stage_b.json'}")
        return

    slot_ids = sorted(dossiers.keys())
    n_items = len(slot_ids)
    tasks: list[dict[str, Any]] = []

    for perm_idx in range(3):
        perm_slots = list(slot_ids)
        random.Random(SEED + perm_idx).shuffle(perm_slots)
        # Re-label into temporary blind presentation labels P_01..P_10 per permutation
        local_ids = [f"Paper_{k:02d}" for k in range(1, n_items + 1)]
        local_to_slot = {lid: sid for lid, sid in zip(local_ids, perm_slots)}

        for dim in DIMENSIONS_V2:
            if dim == "novelty":
                sys_p = load_v41_prompt_text("v41_stage_b_value_system")
            elif dim == "overall":
                sys_p = load_v41_prompt_text("v41_stage_b_overall_system")
            else:
                sys_p = load_v41_prompt_text("v41_stage_b_credibility_system")

            blocks = [
                dossiers[local_to_slot[lid]].render_for_comparison(lid, aspect=dim)
                for lid in local_ids
            ]
            prefix = RANKING_FORK_PREFIX_TEMPLATE.format(
                n_papers=n_items,
                id_list_str=", ".join(local_ids),
                dossiers_block="\n\n".join(blocks),
            )
            dim_upper, v41_rubric_txt = _v41_stage_b_rubric_text(dim)
            if dim == "overall":
                suffix = RANKING_V41_OVERALL_SUFFIX.format(n_papers=n_items, rubric=v41_rubric_txt)
            else:
                suffix = RANKING_V41_DIM_SUFFIX.format(
                    n_papers=n_items, dim=dim, dim_upper=dim_upper, rubric=v41_rubric_txt
                )
            tid = f"perm{perm_idx}_{dim}"
            tasks.append(
                {
                    "task_id": tid,
                    "perm_idx": perm_idx,
                    "dim": dim,
                    "local_ids": local_ids,
                    "local_to_slot": local_to_slot,
                    "system_prompt": sys_p,
                    "user_prompt": f"{prefix}{suffix}",
                }
            )
    _write_json(WORK / "tasks_stage_b.json", tasks)
    print(f"Prepared {len(tasks)} isolated V/H Stage B tasks -> {WORK / 'tasks_stage_b.json'}")


def _score_stage_b_subset(
    slot_ids: list[str],
    tasks: list[dict[str, Any]],
    b_resp: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    slot_idx = {sid: i for i, sid in enumerate(slot_ids)}
    n = len(slot_ids)
    rank_lists_by_dim: dict[str, list[list[int]]] = {d: [] for d in DIMENSIONS_V2}
    rationales: dict[str, list[str]] = {sid: [] for sid in slot_ids}

    for t in tasks:
        tid = t["task_id"]
        parsed = b_resp[tid]
        cleaned_local = _sanitize_ranking_list(parsed.get("ranking"), t["local_ids"], strict=True)
        slot_order = [t["local_to_slot"][lid] for lid in cleaned_local]
        rank_lists_by_dim[t["dim"]].append([slot_idx[sid] for sid in slot_order])
        if t["dim"] == "overall" and isinstance(parsed.get("brief_rationales"), dict):
            for lid, txt in parsed["brief_rationales"].items():
                if lid in t["local_to_slot"] and isinstance(txt, str) and txt.strip():
                    rationales[t["local_to_slot"][lid]].append(txt.strip())

    per_slot: dict[str, dict[str, Any]] = {}
    pl_inputs: list[list[int]] = []
    for d in ("novelty", "methodology", "experiments", "veto_resistance", "overall"):
        pl_inputs.extend(rank_lists_by_dim[d])
    pl_overall = fit_plackett_luce(pl_inputs or rank_lists_by_dim["overall"], n)

    w_rankings: list[list[int]] = []
    w_vals: list[float] = []
    for d in DIMENSIONS_V2:
        w_d = V41_PL_DIM_WEIGHTS.get(d, 0.0)
        if w_d > 0.0 and rank_lists_by_dim[d]:
            for rk_list in rank_lists_by_dim[d]:
                w_rankings.append(rk_list)
                w_vals.append(w_d)
    pl_weighted = fit_plackett_luce(w_rankings, n, weights=w_vals) if w_rankings else pl_overall

    cycle_diag = compute_stage_b_cycle_diagnostics(rank_lists_by_dim, n)
    for sid in slot_ids:
        si = slot_idx[sid]
        dim_pcts: dict[str, float] = {}
        dim_ranks: dict[str, float] = {}
        for d in DIMENSIONS_V2:
            ranks_1 = [r_list.index(si) + 1 for r_list in rank_lists_by_dim[d]]
            mr = sum(ranks_1) / float(len(ranks_1))
            dim_ranks[d] = round(mr, 3)
            dim_pcts[d] = round(max(0.0, min(1.0, (n - mr) / float(n - 1))), 4)
        other_thetas = [float(pl_overall[j]) for j in range(n) if j != si]
        pl_margin = float(pl_overall[si]) - sum(other_thetas) / float(len(other_thetas))
        other_w = [float(pl_weighted[j]) for j in range(n) if j != si]
        pl_margin_w = float(pl_weighted[si]) - sum(other_w) / float(len(other_w))
        per_slot[sid] = {
            "dim_percentiles": dim_pcts,
            "dim_mean_ranks": dim_ranks,
            "pl_margin": round(pl_margin, 4),
            "pl_margin_weighted": round(pl_margin_w, 4),
            "rationales": rationales[sid],
        }
    return per_slot, cycle_diag


def _compute_stage_b_per_slot() -> tuple[dict[str, Any], dict[str, TechnicalDossier], dict[str, dict[str, Any]], dict[str, Any]]:
    manifest, dossiers = _load_dossiers()
    b_tasks = _read_json(WORK / "tasks_stage_b.json")
    b_resp = _read_json(WORK / "resp_stage_b.json")
    if manifest.get("cohort_mode") == "per_candidate_k10" and manifest.get("cohorts"):
        all_per_slot: dict[str, dict[str, Any]] = {}
        cycle_by_cohort: dict[str, Any] = {}
        for cname, ch in manifest["cohorts"].items():
            sub_tasks = [t for t in b_tasks if t.get("cohort_id") == cname]
            ps_c, cyc_c = _score_stage_b_subset(sorted(ch["all_slots"]), sub_tasks, b_resp)
            all_per_slot.update(ps_c)
            cycle_by_cohort[cname] = cyc_c
        return manifest, dossiers, all_per_slot, cycle_by_cohort

    per_slot, cycle_diag = _score_stage_b_subset(sorted(dossiers.keys()), b_tasks, b_resp)
    return manifest, dossiers, per_slot, cycle_diag


def _stage_c_excerpt_and_trunc(blind_text: str) -> tuple[str, bool]:
    ex = _head_tail_excerpt(
        blind_text,
        head_chars=28000,
        tail_chars=14000,
        preserve_technical_appendix=True,
    )
    trunc = (
        "[... middle text omitted" in ex
        or "[... middle section omitted" in ex
        or "[... appendix tail trimmed" in ex
        or "[... technical appendix omitted" in ex
    )
    return ex, trunc


def cmd_prepare_stage_c1() -> None:
    manifest, dossiers, per_slot, cycle_diag = _compute_stage_b_per_slot()
    _write_json(WORK / "stage_b_summary.json", {"per_slot": per_slot, "cycle_diagnostics": cycle_diag})

    p_sys = load_v41_prompt_text("v41_stage_c_prosecutor_system")
    if manifest.get("cohort_mode") == "per_candidate_k10" and manifest.get("cohorts"):
        anchors_by_cand: dict[str, Any] = {}
        tasks: list[dict[str, Any]] = []
        cand_slots: list[str] = []
        for cname, ch in manifest["cohorts"].items():
            cand_aid = ch["cand_slot"]
            cand_slots.append(cand_aid)
            ordered_icml = sorted(
                ch["peer_slots"],
                key=lambda aid: (per_slot[aid]["dim_mean_ranks"]["overall"], aid),
            )
            blind_map = {aid: manifest["slots"][aid]["blind_text"] for aid in ordered_icml}
            selected_pairs, stratum_sizes = select_stratified_pairwise_anchors(ordered_icml, blind_map, n_anchors=3, seed=SEED)
            icml_slots = [aid for aid, _ in selected_pairs]
            anchors_by_cand[cand_aid] = {"cohort_id": cname, "anchor_slots": icml_slots, "stratum_sizes": stratum_sizes}
            for aid in [cand_aid, *icml_slots]:
                ex, sc_trunc = _stage_c_excerpt_and_trunc(manifest["slots"][aid]["blind_text"])
                brief = dossiers[aid].render_v41_stage_c_brief(stage_c_truncated=sc_trunc if sc_trunc else None)
                tasks.append(
                    {
                        "task_id": f"pros_{aid}",
                        "anon_id": aid,
                        "cohort_id": cname,
                        "system_prompt": p_sys,
                        "user_prompt": f"FACTUAL SKELETON DIGEST:\n{brief}\n\nMANUSCRIPT EXCERPT:\n{ex}",
                    }
                )
        _write_json(WORK / "stage_c_anchors.json", {"cohort_mode": "per_candidate_k10", "cand_slots": cand_slots, "by_candidate": anchors_by_cand})
        _write_json(WORK / "tasks_stage_c1.json", tasks)
        print(f"Prepared {len(tasks)} isolated K=10 Prosecutor tasks -> {WORK / 'tasks_stage_c1.json'}")
        return

    # Legacy 4+6 joint cohort mode
    ordered_icml = sorted(
        (aid for aid, s in manifest["slots"].items() if s["role"] == "icml2026_peer"),
        key=lambda aid: (per_slot[aid]["dim_mean_ranks"]["overall"], aid),
    )
    blind_map = {aid: manifest["slots"][aid]["blind_text"] for aid in ordered_icml}
    selected_pairs, stratum_sizes = select_stratified_pairwise_anchors(
        ordered_icml, blind_map, n_anchors=3, seed=SEED
    )
    icml_slots = [aid for aid, _ in selected_pairs]
    cand_slots = sorted(v["anon_id"] for v in manifest["candidates"].values())
    active_slots = cand_slots + icml_slots

    tasks = []
    for aid in active_slots:
        ex, sc_trunc = _stage_c_excerpt_and_trunc(manifest["slots"][aid]["blind_text"])
        brief = dossiers[aid].render_v41_stage_c_brief(stage_c_truncated=sc_trunc if sc_trunc else None)
        tasks.append(
            {
                "task_id": f"pros_{aid}",
                "anon_id": aid,
                "system_prompt": p_sys,
                "user_prompt": f"FACTUAL SKELETON DIGEST:\n{brief}\n\nMANUSCRIPT EXCERPT:\n{ex}",
            }
        )
    _write_json(
        WORK / "stage_c_anchors.json",
        {"cand_slots": cand_slots, "anchor_slots": icml_slots, "stratum_sizes": stratum_sizes},
    )
    _write_json(WORK / "tasks_stage_c1.json", tasks)
    print(f"Prepared {len(tasks)} isolated Prosecutor tasks -> {WORK / 'tasks_stage_c1.json'}")


def cmd_prepare_stage_c2() -> None:
    manifest, dossiers = _load_dossiers()
    c1_tasks = _read_json(WORK / "tasks_stage_c1.json")
    c1_resp = _read_json(WORK / "resp_stage_c1.json")
    d_sys = load_v41_prompt_text("v41_stage_c_defender_system")
    tasks: list[dict[str, Any]] = []
    validated_c1: dict[str, Any] = {}
    for t in c1_tasks:
        aid = t["anon_id"]
        charges = validate_v41_prosecutor_payload(c1_resp[t["task_id"]])
        validated_c1[aid] = charges
        ex, sc_trunc = _stage_c_excerpt_and_trunc(manifest["slots"][aid]["blind_text"])
        claims_ctx = dossiers[aid].render_v41_claims_context(stage_c_truncated=sc_trunc if sc_trunc else None)
        tasks.append(
            {
                "task_id": f"def_{aid}",
                "anon_id": aid,
                "system_prompt": d_sys,
                "user_prompt": (
                    f"CLAIMS & VISIBILITY CONTEXT:\n{claims_ctx or 'N/A'}\n\n"
                    f"PROSECUTOR CHARGES:\n{json.dumps(charges, ensure_ascii=False, indent=2)}\n\n"
                    f"MANUSCRIPT EXCERPT:\n{ex}"
                ),
            }
        )
    _write_json(WORK / "validated_stage_c1.json", validated_c1)
    _write_json(WORK / "tasks_stage_c2.json", tasks)
    print(f"Prepared {len(tasks)} isolated Defender tasks -> {WORK / 'tasks_stage_c2.json'}")


def cmd_prepare_stage_c3() -> None:
    manifest, dossiers = _load_dossiers()
    c2_tasks = _read_json(WORK / "tasks_stage_c2.json")
    c2_resp = _read_json(WORK / "resp_stage_c2.json")
    anc_cfg = _read_json(WORK / "stage_c_anchors.json")

    ex_map: dict[str, str] = {}
    trunc_map: dict[str, bool] = {}
    active_ids = (
        {cid for cid, info in (anc_cfg.get("by_candidate") or {}).items()}
        | {a for info in (anc_cfg.get("by_candidate") or {}).values() for a in info.get("anchor_slots", [])}
        if anc_cfg.get("cohort_mode") == "per_candidate_k10"
        else set(anc_cfg["cand_slots"] + anc_cfg["anchor_slots"])
    )
    for aid in active_ids:
        ex, sc_trunc = _stage_c_excerpt_and_trunc(manifest["slots"][aid]["blind_text"])
        ex_map[aid] = ex
        trunc_map[aid] = sc_trunc

    brief_map: dict[str, str] = {}
    validated_c2: dict[str, Any] = {}
    _imp_prio = {"thesis_fatal": 0, "undetermined": 1, "localized_caveat": 2, "none": 3}
    _st_prio = {"contradicted": 0, "unsupported": 1, "scope_limited": 2, "unobservable": 3, "supported": 4, "not_applicable": 5}
    for t in c2_tasks:
        aid = t["anon_id"]
        def_p = validate_v41_defender_payload(c2_resp[t["task_id"]])
        validated_c2[aid] = def_p
        sorted_res = sorted(
            def_p["resolutions"],
            key=lambda r: (
                _imp_prio.get(str(r.get("impact", "undetermined")).lower(), 4),
                _st_prio.get(str(r.get("verification_status", "")).lower(), 6),
            ),
        )
        res_lines = [
            (
                f"- [{r['verification_status'].upper()}"
                + (f" | {r['impact']}" if r.get("impact") and r.get("impact") != "undetermined" else "")
                + f"] `{r['charge_id']}` ({','.join(r['affected_claims'])}): "
                f"{r['resolution_note']} [{r['evidence_span']}]"
            )
            for r in sorted_res
        ]
        table_body = (
            "\n".join(res_lines)
            if res_lines
            else "- No substantive defect charges raised by Blind Prosecutor; evaluate inherent exogenous consequence and ΔV vs B* strictly."
        )
        ro = def_p["routing_override"]
        ro_txt = f"\nRoutingOverride={ro['new_contribution_type']}/{ro['new_evidence_paradigm']}: {ro['evidence_reason']}" if ro.get("override") else ""
        base_brief = dossiers[aid].render_v41_stage_c_brief(
            stage_c_truncated=trunc_map.get(aid) if trunc_map.get(aid) else None
        )
        brief_map[aid] = f"{base_brief}\n[Isolated Defender Verification Table]\n{table_body}{ro_txt}"

    _write_json(WORK / "validated_stage_c2.json", validated_c2)
    meta_map = {aid: dossiers[aid].locked_routing_header() for aid in ex_map}

    tasks: list[dict[str, Any]] = []
    if anc_cfg.get("cohort_mode") == "per_candidate_k10":
        pairs: list[tuple[str, str]] = []
        for cid, info in (anc_cfg.get("by_candidate") or {}).items():
            anchs = info["anchor_slots"]
            pairs.extend((cid, a) for a in anchs)
            if len(anchs) >= 2:
                pairs.append((anchs[0], anchs[1]))
    else:
        pairs = [(c, a) for c in anc_cfg["cand_slots"] for a in anc_cfg["anchor_slots"]] + [
            (anc_cfg["anchor_slots"][0], anc_cfg["anchor_slots"][1])
        ]
    for left, right in pairs:
        for left_is_a in (True, False):
            a_id, b_id = (left, right) if left_is_a else (right, left)
            sys_p, usr_p = render_v41_stage_c_prompts(
                ex_map[a_id],
                ex_map[b_id],
                meta_a=meta_map[a_id],
                meta_b=meta_map[b_id],
                v41_brief_a=brief_map[a_id],
                v41_brief_b=brief_map[b_id],
            )
            tasks.append(
                {
                    "task_id": f"duel_{left}_vs_{right}_{'AB' if left_is_a else 'BA'}",
                    "left": left,
                    "right": right,
                    "left_is_a": left_is_a,
                    "system_prompt": sys_p,
                    "user_prompt": usr_p,
                }
            )
    _write_json(WORK / "tasks_stage_c3.json", tasks)
    print(f"Prepared {len(tasks)} isolated Judge duels -> {WORK / 'tasks_stage_c3.json'}")


def _build_final_report(*, write_live_summary: bool = True, out_filename: str = "trial1_live_host_summary.json") -> dict[str, Any]:
    manifest, dossiers, per_slot, cycle_diag = _compute_stage_b_per_slot()
    c1 = {aid: validate_v41_prosecutor_payload(v) for aid, v in _read_json(WORK / "validated_stage_c1.json").items()}
    # Re-validate raw Defender responses cleanly under updated severity clamping (if available)
    c2_raw_path = WORK / "resp_stage_c2.json"
    c2_tasks_path = WORK / "tasks_stage_c2.json"
    if c2_raw_path.is_file() and c2_tasks_path.is_file():
        raw_c2_resp = _read_json(c2_raw_path)
        c2 = {t["anon_id"]: validate_v41_defender_payload(raw_c2_resp[t["task_id"]]) for t in _read_json(c2_tasks_path)}
    else:
        c2 = {aid: validate_v41_defender_payload(v) for aid, v in _read_json(WORK / "validated_stage_c2.json").items()}
    c3_tasks = _read_json(WORK / "tasks_stage_c3.json")
    c3_resp = _read_json(WORK / "resp_stage_c3.json")
    anc_cfg = _read_json(WORK / "stage_c_anchors.json")

    cal_lw = PriorAdjustedCalibrator.load(ROOT / "configs" / "calibration_weights_v41_lw.json")
    cal_pw = PriorAdjustedCalibrator.load(ROOT / "configs" / "calibration_weights_v41_pw.json")
    pi_v, noise_v, n_rev = lookup_venue_params("ICML", 2027)
    eff_noise = float(noise_v if noise_v is not None else 2.85)
    eff_nrev = float(n_rev if n_rev is not None else 3.5)

    duels: dict[tuple[str, str, bool], dict[str, Any]] = {}
    for t in c3_tasks:
        parsed = c3_resp[t["task_id"]]
        winner = str(parsed.get("winner", "")).strip().upper()
        if winner not in ("A", "B"):
            raise ValueError(f"Invalid winner in {t['task_id']}")
        duels[(t["left"], t["right"], bool(t["left_is_a"]))] = parsed

    out_report: dict[str, Any] = {
        "cohort_mode": manifest.get("cohort_mode", "joint_4plus6"),
        "venue_params": {"venue": "ICML", "year": 2027, "pi_v": pi_v, "noise_ratio_v": eff_noise, "n_reviewers": eff_nrev},
        "candidates": {},
        "stage_b_cycle_diagnostics": cycle_diag,
    }
    for pid, meta in manifest["candidates"].items():
        aid = meta["anon_id"]
        slot_b = per_slot[aid]
        dp = slot_b["dim_percentiles"]
        if anc_cfg.get("cohort_mode") == "per_candidate_k10":
            c_anc = (anc_cfg.get("by_candidate") or {})[aid]
            cand_anchors = c_anc["anchor_slots"]
            stratum_sizes = c_anc.get("stratum_sizes")
            k_refs = len((manifest.get("cohorts") or {}).get(pid, {}).get("peer_slots", [])) or 10
            cyc_cand = cycle_diag.get(pid, {})
        else:
            cand_anchors = anc_cfg["anchor_slots"]
            stratum_sizes = anc_cfg.get("stratum_sizes")
            k_refs = len(dossiers) - 1
            cyc_cand = cycle_diag

        a0, a1 = cand_anchors[0], cand_anchors[1]
        tri_ab = duels[(a0, a1, True)]["winner"] == "A"
        tri_ba = duels[(a0, a1, False)]["winner"] == "B"
        tri_u01 = 1.0 if (tri_ab and tri_ba) else (0.0 if (not tri_ab and not tri_ba) else 0.5)

        u_vals: list[float] = []
        cons_cnt = 0
        pw_details: list[dict[str, Any]] = []
        for anch in cand_anchors:
            p_ab = duels[(aid, anch, True)]
            p_ba = duels[(aid, anch, False)]
            won_ab = p_ab["winner"] == "A"
            won_ba = p_ba["winner"] == "B"
            cons = won_ab == won_ba
            if cons:
                cons_cnt += 1
                u_j = 1.0 if won_ab else 0.0
                out_lbl = "WIN" if won_ab else "LOSS"
            else:
                u_j = 0.5
                out_lbl = "TIE"
            u_vals.append(u_j)
            r_ab = str(p_ab.get("verdict_reason", "") or "").strip()
            r_ba = str(p_ba.get("verdict_reason", "") or "").strip()
            if cons:
                comb_reason = r_ab or r_ba
            elif r_ab and r_ba:
                comb_reason = f"[A-first: {r_ab}] | [B-first: {r_ba}]"
            else:
                comb_reason = r_ab or r_ba
            pw_details.append(
                {
                    "anchor_id": manifest["slots"][anch]["paper_id"],
                    "outcome": out_lbl,
                    "position_consistent": cons,
                    "winner_ab": str(p_ab.get("winner", "")).strip().upper(),
                    "winner_ba": str(p_ba.get("winner", "")).strip().upper(),
                    "verdict_reason": comb_reason,
                    "verdict_reason_ab": r_ab,
                    "verdict_reason_ba": r_ba,
                }
            )
        pw_sum = summarize_stage_c(u_vals, k_refs, alpha=0.10, stratum_sizes=stratum_sizes)
        swap_cons = cons_cnt / float(max(len(cand_anchors), 1))

        f01 = 1.0 if u_vals[0] > 0.5 else (-1.0 if u_vals[0] < 0.5 else 0.0)
        f02 = 1.0 if u_vals[1] > 0.5 else (-1.0 if u_vals[1] < 0.5 else 0.0)
        f12 = 1.0 if tri_u01 > 0.5 else (-1.0 if tri_u01 < 0.5 else 0.0)
        tri_hodge = hodge_decompose([(0, 1, -f01), (0, 2, -f02), (1, 2, -f12)], 3)

        r_sorted = sorted((dp["novelty"], dp["methodology"], dp["experiments"]))
        feat_v2 = compute_vh_contribution_features(
            {
                "r_overall": dp["overall"],
                "r_novelty": dp["novelty"],
                "r_methodology": dp["methodology"],
                "r_experiments": dp["experiments"],
                "r_veto_resistance": dp["veto_resistance"],
                "r_min_core": 0.5 * r_sorted[0] + 0.5 * r_sorted[1],
                "pl_margin": slot_b["pl_margin"],
            }
        )
        cand_dos = dossiers[aid]
        cand_resolutions = (c2.get(aid) or {}).get("resolutions") or []
        rec_flaw, rec_reason = reconcile_v41_fatal_flaw_severity(cand_dos.dossier, cand_resolutions)
        cal = predict_v41_fused_with_ci(
            cal_lw,
            cal_pw,
            feat_v2,
            {"pw_win_rate": float(pw_sum["q_hat"]), "pw_margin_mean": 0.0},
            venue_accept_rate=pi_v,
            venue_noise_ratio=eff_noise,
            venue_n_reviewers=eff_nrev,
            recency_logit_offset=-0.45,
            k_refs=k_refs,
            swap_consistency_rate=swap_cons,
            cycle_diagnostics=cyc_cand,
            escalated=True,
            escalation_reasons=["v41_full_audit"],
            seed=SEED,
        )
        pos = classify_positioning(
            cal["p_oracle"],
            pi_v,
            fatal_flaw_severity=rec_flaw,
            champion_strength=str(cand_dos.dossier.get("champion_strength", "solid")),
            p_single_shot=cal["p_single_shot"],
            venue_noise_ratio=eff_noise,
            venue_n_reviewers=eff_nrev,
            ai_noise_var=cal_lw.ai_noise_var,
        )
        cal["positioning"] = pos
        out_report["candidates"][pid] = {
            "role": meta["role"],
            "anon_id": aid,
            "v4_ruler_baseline": meta["v4_ruler_baseline"],
            "v4_1": {
                "p_oracle": round(cal["p_oracle"], 4),
                "p_1shot": round(cal["p_single_shot"], 4),
                "ci_90": [round(cal["ci_low"], 4), round(cal["ci_high"], 4)],
                "tier": pos["label"],
                "veto_capped": bool(pos.get("veto_capped", False)),
                "fatal_flaw_severity": rec_flaw,
                "fatal_flaw_reason": rec_reason,
                "expected_scientific_contribution": cal["expected_scientific_contribution"],
                "toy_guard_factor": cal["toy_guard_factor"],
                "support_warnings": cal["support_warnings"],
                "dim_percentiles": dp,
                "pl_margin": slot_b["pl_margin"],
                "pl_margin_weighted": slot_b.get("pl_margin_weighted", slot_b["pl_margin"]),
                "pw_win_rate": float(pw_sum["q_hat"]),
                "swap_consistency_rate": round(swap_cons, 3),
                "stage_c_triangle_hodge": tri_hodge,
                "prosecutor_charges": (c1.get(aid) or {}).get("charges", []),
                "defender_resolutions": cand_resolutions,
                "routing_override": (c2.get(aid) or {}).get("routing_override", {}),
                "pairwise_details": pw_details,
                "overall_rationales": slot_b["rationales"],
            },
        }

    # Check ICML2026 anchor thesis_fatal rates under updated severity reconciliation
    anchor_audit: dict[str, Any] = {}
    all_anc_ids = (
        sorted({a for info in (anc_cfg.get("by_candidate") or {}).values() for a in info.get("anchor_slots", [])})
        if anc_cfg.get("cohort_mode") == "per_candidate_k10"
        else list(anc_cfg.get("anchor_slots") or [])
    )
    for anc in all_anc_ids:
        if anc in dossiers:
            anc_res = (c2.get(anc) or {}).get("resolutions") or []
            a_sev, a_reason = reconcile_v41_fatal_flaw_severity(dossiers[anc].dossier, anc_res)
            anchor_audit[manifest["slots"][anc]["paper_id"]] = {
                "anon_id": anc,
                "reconciled_severity": a_sev,
                "reconciled_reason": a_reason,
                "n_defender_thesis_fatal_after_clamp": sum(
                    1 for r in anc_res if r.get("verification_status") == "contradicted" and r.get("impact") == "thesis_fatal"
                ),
            }
    out_report["anchor_severity_audit"] = anchor_audit

    if write_live_summary:
        out_file = ROOT / "results" / "v41" / out_filename
        _write_json(out_file, out_report)
        print(f"\nSaved full Trial1 summary -> {out_file}")
    return out_report


def cmd_finalize() -> None:
    out_report = _build_final_report(write_live_summary=True, out_filename="trial1_live_host_summary.json")
    print("\n=== Trial1 Before (v4_ruler) vs After (v4_1 Blind + Isolated V/H + P->D->J) ===")
    ordered = ("04_ADE", "01_INTACT", "03_One_Order_Many_Queries", "02_AUROC_Certificates")
    for pid in ordered:
        c = out_report["candidates"][pid]
        b = c["v4_ruler_baseline"]
        n = c["v4_1"]
        print(
            f"{pid:26} [{c['role']:11}] | OLD(v4_ruler): p_orac={b['p_oracle']:.3f} ({b['tier']:15}) "
            f"| NEW(v4_1): p_orac={n['p_oracle']:.3f} p_1s={n['p_1shot']:.3f} ({n['tier']:15} | sev={n['fatal_flaw_severity']}) "
            f"| V={n['dim_percentiles']['novelty']:.2f} Hm={n['dim_percentiles']['methodology']:.2f} "
            f"He={n['dim_percentiles']['experiments']:.2f} ov={n['dim_percentiles']['overall']:.2f} "
            f"PLw={n['pl_margin_weighted']:+.2f} tg={n['toy_guard_factor']:.2f} pw={n['pw_win_rate']:.2f}"
        )


def cmd_replay_audit() -> None:
    """Offline deterministic simulation on existing Trial1 WORK/ payloads (zero LLM calls)."""
    out_report = _build_final_report(write_live_summary=True, out_filename="trial1_replay_simulation.json")
    print("\n=== Offline Replay Simulation (Deterministic Fixes on Cached Trial1 Stage A/B/C) ===")
    for pid in ("04_ADE", "01_INTACT", "03_One_Order_Many_Queries", "02_AUROC_Certificates"):
        c = out_report["candidates"][pid]["v4_1"]
        print(
            f"{pid:26} | p_orac={c['p_oracle']:.4f} p_1s={c['p_1shot']:.4f} tier={c['tier']:17} "
            f"sev={c['fatal_flaw_severity']:5} V={c['dim_percentiles']['novelty']:.3f} "
            f"PL={c['pl_margin']:+.3f} PLw={c['pl_margin_weighted']:+.3f} tg={c['toy_guard_factor']:.3f}"
        )
    print("\n--- ICML 2026 Anchor Severity Audit After Clamping & Reconciliation ---")
    for aid, info in sorted((out_report.get("anchor_severity_audit") or {}).items()):
        print(
            f"  {aid:22} | sev={info['reconciled_severity']:5} | verified_contradicted_fatal={info['n_defender_thesis_fatal_after_clamp']} "
            f"| {info['reconciled_reason'][:90]}"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "step",
        choices=["prepare-a", "prepare-b", "prepare-c1", "prepare-c2", "prepare-c3", "finalize", "replay-audit"],
    )
    ap.add_argument(
        "--cohort-mode",
        choices=["per-candidate", "joint-4plus6"],
        default="per-candidate",
        help="Cohort layout for prepare-a (default per-candidate K=10 isolated pools).",
    )
    args = ap.parse_args()
    if args.step == "prepare-a":
        cmd_prepare_stage_a(cohort_mode=args.cohort_mode)
    else:
        {
            "prepare-b": cmd_prepare_stage_b,
            "prepare-c1": cmd_prepare_stage_c1,
            "prepare-c2": cmd_prepare_stage_c2,
            "prepare-c3": cmd_prepare_stage_c3,
            "finalize": cmd_finalize,
            "replay-audit": cmd_replay_audit,
        }[args.step]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
