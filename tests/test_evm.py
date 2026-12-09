# -*- coding: utf-8 -*-
"""Offline tests of the EVM tracer: a fake client replays a small hand-made graph."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cases", "binance-2026"))

from soltrace.evm import NATIVE, Row, node  # noqa: E402
from soltrace.evmtrace import EvmTracer  # noqa: E402

CH = "Ethereum"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
DAI = "0x6b175474e89094c44da98b954eedeac495271d0f"
FAKE = "0x0fa3423c0000000000000000000000000000beef"      # look-alike "USDC" token of a poisoner
ZERO = "0x0000000000000000000000000000000000000000"
S, W1, W2, OLD = "0x" + "a1" * 20, "0x" + "b2" * 20, "0x" + "c3" * 20, "0x" + "d4" * 20
EXEC, ADAPTER, VAULT, CFDEP, THOR, LOOK = ("0x" + "e5" * 20, "0x" + "00" * 5 + "f6" * 15, "0x" + "17" * 20,
                                         "0x" + "28" * 20, "0x" + "39" * 20, "0x" + "a1" * 19 + "ff")
E6, E18 = 10 ** 6, 10 ** 18


def tok(tx, i, t, frm, to, asset, raw, dec):
    return Row(CH, tx, "t%d" % i, t, t, frm, to, asset, raw, dec, "token", "")


def eth(tx, t, frm, to, wei, kind="native"):
    return Row(CH, tx, "n" if kind == "native" else "i1", t, t, frm, to, NATIVE, wei, 18, kind, "")


ROWS = [
    eth("0x00", 500, OLD, W1, 1 * E18),                                   # W1 existed before the theft
    tok("0x01", 0, 1010, ZERO, S, USDC, 100000 * E6, 6),                  # CCTP mint
    tok("0x02", 0, 1100, S, EXEC, USDC, 100000 * E6, 6),                  # swap USDC -> DAI
    tok("0x02", 1, 1100, ADAPTER, S, DAI, 99990 * E18, 18),
    tok("0x03", 0, 1150, S, LOOK, FAKE, 0, 6),                   # poisoning: fake token, zero value
    tok("0x04", 0, 1160, LOOK, S, USDC, 222, 6),                          # dust from a look-alike address
    tok("0x05", 0, 1200, S, W1, DAI, 99990 * E18, 18),
    tok("0x06", 0, 1300, W1, CFDEP, DAI, 50000 * E18, 18),               # into a Chainflip deposit channel
    tok("0x07", 0, 1400, W1, W2, DAI, 49990 * E18, 18),
    eth("0x08", 1500, W2, THOR, 10 * E18),                                # ETH into THORChain router
]


class FakeClient:
    calls = 0

    def block_at(self, chain, ts, closest="after"):
        return int(ts)

    def rows(self, chain, addr, b0, b1):
        return [r for r in ROWS if addr in (r.frm, r.to)], {}, True

    def blockscout_address(self, addr):
        contract = addr in (EXEC, ADAPTER, VAULT, CFDEP, THOR)
        names = {EXEC: "GenericSwapExecutor", THOR: "THORChain_Router", CFDEP: "Deposit", VAULT: "Vault"}
        return {"is_contract": contract, "name": names.get(addr), "metadata": None, "public_tags": [],
                "creator_address_hash": VAULT if addr == CFDEP else None, "proxy_type": None}

    def _rs(self, chain, **p):
        a = p.get("address")
        rs = sorted([r for r in ROWS if a in (r.frm, r.to)], key=lambda r: r.time)
        return {"result": [{"timeStamp": str(rs[0].time)}] if rs and p["action"] == "txlist" else []}


class EvmTraceTest(unittest.TestCase):
    def setUp(self):
        known = {"creator:" + node(CH, VAULT): "Chainflip deposit channel"}
        self.tr = EvmTracer(FakeClient(), {node(CH, S): 1000}, 0, 10 ** 6, depth=3, known=known,
                            log=lambda *a: None).run()

    def test_wallets_expanded_services_not(self):
        n = self.tr.nodes
        for a in (S, W1, W2):
            self.assertTrue(n[node(CH, a)]["expanded"], a)
        for a in (EXEC, CFDEP, THOR):
            self.assertFalse(n[node(CH, a)]["expanded"], a)

    def test_labels(self):
        self.assertEqual(self.tr.label(node(CH, CFDEP)), "Chainflip deposit channel")
        self.assertEqual(self.tr.kind(node(CH, CFDEP)), "service")
        self.assertEqual(self.tr.label(node(CH, THOR)), "THORChain_Router")

    def test_dust_and_fake_tokens_do_not_extend_the_trace(self):
        self.assertNotIn(node(CH, LOOK), self.tr.nodes)

    def test_entry_times(self):
        e = self.tr.entry_times()
        self.assertEqual(e[node(CH, W1)], 1200)
        self.assertEqual(e[node(CH, W2)], 1400)

    def test_first_activity_before_theft_is_kept(self):
        self.assertEqual(self.tr.nodes[node(CH, W1)]["first_activity"], 500)


class ThorMemoTest(unittest.TestCase):
    def test_decode(self):
        import evm_analyze as A
        memo = b"=:BTC.BTC:bc1qexample:0/1/0"
        def w(x):
            return x.to_bytes(32, "big")
        body = (b"\0" * 12 + bytes.fromhex("11" * 20)) + b"\0" * 32 + w(10 ** 18) + w(5 * 32) + w(1800000000)
        body += w(len(memo)) + memo + b"\0" * (32 - len(memo) % 32)
        self.assertEqual(A.decode_thor(A.DEPOSIT_WITH_EXPIRY + body.hex()), memo.decode())
        self.assertIsNone(A.decode_thor("0xa9059cbb" + "00" * 64))


if __name__ == "__main__":
    unittest.main()
