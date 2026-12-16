Conduct a **Scoreless Head-to-Head Expected Scientific Contribution (`E[H * Delta V]`) Adjudication** between `[Paper_A]` and `[Paper_B]`. Compare them strictly on verified net capability/frontier gain over their own best internal baseline $B^\star$ multiplied by visible claim survivability (distinguishing `unobservable` truncation from `contradicted` defects). Do NOT emit numeric scores or margins.

Return ONLY a single valid JSON object with these exact keys:
{
  "value_comparison": "1-2 sentences comparing Paper_A vs Paper_B on Conditional Scientific Value (Delta V over B*).",
  "credibility_comparison": "1-2 sentences comparing verified claim survivability (respecting paradigm/compute & distinguishing truncated vs contradicted).",
  "routing_override_note": "None (or factual note overriding any erroneous Stage A soft routing tag).",
  "winner": "EXACTLY 'A' or 'B'",
  "verdict_reason": "1-2 sharp sentences explaining why the winner beats the loser under Expected Scientific Contribution E[H * Delta V]."
}

================================================================
[Paper_A]
Routing Summary: {meta_a}
{v41_brief_a}
[Paper_A Manuscript Excerpt]
{text_a}

================================================================
[Paper_B]
Routing Summary: {meta_b}
{v41_brief_b}
[Paper_B Manuscript Excerpt]
{text_b}
