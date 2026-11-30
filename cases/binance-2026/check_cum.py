# -*- coding: utf-8 -*-
import json, sys, calendar, time
from decimal import Decimal
sys.path.insert(0, '.')
from soltrace.model import Transfer, amount, utc
SEED = "AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU"; EZE = "Eze86Ngj2Ue4xKBbTHgXbhm22xnVF4aTxKrhUuVNDrrD"
SOL = "So11111111111111111111111111111111111111111"
d = json.load(open(sys.argv[1]))
T = [Transfer(*t) for t in d["transfers"]]
rows = sorted([t for t in T if t.mint == SOL and t.kind == "transfer" and t.frm == SEED and t.to != EZE], key=lambda t: (t.time, t.slot, t.tx_idx, t.ix_idx, t.inner_idx))
def ts(s): return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M"))
# forward cumulative on Nov 3
c = Decimal(0); marks = [100000, 130000, 137000, 140000, 170186]
for t in rows:
    if ts("2026-11-03 00:00") <= t.time < ts("2026-11-04 00:00"):
        c += amount(t)
        while marks and c >= marks[0]:
            print("Nov3 cumulative reaches", marks.pop(0), "at", utc(t.time)); 
# backward cumulative from Nov 4 09:07
c = Decimal(0); rec = set(); first = None
for t in reversed(rows):
    if t.time < ts("2026-11-04 09:07"):
        c += amount(t); rec.add(t.to)
        if c >= 725000 and first is None:
            first = t; print("725k reached going back at", utc(t.time), "recipients", len(rec)); 
for start in ["2026-11-03 12:00","2026-11-03 14:00","2026-11-03 16:00","2026-11-03 17:46","2026-11-04 00:00","2026-11-04 05:45"]:
    sel = [t for t in rows if ts(start) <= t.time < ts("2026-11-04 09:07")]
    print("from", start, "to 11-04 09:07:", len(sel), "tx", sum((amount(t) for t in sel), Decimal(0)), "SOL", len({t.to for t in sel}), "recipients")
