# -*- coding: utf-8 -*-
"""Re-run the saved trace offline from the cache and compare it with trace.json.

python3 cases/binance-2026/replay_check.py <trace.json> <out replay.json>

Also counts the credits a run from an empty cache would spend, by the Helius price list
(docs, 30.11.2026): getTransfersByAddress 10 per page, batch identity 100 per call of up to
100 addresses, getMultipleAccounts 1 per call of up to 100 addresses.
"""
import calendar
import json
import math
import os
import sys
import time
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from soltrace import helius as H  # noqa: E402
from soltrace.trace import Tracer  # noqa: E402


def main(trace_path, out_path):
    saved = json.load(open(trace_path, encoding="utf-8"))
    a = saved["meta"]["args"]
    cost = {"transfer_pages": 0, "first_calls": 0, "identity_calls": 0, "account_calls": 0}

    class Counting(H.Helius):
        def _cached(self, kind, payload, fetch):
            r = super()._cached(kind, payload, fetch)
            if kind == "transfers":
                cost["transfer_pages"] += r["pages"]
            elif kind == "first":
                cost["first_calls"] += 1
            return r

        def identities(self, addrs):
            cost["identity_calls"] += math.ceil(len(dict.fromkeys(addrs)) / 100)
            return super().identities(addrs)

        def account_owners(self, addrs):
            cost["account_calls"] += math.ceil(len(dict.fromkeys(addrs)) / 100)
            return super().account_owners(addrs)

    ts = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M")) if s else None
    c = Counting(os.path.join(HERE, "cache"), offline=True)
    thr = {H.SOL_MINT: Decimal(a["min_sol"]), H.USDC_MINT: Decimal(a["min_usd"]), H.USDT_MINT: Decimal(a["min_usd"])}
    tr = Tracer(c, a["seeds"], depth=a["depth"], thresholds=thr, t_from=ts(a["t_from"]), t_to=ts(a["t_to"]),
                max_pages=a["max_pages"], stop=a["stop"], log=lambda *x: None).run()
    same = (set(tr.nodes) == set(saved["nodes"])
            and all(tr.nodes[x]["depth"] == saved["nodes"][x]["depth"] for x in tr.nodes)
            and sorted(json.dumps(list(t)) for t in tr.transfers.values()) == sorted(json.dumps(t) for t in saved["transfers"]))
    credits = (cost["transfer_pages"] + cost["first_calls"]) * 10 + cost["identity_calls"] * 100 + cost["account_calls"]
    out = {"offline_replay_identical": same, "nodes": len(tr.nodes), "transfers": len(tr.transfers),
           "cost": cost, "credits_from_empty_cache": credits,
           "requests_from_empty_cache": sum(cost.values()), "checked_at_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime())}
    json.dump(out, open(out_path, "w", encoding="utf-8"), indent=1)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
