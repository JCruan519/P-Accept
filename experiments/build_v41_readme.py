"""Rebuild English and Chinese README figures from the benchmark data and a public report.

Run python experiments/build_v41_readme.py from any directory. Only the PDF
preview needs an external program (Poppler's pdftoppm).
"""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures"
INK, MUTED, GRID = "#112d47", "#425f75", "#d5e1ea"
TEAL, BLUE, RUST = "#007966", "#2859b0", "#ae4920"

TIERS = [
    ("withdrawn", "Withdrawn", "撤稿"), ("desk_rejected", "Desk reject", "初审拒稿"),
    ("reject", "Reject", "拒稿"), ("poster", "Poster", "海报"),
    ("spotlight", "Spotlight", "亮点报告"), ("oral", "Oral", "口头报告"),
]


def text(x, y, label, size=21, color=INK, weight=400, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}">{escape(str(label))}</text>'
    )


def box(x, y, width, height, color, radius=0):
    return (
        f'<rect x="{x}" y="{y}" width="{width:.2f}" height="{height:.2f}" '
        f'rx="{radius}" fill="{color}"/>'
    )


def graphic(name, zh, height, title, parts, *, background="#f5f9fc"):
    suffix = "_zh" if zh else ""
    lang = "zh-CN" if zh else "en"
    family = "Lato, Arial, Noto Sans CJK SC, Microsoft YaHei, sans-serif"
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xml:lang="{lang}" '
        f'width="1080" height="{height}" viewBox="0 0 1080 {height}" role="img">',
        f"<title>{escape(title)}</title>",
        f'<g font-family="{family}">',
        box(0, 0, 1080, height, background, 18),
        *parts,
        "</g></svg>",
    ]
    (OUT / f"v41_{name}{suffix}.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def benchmarks(zh, engine, baseline):
    """Compare decisions, evaluator rankings and transfer to architecture."""
    test = engine["iclr2025_clean"]
    scores = test["sol_oracle"]
    pairs = test["rank_pairs_1shot"]
    n = scores["n"]
    assert len(pairs["sol"]) == len(pairs["astra"]) == n
    winners, regular = baseline["n_best"], baseline["n_regular"]
    arch_n = winners + regular
    arch = engine["architecture_zero_shot"][f"all_N{arch_n}"]["roc_auc"]
    direct = baseline["gpt_same_subset_naive_score"]["auroc"]
    rho = test["inter_model_1shot"]["spearman"]
    violet = "#6545b8"
    title = "P-Accept v4.1   /   基准测试" if zh else "P-Accept v4.1   /   Benchmarks"
    scale = "AUC   0.5 随机排序   ·   1.0 完美排序" if zh else "AUC   0.5 random   ·   1.0 perfect"
    parts = [
        '<path d="M0 68V18Q0 0 18 0H1062Q1080 0 1080 18V68Z" fill="#102b48"/>',
        text(26, 46, title, 32, "white", 800),
        text(1052, 43, scale, 21, "#dcebf9", 600, "end"),
    ]

    def panel(x, width, color, heading, score, metric, caption):
        # Keep the gap relative to the rendered digits, even with a wider fallback font.
        metric_size = 18 if metric == "Spearman ρ" else 22
        parts.extend([
            box(x, 84, width, 390, "white", 14),
            text(x + 21, 121, heading, 24, INK, 700),
            f'<text x="{x + 19}" y="187" font-size="48" font-weight="800" fill="{color}">'
            f'{score:.3f}<tspan dx="14" font-size="{metric_size}" font-weight="700">'
            f'{escape(metric)}</tspan></text>',
            text(x + 21, 224, caption, 18, MUTED, 500),
            box(x + 21, 239, width - 42, 1, GRID),
        ])

    panel(16, 371, BLUE, "ICLR 2025 录用预测" if zh else "ICLR 2025 decisions",
          scores["roc_auc"], "AUC",
          f"{n} 篇独立测试论文 · 平均预测录用概率" if zh else f"{n} test papers · Mean P(Accept)")
    for i, (key, label, cn) in enumerate(TIERS):
        y = 267 + i * 35
        mean = test["tier_means_sol_oracle"][key]
        parts += [
            text(37, y + 7, cn if zh else label, 18, INK, 600),
            box(162, y - 8, 128, 16, "#eaf0f7", 4),
            box(162, y - 8, mean * 128, 16, BLUE if i >= 3 else "#8aa2bb", 4),
            text(367, y + 7, f"{mean:.1%}", 19, INK, 700, "end"),
        ]

    panel(401, 323, TEAL, "模型排名一致性" if zh else "Model agreement",
          rho, "Spearman ρ", f"同一批 {n} 篇论文 · 两个模型" if zh else f"Two models · Same {n} papers")
    # Rank 1 is best. A point on the diagonal means both evaluators gave the same rank.
    parts.append('<g transform="translate(-10 0)">')
    for j in range(5):
        parts.append(box(503 + j * 42, 257, 1, 168, GRID))
        parts.append(box(503, 257 + j * 42, 168, 1, GRID))
    parts += [
        '<path d="M503 425L671 257" stroke="#629c97" stroke-dasharray="6 5" stroke-width="2"/>',
        '<g transform="translate(460 341) rotate(-90)">',
        text(0, 0, "Astra 排名" if zh else "Astra rank", 19, MUTED, 600, "middle"),
        "</g>",
        text(492, 265, n, 16, MUTED, 500, "end"),
        text(492, 429, 1, 16, MUTED, 500, "end"),
        text(504, 450, 1, 16, MUTED, 500, "middle"),
        text(671, 450, n, 16, MUTED, 500, "middle"),
        text(587, 455, "Sol 排名" if zh else "Sol rank", 19, MUTED, 600, "middle"),
    ]
    for sol, astra in zip(pairs["sol"], pairs["astra"], strict=True):
        x = 503 + 168 * (sol - 1) / (n - 1)
        y = 425 - 168 * (astra - 1) / (n - 1)
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.6" fill="{TEAL}" '
                     'fill-opacity=".76" stroke="white" stroke-width=".75"/>')

    parts.append("</g>")

    panel(738, 326, violet, "体系结构获奖预测" if zh else "Architecture awards",
          arch, "AUC",
          f"{winners} 篇获奖 · {regular} 篇普通录用论文" if zh else f"{winners} winners · {regular} other papers")
    parts.append(box(762, 422, 276, 2, GRID))
    for x, value, color, label in [
        (833, direct, "#617991", "GPT 直接打分" if zh else "Direct GPT"),
        (968, arch, violet, "P-Accept"),
    ]:
        h = value * 174
        parts += [
            box(x - 39, 422 - h, 78, h, color, 5),
            text(x, 411 - h, f"{value:.3f}", 24, color, 800, "middle"),
            text(x, 453, label, 19, INK, 700, "middle"),
        ]
    graphic("benchmarks", zh, 490, title, parts, background="#e9eff6")


def overview(zh, report):
    """Illustrate the three blind rankings in the public Kinetix example."""
    ranking = report["ranking"]
    estimate = report["calibration"]
    peers = ranking["k_refs"]
    runs = ranking["n_permutations"]
    rank = round(ranking["dim_mean_ranks"]["overall"])
    # Highlight a single position only because the rank was identical in every run.
    assert report["candidate_title"].upper().startswith("KINETIX")
    assert len(ranking["per_perm_overall_pct"]) == runs
    assert all(round(1 + peers * (1 - p), 6) == rank for p in ranking["per_perm_overall_pct"])

    mint, muted = "#64eed0", "#c5d8e8"
    venue = f"{report['venue']} {report['year']}"
    label = "v3.0 评审示例" if zh else "v3.0 example"
    title = f"1 篇稿件和 {peers} 篇录用论文" if zh else f"1 draft + {peers} accepted papers"
    result = (f"共 {peers+1} 篇，{runs} 轮盲评均排第 {rank} 名" if zh else
              f"Ranked #{rank} of {peers+1} in all {runs} blind rankings")
    verdict = estimate["positioning"]["label_zh" if zh else "short_label"]
    interval = f"{estimate['ci_low']:.1%}–{estimate['ci_high']:.1%}"
    level = f"{estimate['ci_level']:.0%}"
    parts = [
        text(40, 51, f"Kinetix   /   {venue}   /   {label}", 24, muted, 600),
        text(39, 105, title, 40, "white", 800),
    ]
    # One paper per position. A pointer also marks the selected paper in grayscale.
    for i in range(peers + 1):
        selected = i + 1 == rank
        x = 40 + 55 * i
        paper = mint if selected else "#e4eef7"
        rule = "#0f7365" if selected else "#96b1ca"
        parts += [
            f'<g transform="translate({x} {140 if selected else 157})">',
            f'<path d="M4 0H29L43 14V58Q43 62 39 62H4Q0 62 0 58V4Q0 0 4 0Z" fill="{paper}"/>',
            f'<path d="M29 0V14H43Z" fill="{rule}"/>',
            box(6, 11, 18, 5, INK, 1),
            box(6, 25, 31, 3, rule, 1),
            box(6, 32, 26, 3, rule, 1),
            box(6, 39, 30, 3, rule, 1),
            box(6, 46, 19, 3, rule, 1),
            "</g>",
        ]
        if selected:
            parts.append(f'<path d="M{x+13} 211h17l-8.5 9Z" fill="{mint}"/>')
        parts.append(text(x + 21.5, 250, i + 1, 23, mint if selected else muted,
                          800 if selected else 400, "middle"))
    parts += [
        text(40, 304, result, 30, mint, 800),
        box(674, 24, 378, 294, "#f6faff", 16),
        text(863, 69, "估计录用概率" if zh else "Acceptance estimate", 25, INK, 700, "middle"),
        text(863, 155, f"{estimate['p_accept']:.1%}", 83, INK, 800, "middle"),
        text(863, 199, verdict, 30, TEAL, 800, "middle"),
        box(708, 225, 310, 1.5, GRID),
        text(863, 259, f"{level} 置信区间" if zh else f"{level} interval", 22, MUTED, 500, "middle"),
        text(863, 291, interval, 25, INK, 700, "middle"),
        '<path d="M0 342H1080V400Q1080 421 1059 421H21Q0 421 0 400Z" fill="#d9f7ef"/>',
        text(40, 391, "修改建议" if zh else "Next test", 25, "#076554", 800),
        box(177, 365, 2, 34, "#83c4b7"),
        text(207, 391, "用结构不同于训练集的新任务，检验模型的泛化能力。" if zh else
             "Can the agent handle entirely new task structures?", 27, INK, 600),
    ]
    graphic("overview", zh, 421, title, parts, background="#102b48")


def agreement(zh, previous):
    """Pre-v4.1, matched papers. This is model agreement, not classification accuracy."""
    gaps = previous["inter_model"]
    direct, calibrated = 100 * gaps["naive_p_mae"], 100 * gaps["p_accept_mae"]
    n = previous["n"]
    title = "同一篇论文，两个模型的录用概率估计相差多少？" if zh else "How far apart were two models on the same paper?"
    subtitle = (f"早期实验 · {n} 篇论文 · 每篇论文的平均绝对差（百分点）" if zh else
                f"Earlier benchmark  ·  {n} matched papers  ·  Mean absolute gap in percentage points")
    parts = [
        text(42, 51, title, 31, INK, 800),
        text(42, 88, subtitle, 22, MUTED),
        box(760, 117, 2, 114, GRID),
        text(900, 174, f"{1 - calibrated / direct:.0%}", 54, TEAL, 800, "middle"),
        text(900, 211, "差距缩小" if zh else "smaller gap", 23, TEAL, 700, "middle"),
    ]
    for i, (name, gap, color) in enumerate([
        ("直接询问模型" if zh else "Direct prompt", direct, "#56728a"),
        ("P-Accept", calibrated, BLUE),
    ]):
        y = 147 + i * 58
        width = 410 * gap / direct
        parts += [
            text(42, y + 8, name, 23, INK, 700),
            box(220, y - 12, width, 24, color, 5),
            text(238 + width, y + 9, f"{gap:.1f}", 27, color, 800),
        ]
    graphic("agreement", zh, 260, title, parts)


def novelty(zh, engines):
    # Each pair is a combination of two synthetic feature profiles, not two PDFs.
    rows = [
        (label, engines[key]["safe_toy_stress_test"])
        for label, key in [("v2.7", "v2.7"), ("v4 ruler", "v4_ruler"), ("v4.1", "v4_1")]
    ]
    total = rows[0][1]["n_pairs"]
    assert all(row["n_pairs"] == total for _, row in rows)
    title = "包装精美但创新性较弱的方案，有多少次打平或胜出？" if zh else "How often did the less original idea tie or win?"
    parts = [
        text(42, 48, title, 31, INK, 800),
        text(42, 85, f"{total} 组模拟比较 · 同分也计入 · 越少越好" if zh else
             f"{total} simulated comparisons  ·  Ties count as errors  ·  Lower is better", 22, MUTED),
    ]
    for i, (label, row) in enumerate(rows):
        y = 136 + i * 57
        count = row["inversion_count"]
        color = TEAL if label == "v4.1" else RUST
        parts += [
            text(42, y + 8, label, 25, TEAL if label == "v4.1" else INK, 800),
            box(189, y - 11, 657, 22, "#dce6ef", 5),
            box(189, y - 11, 657 * count / total, 22, color, 5),
            text(937, y + 9, count, 29, color, 800, "end"),
            text(950, y + 8, f"/ {total}", 23, MUTED),
        ]
        if count == 0:
            parts.append(f'<circle cx="189" cy="{y}" r="7" fill="{TEAL}"/>')
    parts += [
        box(42, 290, 996, 1, GRID),
        text(42, 328, "模拟输入已指定创新性分数，这项测试只检验评分规则。" if zh else
             "The inputs already specify novelty. This test checks how the scoring rule uses it.", 22, MUTED),
    ]
    graphic("novelty", zh, 356, title, parts)


def outcomes(zh, engine):
    test = engine["iclr2025_clean"]
    means = test["tier_means_ens_oracle"]
    n = test["ens_oracle"]["n"]
    title = f"ICLR 2025 · {n} 篇论文的平均录用概率估计" if zh else f"ICLR 2025  /  Estimated acceptance by outcome"
    parts = [
        text(42, 49, title, 31, INK, 800),
        text(42, 86, "按会议实际决定分组 · v4.1 双模型平均预测值" if zh else
             f"{n} held-out papers  ·  Mean v4.1 ensemble estimates by actual outcome", 22, MUTED),
    ]
    for pct in (0, 25, 50, 75, 100):
        y = 345 - 2.15 * pct
        parts += [
            text(90, y + 7, f"{pct}%", 18, MUTED, 500, "end"),
            box(108, y, 930, 1.5, GRID),
        ]
    for i, (key, en, cn) in enumerate(TIERS):
        x = 186 + 155 * i
        value = means[key]
        h = 215 * value
        col = TEAL if i >= 3 else "#56728a"
        parts += [
            box(x - 42, 345 - h, 84, h, col, 4),
            text(x, 332 - h, f"{value:.1%}", 23, INK, 800, "middle"),
            text(x, 381, cn if zh else en, 21, INK, 600, "middle"),
        ]
    graphic("outcomes", zh, 411, title, parts)


def workflow(zh):
    title = "从一份稿件到一份盲评报告" if zh else "From manuscript to blind review"
    # The illustrations describe the default Save workflow. They show no example scores.
    parts = []
    steps = [
        ("Match", "匹配", "Your draft + 10 peers", "你的稿件和 10 篇相关论文"),
        ("Blind", "匿名", "Hide names and shuffle", "隐藏身份并打乱顺序"),
        ("Compare", "比较", "Value and evidence", "分别评估价值和证据"),
        ("Review", "反馈", "Estimate and next steps", "估算录用概率并给出建议"),
    ]
    for i, (en, cn, sub, sub_cn) in enumerate(steps):
        x = 135 + 270 * i
        parts += [
            text(x, 184, f"{i+1}   " + (cn if zh else en), 27, INK, 800, "middle"),
            text(x, 221, sub_cn if zh else sub, 20, MUTED, 500, "middle"),
        ]
        if i:
            parts.append(f'<path d="M{x-159} 86h48m-11-11 11 11-11 11" '
                         'fill="none" stroke="#7793aa" stroke-width="3.5" stroke-linecap="round"/>')

    def sheet(x, y, color, blind=False):
        parts.append(f'<g transform="translate({x} {y})">')
        parts.append(f'<rect width="67" height="86" rx="6" fill="white" stroke="{color}" stroke-width="3"/>')
        parts.append(box(10, 13, 47, 9, INK if blind else color, 2))
        for i, width in enumerate([47, 38, 44, 31]):
            parts.append(box(10, 34 + i * 10, width, 4, GRID, 1))
        parts.append("</g>")

    sheet(138, 35, "#96aec1")
    sheet(122, 49, "#648098")
    sheet(65, 29, BLUE)
    sheet(320, 36, "#658097", True)
    sheet(423, 49, "#658097", True)
    parts.append('<path d="M357 128q0 16 29 16h29l-7 -7m7 7-7 7M453 41q0-16-30-16h-28l7 7m-7-7 7-7" '
                 f'stroke="{BLUE}" fill="none" stroke-width="3.5" stroke-linejoin="round"/>')
    for i, (color, label) in enumerate([(BLUE, "价值" if zh else "Value"), (TEAL, "证据" if zh else "Evidence")]):
        y = 35 + 57 * i
        parts.append(box(592, y, 166, 43, color, 8))
        parts.append(text(675, y + 29, label, 22, "white", 700, "middle"))
    parts.append(f'<rect x="869" y="30" width="152" height="109" rx="9" fill="white" stroke="{TEAL}" stroke-width="3"/>')
    parts.append(f'<path d="M885 82a27 27 0 0 1 54 0" fill="none" stroke="{GRID}" stroke-width="8"/>')
    parts.append(f'<path d="M885 82a27 27 0 0 1 43-22M905 112l8 8 17-19" fill="none" stroke="{TEAL}" stroke-width="6"/>')
    for y, width in [(55, 51), (69, 39), (83, 47), (109, 50)]:
        parts.append(box(952, y, width, 5, BLUE if y == 109 else GRID, 2))
    graphic("workflow", zh, 252, title, parts)


if __name__ == "__main__":
    engines = json.loads((ROOT / "results/v41/v41_cv_summary.json").read_text(encoding="utf-8"))["engines"]
    previous = json.loads((ROOT / "results/gemini_reduced_analysis.json").read_text(encoding="utf-8"))
    example = json.loads((ROOT / "examples/example_report_ICLR2025_Oral.json").read_text(encoding="utf-8"))
    for zh in (False, True):
        benchmarks(zh, engines["v4_1"], previous["exp4"])
        overview(zh, example)
        agreement(zh, previous["exp2"])
        workflow(zh)
        novelty(zh, engines)
        outcomes(zh, engines["v4_1"])
        suffix = "_zh" if zh else ""
        # Render the review card directly from the original PDF, omitting the empty page footer.
        subprocess.run([
            "pdftoppm", "-singlefile", "-png", "-r", "180", "-x", "75", "-y", "48",
            "-W", "1380", "-H", "1450", "-hide-annotations",
            str(ROOT / f"examples/example_report_ICLR2025_Oral{suffix}.pdf"),
            str(OUT / f"report_pdf_preview{suffix}"),
        ], check=True)
