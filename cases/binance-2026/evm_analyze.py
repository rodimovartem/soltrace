# -*- coding: utf-8 -*-
"""Facts for the stage-2 report (Ethereum and Avalanche) from out_evm/trace.json.

python3 cases/binance-2026/evm_analyze.py [--offline]

Writes report/evm_facts.json and out_evm/{wallets,exits,thorchain}.csv. Extra network calls
(cached like the trace): USDC blacklist status of the CCTP recipients (eth_call isBlacklisted),
all transfers of the "Court Notice" NFT contract, Chainflip deposit channels are not resolved.
"""
import calendar
import csv
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from soltrace.evm import ASSETS, NATIVE, STABLE, Client, amount, node, split, symbol, tracked, utc  # noqa: E402
from soltrace.evmtrace import FLOOR, THRESHOLDS, load  # noqa: E402

OUT = os.path.join(HERE, "out_evm")
SRC = os.path.join(HERE, "sources", "raw")
ZERO = "0x0000000000000000000000000000000000000000"
THEFT_START = calendar.timegm(time.strptime("2026-10-29 20:05", "%Y-%m-%d %H:%M"))  # Elliptic: 20:05-23:56 UTC
T_NFT_CHECK = calendar.timegm(time.strptime("2026-12-09 00:00", "%Y-%m-%d %H:%M"))  # fixed, for a repeatable run
NOV4_END = calendar.timegm(time.strptime("2026-11-05 00:00", "%Y-%m-%d %H:%M"))
USDC = {"Ethereum": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "Avalanche": "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"}
THOR_ROUTERS = {  # THORChain /thorchain/inbound_addresses via gateway.liquify.com (dev.thorchain.org), 09.12.2026
    node("Ethereum", "0xd37bbe5744d730a1d98d8dc97c42f0ca46ad7146"),
    node("Avalanche", "0x00dc6100103bc402d490aee3f9a5560cbd91f1d4"),
}
NFT = "0x18e3b8a95ce287023158739ab692905b360c6131"   # ERC-721 "ADGMCFI-PCA-2026-007", Court Notice
VELORA = {  # velora.xyz/docs/resources/chains-and-contracts.md: same address on every supported chain
    "0x0000000000bbf5c5fd284e657f01bd000933c96d": "Velora Delta",
    "0x6a000f20005980200259b80c5102003040001068": "Velora Augustus v6.2",
}
SKY_LITE_PSM = "0xf6e72db5454dd049d0788e411b06cfaf16853042"  # Sky ChainLog getAddress("MCD_LITE_PSM_USDC_A")
DEPOSIT_WITH_EXPIRY = "0x44bc937b"                   # depositWithExpiry(address,address,uint256,string,uint256)
PRICE = {"ETH": Decimal("2273.6272778684292"), "AVAX": Decimal("8.513841221722533"),
         "BTC": Decimal("77384.58950168235")}         # CoinGecko /coins/{id}/history?date=04-11-2026


def D(x):
    return Decimal(str(x))


def usd(chain, asset, x):
    s = symbol(chain, asset)
    if s in STABLE:
        return D(x)
    if s in ("ETH", "WETH", "WETH.e", "dETH"):
        return D(x) * PRICE["ETH"]
    if s in ("AVAX", "WAVAX"):
        return D(x) * PRICE["AVAX"]
    if s in ("WBTC", "BTC.b"):
        return D(x) * PRICE["BTC"]
    return Decimal(0)


def group(label, kind, n, data):
    """Coarse group of an end point for the summary tables."""
    l = (label or "").lower()
    if n in THOR_ROUTERS or "thorchain" in l:
        return "THORChain"
    if "chainflip" in l:
        return "Chainflip"
    if "tornado" in l:
        return "Tornado Cash"
    if "privacy" in l:
        return "Privacy Cash"
    if "cctp" in l:
        return "Circle CCTP"
    v = data["nodes"].get(n) or {}
    if v.get("hub"):
        return "hub wallet"
    if kind == "wallet":
        return "wallet beyond depth" if not v.get("expanded") else "traced wallet"
    if label == "unverified contract":
        return "unverified contract"
    return "other service"


def decode_thor(inp):
    """memo of THORChain Router depositWithExpiry(vault, asset, amount, memo, expiry)"""
    if not inp or not inp.startswith(DEPOSIT_WITH_EXPIRY):
        return None
    b = bytes.fromhex(inp[10:])
    off = int.from_bytes(b[96:128], "big")
    ln = int.from_bytes(b[off:off + 32], "big")
    return b[off + 32:off + 32 + ln].decode("utf-8", "replace")


CCTP_DOMAINS = {0: "Ethereum", 1: "Avalanche", 2: "OP Mainnet", 3: "Arbitrum", 5: "Solana", 6: "Base", 7: "Polygon PoS"}
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + out


def router_memo(inp):
    """Last printable ABI string argument of a call (THORChain Router transferOut memo)."""
    if not inp or len(inp) < 10:
        return None
    b = bytes.fromhex(inp[10:])
    best = None
    for off in range(0, len(b) - 32, 32):
        o = int.from_bytes(b[off:off + 32], "big")
        if 0 < o < len(b) - 32 and o % 32 == 0:
            ln = int.from_bytes(b[o:o + 32], "big")
            if 0 < ln < 300 and o + 32 + ln <= len(b):
                x = b[o + 32:o + 32 + ln]
                if all(32 <= ch < 127 for ch in x):
                    best = x.decode()
    return best


def main(offline=False):
    data = load(os.path.join(OUT, "trace.json"))
    rows, nodes, info, entry = data["rows"], data["nodes"], data["info"], data["entry"]
    labels, kinds, txs, seeds = data["labels"], data["kinds"], data["txs"], data["seeds"]
    c = Client(os.path.join(HERE, "cache", "evm"), offline=offline)
    by = defaultdict(list)
    for r in rows:
        by[node(r.chain, r.frm)].append(r)
        if r.to:
            by[node(r.chain, r.to)].append(r)
    core = {n for n, v in nodes.items() if v.get("expanded") and not v.get("hub") and n in entry}
    sig = lambda r: tracked(r) and amount(r) >= D(FLOOR[symbol(r.chain, r.asset)])
    F = {}

    # ---------- 1. bridge: every Solana burn has its mint ----------
    cc = json.load(open(os.path.join(HERE, "report", "cctp.json"), encoding="utf-8"))
    mints = defaultdict(list)
    for s in seeds:
        ch, a = split(s)
        for r in by[s]:
            if r.frm == ZERO and r.to == a and r.asset == USDC[ch] and r.kind == "token":
                mints[s].append([r, False])
    matched, unmatched = [], []
    for b in sorted(cc["rows"], key=lambda x: x["time"]):
        s = node(b["chain"], b["recipient"])
        bt = calendar.timegm(time.strptime(b["time"], "%Y-%m-%d %H:%M:%S"))
        amt = D(b["usdc"])
        cand = [m for m in mints[s] if not m[1] and amt * D("0.995") <= amount(m[0]) <= amt
                and 0 <= m[0].time - bt <= 6 * 3600]
        if not cand:
            unmatched.append(b["sig"])
            continue
        m = min(cand, key=lambda m: (m[0].time, m[0].tx))
        m[1] = True
        matched.append({"sig": b["sig"], "chain": b["chain"], "recipient": b["recipient"], "burn_time": bt,
                        "mint_time": m[0].time, "burned": str(amt), "minted": str(amount(m[0])), "mint_tx": m[0].tx})
    lags = sorted(m["mint_time"] - m["burn_time"] for m in matched)
    extra = [[s, utc(m[0].time), str(amount(m[0])), m[0].tx] for s, ms in mints.items() for m in ms if not m[1]]
    by_chain = defaultdict(lambda: [0, Decimal(0), Decimal(0)])
    for m in matched:
        x = by_chain[m["chain"]]
        x[0] += 1
        x[1] += D(m["burned"])
        x[2] += D(m["minted"])
    self_sent = sum(1 for m in matched if (txs.get(m["chain"] + ":" + m["mint_tx"]) or {}).get("method") == "receiveMessage"
                    and txs[m["chain"] + ":" + m["mint_tx"]].get("from") == m["recipient"].lower())
    F["bridge"] = {"burns": len(cc["rows"]), "matched": len(matched), "unmatched": unmatched,
                   "mint_tx_sent_by_recipient": self_sent,
                   "lag_min_s": lags[0], "lag_median_s": statistics.median(lags), "lag_max_s": lags[-1],
                   "fee_usdc": str(sum(D(m["burned"]) - D(m["minted"]) for m in matched)),
                   "by_chain": {k: [v[0], str(v[1]), str(v[2])] for k, v in by_chain.items()},
                   "extra_mints": len(extra), "extra_usdc": str(sum(D(e[2]) for e in extra)),
                   "extra_list": extra}

    # ---------- 2. how long USDC stayed on the recipients ----------
    dwell = []
    for m in matched:
        s = node(m["chain"], m["recipient"])
        ch, a = split(s)
        outs = [r for r in by[s] if r.frm == a and r.asset == USDC[ch] and r.time >= m["mint_time"] and sig(r)]
        if outs:
            dwell.append(min(r.time for r in outs) - m["mint_time"])
    dwell.sort()
    F["usdc_dwell"] = {"n": len(dwell), "median_s": statistics.median(dwell), "p90_s": dwell[int(len(dwell) * 0.9)],
                       "max_s": dwell[-1], "within_10min": sum(1 for x in dwell if x <= 600)}

    # ---------- 3. USDC blacklist status (Circle) of the recipients, now ----------
    at = {ch: int(c._rs(ch, module="proxy", action="eth_blockNumber")["result"], 16) for ch in USDC}  # cached with the calls
    bl = {}
    for s in sorted(seeds):
        ch, a = split(s)
        d = c._rs(ch, module="proxy", action="eth_call", to=USDC[ch],
                  data="0xfe575a87" + a[2:].rjust(64, "0"), tag="latest")   # isBlacklisted(address)
        if not str(d.get("result", "")).startswith("0x"):
            raise RuntimeError("eth_call failed: %s" % str(d)[:200])
        bl[s] = int(d["result"], 16) == 1
    BLACKLISTED_TOPIC = "0xffa4e6181777692565cf28528fc88fd1516ea86b56da075235fa575af6a4b855"  # Blacklisted(address)
    bl_detail = []
    for s_ in sorted(k for k, v in bl.items() if v):
        ch, a = split(s_)
        d = c._rs(ch, module="logs", action="getLogs", address=USDC[ch], fromBlock=data["meta"]["blocks"][ch][0],
                  toBlock=at[ch], topic0=BLACKLISTED_TOPIC, topic0_1_opr="and", topic1="0x" + a[2:].rjust(64, "0"))
        ev = d.get("result") if isinstance(d.get("result"), list) else []
        t_bl = min(int(e["timeStamp"], 16) for e in ev) if ev else None
        outs = [r.time for r in by[s_] if r.frm == a and r.asset == USDC[ch] and sig(r)]
        bl_detail.append({"node": s_, "blacklisted_utc": utc(t_bl) if t_bl else None, "tx": ev[0]["transactionHash"] if ev else None,
                          "last_usdc_out_utc": utc(max(outs)) if outs else None,
                          "gap_s": (t_bl - max(outs)) if (t_bl and outs) else None})
    # who sent the blacklist transactions, and which address holds the contract's blacklister role now
    role = {}
    for ch in USDC:
        d = c._rs(ch, module="proxy", action="eth_call", to=USDC[ch], data="0xbd102430", tag="latest")  # blacklister()
        role[ch] = "0x" + str(d.get("result", ""))[-40:]
    for d_ in bl_detail:
        ch = split(d_["node"])[0]
        t_ = c._rs(ch, module="proxy", action="eth_getTransactionByHash", txhash=d_["tx"])["result"]
        d_["sent_by"] = t_["from"].lower()
        d_["sent_by_is_blacklister_role"] = d_["sent_by"] == role[ch].lower()
    F["usdc_blacklisted"] = {"detail": bl_detail, "checked": len(bl), "blacklisted": sorted(k for k, v in bl.items() if v),
                             "blocks_at_check": at, "blacklister_role": role,
                             "checked_distinct": len({split(s)[1] for s in bl})}

    # ---------- 4. per-transaction net flows of traced wallets: swaps and exits ----------
    net = defaultdict(lambda: defaultdict(Decimal))
    tx_cp = defaultdict(set)
    for w in core:
        ch, a = split(w)
        for r in by[w]:
            if r.time < entry[w] or not tracked(r):
                continue
            k = (w, r.tx)
            if r.frm == a:
                net[k][r.asset] -= amount(r)
                if r.to:
                    tx_cp[k].add(node(ch, r.to))
            if r.to == a:
                net[k][r.asset] += amount(r)
    swaps = []
    swap_tx = set()
    for (w, tx), m in net.items():
        out = {x: -v for x, v in m.items() if v < 0}
        inc = {x: v for x, v in m.items() if v > 0}
        if out and inc:
            ch = split(w)[0]
            venue = sorted({labels.get(n) or "" for n in tx_cp[(w, tx)]} - {""})
            swaps.append({"wallet": w, "tx": tx, "time": min(r.time for r in by[w] if r.tx == tx),
                          "out": {symbol(ch, x): str(v) for x, v in out.items()},
                          "in": {symbol(ch, x): str(v) for x, v in inc.items()}, "venue": venue})
            swap_tx.add((w, tx))
    pair = defaultdict(lambda: [0, Decimal(0), Decimal(0)])
    for s in swaps:
        if len(s["out"]) == 1 and len(s["in"]) == 1:
            (o, ov), (i, iv) = list(s["out"].items())[0], list(s["in"].items())[0]
            k = split(s["wallet"])[0] + ": " + o + " -> " + i + " | " + ", ".join(s["venue"])
            pair[k][0] += 1
            pair[k][1] += D(ov)
            pair[k][2] += D(iv)
    # which contract each swap transaction called (Velora Delta settles signed orders through a solver)
    called = Counter()
    for sw in swaps:
        ch = split(sw["wallet"])[0]
        d = c._rs(ch, module="proxy", action="eth_getTransactionByHash", txhash=sw["tx"])
        to = ((d.get("result") or {}).get("to") or "").lower()
        sw["tx_to"] = to
        sw["tx_from"] = ((d.get("result") or {}).get("from") or "").lower()
        called[(ch, VELORA.get(to, to))] += 1
    F["swap_tx_called"] = [[k[0], k[1], v] for k, v in called.most_common()]
    F["swaps_signed_by_wallet"] = sum(1 for sw in swaps if sw["tx_from"] == split(sw["wallet"])[1])
    F["delta_sent_by_wallet"] = sum(1 for sw in swaps if VELORA.get(sw["tx_to"]) == "Velora Delta"
                                    and sw["tx_from"] == split(sw["wallet"])[1])
    F["swaps"] = {"count": len(swaps), "by_pair_venue": sorted([[k, v[0], str(v[1]), str(v[2])] for k, v in pair.items()],
                                                               key=lambda x: -D(x[2]))}

    exits = []
    for w in core:
        ch, a = split(w)
        for r in by[w]:
            if r.frm != a or r.time < entry[w] or not sig(r) or not r.to:
                continue
            b = node(ch, r.to)
            if b in core or (w, r.tx) in swap_tx:
                continue
            g = group(labels.get(b), kinds.get(b), b, data)
            exits.append({"wallet": w, "to": b, "label": labels.get(b) or "", "group": g, "chain": ch,
                          "asset": symbol(ch, r.asset), "amount": str(amount(r)), "usd": str(usd(ch, r.asset, amount(r))),
                          "time": r.time, "tx": r.tx, "kind": r.kind})
    eg = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    for e in exits:
        x = eg[e["chain"] + " | " + e["group"]][e["asset"]]
        x[0] += 1
        x[1] += D(e["amount"])
    F["exits_by_group"] = {k: {a: [v[0], str(v[1])] for a, v in m.items()} for k, m in eg.items()}
    F["exits_usd_by_group"] = {k: str(sum((D(e["usd"]) for e in exits if e["chain"] + " | " + e["group"] == k), Decimal(0)))
                               for k in eg}
    lab = defaultdict(lambda: [0, Decimal(0)])
    for e in exits:
        x = lab[(e["chain"], e["group"], e["label"] or e["to"])]
        x[0] += 1
        x[1] += D(e["usd"])
    F["exits_by_label"] = sorted([[k[0], k[1], k[2], v[0], str(v[1])] for k, v in lab.items()], key=lambda x: -D(x[4]))[:40]

    # ---------- 5. THORChain deposits and their memos ----------
    thor = []
    for e in exits:
        if e["group"] != "THORChain":
            continue
        t = txs.get(e["chain"] + ":" + e["tx"]) or {}
        memo = decode_thor(t.get("input"))
        parts = (memo or "").split(":")
        thor.append(dict(e, memo=memo, target=parts[1] if len(parts) > 1 else None,
                         dest=parts[2] if len(parts) > 2 else None))
    tgt = defaultdict(lambda: [0, Decimal(0)])
    for t in thor:
        x = tgt[(t["chain"], t["asset"], t["target"])]
        x[0] += 1
        x[1] += D(t["amount"])
    by_nov4 = [t for t in thor if t["time"] < NOV4_END and t["chain"] == "Ethereum" and t["asset"] == "ETH"]
    F["thorchain"] = {"deposits": len(thor), "by_target": [[k[0], k[1], k[2], v[0], str(v[1])] for k, v in tgt.items()],
                      "no_memo": sum(1 for t in thor if not t["memo"]),
                      "eth_by_nov4": str(sum((D(t["amount"]) for t in by_nov4), Decimal(0))), "eth_by_nov4_n": len(by_nov4),
                      "eth_all": str(sum((D(t["amount"]) for t in thor if t["chain"] == "Ethereum" and t["asset"] == "ETH"), Decimal(0))),
                      "first": utc(min(t["time"] for t in thor)) if thor else None,
                      "last": utc(max(t["time"] for t in thor)) if thor else None,
                      "dest_addresses": len({t["dest"] for t in thor if t["dest"]})}

    # payments from the THORChain Router to traced wallets: OUT (result of a swap) or REFUND (swap not executed);
    # the memo is the string argument of the Router's transferOut call (selector 0x574da717)
    back = []
    for r in rows:
        f, w = node(r.chain, r.frm), node(r.chain, r.to) if r.to else None
        if f in THOR_ROUTERS and w in core and r.asset == NATIVE:
            t = c._rs(r.chain, module="proxy", action="eth_getTransactionByHash", txhash=r.tx)["result"]
            m = router_memo(t.get("input", ""))
            back.append({"wallet": w, "chain": r.chain, "time": r.time, "amount": str(amount(r)), "memo": m,
                         "type": (m or "").split(":")[0].upper(), "after_entry": r.time >= entry[w], "tx": r.tx})
    bk = defaultdict(lambda: [0, Decimal(0)])
    for b in back:
        x = bk[(b["chain"], b["type"], "after entry" if b["after_entry"] else "before entry")]
        x[0] += 1
        x[1] += D(b["amount"])
    F["thorchain_back"] = [[k[0], k[1], k[2], v[0], str(v[1])] for k, v in sorted(bk.items())]
    refund_after = lambda ch: sum((D(b["amount"]) for b in back if b["chain"] == ch and b["type"] == "REFUND" and b["after_entry"]), Decimal(0))
    gross = lambda ch, t1=None: sum((D(t["amount"]) for t in thor if t["chain"] == ch and (t1 is None or t["time"] < t1)), Decimal(0))
    ref_by = lambda ch, t1: sum((D(b["amount"]) for b in back if b["chain"] == ch and b["type"] == "REFUND" and b["after_entry"]
                                 and b["time"] < t1), Decimal(0))
    F["thorchain"]["net"] = {ch: {"gross": str(gross(ch)), "refunds_after_entry": str(refund_after(ch)),
                                  "net": str(gross(ch) - refund_after(ch))} for ch in ("Ethereum", "Avalanche")}
    cut = {}
    for hh in ("2026-11-04 18:00", "2026-11-04 21:00", "2026-11-05 00:00"):
        t1 = calendar.timegm(time.strptime(hh, "%Y-%m-%d %H:%M"))
        cut[hh] = {"gross": str(gross("Ethereum", t1)), "refunds": str(ref_by("Ethereum", t1)),
                   "net": str(gross("Ethereum", t1) - ref_by("Ethereum", t1))}
    F["thorchain"]["eth_cumulative"] = cut

    # ETH that the traced stablecoins became, and other ETH that reached the traced wallets
    eth_from_swaps = sum((D(v) for sw in swaps if split(sw["wallet"])[0] == "Ethereum"
                          for k, v in sw["in"].items() if k == "ETH"
                          and set(sw["out"]) <= {"USDC", "DAI", "USDT", "USDS"}), Decimal(0))
    pre, ext_after = Decimal(0), Decimal(0)
    for w in core:
        ch, a = split(w)
        if ch != "Ethereum":
            continue
        for r in by[w]:
            if r.to != a or r.asset != NATIVE:
                continue
            fnode = node(ch, r.frm)
            if r.time < entry[w]:
                pre += amount(r)
            elif fnode not in core and (w, r.tx) not in swap_tx and fnode not in THOR_ROUTERS and amount(r) >= D("0.05"):
                ext_after += amount(r)
    F["eth_accounting"] = {"eth_from_swaps_of_stablecoins": str(eth_from_swaps), "eth_received_before_entry": str(pre),
                           "eth_from_untraced_after_entry": str(ext_after),
                           "thorchain_out_after_entry": str(sum((D(b["amount"]) for b in back if b["chain"] == "Ethereum"
                                                                 and b["type"] == "OUT" and b["after_entry"]), Decimal(0)))}

    # ---------- 5b. Chainflip swaps opened by the deposits ----------
    cf = []
    for e in exits:
        if e["group"] != "Chainflip":
            continue
        sw = c.chainflip_swap(e["tx"])
        cf.append(dict(e, swap=sw))
    cft = defaultdict(lambda: [0, Decimal(0)])
    for x in cf:
        sw = x["swap"] or {}
        k = (x["chain"], x["asset"], sw.get("destinationAsset") or ("rejected: " + sw["failed"] if sw.get("failed") else None))
        cft[k][0] += 1
        cft[k][1] += D(x["amount"])
    # was a rejected deposit paid back? USDC from the Chainflip Vault to the depositing wallet afterwards
    vault = node("Ethereum", "0xf5e10380213880111522dd0efd3dbb45b9f62bcc")
    rej = [x for x in cf if x["swap"] and x["swap"].get("failed")]
    back = []
    for x in rej:
        ch, a = split(x["wallet"])
        back += [r for r in by[x["wallet"]] if node(ch, r.frm) == vault and r.to == a and r.time >= x["time"]]
    fetched = 0
    for x in rej:
        ch_addr = split(x["to"])[1]
        tt, _ = c.account("Ethereum", "tokentx", ch_addr, data["meta"]["blocks"]["Ethereum"][0], data["meta"]["blocks"]["Ethereum"][1])
        if any(y["from"].lower() == ch_addr and y["to"].lower() == split(vault)[1] and int(y["timeStamp"]) >= x["time"]
               and D(int(y["value"])) / D(10 ** 6) == D(x["amount"]) for y in tt):
            fetched += 1
    F["chainflip_rejected"] = {"n": len(rej), "fetched_to_vault_same_amount": fetched, "usdc": str(sum((D(x["amount"]) for x in rej), Decimal(0))),
                               "reasons": dict(Counter(x["swap"]["failed"] for x in rej)),
                               "paid_back_rows": len(back), "paid_back": {symbol("Ethereum", r.asset): str(amount(r)) for r in back}
                               if len({r.asset for r in back}) <= 1 else "mixed",
                               "paid_back_total": str(sum((amount(r) for r in back), Decimal(0))),
                               "first": utc(min(x["time"] for x in rej)) if rej else None,
                               "last": utc(max(x["time"] for x in rej)) if rej else None}
    F["chainflip"] = {"deposits": len(cf), "resolved": sum(1 for x in cf if x["swap"] and not x["swap"].get("failed")),
                      "by_target": [[k[0], k[1], k[2], v[0], str(v[1])] for k, v in cft.items()],
                      "amount_mismatch": sum(1 for x in cf if x["swap"] and not x["swap"].get("failed") and x["asset"] in ("USDC", "USDT")
                                             and abs(D(x["swap"]["depositAmount"]) / D(10 ** 6) - D(x["amount"])) > D("0.01")),
                      "dest_addresses": len({x["swap"]["destinationAddress"] for x in cf if x["swap"] and not x["swap"].get("failed")}),
                      "first": utc(min(x["time"] for x in cf)) if cf else None,
                      "last": utc(max(x["time"] for x in cf)) if cf else None}

    # what each accepted swap paid out: BTC egress and USDC refund egress (same explorer API).
    # A refund is USDC sent back by the Vault; where it landed on a traced wallet, the row is in the trace.
    out = []
    for x in cf:
        sw = x["swap"] or {}
        if not sw.get("nativeId") or sw.get("failed"):
            continue
        o = c.chainflip_outcome(sw["nativeId"]) or {}
        eg, rf = o.get("egress") or {}, o.get("refund") or {}
        out.append(dict(x, egress_btc=D(eg.get("amount") or 0) / D(10 ** 8) if eg else Decimal(0),
                        refund_usdc=D(rf.get("amount") or 0) / D(10 ** 6) if rf else Decimal(0),
                        has_egress=bool(o.get("egressId")), has_refund=bool(o.get("refundEgressId"))))
    refunded = [x for x in out if x["has_refund"]]
    vault_to_core = [r for w in core for r in by[w]
                     if node(r.chain, r.frm) == vault and r.to == split(w)[1] and r.asset != NATIVE]
    landed = []
    for x in refunded:
        hit = [r for r in vault_to_core if amount(r) == x["refund_usdc"] and r.time >= x["time"]]
        landed.append([x["swap"]["nativeId"], str(x["refund_usdc"]), node(hit[0].chain, hit[0].to) if hit else None,
                       utc(hit[0].time) if hit else None])
    refund_rows = {(l[2], l[3], l[1]) for l in landed if l[2]}
    other_vault = [r for r in vault_to_core if (node(r.chain, r.to), utc(r.time), str(amount(r))) not in refund_rows]
    F["chainflip_rejected"]["vault_to_traced_other"] = [
        [node(r.chain, r.to), utc(r.time), str(amount(r)), r.tx,
         min(([x["wallet"], utc(x["time"]), x["amount"]] for x in rej if x["time"] <= r.time),
             key=lambda y: abs(D(y[2]) - amount(r)), default=None)] for r in other_vault]
    redeposit = [e for e in exits if e["group"] == "Chainflip" for r in other_vault
                 if e["wallet"] == node(r.chain, r.to) and e["time"] >= r.time and D(e["amount"]) == amount(r)]
    F["chainflip_rejected"]["vault_to_traced_other_redeposited"] = [[e["wallet"], utc(e["time"]), e["amount"], e["tx"]] for e in redeposit]
    dep_ok = sum((D(x["amount"]) for x in out), Decimal(0))
    ref_sum = sum((x["refund_usdc"] for x in refunded), Decimal(0))
    F["chainflip"]["outcome"] = {
        "swaps": len(out), "with_egress": sum(1 for x in out if x["has_egress"]),
        "refunded": len(refunded), "refunded_in_full": sum(1 for x in refunded if not x["has_egress"]),
        "deposited_usdc": str(dep_ok), "refund_usdc": str(ref_sum), "swapped_usdc": str(dep_ok - ref_sum),
        "egress_btc": str(sum((x["egress_btc"] for x in out), Decimal(0))),
        "refund_detail": landed,
        "refund_landed_on_traced": sum(1 for l in landed if l[2]),
        "refund_landed_usdc": str(sum((D(l[1]) for l in landed if l[2]), Decimal(0)))}

    # ---------- 5c. bitcoin addresses paid by THORChain and Chainflip ----------
    btc_dest = defaultdict(lambda: {"via": set(), "usd": Decimal(0), "n": 0})
    for t in thor:
        if (t["target"] or "").upper().startswith("BTC.BTC") or (t["target"] or "").lower() in ("b", "btc"):
            d = btc_dest[t["dest"]]
            d["via"].add("THORChain")
            d["usd"] += D(t["usd"])
            d["n"] += 1
    for x in out:   # accepted Chainflip swaps; a swap refunded in full paid nothing out
        if x["swap"].get("destinationAsset") == "Btc" and x["has_egress"]:
            d = btc_dest[x["swap"]["destinationAddress"]]
            d["via"].add("Chainflip")
            d["usd"] += D(x["usd"]) * (D(x["amount"]) - x["refund_usdc"]) / D(x["amount"])
            d["n"] += 1
    all_e09 = {l.strip() for l in open(os.path.join(SRC, "elliptic_blocklist_2026-12-09.csv"), encoding="utf-8") if l.strip()}
    living_btc = set()
    with open(os.path.join(SRC, "adgm", "living_list_2026-12-09.csv"), encoding="utf-8") as f:
        for x in csv.DictReader(f):
            if x["chain"].lower() == "btc":
                living_btc.add(x["address"].strip())
    fbi_all = {l.strip() for l in open(os.path.join(HERE, "sources", "fbi_addresses_2026-10-31.txt"), encoding="utf-8")
               if l.strip() and not l.startswith("#")}
    F["btc_destinations"] = {"addresses": len(btc_dest), "payments": sum(d["n"] for d in btc_dest.values()),
                             "usd": str(sum((d["usd"] for d in btc_dest.values()), Decimal(0))),
                             "in_elliptic_09": sum(1 for a in btc_dest if a in all_e09),
                             "in_living": sum(1 for a in btc_dest if a in living_btc),
                             "in_fbi": sum(1 for a in btc_dest if a in fbi_all),
                             "living_btc_rows": len(living_btc), "living_btc_note": "chain code btc"}
    with open(os.path.join(HERE, "report", "evm_btc_destinations.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["btc_address", "via", "payments", "usd_2026_11_04", "in_elliptic_09_12", "in_living_list"])
        for a, d in sorted(btc_dest.items(), key=lambda x: -x[1]["usd"]):
            w.writerow([a, "+".join(sorted(d["via"])), d["n"], str(d["usd"]), a in all_e09, a in living_btc])
    with open(os.path.join(HERE, "report", "evm_chainflip.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "chain", "wallet", "deposit_channel", "asset", "amount", "swap_id", "destination_asset",
                    "destination_address", "tx"])
        for x in sorted(cf, key=lambda x: x["time"]):
            sw = x["swap"] or {}
            w.writerow([utc(x["time"]), x["chain"], split(x["wallet"])[1], split(x["to"])[1], x["asset"], x["amount"],
                        sw.get("nativeId", ""), sw.get("destinationAsset") or ("rejected: " + sw["failed"] if sw.get("failed") else ""),
                        sw.get("destinationAddress", ""), x["tx"]])

    # ---------- 5d. USDC burned again through CCTP (onward to another chain) ----------
    TM = "0x28b5a0e9c621a5badaa536219b3a228c8168cf5d"   # TokenMessengerV2, same address on both chains
    onward = []
    for e in exits:
        if e["asset"] != "USDC" or e["group"] not in ("Circle CCTP", "other service"):
            continue
        rc = c._rs(e["chain"], module="proxy", action="eth_getTransactionReceipt", txhash=e["tx"])["result"]
        for l in rc.get("logs", []):
            if l["address"].lower() != TM or len(l.get("topics", [])) < 3:
                continue
            ld = bytes.fromhex(l["data"][2:])
            rec = ld[32:64]
            dom = int.from_bytes(ld[64:96], "big")
            onward.append({"chain": e["chain"], "wallet": e["wallet"], "via": e["label"], "time": e["time"], "tx": e["tx"],
                           "usdc": str(D(int.from_bytes(ld[0:32], "big")) / D(10 ** 6)), "domain": dom,
                           "to_chain": CCTP_DOMAINS.get(dom, "domain %d" % dom),
                           "recipient": ("0x" + rec[12:].hex()) if rec[:12] == b"\0" * 12 else b58(rec)})
    od = defaultdict(lambda: [0, Decimal(0), set()])
    for o in onward:
        x = od[(o["chain"], o["to_chain"])]
        x[0] += 1
        x[1] += D(o["usdc"])
        x[2].add(o["recipient"])
    F["cctp_onward"] = [[k[0], k[1], v[0], str(v[1]), sorted(v[2])] for k, v in od.items()]
    # amount sent by the traced wallets in those transactions (the burn is net of the TokenMessengerWithFees fee)
    sent = defaultdict(Decimal)
    for (ch, tx), to_ch in {(o["chain"], o["tx"]): o["to_chain"] for o in onward}.items():
        sent[(ch, to_ch)] += sum((D(e["amount"]) for e in exits if e["chain"] == ch and e["tx"] == tx and e["asset"] == "USDC"), Decimal(0))
    F["cctp_onward_sent"] = [[k[0], k[1], str(v)] for k, v in sorted(sent.items())]
    F["cctp_onward_recipients_traced"] = sorted({o["recipient"] for o in onward if node(o["to_chain"], o["recipient"]) in core}
                                                if onward else [])

    # ---------- 6. time from the Solana burn to the exit into a cross-chain swap service ----------
    origin = {}
    for s, t0 in seeds.items():
        origin[s] = (t0, s)
    for n in sorted(core - set(seeds), key=lambda n: entry[n]):
        par = [p for p in nodes[n]["parents"] if p in origin and entry[p] <= entry[n]]
        if par:
            origin[n] = min(origin[p] for p in par)
    lag_x = [e["time"] - origin[e["wallet"]][0] for e in exits
             if e["group"] in ("THORChain", "Chainflip") and e["wallet"] in origin]
    lag_x.sort()
    F["burn_to_crosschain"] = {"n": len(lag_x), "median_s": statistics.median(lag_x) if lag_x else None,
                               "p25_s": lag_x[len(lag_x) // 4] if lag_x else None,
                               "p75_s": lag_x[3 * len(lag_x) // 4] if lag_x else None,
                               "within_1h": sum(1 for x in lag_x if x <= 3600),
                               "within_2h": sum(1 for x in lag_x if x <= 7200)}
    # Two bounds for every deposit: which burn paid for it is not known, so measure from the latest
    # and from the earliest burn (before the deposit) to a recipient the wallet descends from.
    anc = {}
    def ancestors(n, seen=()):
        if n in anc:
            return anc[n]
        if n in seeds:
            return {n}
        a = set()
        for p in nodes[n]["parents"]:
            if p in core and p not in seen:
                a |= ancestors(p, seen + (n,))
        if not seen:
            anc[n] = a
        return a
    burns_at = defaultdict(list)
    for m in matched:
        burns_at[node(m["chain"], m["recipient"])].append(m["burn_time"])
    lo, hi, none = [], [], 0
    xdeps = [e for e in exits if e["group"] in ("THORChain", "Chainflip")]
    for e in xdeps:
        prior = [b for s in ancestors(e["wallet"]) for b in burns_at[s] if b <= e["time"]]
        if not prior:
            none += 1
            continue
        lo.append(e["time"] - max(prior))
        hi.append(e["time"] - min(prior))
    for name, xs in (("from_latest_burn", lo), ("from_earliest_burn", hi)):
        xs.sort()
        F["burn_to_crosschain"][name] = {"n": len(xs), "median_s": statistics.median(xs) if xs else None,
                                         "p25_s": xs[len(xs) // 4] if xs else None, "p75_s": xs[3 * len(xs) // 4] if xs else None,
                                         "within_1h": sum(1 for x in xs if x <= 3600), "within_2h": sum(1 for x in xs if x <= 7200)}
    F["burn_to_crosschain"]["deposits"] = len(xdeps)
    F["burn_to_crosschain"]["no_prior_burn"] = none

    # ---------- 7. nodes, freshness, balances left ----------
    depth = Counter(nodes[n]["depth"] for n in core)
    fresh = [n for n in core if nodes[n].get("first_activity") is not None and nodes[n]["first_activity"] >= THEFT_START]
    older = sorted([[n, utc(nodes[n]["first_activity"])] for n in core
                    if nodes[n].get("first_activity") is not None and nodes[n]["first_activity"] < THEFT_START],
                   key=lambda x: x[1])
    left = defaultdict(Decimal)
    for w in core:
        ch, a = split(w)
        bal = defaultdict(Decimal)
        for r in by[w]:
            if not tracked(r):
                continue
            if r.to == a:
                bal[r.asset] += amount(r)
            if r.frm == a:
                bal[r.asset] -= amount(r)
        for x, v in bal.items():
            if v > D(FLOOR[symbol(ch, x)]):
                left[ch + " " + symbol(ch, x)] += v
    F["nodes"] = {"core": len(core), "by_depth": dict(depth), "all_nodes": len(nodes),
                  "expanded": sum(1 for v in nodes.values() if v.get("expanded")),
                  "hubs": sorted(n for n, v in nodes.items() if v.get("hub")),
                  "incomplete": sorted(n for n, v in nodes.items() if v.get("expanded") and not v.get("complete")),
                  "chains": dict(Counter(split(n)[0] for n in core)),
                  "fresh": len(fresh), "older": older, "with_first": sum(1 for n in core if nodes[n].get("first_activity"))}
    F["left_on_traced"] = {k: str(v) for k, v in left.items()}

    # ---------- 8. gas funders of the CCTP recipients ----------
    fund = defaultdict(set)
    for s in seeds:
        ch, a = split(s)
        ins = [r for r in by[s] if r.to == a and r.asset == NATIVE and r.kind == "native" and r.time <= seeds[s] + 3600]
        if ins:
            f0 = min(ins, key=lambda r: r.time)
            fund[node(ch, f0.frm)].add(s)
    F["gas_funders"] = {"seeds_with_funding": sum(len(v) for v in fund.values()),
                        "funders": sorted([[k, len(v), labels.get(k) or ""] for k, v in fund.items()], key=lambda x: -x[1])}

    # ---------- 9. lists: Elliptic (30.11 and 09.12), the court's Living List, FBI ----------
    def evm_set(path):
        return {l.strip().lower() for l in open(path, encoding="utf-8") if l.strip().lower().startswith("0x")}
    e30 = evm_set(os.path.join(SRC, "elliptic_blocklist_2026-11-30.csv"))
    e09 = evm_set(os.path.join(SRC, "elliptic_blocklist_2026-12-09.csv"))
    fbi = evm_set(os.path.join(HERE, "sources", "fbi_addresses_2026-10-31.txt"))
    # Living List chain codes (09.12.2026): btc, tron, evm (any EVM chain), solana, xrp, eth, near, avalanche, base, ...
    living = defaultdict(list)
    with open(os.path.join(SRC, "adgm", "living_list_2026-12-09.csv"), encoding="utf-8") as f:
        for x in csv.DictReader(f):
            living[(x["chain"].lower(), x["address"].strip().lower())].append(x)
    LIVING_CODES = {"Ethereum": ("eth", "evm"), "Avalanche": ("avalanche", "evm")}

    def in_living(n):
        ch, a = split(n)
        return [x for code in LIVING_CODES[ch] for x in living.get((code, a), [])]
    lv = {n: in_living(n) for n in core}
    in_e = lambda n: split(n)[1] in e09
    F["lists"] = {"elliptic_30_evm": len(e30), "elliptic_09_evm": len(e09),
                  "core_in_e30": sum(1 for n in core if split(n)[1] in e30), "core_in_e09": sum(1 for n in core if in_e(n)),
                  "seeds_in_e09": sum(1 for n in seeds if in_e(n)), "seeds": len(seeds),
                  "core_in_fbi": sum(1 for n in core if split(n)[1] in fbi),
                  "living_rows": sum(len(v) for v in living.values()),
                  "living_rows_by_code": dict(Counter(k[0] for k, v in living.items() for _ in v)),
                  "core_in_living": sum(1 for n in core if lv[n]),
                  "core_in_living_listed": sum(1 for n in core if any(x["status"] == "listed" for x in lv[n])),
                  "core_in_living_by_code": dict(Counter(x["chain"] for n in core for x in lv[n][:1])),
                  "core_in_either": sum(1 for n in core if in_e(n) or lv[n]),
                  "core_in_neither": sorted(n for n in core if not in_e(n) and not lv[n]),
                  "core_in_e09_not_living": sum(1 for n in core if in_e(n) and not lv[n]),
                  "core_in_living_not_e09": sorted(n for n in core if lv[n] and not in_e(n))}
    btc_in_living = sum(1 for a in btc_dest if living.get(("btc", a.lower())) or living.get(("btc", a)))
    F["btc_destinations"]["in_living"] = btc_in_living
    all_e30 = {l.strip() for l in open(os.path.join(SRC, "elliptic_blocklist_2026-11-30.csv"), encoding="utf-8") if l.strip()}
    F["btc_destinations"]["in_elliptic_30"] = sum(1 for a in btc_dest if a in all_e30)
    # the counts above are per (chain, address); the same address can be traced on both chains
    dist = lambda ns: len({split(n)[1] for n in ns})
    F["lists"]["distinct"] = {"core": dist(core), "seeds": dist(seeds), "core_in_e30": dist(n for n in core if split(n)[1] in e30),
                              "core_in_e09": dist(n for n in core if in_e(n)), "core_in_living": dist(n for n in core if lv[n])}

    # ---------- 10. the "Court Notice" NFT ----------
    latest = c.block_at("Ethereum", T_NFT_CHECK, "before")
    got, when = [], []
    for n in sorted(core):
        ch, a = split(n)
        if ch != "Ethereum":
            continue
        nft, ok = c.account("Ethereum", "tokennfttx", a, 0, latest)
        hits = [x for x in nft if x["contractAddress"].lower() == NFT and x["to"].lower() == a]
        if hits:
            got.append(n)
            when += [int(x["timeStamp"]) for x in hits]
    tok = c._get("https://eth.blockscout.com/api/v2/tokens/" + NFT)
    cnt = c._get("https://eth.blockscout.com/api/v2/tokens/" + NFT + "/counters")
    F["court_nft"] = {"contract": NFT, "holders": tok.get("holders_count"), "transfers": cnt.get("transfers_count"),
                      "core_eth": sum(1 for n in core if split(n)[0] == "Ethereum"), "core_received": len(got),
                      "seeds_received": sum(1 for n in got if n in seeds),
                      "first": utc(min(when)) if when else None, "last": utc(max(when)) if when else None,
                      "checked_to_block": latest}

    F["chronology"] = {
        "first_burn": cc["first"], "last_burn": cc["last"],
        "first_mint": utc(min(m["mint_time"] for m in matched)), "last_mint": utc(max(m["mint_time"] for m in matched)),
        "thor_first": {ch: utc(min(t["time"] for t in thor if t["chain"] == ch)) for ch in ("Ethereum", "Avalanche")},
        "thor_last": {ch: utc(max(t["time"] for t in thor if t["chain"] == ch)) for ch in ("Ethereum", "Avalanche")},
        "cf_first": cf and utc(min(x["time"] for x in cf)), "cf_last": cf and utc(max(x["time"] for x in cf)),
        "first_swap": utc(min(sw["time"] for sw in swaps)), "last_swap": utc(max(sw["time"] for sw in swaps)),
    }
    F["meta"] = {"trace": data["meta"], "analyzed_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
                 "extra_calls": c.calls, "prices_usd_2026_11_04": {k: str(v) for k, v in PRICE.items()},
                 "thresholds": THRESHOLDS, "floor": FLOOR}
    os.makedirs(os.path.join(HERE, "report"), exist_ok=True)
    json.dump(F, open(os.path.join(HERE, "report", "evm_facts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # cache files this analysis read or wrote, for evm_replay_check.py (requests from an empty cache)
    with open(os.path.join(OUT, "analysis_cache_used.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(os.path.basename(x) for x in c.used)) + "\n")
    with open(os.path.join(HERE, "report", "evm_exits.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "chain", "wallet", "to", "label", "group", "asset", "amount", "usd_2026_11_04", "tx"])
        for e in sorted(exits, key=lambda e: e["time"]):
            w.writerow([utc(e["time"]), e["chain"], split(e["wallet"])[1], split(e["to"])[1], e["label"], e["group"],
                        e["asset"], e["amount"], e["usd"], e["tx"]])
    with open(os.path.join(HERE, "report", "evm_thorchain.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "chain", "wallet", "asset", "amount", "target", "destination", "memo", "tx"])
        for t in sorted(thor, key=lambda t: t["time"]):
            w.writerow([utc(t["time"]), t["chain"], split(t["wallet"])[1], t["asset"], t["amount"], t["target"],
                        t["dest"], t["memo"], t["tx"]])
    with open(os.path.join(HERE, "report", "evm_wallets.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["chain", "address", "depth", "entry_utc", "first_activity_utc", "in_elliptic_09_12", "living_list_status"])
        for n in sorted(core, key=lambda n: (nodes[n]["depth"], n)):
            ch, a = split(n)
            fa = nodes[n].get("first_activity")
            w.writerow([ch, a, nodes[n]["depth"], utc(entry[n]), utc(fa) if fa else "", a in e09,
                        "+".join(sorted({x["status"] for x in lv[n]}))])
    print(json.dumps({k: F[k] for k in ("bridge", "usdc_dwell", "nodes", "thorchain", "chainflip", "btc_destinations",
                                        "burn_to_crosschain", "lists", "court_nft")},
                     ensure_ascii=False, default=str)[:6000])


if __name__ == "__main__":
    main(offline="--offline" in sys.argv)
