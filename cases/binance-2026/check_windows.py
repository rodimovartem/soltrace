# -*- coding: utf-8 -*-
import json, sys, calendar, time
from decimal import Decimal
sys.path.insert(0, '.')
from soltrace.model import Transfer, amount, utc
SEED = "AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU"; EZE = "Eze86Ngj2Ue4xKBbTHgXbhm22xnVF4aTxKrhUuVNDrrD"
SOL = "So11111111111111111111111111111111111111111"
d = json.load(open(sys.argv[1])); nodes = d["nodes"]
T = [Transfer(*t) for t in d["transfers"]]
rows = sorted([t for t in T if t.mint == SOL and t.kind == "transfer" and SEED in (t.frm, t.to)], key=lambda t: (t.time, t.slot, t.tx_idx, t.ix_idx, t.inner_idx))
def ts(s): return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M:%S"))
def out(a, b, exclude=(EZE,)):
    sel = [t for t in rows if ts(a) <= t.time < ts(b) and t.frm == SEED and t.to not in exclude]
    rec = {}
    for t in sel: rec.setdefault(t.to, t.time)
    return sel, rec
for a, b in [("2026-11-01 00:00:00","2026-11-01 12:00:00"),("2026-11-03 00:00:00","2026-11-03 17:46:44"),("2026-11-03 00:00:00","2026-11-04 00:00:00"),("2026-11-03 17:46:44","2026-11-04 09:07:00"),("2026-11-04 05:45:00","2026-11-04 09:07:00"),("2026-11-04 00:00:00","2026-11-04 09:07:00")]:
    sel, rec = out(a, b)
    new = 0
    for r, t0 in rec.items():
        fa = (nodes.get(r) or {}).get("first_activity")
        if fa is not None and fa >= t0 - 3600*24: new += 1
    print(a, "->", b, "transfers", len(sel), "SOL", sum((amount(t) for t in sel), Decimal(0)), "recipients", len(rec), "of them first activity within 24h before receipt:", new, "| first", utc(sel[0].time) if sel else None, "last", utc(sel[-1].time) if sel else None)
print("Nov 1 detail:")
for t in rows:
    if ts("2026-11-01 00:00:00") <= t.time < ts("2026-11-01 23:59:59") and t.frm == SEED:
        print(" ", utc(t.time), amount(t), t.to, t.sig[:12])
