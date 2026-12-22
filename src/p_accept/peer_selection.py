"""Offline, opt-in selection from papers collected by an agent or researcher.

Only matched proceedings records enter calibration. Optional arXiv papers
are kept separately for an additional, uncalibrated ranking.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from datetime import date
from itertools import islice
from pathlib import Path
from urllib.parse import urlsplit

from p_accept.blind import RawPaper, blind_pdf_file
from p_accept.presets import (
    is_valid_pdf,
    load_preset_papers,
    min_pages_for_venue,
    normalize_venue_name,
    paper_identity_keys,
    read_peer_provenance,
    resolve_preset,
    title_tokens,
    write_peer_provenance,
)
from p_accept.protocol import LOW_PEER_SIM_THRESHOLD, PoolAuditResult, audit_reference_pool

PAPER_TYPES = ("survey", "method", "benchmark", "theory")
_MAIN_TIERS = {"main", "poster", "oral", "spotlight", "award"}
_SURVEY_TITLE = re.compile(r"\b(survey|review|overview|taxonomy)\b", re.I)
_FIELDS = ("title", "venue", "manuscript_type", "available_on", "source_url", "provenance", "tier")
_RECEIPT = "peer_selection.json"
_ARXIV_DIR = "arxiv-ranking"


def _is_preprint(row: dict) -> bool:
    url = urlsplit(row["source_url"])
    return (
        row["provenance"] == "arxiv_preprint"
        and url.hostname in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
        and re.fullmatch(r"/(?:abs|pdf)/(?:\d{4}\.\d{4,5}|[\w.-]+/\d{7})(?:v\d+)?(?:\.pdf)?", url.path) is not None
    )


def _public_url(value: str) -> bool:
    """Keep local paths, credentials and signed query strings out of receipts."""
    try:
        url = urlsplit(value)
    except ValueError:
        return False
    return bool(
        url.scheme == "https" and url.hostname and url.netloc == url.hostname and url.path
        and not url.fragment and not re.search(r"[\s\\]", value)
        and (not url.query or (
            url.hostname in {"openreview.net", "api2.openreview.net"}
            and re.fullmatch(r"id=[a-zA-Z0-9_-]+", url.query)
        ))
    )


def _accepted_index(venue: str, year: int, proceedings: Path | None) -> dict:
    """Match the exact edition. Never silently resolve to an older preset."""
    if proceedings is None:
        preset = resolve_preset(venue, ref_year=year)
        papers = load_preset_papers(preset) if preset and preset["year"] == year else []
    else:
        index = json.loads(proceedings.read_text(encoding="utf-8"))
        if (
            not isinstance(index, dict) or index.get("venue") != venue
            or index.get("year") != year or not isinstance(index.get("papers"), list)
        ):
            raise ValueError(f"Expected a {venue} {year} proceedings index with a papers array.")
        papers = index["papers"]

    accepted = {}
    for paper in papers:
        if not isinstance(paper, dict) or not isinstance(paper.get("title"), str):
            raise ValueError("Invalid proceedings entry.")
        tier = paper.get("tier")
        url = paper.get("pdf_url") or ""
        if paper.get("venue", venue) != venue or paper.get("year", year) != year:
            continue
        if not isinstance(tier, str) or tier not in _MAIN_TIERS:
            continue
        if not isinstance(url, str) or not _public_url(url):
            continue
        host = urlsplit(url).hostname
        if not host or host == "arxiv.org" or host.endswith(".arxiv.org"):
            continue
        accepted[(url, frozenset(title_tokens(paper["title"])))] = tier
    return accepted


def _load_manifest(path: Path, since: date, as_of: date, paper_type: str, rejected: Counter) -> list[dict]:
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError("Expected a JSON array of papers.")
    rows = []
    for number, row in enumerate(entries, 1):
        if (
            not isinstance(row, dict) or type(row.get("year")) is not int
            or any(not isinstance(row.get(k), str) or not row[k].strip() for k in (*_FIELDS, "local_path"))
        ):
            raise ValueError(f"Missing or malformed metadata in manifest row {number}.")
        if (
            row["manuscript_type"] not in PAPER_TYPES
            or row["provenance"] not in {"official_proceedings", "arxiv_venue_verified", "arxiv_preprint"}
        ):
            raise ValueError(f"Unknown manuscript type or provenance in row {number}.")
        try:
            when = date.fromisoformat(row["available_on"])
        except ValueError:
            raise ValueError(f"Invalid available_on date in row {number}.") from None
        if row["manuscript_type"] != paper_type:
            rejected["wrong_type"] += 1
        elif not since <= when <= as_of or row["year"] > as_of.year:
            rejected["outside_window"] += 1
        elif (
            paper_type == "survey" and not _SURVEY_TITLE.search(row["title"])
            and row.get("genre_verified") is not True
        ):
            rejected["unconfirmed_type"] += 1
        elif not _public_url(row["source_url"]):
            rejected["invalid_source"] += 1
        else:
            rows.append({**row, "venue": normalize_venue_name(row["venue"]), "available_on": when.isoformat()})
    return rows


def _read_peer(root: Path, row: dict, min_pages: int) -> RawPaper | None:
    """Only read local PDFs beneath the manifest directory, including after symlink resolution."""
    relative = Path(row["local_path"])
    try:
        path = (root / relative).resolve()
        if relative.is_absolute() or not path.is_relative_to(root) or path.suffix != ".pdf" or not path.is_file():
            return None
        if not is_valid_pdf(path.read_bytes(), min_pages=min_pages):
            return None
        paper = blind_pdf_file(path)
    except (OSError, ValueError, RuntimeError):
        return None
    if not paper.raw_text.strip():
        return None
    return paper


def _selection_files(directory: Path) -> dict[str, str]:
    paths = [directory / "peer_provenance.json", *directory.glob("*.pdf")]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def validate_selection(directory: Path, venue: str, year: int | None, ref_year: int) -> dict | None:
    """Detect a different edition or changed files before evaluate loads a staged folder."""
    receipt = directory / _RECEIPT
    if not receipt.exists():
        return None  # Ordinary --refs-dir folders retain their existing handling.
    recorded = json.loads(receipt.read_text(encoding="utf-8"))
    if (
        not isinstance(recorded, dict)
        or recorded.get("venue") != normalize_venue_name(venue)
        or recorded.get("ref_year") != ref_year
        or year != ref_year + 1
        or recorded.get("files") != _selection_files(directory)
    ):
        raise ValueError("The edition or the staged files no longer match the selection.")
    if "arxiv_files" in recorded:
        folder = directory / _ARXIV_DIR
        if folder.is_symlink() or recorded["arxiv_files"] != _selection_files(folder):
            raise ValueError("The staged arXiv papers have changed.")
    return recorded


def load_arxiv_ranking_pool(
    directory: Path, candidate: RawPaper, accepted: list[RawPaper], k: int, venue: str, selection: dict,
) -> PoolAuditResult:
    """Re-audit the full ranking separately, without touching the accepted paper audit."""
    folder = directory / _ARXIV_DIR
    extra = read_peer_provenance(folder)
    paths = sorted(folder.glob("*.pdf"))
    if not paths or set(extra) != {p.name for p in paths} or not all(_is_preprint(r) for r in extra.values()):
        raise ValueError("Invalid arXiv ranking metadata.")
    papers = [blind_pdf_file(p, paper_id=p.stem) for p in paths]
    for paper in papers:
        paper.metadata["tier"] = "preprint"
    ids = selection.get("ranking_accepted_ids")
    if not isinstance(ids, list) or not all(isinstance(key, str) for key in ids):
        raise ValueError("Missing ranking cohort.")
    by_id = {p.paper_id: p for p in accepted}
    if len(set(ids)) != len(ids) or not set(ids) <= by_id.keys():
        raise ValueError("Invalid proceedings subset.")
    merged = [by_id[key] for key in ids] + papers
    audit = audit_reference_pool(
        candidate, merged, required_k=k, min_pages=min_pages_for_venue(venue),
        peer_provenance={**read_peer_provenance(directory), **extra},
    )
    if len(audit.valid_refs) != k or len(merged) != k or audit.low_relevance:
        raise ValueError("Combined ranking failed the peer count, duplicate or topical checks.")
    return audit


def select_peers(
    candidate: RawPaper,
    manifest: Path,
    *,
    venue: str,
    year: int,
    paper_type: str,
    since: date,
    as_of: date,
    k: int,
    out_dir: Path,
    proceedings: Path | None = None,
    include_arxiv: bool = False,
) -> dict:
    """Stage an audited prior-year cohort in a new directory, or report the shortfall."""
    if k < 1 or since > as_of or paper_type not in PAPER_TYPES:
        raise ValueError("Expected a positive k, a valid paper type and since <= as-of.")
    if out_dir.exists() or out_dir.is_symlink():
        raise ValueError("Choose a new output directory. Existing files will not be replaced.")
    venue = normalize_venue_name(venue)
    accepted = _accepted_index(venue, year - 1, proceedings)
    rejected: Counter = Counter()
    rows = _load_manifest(manifest, since, as_of, paper_type, rejected)
    root = manifest.resolve().parent
    min_pages = min_pages_for_venue(venue)

    def priority(row: dict) -> int:
        if row["provenance"] == "arxiv_preprint":
            return 2
        key = (row["source_url"], frozenset(title_tokens(row["title"])))
        if (
            row["venue"] == venue and row["year"] == year - 1
            and row["tier"] == accepted.get(key) and row["provenance"] == "official_proceedings"
        ):
            return 0
        return 1

    # Sort before deduplication so an earlier list entry cannot displace a published copy.
    rows.sort(key=lambda r: (
        priority(r), -date.fromisoformat(r["available_on"]).toordinal(),
        r["title"], r["source_url"], r["venue"], r["year"], r["tier"], r["provenance"], r["local_path"],
    ))
    seen = paper_identity_keys({"title": candidate.title})
    eligible, supplemental = [], []
    metadata = {}
    choices = {}
    for row in rows:
        keys = paper_identity_keys({"title": row["title"], "url": row["source_url"]})
        if keys & seen:
            rejected["self_or_duplicate"] += 1
            continue
        paper = _read_peer(root, row, min_pages)
        if paper is None:
            rejected["invalid_pdf"] += 1
            continue
        tokens = title_tokens(row["title"])
        if not tokens or (
            tokens != title_tokens(paper.title) and not tokens.issubset(title_tokens(paper.raw_text[:1000]))
        ):
            rejected["title_mismatch"] += 1
            continue
        seen.update(keys)
        paper.paper_id = f"peer_{len(metadata) + 1:04d}"
        metadata[paper.paper_id] = {key: row[key] for key in (*_FIELDS, "year")}
        if include_arxiv and _is_preprint(row) and "include_in_ranking" in row:
            if not isinstance(row["include_in_ranking"], bool):
                raise ValueError("include_in_ranking must be a JSON boolean.")
            choices[paper.paper_id] = row["include_in_ranking"]
        if priority(row) == 0:
            eligible.append(paper)
        else:
            supplemental.append(paper)

    # Separate corpora so adding preprints cannot influence the calibrated TF-IDF audit.
    selected, context = [], []
    for group, dest in ((eligible, selected), (supplemental, context)):
        audit = audit_reference_pool(candidate, group, required_k=k, min_pages=min_pages)
        if audit.rejected_self_matches or audit.rejected_duplicates:
            rejected["self_or_duplicate"] += len(audit.rejected_self_matches) + len(audit.rejected_duplicates)
        for paper, peer in zip(audit.valid_refs, audit.peer_audits):
            if peer.topic_similarity < LOW_PEER_SIM_THRESHOLD:
                rejected["low_similarity"] += 1
                continue
            metadata[paper.paper_id]["topic_similarity"] = peer.topic_similarity
            dest.append(paper)

    # Stable sort preserves the most recent version on equal topical scores.
    selected.sort(key=lambda p: -metadata[p.paper_id]["topic_similarity"])
    # Fitting TF-IDF on the exact cohort can reveal another near duplicate.
    spares = iter(selected)
    cohort = list(islice(spares, k))
    while True:
        final = audit_reference_pool(candidate, cohort, required_k=k, min_pages=min_pages)
        removed = len(cohort) - len(final.valid_refs)
        if not removed:
            break
        rejected["self_or_duplicate"] += removed
        replacements = list(islice(spares, removed))
        if not replacements:
            break
        cohort = final.valid_refs + replacements
    for paper, peer in zip(final.valid_refs, final.peer_audits):
        metadata[paper.paper_id]["topic_similarity"] = peer.topic_similarity
    shortfall = k - len(final.valid_refs)
    report = {
        "venue": venue, "ref_year": year - 1, "paper_type": paper_type,
        "since": since.isoformat(), "as_of": as_of.isoformat(), "requested": k,
        "shortfall": shortfall, "low_relevance": final.low_relevance,
        "index": ("proceedings" if proceedings else "preset") if accepted else "unavailable",
        "ready": not shortfall and not final.low_relevance,
        "rejected": dict(rejected), "mean_topic_similarity": final.mean_topic_similarity,
        "target_peers": [metadata[p.paper_id] for p in final.valid_refs],
        "context_only": [metadata[p.paper_id] for p in context],
    }
    preprints: list[RawPaper] = []
    if include_arxiv:
        # The agent nominates individual papers before any scores are known.
        # Unmarked preprints can fill vacancies only when no choices were supplied.
        options = [
            p for p in context
            if _is_preprint(metadata[p.paper_id]) and choices.get(p.paper_id, not choices)
        ]
        options.sort(key=lambda p: -metadata[p.paper_id]["topic_similarity"])
        # Deduplicate across sources before allocating places. A published
        # version wins even if it would fall outside the final ranking subset.
        if options:
            joint = audit_reference_pool(
                candidate, final.valid_refs + options, required_k=k, min_pages=min_pages,
            )
            eligible_ids = {p.paper_id for p in joint.valid_refs}
            limit = k if choices else shortfall
            preprints = [p for p in options if p.paper_id in eligible_ids][:limit]
        ranked_accepted = final.valid_refs[:k - len(preprints)]
        combined = audit_reference_pool(candidate, ranked_accepted + preprints, required_k=k, min_pages=min_pages)
        included = {p.paper_id for p in preprints}
        for pid in included:
            metadata[pid]["tier"] = "preprint"
        remaining = k - len(combined.valid_refs)
        report.update(
            calibration_ready=report["ready"], ranking_shortfall=remaining,
            ranking_proceedings=[metadata[p.paper_id] for p in ranked_accepted],
            ranking_preprints=[metadata[p.paper_id] for p in preprints],
            context_only=[metadata[p.paper_id] for p in context if p.paper_id not in included],
            ranking_low_relevance=combined.low_relevance,
            ready=not remaining and not combined.low_relevance and (bool(shortfall) or not final.low_relevance),
        )
    if not report["ready"]:
        return report

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir.parent) as tmp:
        stage = Path(tmp)
        provenance = {}
        for paper in final.valid_refs:
            name = f"{paper.paper_id}.pdf"
            shutil.copyfile(paper.source_path, stage / name)
            provenance[name] = {"paper_id": paper.paper_id, **metadata[paper.paper_id]}
        write_peer_provenance(stage, provenance)
        receipt = {key: report[key] for key in ("venue", "ref_year", "paper_type", "since", "as_of", "index")}
        receipt["files"] = _selection_files(stage)
        if preprints:
            folder = stage / _ARXIV_DIR
            folder.mkdir()
            extra = {}
            for i, paper in enumerate(preprints, 1):
                pid = f"arxiv_{i:04d}"
                name = f"{pid}.pdf"
                shutil.copyfile(paper.source_path, folder / name)
                extra[name] = {"paper_id": pid, **metadata[paper.paper_id]}
            write_peer_provenance(folder, extra)
            # Passing the subfolder directly as --refs-dir must fail closed.
            (folder / _RECEIPT).write_text('{"ranking_only": true}\n', encoding="utf-8")
            receipt.update(
                arxiv_files=_selection_files(folder), requested=k,
                ranking_accepted_ids=[p.paper_id for p in ranked_accepted],
            )
        (stage / _RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        stage.rename(out_dir)
    return report
