#!/usr/bin/env python
"""
Draw U3 and the CC order of v6.12.0's second unseen step
(eval/unseen_fixes/GATE.md, section 3).

For biology researchers: this replays A11's seeded walk and every later draw
paper for paper (A11, T38b, T38d, T37c and U1, in the order they were made),
then takes:
- U3: the next 20 papers (role `unseen_v612b`), read by Prajnya ON and OFF;
- CC: the next 200 papers in walk order (role `cc_v612b`), the cut-code scan
  set. They are downloaded and scanned ON THE CPU one at a time, in this
  order, until 10 wrong cut-code groups are found; nothing else reads them.
Nobody chooses them, and they have not been looked at.

Writes benchmark/corpus/MANIFEST_UNSEEN_V612B.tsv and MANIFEST_CC_V612B.tsv.
Later benchmark draws exclude U3 and every CC paper actually walked.

Run (from src/v6):  python benchmark/corpus_tools/draw_unseen_v612b.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest_a11 as a11  # noqa: E402
import draw_confirm_t38b as t38b  # noqa: E402
import draw_confirm_t38d as t38d  # noqa: E402
import draw_unseen_v612 as u1  # noqa: E402
from subject_tree import SubjectTree  # noqa: E402

DRAWS = (("U3", 20, "unseen_v612b", a11.CORPUS_DIR / "MANIFEST_UNSEEN_V612B.tsv"),
         ("CC", 200, "cc_v612b", a11.CORPUS_DIR / "MANIFEST_CC_V612B.tsv"))
#: Every earlier draw of the walk, in the order it was made: U1 came last.
EARLIER = u1.EARLIER + ((u1.OUT, u1.ROLE),)


def main() -> int:
    """Replay A11 and every later draw; draw U3 and CC only if all match."""
    a11.TREE = SubjectTree()
    published = t38b.read_manifest(a11.CORPUS_DIR / "MANIFEST_A11.tsv")
    # The replayed papers are not exclusions, or the replay would skip them.
    replayed = [a11.CORPUS_DIR / "MANIFEST_A11.tsv"] + [m for m, _ in EARLIER]
    if "--extend-cc" in sys.argv:        # U3 and CC's first 24 are replayed too
        replayed += [out for _, _, _, out in DRAWS]
    replayed_dois = {row["doi"] for manifest in replayed
                     for row in t38b.read_manifest(manifest)}
    excluded = a11.exclusions() - replayed_dois
    walkers, replayed = t38b.replay_a11(excluded)
    if [p.pmcid for p in replayed] != [row["pmcid"] for row in published]:
        print("STOP: the replay does not reproduce MANIFEST_A11.tsv; nothing drawn.")
        return 1
    row = sum(1 for p in replayed if p.role == "pilot")
    for manifest, role in EARLIER:
        expected = [r["pmcid"] for r in t38b.read_manifest(manifest)]
        previous, row = t38d.next_in_turn(walkers, len(expected), start_row=row, role=role)
        if [p.pmcid for p in previous] != expected:
            print(f"STOP: the replay does not reproduce {manifest.name}; nothing drawn.")
            return 1
        print(f"replay reproduces {manifest.name} ({len(previous)})")
    if "--extend-cc" in sys.argv:
        return extend_cc(walkers, row)
    for name, count, role, out in DRAWS:
        drawn, row = t38d.next_in_turn(walkers, count, start_row=row, role=role)
        t38b.OUT = out                   # write_manifest writes to t38b.OUT
        t38b.write_manifest(drawn)
        print(f"{name}: {len(drawn)} papers drawn -> {out.name}")
    return 0


# --- helpers (after the main function) ---------------------------------------

def extend_cc(walkers, row) -> int:
    """
    CC to its full 200 (eval/unseen_fixes/GATE.md, Amendment 2).

    `next_in_turn` gives up after 24 tries, which cut the first CC draw at 24
    papers. Here U3 and those 24 are replayed and checked paper for paper,
    then `next_in_turn` is called again from the row it stopped at, until
    200 papers or a call that finds none: the order an uncapped walk gives.
    """
    (_, u3_count, u3_role, u3_out), (_, cc_count, cc_role, cc_out) = DRAWS
    for count, role, out in ((u3_count, u3_role, u3_out), (None, cc_role, cc_out)):
        expected = [r["pmcid"] for r in t38b.read_manifest(out)]
        drawn, row = t38d.next_in_turn(walkers, len(expected), start_row=row, role=role)
        if [p.pmcid for p in drawn] != expected:
            print(f"STOP: the replay does not reproduce {out.name}; nothing written.")
            return 1
        print(f"replay reproduces {out.name} ({len(drawn)})")
    cc = drawn
    # In steps (`--extend-cc 54`): the walk is slow (most candidates fail the
    # field rule), and it stops once CC holds 10 wrong groups. Same order.
    flag = sys.argv.index("--extend-cc")
    target = min(cc_count, int(sys.argv[flag + 1]) if len(sys.argv) > flag + 1 else cc_count)
    while len(cc) < target:
        more, row = t38d.next_in_turn(walkers, target - len(cc), start_row=row, role=cc_role)
        if not more:
            break
        cc.extend(more)
    t38b.OUT = cc_out
    t38b.write_manifest(cc)
    print(f"CC: {len(cc)} papers -> {cc_out.name} (the first {len(expected)} unchanged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
