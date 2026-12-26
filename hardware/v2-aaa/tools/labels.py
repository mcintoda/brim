#!/usr/bin/env python3
"""Back silkscreen of the v2 AAA board: which way round each cell goes, and the board name. Idempotent."""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402

# text, x, y (from the front, mm from the top-left corner), height
LABELS = [("+", 13.4, 48.6, 3.0), ("-", 13.4, 88.4, 3.0), ("-", 24.6, 48.6, 3.0), ("+", 24.6, 88.4, 3.0),
          ("LITHIUM AAA", 13.4, 82.5, 1.0), ("LITHIUM AAA", 24.6, 82.5, 1.0), ("1.5V FR03 ONLY", 13.4, 84.5, 0.8), ("1.5V FR03 ONLY", 24.6, 84.5, 0.8),
          ("brim v2 AAA rev A", 19.0, 36.0, 1.0), ("BAT", 8.67, 29.4, 0.8)]

b = pcbnew.LoadBoard(B.PCB)
names = {t for t, *_ in LABELS}
for d in list(b.GetDrawings()):
    if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.B_SilkS and d.GetText() in names:
        b.Delete(d)
for s, x, y, h in LABELS:
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s); t.SetLayer(pcbnew.B_SilkS); t.SetMirrored(True); t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(h), pcbnew.FromMM(h))); t.SetTextThickness(pcbnew.FromMM(max(0.15, h * 0.15)))
    t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(100 + x), pcbnew.FromMM(50 + y)))
    b.Add(t)
b.Save(B.PCB)
print("cell polarity and board name on the back silkscreen")
