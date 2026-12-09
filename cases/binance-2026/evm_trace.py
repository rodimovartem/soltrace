# -*- coding: utf-8 -*-
"""Stage 2: follow the USDC that left Solana through Circle CCTP on Ethereum and Avalanche.

python3 cases/binance-2026/evm_trace.py [--offline]

Seeds are the 211 (chain, recipient) pairs decoded from the CCTP burns of stage 1
(report/cctp.json); a seed's entry time is its earliest burn on Solana (the mint on the
destination chain follows 13 s to 10 min later). Window and depth are the same as in stage 1.
"""
import calendar
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from soltrace.evm import Client, node  # noqa: E402
from soltrace.evmtrace import EvmTracer  # noqa: E402

T_FROM = calendar.timegm(time.strptime("2026-10-29T20:00", "%Y-%m-%dT%H:%M"))
T_TO = calendar.timegm(time.strptime("2026-11-30T00:00", "%Y-%m-%dT%H:%M"))

# End points identified from primary sources (see README, "Sources", and sources/evm_sources.md).
CCTP_V2 = {  # developers.circle.com/cctp/references/contract-addresses, same address on both chains
    "0x28b5a0e9c621a5badaa536219b3a228c8168cf5d": "Circle CCTP TokenMessengerV2",
    "0x71f54f818671cd0d7ea140da213e5c8b5c92a408": "Circle CCTP TokenMessengerWithFees",
    "0x81d40f21f12a8f0e3252bccb954d722d4c464b64": "Circle CCTP MessageTransmitterV2",
    "0xfd78ee919681417d192449715b2594ab58f5d002": "Circle CCTP TokenMinterV2",
}
KNOWN = {}
for chain in ("Ethereum", "Avalanche"):
    for a, name in CCTP_V2.items():
        KNOWN[node(chain, a)] = name
# docs.chainflip.io/protocol/supported-chains-assets/mainnet-addresses; deposit channels are
# Deposit contracts deployed by the Vault (Vault.sol / Deposit.sol, verified source)
CHAINFLIP_VAULT = "0xf5e10380213880111522dd0efd3dbb45b9f62bcc"
KNOWN[node("Ethereum", CHAINFLIP_VAULT)] = "Chainflip Vault"
KNOWN["creator:" + node("Ethereum", CHAINFLIP_VAULT)] = "Chainflip deposit channel"


def seeds():
    c = json.load(open(os.path.join(HERE, "report", "cctp.json"), encoding="utf-8"))
    s = {}
    for r in c["rows"]:
        t = calendar.timegm(time.strptime(r["time"], "%Y-%m-%d %H:%M:%S"))
        n = node(r["chain"], r["recipient"])
        s[n] = min(s.get(n, t), t)
    return s


def main(offline=False):
    cache = os.path.join(HERE, "cache", "evm")
    out = os.path.join(HERE, "out_evm")
    c = Client(cache, offline=offline)
    tr = EvmTracer(c, seeds(), T_FROM, T_TO, depth=3, known=KNOWN).run()
    meta = {"t_from": "2026-10-29T20:00", "t_to": "2026-11-30T00:00", "depth": 3, "hub_senders": 50,
            "run_at_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "api_calls": c.calls,
            "blocks": tr.blocks, "sources": "Routescan API (data), Blockscout API v2 (Ethereum labels)"}
    tr.save(out, meta)
    print("saved", out, "calls", c.calls)


if __name__ == "__main__":
    main(offline="--offline" in sys.argv)
