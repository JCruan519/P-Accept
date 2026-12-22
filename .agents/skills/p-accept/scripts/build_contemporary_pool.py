#!/usr/bin/env python3
"""Build a validated contemporary same-field peer pool for P-Accept.

Downloads or copies PDFs strictly in manifest priority order (e.g., latest
accepted venue papers -> contemporary sister-venue accepted papers ->
contemporary same-field arXiv preprints), verifies PDF integrity, page count,
non-duplication, and candidate non-self-matching, writes `peer_provenance.json`
and `venue_meta.json`, and runs `p_accept.protocol.audit_reference_pool`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pymupdf

from p_accept.blind import RawPaper, blind_pdf_file
from p_accept.protocol import _paper_content_hash, audit_reference_pool

VALID_PROVENANCES = frozenset(
    {"official_proceedings", "arxiv_venue_verified", "arxiv_preprint", "local_pdf"}
)
VALID_GENRES = frozenset({"any", "survey", "method", "benchmark", "theory"})
SURVEY_TITLE_RE = re.compile(r"\b(survey|review|overview|taxonomy)\b", re.IGNORECASE)
USER_AGENT = "P-Accept-ContemporaryPool/1.1 (Academic Blind Review Benchmark)"


def _safe_filename(paper_id: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", paper_id.strip()).strip("._-") or "peer"
    return f"{stem}.pdf"


def _download_pdf(url: str, timeout: int = 25, retries: int = 1) -> bytes:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            if not data.startswith(b"%PDF-"):
                raise ValueError(f"URL did not return a valid PDF header: {url}")
            return data
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last_exc = exc
            if attempt >= retries:
                break
    raise RuntimeError(f"Failed to download {url}: {last_exc}")


def _pdf_page_count_from_bytes(raw: bytes) -> int:
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        return len(doc)


def _load_candidate(path: Path) -> RawPaper:
    if path.suffix.lower() == ".pdf":
        return blind_pdf_file(path, paper_id=f"CAND_{path.stem}", label="candidate")
    text = path.read_text(encoding="utf-8")
    first_line = next((ln.strip().lstrip("# ").strip() for ln in text.splitlines() if ln.strip()), path.stem)
    return RawPaper(
        paper_id=f"CAND_{path.stem}",
        title=first_line,
        raw_text=text,
        source_path=str(path),
        label="candidate",
    )


def _validate_manifest_entry(entry: dict[str, Any], idx: int) -> dict[str, Any]:
    required = ("paper_id", "title", "venue", "year", "provenance", "tier")
    missing = [key for key in required if not entry.get(key)]
    if missing:
        raise ValueError(f"Manifest entry #{idx} missing required field(s): {', '.join(missing)}")
    prov = str(entry["provenance"]).strip()
    if prov not in VALID_PROVENANCES:
        raise ValueError(
            f"Manifest entry #{idx} ({entry['paper_id']}) has invalid provenance {prov!r}; "
            f"expected one of {sorted(VALID_PROVENANCES)}"
        )
    if not entry.get("pdf_url") and not entry.get("local_path"):
        raise ValueError(f"Manifest entry #{idx} ({entry['paper_id']}) needs 'pdf_url' or 'local_path'")
    return entry


def _matches_expected_genre(entry: dict[str, Any], expected_genre: str) -> tuple[bool, str]:
    exp = expected_genre.strip().lower()
    if exp == "any":
        return True, "ok"
    declared = str(entry.get("manuscript_type") or "").strip().lower()
    if declared != exp:
        return False, f"manuscript_type={declared!r} != expected {exp!r}"
    if exp == "survey":
        title = str(entry.get("title") or "")
        if not SURVEY_TITLE_RE.search(title) and not bool(entry.get("genre_verified", False)):
            return False, (
                "survey title lacks survey/review/overview/taxonomy marker and genre_verified is not true"
            )
    return True, "ok"


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Build a verified contemporary same-field P-Accept peer pool.")
    ap.add_argument("--manifest", required=True, help="Path to JSON list of prioritized peer candidates.")
    ap.add_argument("--candidate", required=True, help="Path to candidate PDF or Markdown file.")
    ap.add_argument("--venue", required=True, help="Target conference acronym (e.g., ACL, ICLR).")
    ap.add_argument("--year", required=True, type=int, help="Target submission year (e.g., 2027).")
    ap.add_argument("--main-page-limit", type=int, default=None, help="Target main-body page limit.")
    ap.add_argument(
        "--expected-genre",
        default="any",
        choices=sorted(VALID_GENRES),
        help="Enforce manuscript-type parity across all selected peers (default: any).",
    )
    ap.add_argument("--out-dir", required=True, help="Output directory for selected peer PDFs and metadata.")
    ap.add_argument("--k", type=int, default=10, help="Number of peers to select (default: 10).")
    ap.add_argument("--min-pages", type=int, default=6, help="Minimum PDF page count (default: 6).")
    ap.add_argument("--timeout", type=int, default=25, help="Per-PDF download timeout in seconds (default: 25).")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    manifest_path = Path(args.manifest).expanduser().resolve()
    cand_path = Path(args.candidate).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    k = max(1, int(args.k))
    min_pages = max(4, int(args.min_pages))

    if not manifest_path.is_file():
        print(f"Manifest not found: {manifest_path}", file=sys.stderr)
        return 1
    if not cand_path.is_file():
        print(f"Candidate not found: {cand_path}", file=sys.stderr)
        return 1

    raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw_manifest, list) or not raw_manifest:
        print("Manifest JSON must be a non-empty list of paper entries.", file=sys.stderr)
        return 1
    entries = [_validate_manifest_entry(item, i) for i, item in enumerate(raw_manifest, start=1)]

    candidate = _load_candidate(cand_path)
    cand_sha = _paper_content_hash(candidate)

    out_dir.mkdir(parents=True, exist_ok=True)
    selected_files: dict[str, dict[str, Any]] = {}
    selected_papers: list[RawPaper] = []
    seen_hashes: set[str] = set()
    skipped: list[str] = []

    for entry in entries:
        if len(selected_papers) >= k:
            break
        pid = str(entry["paper_id"]).strip()
        genre_ok, genre_reason = _matches_expected_genre(entry, args.expected_genre)
        if not genre_ok:
            skipped.append(f"{pid}: genre mismatch ({genre_reason})")
            print(f"  [SKIP] {pid}: genre mismatch ({genre_reason})", file=sys.stderr)
            continue
        fname = _safe_filename(pid)
        dest = out_dir / fname
        source_url = str(entry.get("pdf_url") or "").strip() or None
        local_path = Path(str(entry["local_path"])).expanduser().resolve() if entry.get("local_path") else None

        try:
            if local_path is not None:
                if not local_path.is_file():
                    raise FileNotFoundError(f"local_path missing: {local_path}")
                raw_bytes = local_path.read_bytes()
                if not raw_bytes.startswith(b"%PDF-"):
                    raise ValueError(f"Invalid PDF header in local_path: {local_path}")
            elif dest.is_file():
                cached = dest.read_bytes()
                if cached.startswith(b"%PDF-"):
                    raw_bytes = cached
                else:
                    raw_bytes = _download_pdf(str(source_url), timeout=args.timeout, retries=1)
            else:
                raw_bytes = _download_pdf(str(source_url), timeout=args.timeout, retries=1)

            sha = hashlib.sha256(raw_bytes).hexdigest()
            if sha == cand_sha:
                skipped.append(f"{pid}: matches candidate SHA-256 (self-match)")
                continue
            if sha in seen_hashes:
                skipped.append(f"{pid}: duplicate PDF content")
                continue

            pages = _pdf_page_count_from_bytes(raw_bytes)
            if pages < min_pages:
                skipped.append(f"{pid}: only {pages} pages (< {min_pages})")
                continue

            if not dest.is_file() or dest.read_bytes() != raw_bytes:
                dest.write_bytes(raw_bytes)

            paper = blind_pdf_file(dest, paper_id=pid, venue=str(entry["venue"]), label=str(entry["tier"]))
            paper.title = str(entry["title"]).strip()
            paper.metadata["tier"] = str(entry["tier"]).strip().lower()
            paper.metadata["ref_year"] = int(entry["year"])
            paper.metadata["source_venue"] = str(entry["venue"]).strip()

            seen_hashes.add(sha)
            selected_papers.append(paper)
            selected_files[fname] = {
                "paper_id": pid,
                "title": str(entry["title"]).strip(),
                "venue": str(entry["venue"]).strip(),
                "year": int(entry["year"]),
                "provenance": str(entry["provenance"]).strip(),
                "tier": str(entry["tier"]).strip().lower(),
                "manuscript_type": str(entry.get("manuscript_type") or "unspecified").strip().lower(),
                "source_url": source_url or str(local_path),
            }
            print(
                f"  [OK {len(selected_papers):02d}/{k:02d}] {pid} | {entry['venue']} {entry['year']} "
                f"| {entry['provenance']} | {pages}p | {entry['title']}"
            )
        except Exception as exc:
            if dest.exists() and fname not in selected_files:
                dest.unlink(missing_ok=True)
            skipped.append(f"{pid}: {type(exc).__name__}: {exc}")
            print(f"  [SKIP] {pid}: {type(exc).__name__}: {exc}", file=sys.stderr)

    # Remove any stray/stale PDFs not in the selected K cohort so p-accept evaluate loads exact K.
    for existing_pdf in sorted(out_dir.glob("*.pdf")):
        if existing_pdf.name not in selected_files:
            existing_pdf.unlink(missing_ok=True)
            print(f"  [PRUNE] removed unselected PDF {existing_pdf.name}")

    # Atomically write provenance sidecar and optional venue metadata.
    prov_path = out_dir / "peer_provenance.json"
    prov_path.write_text(json.dumps(selected_files, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.main_page_limit is not None:
        meta_path = out_dir / "venue_meta.json"
        meta_path.write_text(
            json.dumps(
                {
                    "venue": args.venue.strip(),
                    "year": int(args.year),
                    "main_body_page_limit": int(args.main_page_limit),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    if len(selected_papers) < k:
        print(
            f"\n[ERROR] Only collected {len(selected_papers)}/{k} valid contemporary peers.",
            file=sys.stderr,
        )
        if skipped:
            print("Skipped entries:", file=sys.stderr)
            for s in skipped:
                print(f"  - {s}", file=sys.stderr)
        return 2

    pool_audit = audit_reference_pool(
        candidate,
        selected_papers,
        required_k=k,
        ref_selection="topic_matched",
        min_pages=min_pages,
        peer_provenance=selected_files,
    )

    print("\n=== Contemporary Peer Pool Audit ===")
    print(f"Selected: {len(pool_audit.valid_refs)}/{k} | mean TF-IDF={pool_audit.mean_topic_similarity:.4f} | min={pool_audit.min_topic_similarity:.4f}")
    for i, pa in enumerate(pool_audit.peer_audits, start=1):
        meta = selected_files.get(Path(pa.source_path).name, {})
        print(
            f"  {i:02d}. [{meta.get('venue', '?')} {meta.get('year', '?')} | {pa.provenance}] "
            f"sim={pa.topic_similarity:.4f} pages={pa.pages}p | {pa.title}"
        )

    # Breakdown summary
    prov_counts: dict[str, int] = {}
    year_counts: dict[int, int] = {}
    venue_counts: dict[str, int] = {}
    genre_counts: dict[str, int] = {}
    for info in selected_files.values():
        prov_counts[info["provenance"]] = prov_counts.get(info["provenance"], 0) + 1
        year_counts[info["year"]] = year_counts.get(info["year"], 0) + 1
        venue_counts[info["venue"]] = venue_counts.get(info["venue"], 0) + 1
        gt = info.get("manuscript_type") or "unspecified"
        genre_counts[gt] = genre_counts.get(gt, 0) + 1
    print(f"By provenance: {prov_counts}")
    print(f"By year: {dict(sorted(year_counts.items()))}")
    print(f"By venue: {venue_counts}")
    print(f"By manuscript_type: {genre_counts}")

    if pool_audit.issues:
        print("\nAudit issues:", file=sys.stderr)
        for iss in pool_audit.issues:
            print(f"  - {iss}", file=sys.stderr)

    if len(pool_audit.valid_refs) < k or pool_audit.low_relevance:
        return 2

    print(f"\nSaved verified pool + peer_provenance.json to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
