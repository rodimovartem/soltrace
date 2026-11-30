# -*- coding: utf-8 -*-
"""Seed wallet timeline vs published claims (Elliptic, Whale Alert, Lookonchain)."""
import json, sys, calendar, time
from collections import defaultdict
from decimal import Decimal
sys.path.insert(0, '.')
from soltrace.model import Transfer, amount, utc
SEED = "AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU"
SOL = "So11111111111111111111111111111111111111111"
d = json.load(open(sys.argv[1]))
T = [Transfer(*t) for t in d["transfers"]]
rows = sorted([t for t in T if t.mint == SOL and t.kind == "transfer" and SEED in (t.frm, t.to)], key=lambda t: (t.time, t.slot, t.tx_idx, t.ix_idx, t.inner_idx))
def ts(s): return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M"))
bal = Decimal(0); peak = (0, None); empty_at = None
inflow = defaultdict(lambda: [0, Decimal(0), None, None])
for t in rows:
    a = amount(t)
    if t.to == SEED:
        bal += a; k = t.frm
        x = inflow[k]; x[0] += 1; x[1] += a; x[2] = x[2] or t.time; x[3] = t.time
    else:
        bal -= a
    if bal > peak[0]: peak = (bal, t.time)
print("SOL rows", len(rows))
for k, x in inflow.items(): print("IN from", k, x[0], x[1], utc(x[2]), utc(x[3]))
print("peak balance", peak[0], utc(peak[1]))
def window(a, b, direction="out", exclude=()):
    sel = [t for t in rows if ts(a) <= t.time < ts(b) and ((t.frm == SEED) if direction == "out" else (t.to == SEED)) and (t.to if direction=="out" else t.frm) not in exclude]
    return len(sel), sum((amount(t) for t in sel), Decimal(0)), len({(t.to if direction=="out" else t.frm) for t in sel}), (utc(sel[0].time), utc(sel[-1].time)) if sel else None
EZE = "Eze86Ngj2Ue4xKBbTHgXbhm22xnVF4aTxKrhUuVNDrrD"
print("out to Eze86:", [(utc(t.time), str(amount(t)), t.sig) for t in rows if t.to == EZE])
print("in from Eze86:", [(utc(t.time), str(amount(t)), t.sig) for t in rows if t.frm == EZE])
print("Nov1 09:30-10:40 out", window("2026-11-01 09:30", "2026-11-01 10:40"))
print("Nov1 all out excl Eze", window("2026-11-01 00:00", "2026-11-02 00:00", exclude=(EZE,)))
print("Nov2 out", window("2026-11-02 00:00", "2026-11-03 00:00"))
print("Nov3 out", window("2026-11-03 00:00", "2026-11-04 00:00"))
print("before Nov3 08:40 out excl Eze", window("2026-10-29 00:00", "2026-11-03 08:40", exclude=(EZE,)))
print("Nov4 00:00-09:07 out", window("2026-11-04 00:00", "2026-11-04 09:07"))
print("Nov4 09:07-24:00 out", window("2026-11-04 09:07", "2026-11-05 00:00"))
print("after Nov5 out", window("2026-11-05 00:00", "2026-12-01 00:00"))
print("after Nov5 in", window("2026-11-05 00:00", "2026-12-01 00:00", "in"))
# running balance at checkpoints
for cp in ["2026-11-01 09:00","2026-11-01 12:00","2026-11-03 00:00","2026-11-04 00:00","2026-11-04 09:07","2026-11-04 12:00","2026-11-04 18:00","2026-11-05 00:00","2026-11-30 00:00"]:
    b = sum((amount(t) if t.to == SEED else -amount(t) for t in rows if t.time < ts(cp)), Decimal(0))
    print("balance before", cp, round(b, 4))
