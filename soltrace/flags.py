# -*- coding: utf-8 -*-
"""Red-flag indicators computed from a finished trace.

Every rule names the open source it comes from. FATF page numbers are the
printed pages of "Virtual Assets Red Flag Indicators of Money Laundering and
Terrorist Financing" (FATF, September 2020).
"""
from collections import defaultdict
from decimal import Decimal

from .helius import SOL_MINT
from .model import ASSETS, amount
from .trace import DISPLAY_FLOOR

DAY = 24 * 3600

RULES = {
    "theft_exposure": {
        "title": "Exposure to addresses named in theft reports",
        "source": "FATF 2020, p. 10: funds from a VA address with direct and indirect exposure links "
                  "to known suspicious sources, including theft reports",
    },
    "burst_to_new": {
        "title": "Multiple high-value transfers within 24 hours to newly created accounts",
        "source": "FATF 2020, pp. 5-6: multiple high-value transactions in short succession, such as "
                  "within a 24-hour period, to a newly created or previously inactive account",
    },
    "multiple_accounts": {
        "title": "Use of many accounts with no business explanation (splitting)",
        "source": "FATF 2020, p. 8: transactions involving the use of multiple VAs, or multiple accounts, "
                  "with no logical business explanation; Elliptic (26.11.2026): splitting the funds "
                  "across thousands of new addresses",
    },
    "conversion": {
        "title": "Conversion of one asset into another",
        "source": "FATF 2020, p. 8: converting a large amount of one type of VA into other types of VAs "
                  "with no logical business explanation; Elliptic (26.11.2026): swapping between assets",
    },
    "mixer": {
        "title": "Use of a mixing service",
        "source": "FATF 2020, p. 10: transactions making use of mixing and tumbling services",
    },
    "vault_hop": {
        "title": "Hop through lending vaults or liquid staking",
        "source": "Elliptic (26.11.2026): hopping through lending vaults and liquid-staking services, "
                  "so that no direct transfer links the sending and receiving addresses",
    },
    "bridge": {
        "title": "Transfer to a cross-chain bridge or swap service",
        "source": "Elliptic (26.11.2026): moving between blockchains through bridges and cross-chain "
                  "swap services",
    },
    "round_trip": {
        "title": "Funds sent back to an address used earlier",
        "source": "Chainalysis (30.10.2026): funds repeatedly circulated among addresses, often sent back "
                  "to addresses involved earlier in the sequence",
    },
}


def _is_new(tr, a, t0):
    fa = (tr.nodes.get(a) or {}).get("first_activity")
    return fa is not None and fa >= t0 - DAY


def compute(tr, mixer_words=("Privacy Cash",), vault_words=("Lend", "Vault", "Stake", "Staking"),
            bridge_words=("Bridge", "Relay", "Mayan", "deBridge", "Wormhole", "Allbridge", "THORChain",
                          "NEAR Intents", "Across", "LI.FI")):
    """Returns {rule_id: {"hits": [...], "count": n, "total": {mint: Decimal}}}

    Hub wallets (many distinct senders, see Tracer.hub_senders) are end points:
    their own transfers and swaps mix in other people's funds, so outflow rules
    skip them. A transfer into a hub still counts for theft exposure of the hub.
    Outflow rules start at Tracer.entry_time: what a wallet did before it first
    received traced funds is not counted.
    """
    res = {k: {"hits": [], "total": defaultdict(Decimal)} for k in RULES}
    traced = set(tr.nodes)
    hubs = {a for a, n in tr.nodes.items() if n.get("hub")}
    expanded = [a for a, n in tr.nodes.items() if n.get("expanded")]
    core = [a for a in expanded if a not in hubs]

    def hit(rule, t, note=""):
        res[rule]["hits"].append({"sig": t.sig, "time": t.time, "from": t.frm, "to": t.to,
                                  "mint": t.mint, "amount": amount(t), "note": note})
        res[rule]["total"][t.mint] += amount(t)

    for a in core:
        t_in = tr.entry_time(a)
        if t_in is None:
            continue
        outs = sorted([t for t in tr.rows_of(a) if t.frm == a and t.mint in ASSETS and t.kind == "transfer"
                       and t.time >= t_in], key=lambda t: t.time)
        big = [t for t in outs if amount(t) >= tr.thr[t.mint]]
        # burst: >= 3 high-value transfers to new accounts within 24 h
        for i, t in enumerate(big):
            window = [u for u in big if t.time <= u.time < t.time + DAY and u.to and _is_new(tr, u.to, u.time)]
            if len(window) >= 3:
                for u in window:
                    if not any(h["sig"] == u.sig and h["to"] == u.to for h in res["burst_to_new"]["hits"]):
                        hit("burst_to_new", u, "%d such transfers from %s within 24 h" % (len(window), a))
                break
        # splitting: one wallet funds >= 5 traced wallets
        rec = {t.to for t in big if t.to in traced and t.to not in hubs and tr.kind(t.to) in ("wallet", "flagged")}
        if len(rec) >= 5:
            for t in big:
                if t.to in rec:
                    hit("multiple_accounts", t, "%s funded %d traced wallets" % (a, len(rec)))
        for t in outs:
            lab = tr.label(t.to) if t.to else ""
            if any(w.lower() in lab.lower() for w in mixer_words):
                hit("mixer", t, lab)
            elif any(w.lower() in lab.lower() for w in bridge_words) or tr.kind(t.to) == "bridge":
                hit("bridge", t, lab)
            elif any(w.lower() in lab.lower() for w in vault_words):
                hit("vault_hop", t, lab)
            # round trip: recipient sent value back to a (from either side's rows)
            if t.to in traced and t.to not in hubs and amount(t) >= tr.thr[t.mint]:
                back = [u for u in tr.rows_of(t.to) if u.frm == t.to and u.to == a and u.mint == t.mint
                        and u.time > t.time and amount(u) >= tr.thr[u.mint]]
                if back and not any(h["sig"] == t.sig for h in res["round_trip"]["hits"]):
                    hit("round_trip", t, "returned in %d transfer(s), first %s" % (len(back), back[0].sig))
        for sig, ts_, out_m, in_m in tr.swaps(a):
            if ts_ < t_in:
                continue
            m = max(out_m, key=lambda k: out_m[k])
            res["conversion"]["hits"].append({"sig": sig, "time": ts_, "from": a, "to": None, "mint": m,
                                              "amount": out_m[m], "note": "out %s / in %s" % (
                                                  {ASSETS[k]: str(v) for k, v in out_m.items()},
                                                  {ASSETS[k]: str(v) for k, v in in_m.items()})})
            res["conversion"]["total"][m] += out_m[m]
    # exposure: every traced node descends from a seed; record the first inbound from a traced wallet
    for a in expanded:
        if a in tr.seeds:
            continue
        inc = sorted([t for t in tr.rows_of(a) if t.to == a and tr.from_traced(t) and t.mint in ASSETS
                      and t.kind == "transfer" and amount(t) >= DISPLAY_FLOOR[t.mint]], key=lambda t: t.time)
        if inc:
            hit("theft_exposure", inc[0], "first inbound from a traced address")
    for k in res:
        res[k]["count"] = len(res[k]["hits"])
        res[k]["total"] = dict(res[k]["total"])
    return res
