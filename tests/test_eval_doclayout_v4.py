"""
The pure helpers of the V3-vs-V4 gate measurement script
(`eval/doclayout_v4/compare.py`), tested without any model or PDF.

For biology researchers: before trusting the numbers the script produces,
these tests pin down the small judgements it makes — what "the model found
the figure" means (IoU >= 0.5), what a stray panel does to "kept together",
how boxes from two lists are paired up greedily, and when two reading
orders count as the same. The module is loaded from its file path because
`eval/` is not an installed package.
"""
import importlib.util
from pathlib import Path

from PIL import Image

COMPARE_PY = Path(__file__).resolve().parents[1] / "eval" / "doclayout_v4" / "compare.py"


def _load_compare():
    """Load eval/doclayout_v4/compare.py as a module, by its path."""
    spec = importlib.util.spec_from_file_location("doclayout_compare", COMPARE_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare = _load_compare()


# ---------------------------------------------------------------------------
# IoU
# ---------------------------------------------------------------------------

def test_iou_identical_boxes_is_one():
    """The same box matches itself completely."""
    assert compare.iou((0, 0, 100, 100), (0, 0, 100, 100)) == 1.0


def test_iou_disjoint_boxes_is_zero():
    """Boxes that do not touch share nothing."""
    assert compare.iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0


def test_iou_half_overlap():
    """A box covering half of another: shared 50 over union 100 = 0.5,
    exactly the gate's 'found' cut-off."""
    value = compare.iou((0, 0, 10, 10), (0, 0, 5, 10))
    assert abs(value - 0.5) < 1e-9


def test_iou_above_and_below_the_found_threshold():
    """The gate's 0.5 cut separates a clear hit from a mere touch.

    A quarter of each box shared is below 0.5; nearly-all-overlap is above.
    """
    assert compare.iou((0, 0, 10, 10), (0, 5, 10, 15)) < 0.5  # quarter overlap
    assert compare.iou((0, 0, 10, 10), (0, 1, 10, 11)) > 0.5  # 9/11 overlap


# ---------------------------------------------------------------------------
# points -> pixels at 300 dpi
# ---------------------------------------------------------------------------

def test_points_to_pixels_at_300_dpi():
    """72 points (one inch) is 300 pixels at 300 dpi; halves follow."""
    assert compare.points_to_pixels((72, 72, 144, 288)) == (300, 300, 600, 1200)


def test_points_to_pixels_respects_other_dpi():
    """At 150 dpi the same inch is 150 pixels — the scale is not hard-coded."""
    assert compare.points_to_pixels((72, 0), dpi=150) == (150, 0)


# ---------------------------------------------------------------------------
# found and kept_together
# ---------------------------------------------------------------------------

def test_figure_found_needs_iou_at_least_half():
    """Found means one image box overlaps the key box with IoU >= 0.5."""
    key = (0, 0, 100, 100)
    assert compare.figure_found([(10, 10, 100, 100)], key) is True   # IoU ~0.69
    assert compare.figure_found([(0, 80, 100, 180)], key) is False   # IoU ~0.12
    assert compare.figure_found([], key) is False


def test_figure_kept_together_when_whole():
    """One box covering the figure: found, and nothing to split it."""
    key = (0, 0, 100, 100)
    assert compare.figure_kept_together([(0, 0, 100, 100)], key) is True


def test_figure_kept_together_fails_on_a_stray_panel_inside():
    """A panel the model boxed separately, sitting inside the key box,
    breaks "kept together" even though the figure was found."""
    key = (0, 0, 100, 100)
    boxes = [(0, 0, 100, 100),          # the finding
             (40, 40, 60, 60)]          # a stray panel fully inside the key box
    assert compare.figure_found(boxes, key) is True
    assert compare.figure_kept_together(boxes, key) is False


def test_figure_kept_together_survives_a_big_neighbour_clipping_the_edge():
    """A large neighbour overlapping less than HALF OF ITS OWN AREA inside
    the key box does not count as a stray panel."""
    key = (0, 0, 100, 100)
    found_box = (0, 0, 100, 100)
    # Own area 3000; only 100x50 = 500 lies inside the key box (< half).
    neighbour = (50, -50, 110, 10)
    boxes = [found_box, neighbour]
    assert compare.figure_found(boxes, key) is True
    assert compare.figure_kept_together(boxes, key) is True


def test_figure_kept_together_false_when_not_found():
    """No finding, no kept-together — even with tidy boxes around it."""
    key = (0, 0, 100, 100)
    assert compare.figure_kept_together([(200, 200, 300, 300)], key) is False


# ---------------------------------------------------------------------------
# count match
# ---------------------------------------------------------------------------

def test_count_matches_only_when_equal():
    """The gate asks for exact equality between detection count and key count."""
    assert compare.count_matches(2, 2) is True
    assert compare.count_matches(1, 2) is False
    assert compare.count_matches(3, 2) is False


# ---------------------------------------------------------------------------
# greedy matching
# ---------------------------------------------------------------------------

def test_greedy_match_pairs_best_overlap_first():
    """Each box is used once; the best overlaps are paired first.

    A0 matches B1 exactly (IoU 1.0) and also touches B0; the greedy order
    must take A0-B1, so A1 can only pair with B0.
    """
    boxes_a = [(0, 0, 100, 100), (5, 5, 105, 105)]
    boxes_b = [(10, 10, 110, 110), (0, 0, 100, 100)]
    pairs = compare.greedy_match(boxes_a, boxes_b)
    assert (0, 1, compare.iou(boxes_a[0], boxes_b[1])) in pairs
    assert (1, 0, compare.iou(boxes_a[1], boxes_b[0])) in pairs
    assert len(pairs) == 2


def test_greedy_match_drops_low_overlap_pairs():
    """Boxes that barely touch are not a match: threshold is respected."""
    boxes_a = [(0, 0, 100, 100)]
    boxes_b = [(0, 90, 100, 190)]  # IoU = 100/1900 ≈ 0.05, below 0.5
    assert compare.greedy_match(boxes_a, boxes_b) == []


def test_greedy_match_empty_lists():
    """Nothing to match, nothing to report."""
    assert compare.greedy_match([], []) == []


# ---------------------------------------------------------------------------
# order agreement
# ---------------------------------------------------------------------------

def test_orders_agree_when_same_order():
    """Matched boxes listed in the same relative order in both models."""
    pairs = [(0, 0, 0.9), (1, 1, 0.8), (2, 2, 0.7)]
    assert compare.orders_agree(pairs) is True


def test_orders_agree_false_on_a_swapped_pair():
    """Two boxes that the models read in opposite directions disagree."""
    pairs = [(0, 1, 0.9), (1, 0, 0.8)]
    assert compare.orders_agree(pairs) is False


def test_orders_agree_true_with_one_pair():
    """A single matched pair has no order to disagree about."""
    assert compare.orders_agree([(0, 0, 0.9)]) is True
    assert compare.orders_agree([]) is True


def test_orders_agree_ignores_gaps_in_the_lists():
    """Unmatched boxes between matched ones do not disturb the order."""
    pairs = [(0, 0, 0.9), (2, 3, 0.8)]  # V3 index 1 matched nothing
    assert compare.orders_agree(pairs) is True


# ---------------------------------------------------------------------------
# falseboxes: disputed selection (gate amendment A1, mark L3b)
# ---------------------------------------------------------------------------

def test_disputed_paired_boxes_drop_out():
    """A box the other model also found at IoU >= 0.5 is not disputed."""
    box = (0, 0, 100, 100)
    disputed, settled = compare.find_disputed_boxes(
        [("image", box, 0.9)], [("image", box, 0.8)])
    assert disputed == []
    assert settled == 0


def test_disputed_pairing_uses_each_models_own_index():
    """Paired boxes drop out for BOTH models when their list positions differ.

    V3 lists boxes A, B; V4 lists C (its own), then B, then A. The pairs are
    V3#0-V4#2 and V3#1-V4#1, so only V4's C (index 0) is disputed. A bug that
    read V3's index for V4 would wrongly dispute V4's B or A instead.
    """
    box_a = (0, 0, 100, 100)
    box_b = (200, 200, 300, 300)
    box_c = (500, 500, 600, 600)
    v3 = [("image", box_a, 0.9), ("image", box_b, 0.9)]
    v4 = [("image", box_c, 0.7), ("image", box_b, 0.8), ("image", box_a, 0.8)]
    disputed, settled = compare.find_disputed_boxes(v3, v4)
    assert disputed == [("v4", "image", box_c, 0.7)]
    assert settled == 0


def test_judgement_template_is_fresh_and_backs_up_old_judgements(
        tmp_path, monkeypatch):
    """A re-run writes all-null judgements (ids are positions, so old values
    could land on other boxes) and first backs up a file holding any."""
    import json

    monkeypatch.setattr(compare, "RESULTS_DIR", tmp_path)
    path = tmp_path / "L3b_judgements.json"
    path.write_text(json.dumps({"boxes": {"d0001": "real"}}), encoding="utf-8")
    compare._write_falsebox_judgements(["d0001", "d0002"])
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "boxes": {"d0001": None, "d0002": None}}
    backups = list(tmp_path.glob("L3b_judgements.*.bak.json"))
    assert len(backups) == 1
    assert json.loads(backups[0].read_text(encoding="utf-8"))["boxes"] == {
        "d0001": "real"}


def test_disputed_partner_with_other_label_stays_disputed():
    """Pairing happens only WITHIN a label: a V3 image box overlapping a
    V4 table box at IoU >= 0.5 is still disputed (and so is the V4 table,
    which has no V3 table partner either)."""
    box = (0, 0, 100, 100)
    disputed, settled = compare.find_disputed_boxes(
        [("image", box, 0.9)], [("table", box, 0.8)])
    assert disputed == [("v3", "image", box, 0.9), ("v4", "table", box, 0.8)]
    assert settled == 0


def test_key_settles_image_box_above_half_its_own_area():
    """The key-settled rule, at the boundary of 'more than half':
    0.49 of the box's own area inside the key box leaves it disputed,
    0.51 settles it. Table boxes are never settled by the key."""
    box = (0, 0, 100, 100)  # own area 10000; key boxes below hold 4900 / 5100
    disputed, settled = compare.find_disputed_boxes(
        [("image", box, 0.9)], [], key_boxes=[(0, 0, 100, 49)])
    assert len(disputed) == 1 and settled == 0
    disputed, settled = compare.find_disputed_boxes(
        [("image", box, 0.9)], [], key_boxes=[(0, 0, 100, 51)])
    assert disputed == [] and settled == 1
    disputed, settled = compare.find_disputed_boxes(
        [("table", box, 0.9)], [], key_boxes=[(0, 0, 100, 100)])
    assert len(disputed) == 1 and settled == 0


def test_disputed_order_is_model_then_label():
    """Ids follow paper/page/model order: within a page, v3 before v4 and
    image before table — the order find_disputed_boxes must list them in."""
    disputed, _settled = compare.find_disputed_boxes(
        [("image", (0, 0, 10, 10), 0.9),    # paired with v4 -> drops out
         ("image", (20, 20, 30, 30), 0.9),  # v3 image, unpaired
         ("table", (40, 40, 50, 50), 0.9)], # v3 table, unpaired
        [("image", (0, 0, 10, 10), 0.8),
         ("image", (60, 60, 70, 70), 0.8)])  # v4 image, unpaired
    assert [(model, label, box) for model, label, box, _score in disputed] == [
        ("v3", "image", (20, 20, 30, 30)),
        ("v3", "table", (40, 40, 50, 50)),
        ("v4", "image", (60, 60, 70, 70))]


# ---------------------------------------------------------------------------
# falseboxes: crop, tile and sheet (pure PIL functions)
# ---------------------------------------------------------------------------

def test_crop_disputed_box_margin_and_outline():
    """The crop keeps a 15% margin of the box's own size on every side and
    outlines the box in its label's colour (red = image)."""
    page = Image.new("RGB", (400, 400), "white")
    crop = compare.crop_disputed_box(page, (100, 100, 200, 200), "image")
    assert crop.size == (130, 130)  # 100 + 2 * 15% of 100
    # The outline sits at (15, 15) inside the crop (the box's top-left corner).
    assert crop.getpixel((15, 15)) == (255, 0, 0)


def test_crop_disputed_box_clamps_at_the_page_edge():
    """A box touching the page edge loses that side of the margin: the crop
    never reaches outside the page (no black padding from an over-crop)."""
    page = Image.new("RGB", (200, 200), "white")
    crop = compare.crop_disputed_box(page, (0, 0, 100, 100), "table")
    assert crop.size == (115, 115)  # margin clipped at x=0/y=0, +15 at x1/y1
    assert crop.getpixel((0, 0)) == (0, 0, 255)  # table outline: blue


def test_scale_to_tile_keeps_aspect_on_white_background():
    """A wide crop shrinks to fit the tile width, centred, white above/below."""
    crop = Image.new("RGB", (600, 300), "black")
    tile = compare.scale_to_tile(crop)
    assert tile.size == (300, 300)
    assert tile.getpixel((150, 10)) == (255, 255, 255)   # white margin
    assert tile.getpixel((150, 150)) == (0, 0, 0)        # the crop itself


def test_make_sheet_is_1200x1280_with_16_tiles():
    """A full sheet: 4x4 tiles of 300x300 plus a 20 px text row each."""
    tiles = [(Image.new("RGB", (300, 300), "white"), f"d{i + 1:04d} v3 image")
             for i in range(16)]
    sheet = compare.make_sheet(tiles)
    assert sheet.size == (1200, 1280)


def test_seventeenth_tile_starts_sheet_two():
    """16 tiles fill sheet 1; the 17th starts sheet 2."""
    tiles = [(i, f"d{i + 1:04d}") for i in range(17)]
    chunks = compare.sheet_chunks(tiles)
    assert [len(chunk) for chunk in chunks] == [16, 1]
    assert chunks[1][0][0] == 16  # the 17th tile (0-based index 16) alone