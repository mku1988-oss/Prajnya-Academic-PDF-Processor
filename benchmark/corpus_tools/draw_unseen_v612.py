#!/usr/bin/env python
"""
Draw U1 of v6.12.0's unseen-paper round: the next 20 eligible papers of
A11's own seeded walk after every earlier draw (eval/unseen_round/GATE.md;
the set the cut-code gate fixed, eval/wrong_chars/GATE.md section 4).

For biology researchers: this replays A11's walk (checked against
MANIFEST_A11.tsv), then T38b's, T38d's and T37c's draws, in the order they
were made (T37c came AFTER T38d, on 2026-11-26), and only if all four
reproduce paper for paper takes the next 20 the same way. Nobody chooses
them, and they have not been looked at.

Writes benchmark/corpus/MANIFEST_UNSEEN_V612.tsv (role `unseen_v612`), which
every later benchmark draw must exclude (PROTOCOL exclusion rule).

Run (from src/v6):  python benchmark/corpus_tools/draw_unseen_v612.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest_a11 as a11  # noqa: E402
import draw_confirm_t37c as t37c  # noqa: E402
import draw_confirm_t38b as t38b  # noqa: E402
import draw_confirm_t38d as t38d  # noqa: E402
from subject_tree import SubjectTree  # noqa: E402

UNSEEN = 20
ROLE = "unseen_v612"
OUT = a11.CORPUS_DIR / "MANIFEST_UNSEEN_V612.tsv"
#: Every earlier draw of the walk, in the order it was made, with its role.
EARLIER = ((t38b.OUT, t38b.ROLE), (t38d.OUT, t38d.ROLE), (t37c.OUT, t37c.ROLE))


def main() -> int:
    """Replay A11 and every later draw; draw the next 20 only if all match."""
    a11.TREE = SubjectTree()
    published = t38b.read_manifest(a11.CORPUS_DIR / "MANIFEST_A11.tsv")
    # The papers being REPLAYED are not exclusions, or the replay would skip
    # them (as in draw_confirm_t37c.py); every other exclusion stays.
    replayed_dois = {row["doi"] for manifest in
                     [a11.CORPUS_DIR / "MANIFEST_A11.tsv"] + [m for m, _ in EARLIER]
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
            print("  replay   ", [p.pmcid for p in previous])
            print("  published", expected)
            return 1
        print(f"replay reproduces {manifest.name} ({len(previous)})")
    unseen, _ = t38d.next_in_turn(walkers, UNSEEN, start_row=row, role=ROLE)
    t38b.OUT = OUT                       # write_manifest writes to t38b.OUT
    t38b.write_manifest(unseen)
    for paper in unseen:
        print(f"{paper.pmcid:12s} {paper.field:24s} {paper.journal:26s} {paper.pages:3d} pages")
    print(f"{len(unseen)} papers drawn -> {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
