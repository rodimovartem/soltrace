# -*- coding: utf-8 -*-
"""Offline tests: a fake client replays a tiny hand-made transfer graph."""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soltrace import flags  # noqa: E402
from soltrace.helius import SOL_MINT, USDC_MINT, SYSTEM_PROGRAM  # noqa: E402
from soltrace.model import amount, normalize  # noqa: E402
from soltrace.trace import Tracer  # noqa: E402

POOL_PROGRAM = "Poo1Program1111111111111111111111111111111"


def row(sig, t, frm, to, mint, raw, decimals, ix=0):
    return {"signature": sig, "slot": t, "blockTime": t, "type": "transfer", "fromUserAccount": frm,
            "toUserAccount": to, "mint": mint, "amount": str(raw), "decimals": decimals,
            "transactionIdx": 0, "instructionIdx": ix, "innerInstructionIdx": 0}


SOL = 10 ** 9
USDC = 10 ** 6
ROWS = [
    row("s0", 500, "A", "OLD", SOL_MINT, 200 * SOL, 9),             # A's own activity before the theft
    row("s1", 1000, "VICTIM", "SEED", SOL_MINT, 1000 * SOL, 9),
    row("s2", 2000, "SEED", "A", SOL_MINT, 400 * SOL, 9),
    row("s3", 2100, "SEED", "B", SOL_MINT, 500 * SOL, 9),
    row("s4", 2200, "SEED", "DUST", SOL_MINT, 1 * SOL, 9),            # below threshold
    row("s5", 3000, "A", "POOL", SOL_MINT, 400 * SOL, 9),              # swap SOL -> USDC
    row("s5", 3000, "POOL", "A", USDC_MINT, 60000 * USDC, 6, ix=1),
    row("s6", 3100, "A", "CEX", USDC_MINT, 60000 * USDC, 6),
    row("s7", 3200, "B", "SEED", SOL_MINT, 500 * SOL, 9),              # round trip
]


class FakeClient:
    calls = 0
    credits = 0

    def transfers(self, address, mint=None, t_from=None, t_to=None, max_pages=0):
        rows = [r for r in ROWS if address in (r["fromUserAccount"], r["toUserAccount"])
                and (mint is None or r["mint"] == mint)]
        return rows, True

    def identities(self, addrs):
        lab = {"CEX": {"name": "Some Exchange", "category": "Centralized Exchange", "type": "exchange"},
               "VICTIM": {"name": "Victim Hot Wallet", "category": "Centralized Exchange", "type": "exchange"}}
        return {a: lab.get(a) for a in addrs}

    def account_owners(self, addrs):
        return {a: {"exists": True, "owner": POOL_PROGRAM if a == "POOL" else SYSTEM_PROGRAM} for a in addrs}

    def first_transfer(self, a):
        rs = [r for r in ROWS if a in (r["fromUserAccount"], r["toUserAccount"])]
        return min(rs, key=lambda r: r["blockTime"]) if rs else None


class TraceTest(unittest.TestCase):
    def setUp(self):
        self.tr = Tracer(FakeClient(), ["SEED"], depth=2, log=lambda *a: None).run()

    def test_amount_is_exact(self):
        t = normalize(row("x", 1, "a", "b", SOL_MINT, 1234567891, 9))
        self.assertEqual(amount(t), Decimal("1.234567891"))

    def test_layers_and_stops(self):
        n = self.tr.nodes
        self.assertEqual(n["A"]["depth"], 1)
        self.assertEqual(n["B"]["depth"], 1)
        self.assertNotIn("DUST", n)                 # below 100 SOL
        self.assertEqual(self.tr.kind("POOL"), "program")   # swap leg: an end point,
        self.assertFalse(n["POOL"].get("expanded"))           # never expanded
        self.assertEqual(self.tr.kind("CEX"), "exchange")
        self.assertIn("CEX", n)                     # end point, 60 000 USDC >= 10 000
        self.assertFalse(n["CEX"].get("expanded"))

    def test_swap_detected(self):
        sw = self.tr.swaps("A")
        self.assertEqual(len(sw), 1)
        self.assertEqual(sw[0][0], "s5")

    def test_source_share(self):
        self.assertEqual(self.tr.source_share("A"), Decimal(1))

    def test_flags(self):
        f = flags.compute(self.tr)
        self.assertEqual(f["conversion"]["count"], 1)
        self.assertEqual(f["round_trip"]["count"], 1)

    def test_entry_time(self):
        self.assertEqual(self.tr.entry_time("SEED"), 1000)   # seed: its first row
        self.assertEqual(self.tr.entry_time("A"), 2000)      # first inbound from a traced wallet
        f = flags.compute(self.tr)
        self.assertNotIn("s0", {h["sig"] for k in f for h in f[k]["hits"]})

    def test_hub_is_end_point_for_flags(self):
        self.tr.nodes["A"]["hub"] = True             # as if A had more than hub_senders senders
        f = flags.compute(self.tr)
        self.assertEqual(f["conversion"]["count"], 0)       # A's own swap is not counted
        self.assertIn("A", {h["to"] for h in f["theft_exposure"]["hits"]})  # A still received traced funds


if __name__ == "__main__":
    unittest.main()
