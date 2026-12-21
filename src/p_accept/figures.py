"""Figure check, measured layer: find each figure in a PDF and report what the file itself records.

Nothing here calls a model, and nothing here feeds P(Accept). For every figure the module reports three
facts that follow from the PDF alone:

- how large the lettering inside the figure is at print size;
- how many pixels an embedded image has for the space it fills on the page;
- whether the lettering is set in Type 3 fonts.

A figure is located from its caption ("Figure 3: ..."): it is the group of drawings and images that sits
directly above the caption, together with the short labels that belong to it.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import pymupdf

CAPTION_RE = re.compile(r"^\s*(?:Figure|Fig\.?)\s*(\d+)\s*[:.|]", re.IGNORECASE)
OTHER_FLOAT_RE = re.compile(r"^\s*(?:Table|Algorithm|Listing)\s*\d+\s*[:.|]", re.IGNORECASE)
FOOTNOTE_RE = re.compile(
    r"^\s*[*\u2217\u2020\u2021\u00a7\u00b6]|equal contribution|correspond|@"
    r"|^\s*\d\s?(?:Work|Equal|Corresponding|Department|University)",
    re.IGNORECASE,
)

# Lettering. Nature asks for 5 to 7 pt at final size, the SIGGRAPH figure guide suggests nothing below
# 6 pt, and ASME sets a 6 pt minimum. So lettering under 6 pt is advice, and lettering under 5 pt, which
# is below all three, is a fix.
SMALL_TEXT_PT = 6.0
VERY_SMALL_TEXT_PT = 5.0
INVISIBLE_TEXT_PT = 1.5  # leftover text objects this small cannot be seen, so they are not lettering
SMALL_TEXT_SHARE = 0.3  # report once this share of the lettering is under SMALL_TEXT_PT
VERY_SMALL_TEXT_SHARE = 0.5  # a fix once this share of the lettering is under VERY_SMALL_TEXT_PT
# Images. Print guidelines commonly ask for 300 dpi (Nature, for photographic images); 200 keeps the
# report to clear cases.
LOW_IMAGE_DPI = 200
LARGE_IMAGE_SHARE = 0.3  # only an image that fills this share of its figure is judged
LISTED_IMAGE_SHARE = 0.05  # smaller images (icons, thumbnails) are left out of the report
TYPE3_SHARE = 0.1

BODY_PARAGRAPH_CHARS = 180  # a text block this long, set at body size, is running text and not a label
LABEL_SIZE_RATIO = 0.92  # a short label next to a figure is set smaller than the body text
TEXT_BOX_SIZE_RATIO = 0.75  # long text this much smaller than the body text is a text box drawn in a figure


class _TextBlock(NamedTuple):
    rect: pymupdf.Rect
    text: str
    size: float  # largest font size in the block, in points


@dataclass(frozen=True)
class FigureRegion:
    """Where one figure sits. Boxes are (x0, y0, x1, y1) in PDF points; `page` counts from 0."""

    number: int
    page: int
    bbox: tuple[float, float, float, float]  # the figure without its caption
    caption_bbox: tuple[float, float, float, float]
    caption: str
    other_text: tuple[tuple[float, float, float, float], ...] = ()  # running text that overlaps the box


def _as_tuple(rect: pymupdf.Rect) -> tuple[float, float, float, float]:
    return (round(rect.x0, 1), round(rect.y0, 1), round(rect.x1, 1), round(rect.y1, 1))


def _text_blocks(page: pymupdf.Page) -> list[_TextBlock]:
    """Text blocks of a page. A block is split wherever a line starts a caption, so each caption stands alone."""
    blocks: list[_TextBlock] = []
    for raw in page.get_text("dict").get("blocks", []):
        if raw.get("type") != 0:
            continue
        lines: list[_TextBlock] = []
        for line in raw.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(span.get("text", "") for span in spans).strip()
            if text:
                lines.append(_TextBlock(pymupdf.Rect(line["bbox"]), text, max(float(s.get("size", 0)) for s in spans)))
        starts = [i for i, ln in enumerate(lines) if i > 0 and (CAPTION_RE.match(ln.text) or OTHER_FLOAT_RE.match(ln.text))]
        for first, last in zip([0, *starts], [*starts, len(lines)]):
            part = lines[first:last]
            if not part:
                continue
            rect = pymupdf.Rect(part[0].rect)
            for ln in part[1:]:
                rect |= ln.rect
            blocks.append(_TextBlock(rect, " ".join(" ".join(ln.text for ln in part).split()), max(ln.size for ln in part)))
    return blocks


def _visible_drawings(page: pymupdf.Page) -> list[dict[str, pymupdf.Rect]]:
    """Vector drawings of a page, each box cut down to the clip paths in force, i.e. to what is shown.

    A plot often draws marks beyond its axes and lets a clip path hide them. The raw box of such a mark
    can reach far outside the figure, so the boxes are intersected with the enclosing clip areas first.
    """
    clips: list[tuple[int, pymupdf.Rect]] = []  # stack of (nesting level, visible area)
    shown: list[dict[str, pymupdf.Rect]] = []
    for item in page.get_drawings(extended=True):
        level = int(item.get("level", 0))
        while clips and clips[-1][0] >= level:  # this item is no longer inside that clip
            clips.pop()
        area = clips[-1][1] if clips else page.rect
        if item["type"] == "group":
            continue
        box = pymupdf.Rect(item["scissor"] if item["type"] == "clip" else item["rect"])
        box = pymupdf.Rect(max(box.x0, area.x0), max(box.y0, area.y0), min(box.x1, area.x1), min(box.y1, area.y1))
        if item["type"] == "clip":
            clips.append((level, box))
        elif box.x1 >= box.x0 and box.y1 >= box.y0:  # a line has no area but is still a mark
            shown.append({"rect": box})
    return shown


def _graphics(
    page: pymupdf.Page, drawings: list[dict[str, pymupdf.Rect]], clip: pymupdf.Rect | None = None
) -> list[pymupdf.Rect]:
    """Boxes of embedded images and of clusters of vector drawings, without page-sized backgrounds.

    With `clip`, only drawings that lie entirely inside it are clustered, so a rule or frame elsewhere on
    the page cannot tie them to other graphics.
    """
    boxes = [pymupdf.Rect(info["bbox"]) for info in page.get_image_info() or []]
    boxes += [pymupdf.Rect(r) for r in page.cluster_drawings(clip=clip, drawings=drawings, x_tolerance=6, y_tolerance=6)]
    kept = []
    for box in boxes:
        box = box & (clip if clip is not None else page.rect)
        if box.is_empty or box.width < 8 or box.height < 8:
            continue
        if box.width > 0.97 * page.rect.width and box.height > 0.9 * page.rect.height:
            continue
        kept.append(box)
    return kept


def _grow(seeds: list[pymupdf.Rect], candidates: list[pymupdf.Rect]) -> pymupdf.Rect:
    """Union of the seeds and every candidate that lies within 20 pt of the union, repeated until stable."""
    members = [s for s in seeds if s in candidates] or seeds[:1]
    area = pymupdf.Rect(members[0])
    for member in members:
        area |= member
    changed = True
    while changed:
        changed = False
        for cand in candidates:
            if cand not in members and (area + (-20, -20, 20, 20)).intersects(cand):
                members.append(cand)
                area |= cand
                changed = True
    return area


def _locate_figure(
    page: pymupdf.Page,
    caption: _TextBlock,
    blocks: list[_TextBlock],
    drawings: list[dict[str, pymupdf.Rect]],
    graphics: list[pymupdf.Rect],
    body_size: float,
    two_column: bool,
    running_text: set[str],
) -> tuple[pymupdf.Rect, list[pymupdf.Rect]] | None:
    """The figure area above `caption` and the running text that overlaps it, or None if nothing is found."""
    width, height = page.rect.width, page.rect.height
    cap = caption.rect
    # A narrow caption that does not straddle the page centre belongs to one column, or to one of two
    # figures set side by side. Its figure can only use graphics in the caption's own horizontal span.
    one_column = cap.width < 0.5 * width and not (cap.x0 < 0.42 * width and cap.x1 > 0.58 * width)
    if not one_column:
        left, right = 0.0, width
    elif two_column:  # the column the caption is in
        left, right = (0.0, width / 2) if (cap.x0 + cap.x1) / 2 < width / 2 else (width / 2, width)
    else:
        left, right = cap.x0 - 0.08 * width, cap.x1 + 0.08 * width
    has_neighbour = any(  # another figure caption in the same row, i.e. figures set side by side
        other.rect != cap and CAPTION_RE.match(other.text) and other.rect.y0 < cap.y1 + 12 and other.rect.y1 > cap.y0 - 12
        for other in blocks
    )

    def usable_graphics(boxes: list[pymupdf.Rect], under_caption: bool) -> list[pymupdf.Rect]:
        """Graphics this caption may claim; `under_caption` admits a blank figure margin that runs under the caption."""
        usable: list[pymupdf.Rect] = []
        for box in boxes:
            if box.y0 < 0.04 * height:  # in the page header
                continue
            if box.y1 > cap.y0 + 6:  # reaches below the top of the caption
                if not under_caption or box.y0 > cap.y0 - 8 or box.y1 > cap.y1 + 6:
                    continue
                box = pymupdf.Rect(box.x0, box.y0, box.x1, cap.y0)
            overlap = min(box.x1, right) - max(box.x0, left)
            if overlap >= 0.6 * box.width:
                usable.append(box)
            elif one_column and overlap >= 0.5 * (right - left):
                if two_column:  # the drawing also covers the other column: keep the part in this one
                    usable.append(pymupdf.Rect(max(box.x0, left), box.y0, min(box.x1, right), box.y1))
                elif has_neighbour:  # it also covers the figure set beside this one: keep the part above this caption
                    usable.append(pymupdf.Rect(max(box.x0, cap.x0 - 6), box.y0, min(box.x1, cap.x1 + 6), box.y1))
                else:  # a wide figure with a short caption set at the left
                    usable.append(box)
        return usable

    def ends_above_caption(box: pymupdf.Rect) -> bool:
        """Seeds: graphics that end just above the caption and overlap it horizontally."""
        return (
            -6 <= cap.y0 - box.y1 <= 0.12 * height
            and min(box.x1, cap.x1 + 0.1 * width) - max(box.x0, cap.x0 - 0.1 * width) > 0
        )

    def graphics_area(boxes: list[pymupdf.Rect], under_caption: bool) -> tuple[pymupdf.Rect, float | None] | None:
        """Union of the graphics that make up the figure, and the height above which other content starts."""
        usable = usable_graphics(boxes, under_caption)
        seeds = [box for box in usable if ends_above_caption(box)]
        if not seeds:
            return None
        area = _grow(seeds, usable)
        # A paragraph or another caption inside the grown area means two figures were merged: keep the lower one.
        cut: float | None = None
        for block in blocks:
            if block.rect == cap or block.rect.y1 > cap.y0 + 1 or block.rect.y0 < area.y0 - 1:
                continue
            overlap = min(block.rect.x1, area.x1) - max(block.rect.x0, area.x0)
            is_paragraph = (
                len(block.text) >= BODY_PARAGRAPH_CHARS
                and block.rect.width >= 0.55 * area.width
                and block.size > TEXT_BOX_SIZE_RATIO * body_size  # much smaller type is a text box of the figure
            )
            is_boundary = is_paragraph or CAPTION_RE.match(block.text) or OTHER_FLOAT_RE.match(block.text)
            if overlap >= 0.5 * block.rect.width and is_boundary:
                cut = block.rect.y1 if cut is None else max(cut, block.rect.y1)
        if cut is not None:  # keep what lies below the cut; a drawing that starts just above it is trimmed
            usable = [pymupdf.Rect(box.x0, max(box.y0, cut), box.x1, box.y1) for box in usable if box.y1 - max(box.y0, cut) >= 8]
            seeds = [box for box in usable if ends_above_caption(box)]
            if not seeds:
                return None
            area = _grow(seeds, usable)
        if area.width < 0.12 * width or area.height < 0.035 * height:
            return None
        return area, cut

    # First only graphics that end above the caption; if that finds no figure, allow one set so tight that
    # its blank margin overlaps the caption.
    found = graphics_area(graphics, under_caption=False) or graphics_area(graphics, under_caption=True)
    if found is None:
        # A rule or frame elsewhere on the page (a running header, a table) can tie this figure's drawings
        # to other graphics. Cluster again, using only what lies in the caption's own span above it.
        region = pymupdf.Rect(left, 0.04 * height, right, cap.y1 + 6)
        found = graphics_area(_graphics(page, drawings, clip=region), under_caption=True)
    if found is None:
        return None
    area, cut = found

    # Short text inside or right next to the graphics, and longer text in small type inside them, belongs
    # to the figure and extends it. Anything else above the caption (a paragraph beside a narrow figure,
    # a footnote) is running text.
    figure = pymupdf.Rect(area)
    other_text: list[pymupdf.Rect] = []
    for block in blocks:
        rect = block.rect
        if rect == cap or rect.y1 > cap.y0 + 1 or (cut is not None and rect.y0 < cut - 1):
            continue
        cx, cy = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
        inside = area.x0 - 8 <= cx <= area.x1 + 8 and area.y0 - 8 <= cy <= area.y1 + 8
        small = block.size <= LABEL_SIZE_RATIO * body_size
        near_and_small = (
            len(block.text) < 60
            and small
            and (rect + (-10, -10, 10, 10)).intersects(area)
            and area.y0 - rect.y1 <= 6  # text further above the graphics is more often a table row than a label
            and rect.y0 >= 0.06 * height
        )
        under_caption_width = cap.x0 - 4 <= rect.x0 and rect.x1 <= cap.x1 + 4 and area.y0 - 4 <= cy <= area.y1 + 4
        if len(block.text) < BODY_PARAGRAPH_CHARS:
            is_label = inside or near_and_small or under_caption_width
        else:
            is_label = inside and block.size <= TEXT_BOX_SIZE_RATIO * body_size  # a text box drawn in the figure
        is_label = is_label and not FOOTNOTE_RE.search(block.text) and _without_digits(block.text) not in running_text
        if is_label:
            figure |= rect
        else:
            other_text.append(rect)
    figure = pymupdf.Rect(max(0.0, figure.x0 - 5), max(0.0, figure.y0 - 5), min(width, figure.x1 + 5), cap.y0)
    return figure, [rect for rect in other_text if rect.intersects(figure)]


def _body_text_size(pages: list[list[_TextBlock]]) -> float:
    """The font size that carries the most characters in the document, i.e. the size of the running text."""
    characters: Counter[float] = Counter()
    for blocks in pages:
        for block in blocks:
            characters[round(block.size * 2) / 2] += len(block.text)
    return characters.most_common(1)[0][0] if characters else 10.0


def _without_digits(text: str) -> str:
    return re.sub(r"\d+", "", text).strip()


def _running_text(doc: pymupdf.Document, pages: list[list[_TextBlock]]) -> set[str]:
    """Running headers and footers: text at the top or bottom edge that repeats on at least a third of the pages."""
    seen: Counter[str] = Counter()
    for index, blocks in enumerate(pages):
        height = doc[index].rect.height
        edge = {_without_digits(b.text) for b in blocks if b.rect.y1 < 0.12 * height or b.rect.y0 > 0.92 * height}
        seen.update(text for text in edge if text)
    return {text for text, count in seen.items() if count >= max(3, len(pages) / 3)}


def _is_two_column(doc: pymupdf.Document, pages: list[list[_TextBlock]], body_size: float) -> bool:
    """True if the paragraphs of running text are typically narrower than half the page."""
    widths = [
        block.rect.width / doc[index].rect.width
        for index, blocks in enumerate(pages)
        for block in blocks
        if len(block.text) >= BODY_PARAGRAPH_CHARS and abs(block.size - body_size) <= 0.5
    ]
    return bool(widths) and statistics.median(widths) < 0.5


def find_figures(doc: pymupdf.Document) -> tuple[list[FigureRegion], list[int]]:
    """Locate every numbered figure. Returns the regions and the numbers whose caption was seen but not placed."""
    pages = [_text_blocks(doc[index]) for index in range(len(doc))]
    body_size = _body_text_size(pages)
    two_column = _is_two_column(doc, pages, body_size)
    running_text = _running_text(doc, pages)
    located: dict[int, FigureRegion] = {}
    missed: set[int] = set()
    for page_index, blocks in enumerate(pages):
        captions = [(block, match) for block in blocks if (match := CAPTION_RE.match(block.text))]
        if not captions:
            continue
        page = doc[page_index]
        drawings = _visible_drawings(page)
        graphics = _graphics(page, drawings)
        for block, match in captions:
            number = int(match.group(1))
            if number in located:
                continue
            found = _locate_figure(page, block, blocks, drawings, graphics, body_size, two_column, running_text)
            if found is None:  # e.g. a sentence that merely starts with "Figure 3."; keep looking on later pages
                missed.add(number)
                continue
            figure, other_text = found
            located[number] = FigureRegion(
                number=number,
                page=page_index,
                bbox=_as_tuple(figure),
                caption_bbox=_as_tuple(block.rect),
                caption=block.text,
                other_text=tuple(_as_tuple(rect) for rect in other_text),
            )
    return [located[n] for n in sorted(located)], sorted(missed - located.keys())


def measure_figure(page: pymupdf.Page, region: FigureRegion) -> dict[str, Any]:
    """Lettering sizes and image resolution of one figure, read from the page it is on."""
    figure = pymupdf.Rect(region.bbox)
    other_text = [pymupdf.Rect(box) for box in region.other_text]
    # Type 3 fonts used on the page, by name without the subset prefix ("BFDGAD+DejaVuSans" -> "DejaVuSans").
    # A Type 3 font without a name shows up in the text spans as "Type3 (...)".
    type3_fonts = {str(font[3]).split("+")[-1] for font in page.get_fonts(full=True) if font[2] == "Type3" and font[3]}
    sizes: list[float] = []  # one entry per character, so longer labels weigh more
    type3_chars = 0
    for block in page.get_text("dict", clip=figure).get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "").strip()
                size = float(span.get("size", 0))
                if not text or size < INVISIBLE_TEXT_PT:
                    continue
                x0, y0, x1, y1 = span["bbox"]
                centre = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
                if not figure.contains(centre) or centre.y > figure.y1 - 1:
                    continue
                if any(box.contains(centre) for box in other_text):
                    continue
                sizes += [size] * len(text)
                font = str(span.get("font", ""))
                if font.startswith("Type3") or font in type3_fonts:
                    type3_chars += len(text)

    lettering: dict[str, Any] | None = None
    if sizes:
        per_size = Counter(round(size, 1) for size in sizes)
        repeated = [size for size, count in per_size.items() if count >= 3]  # a size used once or twice is a stray glyph
        lettering = {
            "characters": len(sizes),
            "median_pt": round(statistics.median(sizes), 1),
            "smallest_pt": min(repeated) if repeated else round(min(sizes), 1),
            "share_below_6pt": round(sum(size < SMALL_TEXT_PT for size in sizes) / len(sizes), 2),
            "share_below_5pt": round(sum(size < VERY_SMALL_TEXT_PT for size in sizes) / len(sizes), 2),
            "type3_share": round(type3_chars / len(sizes), 2),
        }

    images: list[dict[str, Any]] = []
    for info in page.get_image_info() or []:
        box = pymupdf.Rect(info["bbox"])
        shown = box & figure
        if shown.is_empty or box.width <= 0 or box.height <= 0:
            continue
        share = shown.get_area() / max(figure.get_area(), 1.0)
        if share < LISTED_IMAGE_SHARE:
            continue
        dpi = min(info["width"] / (box.width / 72.0), info["height"] / (box.height / 72.0))
        images.append({"pixels": [int(info["width"]), int(info["height"])], "dpi": round(dpi), "share_of_figure": round(share, 2)})
    images.sort(key=lambda image: -image["share_of_figure"])
    return {"lettering": lettering, "images": images}


def figure_findings(measured: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn the measurements of one figure into findings. Levels: fix, advice, tip."""
    findings: list[dict[str, Any]] = []
    lettering = measured.get("lettering")
    if lettering and lettering["share_below_6pt"] >= SMALL_TEXT_SHARE:
        below_every_guideline = lettering["share_below_5pt"] >= VERY_SMALL_TEXT_SHARE
        findings.append({"code": "small_text", "level": "fix" if below_every_guideline else "advice"})
    low = [
        image["dpi"]
        for image in measured.get("images", [])
        if image["dpi"] < LOW_IMAGE_DPI and image["share_of_figure"] >= LARGE_IMAGE_SHARE
    ]
    if low:
        findings.append({"code": "low_resolution_image", "level": "advice", "dpi": min(low)})
    if lettering and lettering["type3_share"] >= TYPE3_SHARE:
        findings.append({"code": "type3_font", "level": "tip"})
    return findings


def check_figures(pdf_path: str | Path) -> dict[str, Any]:
    """Run the measured layer on one PDF and return a JSON-serialisable result."""
    pdf_path = Path(pdf_path)
    with pymupdf.open(str(pdf_path)) as doc:
        regions, not_located = find_figures(doc)
        figures = []
        for region in regions:
            measured = measure_figure(doc[region.page], region)
            figures.append(
                {
                    "number": region.number,
                    "page": region.page + 1,
                    "caption": region.caption,
                    "bbox": list(region.bbox),
                    **measured,
                    "findings": figure_findings(measured),
                }
            )
        pages = len(doc)
    codes = Counter(finding["code"] for figure in figures for finding in figure["findings"])
    return {
        "candidate": pdf_path.name,
        "pages": pages,
        "figures": figures,
        "captions_not_located": not_located,
        "summary": {
            "figures": len(figures),
            "small_text": codes["small_text"],
            "low_resolution_image": codes["low_resolution_image"],
            "type3_font": codes["type3_font"],
        },
        "model_calls": 0,
        "part_of_p_accept": False,
    }


_TEXT = {
    "en": {
        "title": "Figure check",
        "scope": "Measured from the PDF file. No model was called, and nothing here is part of P(Accept).",
        "none": "No numbered figure was found in this PDF.",
        "summary": "**{figures} figures found.** Lettering under 6 pt: {small_text}. Low-resolution image: {low_resolution_image}. Type 3 fonts: {type3_font}.",
        "head": "| Figure | Page | Lettering, median / smallest | Under 6 pt | Largest image | Findings |\n|---|---:|---|---:|---|---|",
        "no_text": "not readable (image or outlined text)",
        "no_image": "none",
        "ok": "none",
        "figure": "Figure {number} (page {page})",
        "levels": {"fix": "Fix", "advice": "Consider", "tip": "Tip"},
        "names": {"small_text": "lettering too small", "low_resolution_image": "low-resolution image", "type3_font": "Type 3 fonts"},
        "small_text": "{share}% of the lettering is under 6 pt at print size, {share5}% under 5 pt (smallest {smallest} pt). Export the figure at its final width and enlarge tick labels, legends and annotations to at least 6 pt.",
        "low_resolution_image": "An image that fills a large part of the figure has only about {dpi} dpi at print size. Export it at 300 dpi or more; for plots and diagrams, use vector graphics instead.",
        "type3_font": "The lettering uses Type 3 fonts, which some camera-ready checks reject. In matplotlib, set `pdf.fonttype` to 42 and export again.",
        "missed": "Not measured: figure {numbers}. The caption was found, but no drawing or image sits directly above it.",
        "notes": "Sizes are read at the PDF's own page size, which is the print size. Lettering inside an embedded image cannot be read and is reported as not readable.",
    },
    "zh": {
        "title": "图表检查",
        "scope": "全部由 PDF 文件实测得出，没有调用模型，也不计入录用概率。",
        "none": "这份 PDF 里没有找到带编号的图。",
        "summary": "**共找到 {figures} 张图。** 文字小于 6 pt：{small_text} 张。位图分辨率偏低：{low_resolution_image} 张。使用 Type 3 字体：{type3_font} 张。",
        "head": "| 图 | 页 | 图内文字，中位 / 最小 | 小于 6 pt | 最大的位图 | 发现 |\n|---|---:|---|---:|---|---|",
        "no_text": "读不出（位图或已转轮廓）",
        "no_image": "无",
        "ok": "无",
        "figure": "图 {number}（第 {page} 页）",
        "levels": {"fix": "需要改", "advice": "建议改", "tip": "提示"},
        "names": {"small_text": "图内文字太小", "low_resolution_image": "位图分辨率偏低", "type3_font": "含 Type 3 字体"},
        "small_text": "按印刷尺寸，图内 {share}% 的文字小于 6 pt，{share5}% 小于 5 pt（最小 {smallest} pt）。按最终宽度出图，把刻度、图例和标注放大到 6 pt 以上。",
        "low_resolution_image": "占图面较大的一张位图在印刷尺寸下只有约 {dpi} dpi。请提高到 300 dpi 以上；如果是统计图或示意图，改用矢量格式导出。",
        "type3_font": "图内文字使用了 Type 3 字体，部分会议的终稿检查不接受。matplotlib 里把 `pdf.fonttype` 设为 42 后重新导出。",
        "missed": "未量测：图 {numbers}。找到了图注，但图注正上方没有图形或位图。",
        "notes": "字号按 PDF 自身的页面尺寸读取，也就是印刷尺寸。嵌在位图里的文字读不出来，会标为“读不出”。",
    },
}


def format_figures_markdown(result: dict[str, Any], *, lang: str = "en") -> str:
    """Markdown report for the result of `check_figures`."""
    text = _TEXT["zh" if lang == "zh" else "en"]
    lines = [f"# {text['title']}: {result['candidate']}", "", text["scope"], ""]
    figures = result["figures"]
    if not figures:
        lines.append(text["none"])
    else:
        lines += [text["summary"].format(**result["summary"]), "", text["head"]]
        for figure in figures:
            lettering = figure["lettering"]
            sizes = f"{lettering['median_pt']} pt / {lettering['smallest_pt']} pt" if lettering else text["no_text"]
            share = f"{round(100 * lettering['share_below_6pt'])}%" if lettering else ""
            image = f"{figure['images'][0]['dpi']} dpi" if figure["images"] else text["no_image"]
            names = ", ".join(text["names"][finding["code"]] for finding in figure["findings"]) or text["ok"]
            lines.append(f"| {figure['number']} | {figure['page']} | {sizes} | {share} | {image} | {names} |")
        for figure in figures:
            if not figure["findings"]:
                continue
            lines += ["", f"## {text['figure'].format(number=figure['number'], page=figure['page'])}", ""]
            caption = figure["caption"]
            lines += [f"> {caption[:160]}{'...' if len(caption) > 160 else ''}", ""]
            for finding in figure["findings"]:
                lettering = figure["lettering"] or {}
                detail = text[finding["code"]].format(
                    share=round(100 * lettering.get("share_below_6pt", 0)),
                    share5=round(100 * lettering.get("share_below_5pt", 0)),
                    smallest=lettering.get("smallest_pt"),
                    dpi=finding.get("dpi"),
                )
                lines.append(f"- **{text['levels'][finding['level']]}: {text['names'][finding['code']]}.** {detail}")
    if result["captions_not_located"]:
        lines += ["", text["missed"].format(numbers=", ".join(str(n) for n in result["captions_not_located"]))]
    lines += ["", text["notes"], ""]
    return "\n".join(lines)
