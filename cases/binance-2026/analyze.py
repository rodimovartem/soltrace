# -*- coding: utf-8 -*-
"""All figures used in the case report, computed from the saved trace.

python3 cases/binance-2026/analyze.py <trace.json> <elliptic_solana.txt> <out facts.json>

Nothing in the report is typed by hand: numbers come from facts.json.
"""
import calendar
import json
import os
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from soltrace import flags as F  # noqa: E402
from soltrace.helius import SOL_MINT, USDC_MINT, USDT_MINT, SYSTEM_PROGRAM  # noqa: E402
from soltrace.model import ASSETS, Transfer, amount, utc  # noqa: E402

SEED = "AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU"      # FBI alert, 31.10.2026
VICTIM = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"    # Binance Hot Wallet 2 (Helius/Orb label)
EZE = "Eze86Ngj2Ue4xKBbTHgXbhm22xnVF4aTxKrhUuVNDrrD"
HVX = "HVxuFQK7u3357o4XNiyqsuZ1bkxGFNFycWRm3Hk6VS7"       # Onchain Lens screenshot, 03.11.2026
RELAY_SIGNER = "77dMUjUGPAvjmh8V7aWrqJhbmFygXRspxsr9eTmZy5Mg"  # Lookonchain screenshot, 01.11.2026


def ts(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M:%S"))


class View:
    """Read-only stand-in for Tracer built from trace.json (same methods flags.py needs)."""

    def __init__(self, data):
        from soltrace.trace import Tracer
        self.d = data
        self.nodes = data["nodes"]
        self.labels = data["labels"]
        self.accounts = data["accounts"]
        self.program_labels = data["program_labels"]
        self.seeds = data["seeds"]
        self.transfers = {}
        self.by_addr = defaultdict(set)
        for i, t in enumerate(Transfer(*x) for x in data["transfers"]):
            self.transfers[i] = t
            if t.frm:
                self.by_addr[t.frm].add(i)
            if t.to:
                self.by_addr[t.to].add(i)
        args = data["meta"]["args"]
        self.thr = {SOL_MINT: Decimal(args["min_sol"]), USDC_MINT: Decimal(args["min_usd"]),
                    USDT_MINT: Decimal(args["min_usd"])}
        self.stop = set(args.get("stop") or [])
        self._entry = None
        # borrow the classification and aggregate methods
        for name in ("kind", "label", "expandable", "_tracked", "rows_of", "swaps", "source_share", "edges",
                     "entry_times", "entry_time", "from_traced"):
            setattr(self, name, getattr(Tracer, name).__get__(self))


GROUPS = [  # (group id, test on label text and category); first match wins
    ("hub", lambda lab, cat: lab == "hub wallet"),
    ("mixer", lambda lab, cat: "privacy cash" in lab),
    ("lending", lambda lab, cat: "lend" in lab or cat in ("Borrow Lend",)),
    ("bridge", lambda lab, cat: cat in ("Cross-chain Bridge", "Bridge")),
    ("exchange", lambda lab, cat: cat == "Centralized Exchange"),
    ("market_maker", lambda lab, cat: cat in ("Trading Firm", "Market Maker")),
    ("dex", lambda lab, cat: cat in ("Market", "Swap", "Aggregator", "Proprietary AMM")
     or any(w in lab for w in ("aggregator", "amm", "market", "raydium", "orca", "meteora", "jupiter"))),
    ("token_account", lambda lab, cat: lab == "account of token program"),
    ("wallet_beyond", lambda lab, cat: lab == "unlabelled wallet"),
    ("other_program", lambda lab, cat: lab.startswith("account of program")),
    ("other_service", lambda lab, cat: True),
]


def group_of(v, a):
    if (v.nodes.get(a) or {}).get("hub"):
        return "hub"
    if v.kind(a) == "wallet" and not v.label(a):
        return "wallet_beyond"
    lab = (v.label(a) or "").lower()
    ident = v.labels.get(a)
    cat = (ident or {}).get("category")
    if not cat:
        acc = v.accounts.get(a) or {}
        pl = v.program_labels.get(acc.get("owner")) if acc.get("owner") else None
        cat = (pl or {}).get("category")
    for gid, test in GROUPS:
        if test(lab, cat):
            return gid
    return "other_service"


def dec(x):
    return str(x.quantize(Decimal("0.000000001")).normalize()) if isinstance(x, Decimal) else x


def main(trace_path, elliptic_path, out_path):
    data = json.load(open(trace_path, encoding="utf-8"))
    v = View(data)
    facts = {"meta": data["meta"]}
    sol_rows = lambda a: sorted([t for t in v.rows_of(a) if t.mint == SOL_MINT and t.kind == "transfer"],
                                key=lambda t: (t.time, t.slot, t.tx_idx or 0, t.ix_idx or 0, t.inner_idx or 0))
    seed = sol_rows(SEED)

    # A. theft inflow
    inflow = [t for t in seed if t.frm == VICTIM]
    facts["theft"] = {"count": len(inflow), "total_sol": dec(sum((amount(t) for t in inflow), Decimal(0))),
                      "first": utc(inflow[0].time), "last": utc(inflow[-1].time),
                      "rows": [[utc(t.time), dec(amount(t)), t.sig] for t in inflow],
                      "victim_label": (v.labels.get(VICTIM) or {}).get("name")}

    # B. seed timeline
    def out_window(a, b, exclude=(EZE,)):
        sel = [t for t in seed if ts(a) <= t.time < ts(b) and t.frm == SEED and t.to not in exclude]
        return {"from": a, "to": b, "transfers": len(sel), "sol": dec(sum((amount(t) for t in sel), Decimal(0))),
                "recipients": len({t.to for t in sel}),
                "first": utc(sel[0].time) if sel else None, "last": utc(sel[-1].time) if sel else None}
    facts["to_eze"] = [[utc(t.time), dec(amount(t)), t.sig] for t in seed if t.to == EZE]
    facts["from_eze"] = [[utc(t.time), dec(amount(t)), t.sig] for t in seed if t.frm == EZE]
    facts["lookonchain_hour"] = out_window("2026-11-01 09:35:19", "2026-11-01 10:35:19", exclude=())
    # Elliptic: "on November 3 about 137,000 SOL left"; "early on November 4 ... about 725,000 SOL to 77 new wallets by 09:07 UTC"
    c, cut = Decimal(0), None
    for t in seed:
        if ts("2026-11-03 00:00:00") <= t.time < ts("2026-11-04 00:00:00") and t.frm == SEED and t.to != EZE:
            c += amount(t)
            if c >= 137000 and cut is None:
                cut = t
    facts["nov3_reaches_137k_at"] = utc(cut.time)
    facts["w_nov3_day"] = out_window("2026-11-03 00:00:00", "2026-11-04 00:00:00")
    facts["w_nov3_to_return"] = out_window("2026-11-03 00:00:00", "2026-11-03 17:46:44")
    facts["w_nov3_to_cut"] = out_window("2026-11-03 00:00:00", utc(cut.time + 1))
    facts["w_cut_to_0907"] = out_window(utc(cut.time + 1), "2026-11-04 09:07:00")
    facts["w_nov3_to_0907"] = out_window("2026-11-03 00:00:00", "2026-11-04 09:07:00")
    facts["w_nov4_to_0907"] = out_window("2026-11-04 00:00:00", "2026-11-04 09:07:00")
    # new wallets among recipients of the cut->09:07 window
    rec_t0 = {}
    for t in seed:
        if cut.time < t.time < ts("2026-11-04 09:07:00") and t.frm == SEED and t.to != EZE:
            rec_t0.setdefault(t.to, t.time)
    facts["w_cut_to_0907"]["new_within_24h"] = sum(
        1 for r, t0 in rec_t0.items() if (v.nodes.get(r) or {}).get("first_activity") is not None
        and v.nodes[r]["first_activity"] >= t0 - 86400)
    facts["w_cut_to_0907"]["recipients_with_first_activity"] = sum(
        1 for r in rec_t0 if (v.nodes.get(r) or {}).get("first_activity") is not None)
    bal, last_out = Decimal(0), None
    for t in seed:
        bal += amount(t) if t.to == SEED else -amount(t)
        if t.frm == SEED and amount(t) >= 1:
            last_out = t
    facts["seed_last_big_out"] = [utc(last_out.time), dec(amount(last_out)), last_out.sig]
    # first moment on 4 Nov when the seed balance (by transfers) fell below 1 SOL, and inflows of 1 SOL+ after it
    bal4, empty_at = Decimal(0), None
    for t in seed:
        bal4 += amount(t) if t.to == SEED else -amount(t)
        if empty_at is None and t.time >= ts("2026-11-04 00:00:00") and bal4 < 1:
            empty_at = t
    facts["seed_empty"] = {"at": utc(empty_at.time), "balance": dec(sum((amount(t) if t.to == SEED else -amount(t)
                                                                         for t in seed if t.time <= empty_at.time), Decimal(0))),
                           "inflows_after": [[utc(t.time), dec(amount(t)), t.frm, t.sig] for t in seed
                                             if t.time > empty_at.time and t.to == SEED and amount(t) >= 1]}
    facts["seed_balance_by_transfers"] = dec(bal)
    facts["seed_balance_before"] = {}
    for cp in ["2026-11-01 09:00:00", "2026-11-04 00:00:00", "2026-11-04 12:00:00", "2026-11-05 00:00:00",
               "2026-11-30 00:00:00"]:
        facts["seed_balance_before"][cp] = dec(sum((amount(t) if t.to == SEED else -amount(t)
                                                    for t in seed if t.time < ts(cp)), Decimal(0)))
    facts["seed_sol_total_out"] = dec(sum((amount(t) for t in seed if t.frm == SEED), Decimal(0)))
    facts["seed_sol_total_in"] = dec(sum((amount(t) for t in seed if t.to == SEED), Decimal(0)))

    # C. layers
    layers = Counter(n["depth"] for n in v.nodes.values())
    expanded = [a for a, n in v.nodes.items() if n.get("expanded")]
    # hub wallets (more than Tracer.hub_senders distinct senders) are end points of the analysis:
    # their own transfers and swaps mix in other people's funds
    hubs = [a for a in expanded if v.nodes[a].get("hub")]
    core = [a for a in expanded if a not in hubs]
    # activity of a wallet before it first received traced funds is not counted (Tracer.entry_times);
    # wallets reached only by transfers made before their sender held traced funds drop out
    entry = {a: v.entry_time(a) for a in core}
    no_entry = [a for a in core if entry[a] is None]
    core = [a for a in core if entry[a] is not None]
    core_set = set(core)
    after = lambda a, t: t.time >= entry[a]
    wallets = [a for a in core if a not in v.seeds]
    facts["nodes"] = {"total": len(v.nodes), "by_depth": dict(layers), "expanded": len(expanded),
                      "core_wallets": len(wallets), "no_entry": no_entry,
                      "core_by_depth": dict(Counter(v.nodes[a]["depth"] for a in wallets)),
                      "incomplete": [a for a in expanded if not v.nodes[a].get("complete")],
                      "incomplete_core": [a for a in core if not v.nodes[a].get("complete")],
                      "hubs": hubs,
                      "hub_info": [{"address": a, "depth": v.nodes[a]["depth"], "senders": v.nodes[a].get("senders"),
                                    "complete": bool(v.nodes[a].get("complete")),
                                    "first_activity": utc(v.nodes[a]["first_activity"]) if v.nodes[a].get("first_activity") else None,
                                    "source_share": dec(v.source_share(a)) if v.source_share(a) is not None else None}
                                   for a in hubs],
                      "kinds": dict(Counter(v.kind(a) for a in v.nodes))}
    fresh = [a for a in wallets if v.nodes[a].get("first_activity") is not None
             and v.nodes[a]["first_activity"] >= ts("2026-10-29 20:05:00")]
    facts["fresh_expanded"] = {"count": len(fresh), "of": len(wallets)}
    shares = [v.source_share(a) for a in wallets]
    shares = [s for s in shares if s is not None]
    facts["source_share"] = {"wallets": len(shares), "min": dec(min(shares)) if shares else None,
                             "ge_99pct": sum(1 for s in shares if s >= Decimal("0.99"))}

    # D. where value left the traced wallets: outflows from core wallets to addresses outside the core
    # (services, hub wallets, wallets beyond the threshold or the depth)
    cat = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    by_label = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    for a in core:
        for t in v.rows_of(a):
            if t.frm != a or t.mint not in ASSETS or t.kind != "transfer" or not t.to or not after(a, t):
                continue
            if t.to in core_set:
                continue
            k = "hub" if t.to in hubs else v.kind(t.to)
            lab = "hub wallet " + t.to if k == "hub" else (v.label(t.to) or ("unlabelled wallet" if k == "wallet" else k))
            cat[ASSETS[t.mint]][k][0] += 1
            cat[ASSETS[t.mint]][k][1] += amount(t)
            by_label[ASSETS[t.mint]][lab][0] += 1
            by_label[ASSETS[t.mint]][lab][1] += amount(t)
    facts["exits_by_kind"] = {m: {k: [c, dec(s)] for k, (c, s) in d.items()} for m, d in cat.items()}
    grp = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    grp_labels = defaultdict(set)
    for a in core:
        for t in v.rows_of(a):
            if t.frm != a or t.mint not in ASSETS or t.kind != "transfer" or not t.to or not after(a, t):
                continue
            if t.to in core_set:
                continue
            g = group_of(v, t.to)
            grp[g][ASSETS[t.mint]][0] += 1
            grp[g][ASSETS[t.mint]][1] += amount(t)
            grp_labels[g].add(t.to if g == "hub" else (v.label(t.to) or "unlabelled wallet"))
    facts["exits_by_group"] = {g: {m: [c, dec(x)] for m, (c, x) in d.items()} for g, d in grp.items()}
    # SOL exits made inside a swap transaction of the sender (the recipient was the other side of a swap)
    in_sw = defaultdict(lambda: [0, Decimal(0), 0, Decimal(0)])
    for a in core:
        sw_sigs = {sig for sig, t0, o, i in v.swaps(a) if t0 >= entry[a]}
        for t in v.rows_of(a):
            if t.frm != a or t.mint != SOL_MINT or t.kind != "transfer" or not t.to or not after(a, t) \
                    or t.to in core_set:
                continue
            r = in_sw[group_of(v, t.to)]
            r[0] += 1
            r[1] += amount(t)
            if t.sig in sw_sigs:
                r[2] += 1
                r[3] += amount(t)
    facts["sol_exits_in_swaps"] = {g: {"transfers": r[0], "sol": dec(r[1]), "in_swaps": r[2], "sol_in_swaps": dec(r[3])}
                                   for g, r in in_sw.items()}
    facts["group_labels"] = {g: sorted(x) for g, x in grp_labels.items()}
    # unlabelled wallets left out: why (below the threshold, or beyond the last traced level)
    max_depth = max(v.nodes[a]["depth"] for a in core)
    wb = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    for a in core:
        for t in v.rows_of(a):
            if t.frm != a or t.mint not in ASSETS or t.kind != "transfer" or not t.to or not after(a, t) \
                    or t.to in core_set or group_of(v, t.to) != "wallet_beyond":
                continue
            why = "below_threshold" if amount(t) < v.thr[t.mint] else (
                "beyond_depth" if v.nodes[a]["depth"] == max_depth else "other")
            wb[why][ASSETS[t.mint]][0] += 1
            wb[why][ASSETS[t.mint]][1] += amount(t)
    facts["wallet_beyond_split"] = {k: {m: [c, dec(x)] for m, (c, x) in d.items()} for k, d in wb.items()}
    facts["exits_by_label"] = {m: sorted([[lab, c, dec(s)] for lab, (c, s) in d.items()],
                                         key=lambda x: -Decimal(x[2]))[:40] for m, d in by_label.items()}

    # E. swaps
    sold, got = defaultdict(Decimal), defaultdict(Decimal)
    n_sw = 0
    for a in core:
        for sig, t0, o, i in v.swaps(a):
            if t0 < entry[a]:
                continue
            n_sw += 1
            for m, x in o.items():
                sold[ASSETS[m]] += x
            for m, x in i.items():
                got[ASSETS[m]] += x
    facts["swaps"] = {"count": n_sw, "sold": {k: dec(x) for k, x in sold.items()},
                      "received": {k: dec(x) for k, x in got.items()}}
    s2u = [0, Decimal(0), Decimal(0), set(), []]
    for a in core:
        for sig, t0, o, i in v.swaps(a):
            if t0 < entry[a]:
                continue
            if set(o) == {SOL_MINT} and set(i) == {USDC_MINT}:
                s2u[0] += 1; s2u[1] += o[SOL_MINT]; s2u[2] += i[USDC_MINT]; s2u[3].add(a); s2u[4].append(t0)
    facts["sol_to_usdc"] = {"tx": s2u[0], "sol": dec(s2u[1]), "usdc": dec(s2u[2]), "wallets": len(s2u[3]),
                            "avg_price": dec((s2u[2] / s2u[1]).quantize(Decimal("0.01"))) if s2u[1] else None,
                            "first": utc(min(s2u[4])) if s2u[4] else None, "last": utc(max(s2u[4])) if s2u[4] else None,
                            "by_day_sol": {}}
    by_day = defaultdict(Decimal)
    for a in core:
        for sig, t0, o, i in v.swaps(a):
            if t0 >= entry[a] and set(o) == {SOL_MINT} and set(i) == {USDC_MINT}:
                by_day[utc(t0)[:10]] += o[SOL_MINT]
    facts["sol_to_usdc"]["by_day_sol"] = {k: dec(x) for k, x in sorted(by_day.items())}

    # F. Privacy Cash and named paths
    pc = [t for a in core for t in v.rows_of(a) if t.frm == a and t.mint == SOL_MINT and after(a, t)
          and "Privacy Cash" in (v.label(t.to) or "")]
    pc_by = defaultdict(lambda: [0, Decimal(0)])
    for t in pc:
        pc_by[t.frm][0] += 1
        pc_by[t.frm][1] += amount(t)
    facts["privacy_cash"] = {"transfers": len(pc), "sol": dec(sum((amount(t) for t in pc), Decimal(0))),
                             "wallets": len(pc_by), "first": utc(min(t.time for t in pc)) if pc else None,
                             "last": utc(max(t.time for t in pc)) if pc else None,
                             "by_wallet": sorted([[a, c, dec(s)] for a, (c, s) in pc_by.items()],
                                                 key=lambda x: -Decimal(x[2])),
                             "labels": sorted({v.label(t.to) for t in pc})}
    pc_back = [t for a in core for t in v.rows_of(a) if t.to == a and t.mint == SOL_MINT
               and "Privacy Cash" in (v.label(t.frm) or "")]
    facts["privacy_cash"]["back_to_traced"] = {"transfers": len(pc_back),
                                               "sol": dec(sum((amount(t) for t in pc_back), Decimal(0)))}
    pc_days = defaultdict(Decimal)
    for t in pc:
        pc_days[utc(t.time)[:10]] += amount(t)
    facts["privacy_cash"]["by_day"] = {k: dec(x) for k, x in sorted(pc_days.items())}
    hv = sol_rows(HVX)
    facts["hvx"] = {"depth": v.nodes.get(HVX, {}).get("depth"), "parents": v.nodes.get(HVX, {}).get("parents"),
                    "in": [[utc(t.time), dec(amount(t)), t.frm, t.sig] for t in hv if t.to == HVX and amount(t) >= 1],
                    "out": [[utc(t.time), dec(amount(t)), t.to, v.label(t.to), t.sig] for t in hv
                            if t.frm == HVX and amount(t) >= 1]}
    rs = sol_rows(RELAY_SIGNER)
    facts["relay_signer"] = {"in_trace": RELAY_SIGNER in v.nodes, "depth": v.nodes.get(RELAY_SIGNER, {}).get("depth"),
                             "parents": v.nodes.get(RELAY_SIGNER, {}).get("parents"),
                             "in": [[utc(t.time), dec(amount(t)), t.frm, t.sig] for t in rs if t.to == RELAY_SIGNER and amount(t) >= 1][:10],
                             "out": [[utc(t.time), dec(amount(t)), t.to, v.label(t.to), t.sig] for t in rs
                                     if t.frm == RELAY_SIGNER and amount(t) >= 1][:10]}

    # G. Elliptic blocklist overlap
    ell = {l.strip() for l in open(elliptic_path, encoding="utf-8") if l.strip()}
    facts["elliptic"] = {"solana_addresses_in_list": len(ell),
                         "expanded_in_list": sum(1 for a in expanded if a in ell), "expanded": len(expanded),
                         "expanded_not_in_list": [a for a in expanded if a not in ell],
                         "core_in_list": sum(1 for a in core if a in ell), "core": len(core),
                         "no_entry_in_list": sum(1 for a in no_entry if a in ell), "no_entry": len(no_entry),
                         "hubs_in_list": sum(1 for a in hubs if a in ell), "hubs": len(hubs),
                         "wallets_in_list": sum(1 for a in wallets if a in ell), "wallets": len(wallets),
                         "seed_in_list": all(s in ell for s in v.seeds),
                         "depth1_in_list": sum(1 for a, n in v.nodes.items() if n["depth"] == 1 and n.get("expanded") and a in ell),
                         "depth1": sum(1 for a, n in v.nodes.items() if n["depth"] == 1 and n.get("expanded"))}
    # H. labels
    lab = Counter((v.labels.get(a) or {}).get("category") for a in v.nodes)
    facts["helius_labels_in_trace"] = {str(k): c for k, c in lab.items()}
    facts["exploiter_labelled_expanded"] = sum(1 for a in expanded if v.kind(a) == "flagged")
    # I. lookalike dust into the seed (address poisoning pattern)
    traced = set(v.nodes)
    pre = {(a[:4], a[-4:]) for a in traced}
    look = [t for t in seed if t.to == SEED and t.frm not in traced and amount(t) < Decimal("0.01")
            and (t.frm[:4], t.frm[-4:]) in pre]
    facts["lookalike_dust"] = {"transfers": len(look), "senders": len({t.frm for t in look}),
                               "examples": [[utc(t.time), dec(amount(t)), t.frm, t.sig] for t in look[:3]]}
    # J. flags
    fl = F.compute(v)
    facts["flags"] = {k: {"count": r["count"], "total": {ASSETS.get(m, m): dec(x) for m, x in r["total"].items()},
                          "examples": [[utc(h["time"]), h["from"], h["to"], ASSETS.get(h["mint"], h["mint"]),
                                        dec(h["amount"]), h["sig"], h["note"]] for h in sorted(r["hits"], key=lambda h: -h["amount"])[:5]],
                          # wallets: who acted (sender); for exposure, the wallets that received traced funds
                          "wallets": len({h["to"] if k == "theft_exposure" else h["from"] for h in r["hits"]})}
                      for k, r in fl.items()}
    json.dump(facts, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # K. wallets of the trace (no services, no hubs): the list to screen deposits against
    import csv
    with open(os.path.join(os.path.dirname(os.path.abspath(out_path)), "wallets.csv"), "w", newline="",
              encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["address", "depth", "first_traced_inflow_utc", "sol_share_from_traced_wallets",
                    "helius_label", "in_elliptic_blocklist", "complete"])
        for a in sorted(core, key=lambda x: (v.nodes[x]["depth"], entry[x])):
            sh = v.source_share(a)
            w.writerow([a, v.nodes[a]["depth"], utc(entry[a]), "" if sh is None else str(sh.quantize(Decimal("0.0001"))),
                        (v.labels.get(a) or {}).get("name") or "", a in ell, bool(v.nodes[a].get("complete"))])
    print("facts saved:", out_path)


if __name__ == "__main__":
    main(*sys.argv[1:4])
