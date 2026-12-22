# Optional peer selection

Use this workflow only when asked to match paper type and publication window. The agent collects papers before blinding. The `select-peers` command reads local files, makes no web or model calls and does not estimate acceptance probabilities.

## Gather papers

Work in a new directory outside the repository. Read the manuscript locally and search with public topic terms. Keep the manuscript and private bibliographic information out of queries. Check the abstract and contribution of each paper. Survey titles do not always contain the word “survey”. For a methods paper, compare the task, constraints and baselines. Record why each match is relevant in private search notes.

Start with the target venue's preceding edition. Identify the exact PDF and check the acceptance track in official proceedings. Collect a few alternatives for missing or unusable PDFs. If requested, also gather related work from other venues and arXiv for a separate qualitative comparison. Keep this work outside the calibrated pool even if the pool is short.

## Generate the inputs

Create `papers.json` as a JSON array. This fictitious row illustrates the schema.

```json
[
  {
    "title": "A Survey of Multilingual Translation",
    "manuscript_type": "survey",
    "available_on": "2025-07-15",
    "venue": "ACL",
    "year": 2025,
    "tier": "main",
    "provenance": "official_proceedings",
    "source_url": "https://papers.example.org/translation.pdf",
    "local_path": "pdfs/translation.pdf"
  }
]
```

- Choose `survey`, `method`, `benchmark` or `theory` based on the paper. If a survey title lacks “survey”, “review”, “overview” or “taxonomy”, add `"genre_verified": true` only after verifying the paper type in the text.
- Use `available_on` for the date by which both this version and the stated publication status were public. Use the later date if they differ. For a preprint use the release date of that version. Exclude versions with unknown dates.
- Use `official_proceedings`, `arxiv_venue_verified` or `arxiv_preprint`. Only official proceedings PDFs are eligible for staging. For arXiv copies, record the public version URL and use the published copy for evaluation if available.
- Match the exact venue, edition, title, public HTTPS PDF URL and tier in the proceedings. Eligible tiers are `main`, `poster`, `spotlight`, `oral` and `award`. Do not label Findings, workshops or other tracks as main papers. Avoid private links or tokens. OpenReview PDF links may include a single `id` parameter.
- Download each PDF beneath the manifest directory. Use a relative path. The command checks PDF validity, length and title, and does not copy local paths into the new selection metadata.

The bundled venue index must cover the exact preceding edition. If that catalog is missing or incomplete, independently extract main-track records from the official proceedings into a separate file, then pass `--proceedings proceedings.json` instead of using the bundled index. Do not derive the index from the candidate list itself. For the fictitious example the index would contain

```json
{
  "venue": "ACL",
  "year": 2025,
  "papers": [
    {"title": "A Survey of Multilingual Translation", "tier": "main", "pdf_url": "https://papers.example.org/translation.pdf"}
  ]
}
```

The agent verifies dates, paper types and the authenticity of any supplied index. The offline command checks the supplied data for agreement. The index and manifest are metadata, so keep the original publication records for verification.

## Select and evaluate

For example, run the following from the directory containing the manifest. Set the inclusive dates to the requested interval. Do not use work that appeared after the submission cutoff.

```bash
p-accept select-peers --candidate draft.pdf --venue ACL --year 2026 \
  --manifest papers.json --paper-type survey --since 2025-01-01 --as-of 2025-12-31 \
  --out-dir selected-refs > selection.json
```

Use a new output directory for each attempt. The default is 10 papers. Set `--k` to match the evaluation mode if needed. The helper filters by type and date, removes self-matches and duplicate versions, and ranks eligible papers by topical similarity with recency as a tie-breaker. It checks the selected cohort again. Additional papers in `context_only` do not enter that calculation. Their similarity scores come from a separate corpus and are not acceptance percentiles.

Read the exit status and the JSON on stdout. A shortfall or failed topic audit returns 2 without creating the output folder. Check `shortfall`, `rejected` and `index`, look for more qualifying papers and report any remaining gap. Never use the unfiltered input folder as a fallback.

On success, keep the selected PDFs and their metadata together. Run the usual evaluation with the same venue, year and paper count. For example, if the official main-body limit is eight pages, run

```bash
p-accept evaluate --candidate draft.pdf --venue ACL --year 2026 \
  --refs-dir selected-refs --main-page-limit 8 --out report.pdf
```

Evaluation checks the selection receipt and still applies its own minimum count, relevance, blinding, calibration and Stage 2 rules. Do not change the recency offset. Keep generated reports local unless you have reviewed them for private information.
