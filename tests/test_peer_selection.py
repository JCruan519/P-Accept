"""Offline integration checks for agent-collected comparison papers."""

import gzip
import json
import socket
from pathlib import Path

import pymupdf
import pytest

from p_accept import cli, presets


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setenv("P_ACCEPT_PRESETS_DIR", str(tmp_path / "presets"))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("unexpected network lookup"))
    monkeypatch.setattr(cli, "create_evaluator", lambda *a, **k: pytest.fail("unexpected evaluator"))


def paper(root: Path, name: str, **overrides) -> dict:
    title = f"{name} for Machine Translation"
    row = dict(
        title=title, venue="ACL", year=2025, tier="main", manuscript_type="survey", genre_verified=True,
        available_on="2025-07-01", provenance="official_proceedings",
        source_url=f"https://papers.example.org/{name}.pdf", local_path=f"{name}.pdf",
    )
    row.update(overrides)
    with pymupdf.open() as pdf:
        pdf.set_metadata({"title": title})
        for i in range(7):
            page = pdf.new_page()
            page.insert_text((40, 80), title, fontsize=18)
            page.insert_text((40, 130), f"Machine translation and multilingual models. {name} {name} {name} {i}.")
        pdf.save(root / f"{name}.pdf")
    return row


def index(root, records, *, year=2025):
    path = root / "proceedings.json"
    papers = [dict(title=r["title"], pdf_url=r["source_url"], tier=r["tier"]) for r in records]
    path.write_text(json.dumps(dict(venue="ACL", year=year, papers=papers)))
    return path


def select(root, rows, *, k=1, out="refs", extra=()):
    (root / "draft.md").write_text("# Survey of Translation\nMachine translation and multilingual language models")
    (root / "manifest.json").write_text(json.dumps(rows))
    return cli.main([
        "select-peers", "--candidate", str(root / "draft.md"), "--manifest", str(root / "manifest.json"),
        "--venue", "ACL", "--year", "2026", "--since", "2025-01-01", "--as-of", "2025-12-31",
        "--paper-type", "survey", "--k", str(k), "--out-dir", str(root / out), *extra,
    ])


def test_selection_is_order_independent_and_separates_context(tmp_path, capsys):
    early = paper(tmp_path, "Retrieval", available_on="2025-01-01")
    late = paper(tmp_path, "Distillation", available_on="2025-12-31")
    method = paper(tmp_path, "Compression", manuscript_type="method")
    before = paper(tmp_path, "Pruning", available_on="2024-12-31")
    future = paper(tmp_path, "Multitask", available_on="2026-01-01")
    other = paper(tmp_path, "Attention", venue="EMNLP")
    preprint = paper(tmp_path, "Routing", provenance="arxiv_preprint", source_url="https://arxiv.org/pdf/2501.00001")
    copy = dict(late, provenance="arxiv_preprint", source_url="https://arxiv.org/pdf/2501.00002")
    extra = ["--proceedings", str(index(tmp_path, [early, late, method, before, future]))]
    rows = [preprint, other, copy, early, future, before, method, late]
    assert select(tmp_path, rows, k=2, extra=extra) == 0
    raw = capsys.readouterr().out
    info = json.loads(raw)
    assert [p["title"] for p in info["target_peers"]] == [late["title"], early["title"]]
    assert [p["title"] for p in info["context_only"]] == [other["title"], preprint["title"]]
    assert info["rejected"] == {"wrong_type": 1, "outside_window": 2, "self_or_duplicate": 1}
    assert info["shortfall"] == 0 and info["ready"]
    dest = tmp_path / "refs"
    assert {p.read_bytes() for p in dest.glob("*.pdf")} == {
        (tmp_path / r["local_path"]).read_bytes() for r in (early, late)
    }
    sidecar = presets.read_peer_provenance(dest)
    assert len(sidecar) == 2
    assert all(p["venue"] == "ACL" and p["manuscript_type"] == "survey" for p in sidecar.values())
    assert str(tmp_path) not in raw + json.dumps(sidecar)
    assert "local_path" not in raw + json.dumps(sidecar)
    assert select(tmp_path, rows[::-1], k=2, out="reordered", extra=extra) == 0
    assert json.loads(capsys.readouterr().out) == info
    assert select(tmp_path, [early, late], k=2, out="clean", extra=extra) == 0
    assert json.loads(capsys.readouterr().out)["target_peers"] == info["target_peers"]


def test_unverified_or_wrong_track_cannot_count_toward_k(tmp_path, capsys):
    ok = paper(tmp_path, "Compression")
    rejected = [
        paper(tmp_path, "Multilingual", tier="findings"),
        paper(tmp_path, "Transfer", year=2024),
        paper(tmp_path, "Translationese", provenance="arxiv_preprint"),
        paper(tmp_path, "Encoders", source_url="https://arxiv.org/pdf/2501.00003"),
        paper(tmp_path, "Grammar", provenance="arxiv_venue_verified"),
    ]
    extra = ["--proceedings", str(index(tmp_path, [ok, *rejected]))]
    unknown = paper(tmp_path, "Unverified")
    assert select(tmp_path, [ok, *rejected, unknown], k=2, extra=extra) == 2
    captured = capsys.readouterr()
    info = json.loads(captured.out)
    assert not info["ready"] and info["shortfall"] == 1
    assert len(info["context_only"]) == 6
    assert "Shortfall: 1/2" in captured.err
    assert not (tmp_path / "refs").exists()


def test_exact_catalog_only_and_default_search_unchanged(tmp_path, capsys):
    item = paper(tmp_path, "Transfer")
    root = tmp_path / "presets"
    root.mkdir()
    records = json.loads(index(tmp_path, [item]).read_text())["papers"]
    with gzip.open(root / "acl.json.gz", "wt") as file:
        json.dump(records, file)

    def preset(year):
        (root / "manifest.json").write_text(json.dumps({
            "presets": [{"venue": "ACL", "year": year, "filename": "acl.json.gz"}],
        }))

    preset(2024)
    assert select(tmp_path, [item]) == 2
    assert json.loads(capsys.readouterr().out)["shortfall"] == 1
    # The existing command still resolves to the latest older catalog.
    assert cli.main(["search-peers", "--candidate", str(tmp_path / "draft.md"),
                     "--venue", "ACL", "--year", "2026", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["preset"]["year"] == 2024
    preset(2025)
    assert select(tmp_path, [item]) == 0
    assert json.loads(capsys.readouterr().out)["target_peers"][0]["title"] == item["title"]


def test_invalid_inputs_and_existing_files_are_safe(tmp_path, capsys):
    item = paper(tmp_path, "Decoding")
    existing = tmp_path / "refs"
    existing.mkdir()
    (existing / "mine.pdf").write_bytes(b"keep")
    assert select(tmp_path, [item]) == 2
    assert (existing / "mine.pdf").read_bytes() == b"keep"
    assert "new output directory" in capsys.readouterr().err
    for bad in [None, {}, dict(item, available_on="not a date"), dict(item, manuscript_type="unknown")]:
        assert select(tmp_path, [bad], out="bad") == 2
        assert not (tmp_path / "bad").exists()
    assert select(tmp_path, [item], out="bad", extra=["--since", "2026-01-01"]) == 2
    assert select(tmp_path, [item], out="bad", extra=["--proceedings", str(index(tmp_path, [item], year=2024))]) == 2


def test_skip_private_urls_mismatched_files_and_self_matches(tmp_path, capsys):
    wrong = paper(tmp_path, "Domains", title="Unrelated title")
    outside = paper(tmp_path, "Adaptation", local_path="../private.pdf")
    self_match = paper(tmp_path, "Leaked", title="Survey of Translation")
    broken = paper(tmp_path, "Models", local_path="missing.pdf")
    tracking_url = paper(tmp_path, "Optimization", source_url="https://papers.example.org/foo?tracking=private")
    rows = [wrong, outside, self_match, broken, tracking_url]
    assert select(tmp_path, rows, extra=["--proceedings", str(index(tmp_path, rows))]) == 2
    result = capsys.readouterr()
    assert "private" not in result.out + result.err
    assert json.loads(result.out)["rejected"] == {
        "invalid_pdf": 2, "title_mismatch": 1, "invalid_source": 1, "self_or_duplicate": 1,
    }


def test_cutoff_and_provenance_checks_precede_scoring(tmp_path, capsys):
    first = paper(tmp_path, "Early", available_on="2025-01-01")
    last = paper(tmp_path, "Later", available_on="2025-12-31")
    preprint = dict(last, provenance="arxiv_preprint", source_url="https://arxiv.org/abs/2503.00001")
    extra = ["--proceedings", str(index(tmp_path, [first, last]))]
    assert select(tmp_path, [preprint, first, last], extra=extra) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["target_peers"][0]["title"] == last["title"]
    assert not report["context_only"]  # duplicate publication wins even if listed last
    assert select(tmp_path, [last], out="missing", extra=[*extra, "--as-of", "2025-12-30"]) == 2
    assert not (tmp_path / "missing").exists()


def test_reject_off_topic_and_unusable_pdfs(tmp_path, capsys):
    invalid = paper(tmp_path, "Empty")
    (tmp_path / invalid["local_path"]).write_bytes(b"broken")
    short = paper(tmp_path, "Short")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((70, 70), short["title"])
        pdf.save(tmp_path / short["local_path"])
    off_topic = paper(tmp_path, "Other", title="Astronomy")
    with pymupdf.open() as pdf:
        pdf.set_metadata({"title": "Astronomy"})
        for i in range(7):
            pdf.new_page().insert_text((70, 70), f"Stellar radiation spectra spectroscopy {i}")
        pdf.save(tmp_path / off_topic["local_path"])
    rows = [invalid, short, off_topic]
    assert select(tmp_path, rows, extra=["--proceedings", str(index(tmp_path, rows))]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["rejected"]["low_similarity"] == 1
    assert report["rejected"]["invalid_pdf"] == 2
    assert not (tmp_path / "refs").exists()


def test_evaluate_checks_the_selection_and_keeps_its_own_guard(tmp_path, capsys, monkeypatch):
    item = paper(tmp_path, "Classification")
    extra = ["--proceedings", str(index(tmp_path, [item]))]
    assert select(tmp_path, [item], extra=extra) == 0
    capsys.readouterr()
    refs = tmp_path / "refs"
    args = [
        "evaluate", "--candidate", str(tmp_path / "draft.md"), "--refs-dir", str(refs),
        "--venue", "ACL", "--year", "2026", "--model", "host",
    ]
    monkeypatch.setattr(cli, "suggest_same_field_papers", lambda *a, **kw: [])
    assert cli.main(args) == 2
    assert "Only 1/10" in capsys.readouterr().err

    def check_rejected(*override):
        assert cli.main([*args, *override]) == 2
        assert "Invalid select-peers" in capsys.readouterr().err

    check_rejected("--venue", "ICLR")
    check_rejected("--year", "2027")
    check_rejected("--ref-year", "2024")
    staged = next(refs.glob("*.pdf"))
    original = staged.read_bytes()
    staged.write_bytes(b"replaced")
    check_rejected()
    staged.write_bytes(original)
    (refs / "extra.pdf").write_bytes(original)
    check_rejected()
    (refs / "extra.pdf").unlink()
    (refs / "peer_provenance.json").write_text("{}")
    check_rejected()


def test_survey_without_title_marker_requires_explicit_verification(tmp_path, capsys):
    row = paper(tmp_path, "Bilingual")
    extra = ["--proceedings", str(index(tmp_path, [row]))]
    for value in (None, "false", False):
        assert select(tmp_path, [dict(row, genre_verified=value)], extra=extra) == 2
        assert json.loads(capsys.readouterr().out)["rejected"]["unconfirmed_type"] == 1
    assert select(tmp_path, [row], extra=extra) == 0


@pytest.mark.parametrize("kind", ["method", "theory", "benchmark"])
def test_other_paper_types_are_selectable_without_survey_keywords(tmp_path, capsys, kind):
    item = paper(tmp_path, "Syntactic", manuscript_type=kind, genre_verified=False)
    survey = paper(tmp_path, "Statistical")
    extra = ["--proceedings", str(index(tmp_path, [survey, item])), "--paper-type", kind]
    assert select(tmp_path, [survey, item], extra=extra) == 0
    info = json.loads(capsys.readouterr().out)
    assert [p["manuscript_type"] for p in info["target_peers"]] == [kind]
    assert info["rejected"] == {"wrong_type": 1}


def test_ten_accepted_papers_reach_the_existing_stage_one_loader(tmp_path, capsys):
    papers = [paper(tmp_path, f"SurveyTopic{n}") for n in range(10)]
    extras = ["--proceedings", str(index(tmp_path, papers))]
    assert select(tmp_path, papers, k=10, extra=extras) == 0
    info = json.loads(capsys.readouterr().out)
    assert len(info["target_peers"]) == 10 and not info["context_only"]
    refs = tmp_path / "refs"
    cli.validate_selection(refs, "ACL", 2026, 2025)
    pool = cli._load_stage1_pool(
        cli._load_candidate(tmp_path / "draft.md"), refs, venue="ACL",
        k=10, ref_selection="topic_matched", seed=42, auto_fetched=False,
    )
    assert len(pool.valid_refs) == 10 and not pool.low_relevance
    assert {r.title for r in pool.peer_audits} == {row["title"] for row in papers}
    assert all(r.provenance == "official_proceedings" for r in pool.peer_audits)


def test_pdf_symlink_cannot_escape_manifest_directory(tmp_path, capsys):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    item = paper(tmp_path, "External")
    (inputs / item["local_path"]).symlink_to(tmp_path / item["local_path"])
    assert select(inputs, [item], extra=["--proceedings", str(index(inputs, [item]))]) == 2
    assert json.loads(capsys.readouterr().out)["rejected"] == {"invalid_pdf": 1}
    assert not (inputs / "refs").exists()
