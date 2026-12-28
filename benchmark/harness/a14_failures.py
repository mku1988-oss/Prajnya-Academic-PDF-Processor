#!/usr/bin/env python
"""
Round 3's failure examples (PROTOCOL.md A14 3c), chosen by rule, never by eye.

For biology researchers: for every measure and every tool this finds the
paper the tool did WORST on (lowest score, or highest for the "lower is
better" measures; ties go to the lowest PMCID) and shows that paper's worst
item, so a reader can see what a low number looks like:
  - text measures: the answer key's text next to the tool's text;
  - figure crops: the page drawn with the true box (green) and the tool's
    crop (red);
  - everything else: the paper and its score.
Prajnya's failures are listed exactly like every other tool's.

Run (from src/v6):
    python benchmark/harness/a14_failures.py --run a14 --manifest MANIFEST_A14.tsv --role scored
Writes benchmark/results/A14_failures_<run>.md and A14_failures_<run>/*.png.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH))

from harness.a14_measures import (CAPTION_SIMILARITY, opening_similarity,  # noqa: E402
                                  furniture_lines, without_digits)
from harness.align import align_paragraphs, build_stream, normalise_paragraph  # noqa: E402
from harness.cores import performance_slots  # noqa: E402
from harness.run_scoring import load_key, load_papers  # noqa: E402

#: Measures where a HIGHER value is worse.
LOWER_IS_BETTER = {"body_furniture_per_10p", "body_caption_leak", "body_table_leak"}
#: Counts and bookkeeping, not quality measures: no failure example.
NOT_MEASURES = {"failed", "title_counted", "abstract_counted",   # A24: for the overall score only
                "tables_image_only_in_key", "tables_unlabelled", "crops_scored",
                "figures_unlocated", "formula_display_count", "formula_inline_count"}
EXCERPT = 300


def main() -> int:
    args = parse_arguments()
    run_dir = BENCH / "outputs" / f"run{args.run}"
    rows = [json.loads(line) for line in
            (run_dir / "scores" / f"per_paper_{args.role}_key_a14.jsonl").read_text(encoding="utf-8").splitlines()]
    papers = {p["pmcid"]: p for p in load_papers(args.role, args.manifest)}
    out_dir = BENCH / "results" / f"A14_failures_{args.run}"
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"# Failure examples, run {args.run} (A14 3c)", "",
             "For each measure and tool: the paper with the worst score (ties: the lowest "
             "PMCID) and its worst item. Chosen by rule, not by eye.", ""]
    worst_rows = {(measure, tool): worst_row([r for r in rows if r["tool"] == tool], measure)
                  for measure in measures(rows) for tool in dict.fromkeys(r["tool"] for r in rows)}
    details = worst_items(worst_rows, papers, run_dir, out_dir, args.run)
    for measure in measures(rows):
        lines += [f"## {measure}", ""]
        for tool in dict.fromkeys(r["tool"] for r in rows):
            worst = worst_rows[(measure, tool)]
            if worst is None:
                continue
            paper = papers[worst["pmcid"]]
            detail = details[(measure, tool)]
            lines += [f"**{tool}**: {worst['pmcid']} ({paper.get('field', '')}), "
                      f"{measure} = {worst[measure]:.3f}", "", detail, ""]
    (BENCH / "results" / f"A14_failures_{args.run}.md").write_text("\n".join(lines), encoding="utf-8",
                                                                  newline="")
    print(f"written: results/A14_failures_{args.run}.md ({len(measures(rows))} measures)")
    return 0


# --- helpers (after the main function) ---------------------------------------

def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="a14")
    parser.add_argument("--manifest", default="MANIFEST_A14.tsv")
    parser.add_argument("--role", default="scored")
    return parser.parse_args()


def worst_items(worst_rows: dict, papers: dict, run_dir, out_dir, run) -> dict:
    """{(measure, tool): worst item}, worked out on all performance cores. All
    measures of one tool on one paper stay in one job: they may draw the same
    picture file, which two jobs must not write at the same time."""
    jobs: dict = {}
    for (measure, tool), worst in worst_rows.items():
        if worst is not None:
            jobs.setdefault((tool, worst["pmcid"]), []).append(measure)
    details = {}
    with ProcessPoolExecutor(max_workers=performance_slots()) as pool:
        running = [pool.submit(items_of_one_paper, names, tool, papers[pmcid], run_dir, out_dir, run)
                   for (tool, pmcid), names in jobs.items()]
        for job in running:
            details.update(job.result())
    return details


def items_of_one_paper(names: list[str], tool, paper, run_dir, out_dir, run) -> dict:
    return {(measure, tool): worst_item(measure, tool, paper, run_dir, out_dir, run)
            for measure in names}


def measures(rows: list[dict]) -> list[str]:
    names = [k for k in rows[0] if k not in ("tool", "pmcid", "role", "stratum") and k not in NOT_MEASURES]
    return [n for n in names if any(isinstance(r.get(n), (int, float)) and not isinstance(r.get(n), bool)
                                    for r in rows)]


def worst_row(rows: list[dict], measure: str):
    """The worst-scoring paper for this tool, ties to the lowest PMCID number."""
    scored = [r for r in rows if isinstance(r.get(measure), (int, float))
              and not isinstance(r.get(measure), bool)]
    if not scored:
        return None
    sign = -1 if measure in LOWER_IS_BETTER else 1
    return min(scored, key=lambda r: (sign * r[measure], int(r["pmcid"][3:])))


def worst_item(measure, tool, paper, run_dir, out_dir, run) -> str:
    """The worst item of one paper, as text or a drawn page; a plain note otherwise."""
    key = load_key(paper["pmcid"])
    common_path = run_dir / "common" / tool / f"{paper['pmcid']}.json"
    if not common_path.exists():
        return "_(no converted output)_"
    common = json.loads(common_path.read_text(encoding="utf-8"))
    body = common.get("body_paragraphs")
    if measure in ("body_coverage", "body_similarity", "body_paragraphs_intact") and body is not None:
        return worst_paragraph(key, body)
    if measure == "body_caption_leak" and body is not None:
        return leaked_caption(key, body)
    if measure == "body_furniture_per_10p" and body is not None:
        return furniture_found(paper, body)
    if measure == "figure_caption_similarity":
        return worst_caption(key, common)
    if measure in ("crop_iou", "crop_right"):
        return worst_crop(key, common, paper, tool, out_dir, run)
    return "_(no single item: see the per-paper scores)_"


def worst_paragraph(key, body) -> str:
    stream = build_stream(body)
    spans = align_paragraphs(key["body_paragraphs"], stream)
    span = min(spans, key=lambda s: (s.score, s.key_index))
    found = stream.text[span.start:span.end] if span.start >= 0 else "(not found)"
    return pair("key paragraph", key["body_paragraphs"][span.key_index],
                f"tool's best match (similarity {span.score:.2f})", found)


def leaked_caption(key, body) -> str:
    stream = build_stream(body)
    best = None
    for item in (key.get("figures") or []) + (key.get("tables") or []):
        opening = normalise_paragraph(item.get("caption") or "")[:100]
        if len(opening) >= 20:
            score = opening_similarity(opening, stream.text)
            if score >= CAPTION_SIMILARITY / 100 and (best is None or score > best[0]):
                best = (score, item.get("label") or item.get("id"), opening)
    if best is None:
        return "_(no caption leaked)_"
    return f"{best[1]}'s caption is in the body text (similarity {best[0]:.2f}): `{best[2]}`"


def furniture_found(paper, body) -> str:
    lines, _ = furniture_lines(BENCH / "corpus" / "cache" / f"{paper['version']}.pdf")
    text = without_digits(build_stream(body).text)
    counted = sorted(((text.count(line), line) for line in lines if line in text), reverse=True)
    if not counted:
        return "_(none found)_"
    return "; ".join(f"`{line}` x{n}" for n, line in counted[:3])


def worst_caption(key, common) -> str:
    from rapidfuzz.distance import Levenshtein
    by_number = {f["label_number"]: f for f in common.get("figures") or []}
    pairs = [(Levenshtein.normalized_similarity(normalise_paragraph(f.get("caption") or ""),
                                                normalise_paragraph(by_number[f["label_number"]].get("caption") or "")),
              f) for f in key.get("figures") or [] if f["label_number"] in by_number]
    if not pairs:
        return "_(no figure found)_"
    score, figure = min(pairs, key=lambda p: p[0])
    return pair(f"key caption, {figure.get('label')}", figure.get("caption") or "",
                f"tool's caption (similarity {score:.2f})", by_number[figure["label_number"]].get("caption") or "")


def worst_crop(key, common, paper, tool, out_dir, run) -> str:
    """The located figure with the lowest IoU, drawn: true box green, tool's crop red."""
    from harness.a11_measures import LOCATE_THRESHOLD, in_points, joint_box
    from harness.figure_locator import crop_iou
    boxes_path = BENCH / "outputs" / "key_boxes" / f"{paper['pmcid']}.json"
    if not boxes_path.exists():
        return "_(figures not located)_"
    boxes = json.loads(boxes_path.read_text(encoding="utf-8"))
    by_number = {f["label_number"]: f for f in common.get("figures") or []}
    worst = None
    for figure in key.get("figures") or []:
        found = (boxes.get("figures") or {}).get(figure["id"])
        if not found or found["score"] < LOCATE_THRESHOLD:
            continue
        crops = [in_points(c, boxes["page_sizes"]) for c in (by_number.get(figure["label_number"]) or {}).get("crops") or []]
        on_page = [b for p, b in crops if p == found["page_index"]]
        tool_box = joint_box(on_page) if on_page else None
        iou = crop_iou(tuple(found["box"]), tool_box) if tool_box else 0.0
        if worst is None or iou < worst[0]:
            worst = (iou, figure, found, tool_box)
    if worst is None:
        return "_(no located figure)_"
    iou, figure, found, tool_box = worst
    image = draw_page(paper, found["page_index"], found["box"], tool_box)
    name = f"{tool}_{paper['pmcid']}_{figure['label_number']}.png"
    image.save(out_dir / name)
    note = " (no crop on this page: only the true box is drawn)" if tool_box is None else ""
    return f"{figure.get('label')}: IoU {iou:.2f}{note}\n\n![{name}](A14_failures_{run}/{name})"


def draw_page(paper, page_index, true_box, tool_box):
    import pypdfium2 as pdfium
    from PIL import ImageDraw
    scale = 1.5
    pdf = pdfium.PdfDocument(str(BENCH / "corpus" / "cache" / f"{paper['version']}.pdf"))
    try:
        image = pdf[page_index].render(scale=scale).to_pil().convert("RGB")
    finally:
        pdf.close()
    draw = ImageDraw.Draw(image)
    draw.rectangle([v * scale for v in true_box], outline=(0, 160, 0), width=4)
    if tool_box:
        draw.rectangle([v * scale for v in tool_box], outline=(220, 0, 0), width=4)
    return image


def pair(left_title, left, right_title, right) -> str:
    return (f"- {left_title}: `{left[:EXCERPT].strip()}`\n"
            f"- {right_title}: `{right[:EXCERPT].strip()}`")


if __name__ == "__main__":
    sys.exit(main())
