"""Rebuild English and Chinese README figures from the checked-in v4.1 benchmark.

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


def graphic(name, zh, height, title, parts):
    suffix = "_zh" if zh else ""
    lang = "zh-CN" if zh else "en"
    family = "Lato, Arial, Noto Sans CJK SC, Microsoft YaHei, sans-serif"
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xml:lang="{lang}" '
        f'width="1080" height="{height}" viewBox="0 0 1080 {height}" role="img">',
        f"<title>{escape(title)}</title>",
        f'<g font-family="{family}">',
        box(0, 0, 1080, height, "#f5f9fc", 18),
        *parts,
        "</g></svg>",
    ]
    (OUT / f"v41_{name}{suffix}.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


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
    groups = [
        ("withdrawn", "Withdrawn", "撤稿"), ("desk_rejected", "Desk reject", "初审拒稿"),
        ("reject", "Reject", "拒稿"), ("poster", "Poster", "海报"),
        ("spotlight", "Spotlight", "亮点报告"), ("oral", "Oral", "口头报告"),
    ]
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
    for i, (key, en, cn) in enumerate(groups):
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
    previous = json.loads((ROOT / "results/gemini_reduced_analysis.json").read_text(encoding="utf-8"))["exp2"]
    for zh in (False, True):
        agreement(zh, previous)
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
