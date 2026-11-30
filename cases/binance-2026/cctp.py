# -*- coding: utf-8 -*-
"""USDC that left the traced wallets through Circle CCTP: burn on Solana, mint on another chain.

python3 cases/binance-2026/cctp.py <trace.json> <elliptic_blocklist.csv> <fbi_addresses.txt> <out cctp.json> [--offline]

For every USDC burn by a traced wallet (after its entry time) the script loads the transaction
(Helius getTransaction, cached), checks that it calls Circle's TokenMessengerMinterV2
(DepositForBurn) and decodes the instruction arguments in the order given by Circle's docs
(developers.circle.com/cctp/solana-programs): amount u64, destinationDomain u32,
mintRecipient Pubkey. The decoded amount must equal the burned amount, which checks the layout.
Domain numbers: developers.circle.com/cctp/supported-domains.
"""
import json
import os
import struct
import sys
from collections import defaultdict
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import analyze as A  # noqa: E402
from soltrace.helius import USDC_MINT, Helius  # noqa: E402
from soltrace.model import amount, utc  # noqa: E402

TOKEN_MESSENGER_MINTER_V2 = "CCTPV2vPZJS2u2BBsUoscuikbYjnpFmbFsvVuJdgUMQe"
DOMAINS = {0: "Ethereum", 1: "Avalanche", 2: "OP Mainnet", 3: "Arbitrum", 5: "Solana", 6: "Base",
           7: "Polygon PoS", 10: "Unichain", 11: "Linea", 13: "Sonic", 14: "World Chain", 17: "BNB Smart Chain",
           19: "HyperEVM"}
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58decode(s):
    n = 0
    for ch in s:
        n = n * 58 + B58.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\0" * pad + raw


def deposits(tx):
    """Yield (amount_raw, domain, recipient_bytes32) for each DepositForBurn of TokenMessengerMinterV2."""
    for ix in tx["transaction"]["message"]["instructions"]:
        if ix.get("programId") != TOKEN_MESSENGER_MINTER_V2 or "data" not in ix:
            continue
        d = b58decode(ix["data"])
        if len(d) < 8 + 8 + 4 + 32:
            continue
        amt, dom = struct.unpack_from("<QI", d, 8)
        yield amt, dom, d[20:52]


def main(trace_path, blocklist_path, fbi_path, out_path, offline=False):
    v = A.View(json.load(open(trace_path, encoding="utf-8")))
    hubs = {a for a, n in v.nodes.items() if n.get("hub")}
    core = [a for a, n in v.nodes.items() if n.get("expanded") and a not in hubs and v.entry_time(a) is not None]
    burns = sorted([t for a in core for t in v.rows_of(a) if t.kind == "burn" and t.frm == a and t.mint == USDC_MINT
                    and t.time >= v.entry_time(a)], key=lambda t: (t.time, t.sig))
    ell = {l.strip().lower() for l in open(blocklist_path, encoding="utf-8") if l.strip()}
    fbi = {l.strip().lower() for l in open(fbi_path, encoding="utf-8") if l.strip().startswith("0x")}
    c = Helius(os.path.join(HERE, "cache"), offline=offline)
    rows, unmatched = [], []
    for t in burns:
        tx = c.transaction(t.sig)
        dep = [x for x in deposits(tx) if x[0] == t.raw]
        if len(dep) != 1:
            unmatched.append(t.sig)
            continue
        amt, dom, rec = dep[0]
        evm = rec[:12] == b"\0" * 12
        addr = "0x" + rec[12:].hex() if evm else rec.hex()
        rows.append({"time": utc(t.time), "wallet": t.frm, "usdc": str(amount(t)), "domain": dom,
                     "chain": DOMAINS.get(dom, "domain %d" % dom), "recipient": addr,
                     "in_elliptic": addr.lower() in ell, "in_fbi": addr.lower() in fbi, "sig": t.sig})
    by_chain = defaultdict(lambda: [0, Decimal(0)])
    rec_sum = defaultdict(Decimal)
    for r in rows:
        by_chain[r["chain"]][0] += 1
        by_chain[r["chain"]][1] += Decimal(r["usdc"])
        rec_sum[r["recipient"]] += Decimal(r["usdc"])
    recips = {r["recipient"]: r for r in rows}
    out = {"burns": len(burns), "decoded": len(rows), "unmatched": unmatched,
           "usdc_burned": str(sum((amount(t) for t in burns), Decimal(0))),
           "usdc_decoded": str(sum((Decimal(r["usdc"]) for r in rows), Decimal(0))),
           "wallets": len({r["wallet"] for r in rows}),
           "first": rows[0]["time"] if rows else None, "last": rows[-1]["time"] if rows else None,
           "by_chain": {k: [n, str(x)] for k, (n, x) in sorted(by_chain.items(), key=lambda x: -x[1][1])},
           "recipients": len(recips),
           "recipients_in_elliptic": sum(1 for r in recips.values() if r["in_elliptic"]),
           "usdc_to_elliptic_listed": str(sum((Decimal(r["usdc"]) for r in rows if r["in_elliptic"]), Decimal(0))),
           "recipients_in_fbi": sum(1 for r in recips.values() if r["in_fbi"]),
           "usdc_to_fbi_listed": str(sum((Decimal(r["usdc"]) for r in rows if r["in_fbi"]), Decimal(0))),
           "top_recipients": sorted([[k, str(x), recips[k]["chain"], recips[k]["in_elliptic"], recips[k]["in_fbi"]]
                                     for k, x in rec_sum.items()], key=lambda x: -Decimal(x[1]))[:10],
           "largest": max(rows, key=lambda r: Decimal(r["usdc"])) if rows else None,
           "program": TOKEN_MESSENGER_MINTER_V2, "api_calls": c.calls, "rows": rows}
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("burns %d decoded %d unmatched %d calls %d" % (len(burns), len(rows), len(unmatched), c.calls))


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if x != "--offline"]
    main(*args[:4], offline="--offline" in sys.argv)
