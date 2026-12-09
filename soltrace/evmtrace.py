# -*- coding: utf-8 -*-
"""Breadth-first trace on EVM chains, same rules as the Solana tracer (trace.py).

  * seeds are (chain, address) pairs with the time at which traced funds arrived there;
  * a node is expanded when it is an ordinary wallet: an address without contract code
    (or an EIP-7702 delegated account, which is still a key-holder's wallet), or an address
    whose public name tag marks it as an exploiter; contracts (DEXs, bridges, deposit
    channels, mixers) and addresses with a public name tag of a known entity are end points;
  * an outgoing transfer of a tracked asset at or above the threshold adds its recipient
    to the next layer; the amount on an edge is the whole transfer;
  * a wallet that received tracked assets from more than `hub_senders` distinct senders is
    treated as a service (for example an exchange deposit wallet) and not expanded;
  * a wallet's activity counts from its entry time: the earliest transfer it received from a
    wallet that already held traced funds.
"""
import heapq
import json
import os
from collections import defaultdict
from decimal import Decimal

from . import evm
from .evm import ASSETS, NATIVE, Row, amount, node, split, symbol, tracked

THRESHOLDS = {  # about 10,000 USD at CoinGecko daily prices of 4 Nov 2026 (ETH 2,273.63; AVAX 8.51; BTC 77,384.59)
    "ETH": "4", "WETH": "4", "WETH.e": "4", "dETH": "4", "AVAX": "1000", "WAVAX": "1000",
    "USDC": "10000", "USDT": "10000", "DAI": "10000", "USDS": "10000", "WBTC": "0.1", "BTC.b": "0.1",
}
FLOOR = {  # below this a transfer is kept in the data but its counterparty is not classified
    "ETH": "0.05", "WETH": "0.05", "WETH.e": "0.05", "dETH": "0.05", "AVAX": "10", "WAVAX": "10",
    "USDC": "100", "USDT": "100", "DAI": "100", "USDS": "100", "WBTC": "0.001", "BTC.b": "0.001",
}
MALICIOUS_WORDS = ("exploit", "hack", "lazarus", "phish", "scam", "drainer", "heist", "tradertraitor")
EIP7702_PREFIX = "0xef0100"


def _dec(table, chain, asset):
    return Decimal(table[symbol(chain, asset)])


class EvmTracer:
    def __init__(self, client, seeds, t_from, t_to, depth=3, hub_senders=50, known=None, log=print):
        """seeds: {node_id: entry_time}; known: {node_id or 'creator:'+node_id: label} for end points
        identified from primary sources (documentation, verified source code)."""
        self.c = client
        self.seeds = dict(seeds)
        self.t_from, self.t_to = t_from, t_to
        self.depth = depth
        self.hub_senders = hub_senders
        self.known = dict(known or {})
        self.log = log
        self.nodes = {}
        self.rows = {}                    # (chain, tx, idx, frm, to, asset, raw) -> Row
        self.by_node = defaultdict(set)
        self.txs = {}                     # chain:tx -> info of transactions sent by expanded nodes
        self.info = {}                    # node -> address info (contract, name, tags, creator)
        self.blocks = {}

    # ---------- classification ----------

    def _info_eth(self, addr):
        d = self.c.blockscout_address(addr)
        if d.get("_http") == 404:
            return {"contract": False, "name": None, "tags": [], "creator": None, "proxy": None}
        tags = [t.get("name") for t in ((d.get("metadata") or {}).get("tags") or []) if t.get("tagType") == "name"]
        tags += [t.get("label") for t in (d.get("public_tags") or []) if t.get("label")]
        return {"contract": bool(d.get("is_contract")), "name": d.get("name"), "tags": [t for t in tags if t],
                "creator": (d.get("creator_address_hash") or "").lower() or None, "proxy": d.get("proxy_type")}

    def _info_rs(self, chain, addr):
        code = self.c.code(chain, addr)
        if code in ("0x", "", None):
            return {"contract": False, "name": None, "tags": [], "creator": None, "proxy": None}
        if code.lower().startswith(EIP7702_PREFIX):
            return {"contract": True, "name": None, "tags": [], "creator": None, "proxy": "eip7702"}
        return {"contract": True, "name": self.c.source_name(chain, addr), "tags": [],
                "creator": self.c.contract_creation(chain, addr), "proxy": None}

    def classify(self, nodes):
        for n in nodes:
            if n in self.info:
                continue
            chain, addr = split(n)
            if addr == "0x0000000000000000000000000000000000000000" or not addr:
                self.info[n] = {"contract": False, "name": "zero address (mint/burn)", "tags": [], "creator": None,
                                "proxy": None}
                continue
            self.info[n] = self._info_eth(addr) if chain == "Ethereum" else self._info_rs(chain, addr)

    def label(self, n):
        if n in self.known:
            return self.known[n]
        i = self.info.get(n) or {}
        if i.get("creator") and ("creator:" + node(split(n)[0], i["creator"])) in self.known:
            return self.known["creator:" + node(split(n)[0], i["creator"])]
        if i.get("tags"):
            return i["tags"][0]
        if i.get("name"):
            return i["name"]
        if i.get("contract") and i.get("proxy") != "eip7702":
            return "unverified contract"
        return ""

    def kind(self, n):
        """wallet | flagged | service | zero"""
        if split(n)[1] == "0x0000000000000000000000000000000000000000":
            return "zero"
        if n in self.known:
            return "service"
        i = self.info.get(n) or {}
        tags = " ".join(i.get("tags") or []).lower()
        if any(w in tags for w in MALICIOUS_WORDS):
            return "flagged"
        if i.get("creator") and ("creator:" + node(split(n)[0], i["creator"])) in self.known:
            return "service"
        if i.get("contract") and i.get("proxy") != "eip7702":
            return "service"
        if i.get("tags"):
            return "service"
        return "wallet"

    def expandable(self, n):
        return self.kind(n) in ("wallet", "flagged")

    # ---------- data ----------

    def _add(self, r):
        k = (r.chain, r.tx, r.idx, r.frm, r.to, r.asset, r.raw)
        self.rows[k] = r
        self.by_node[node(r.chain, r.frm)].add(k)
        if r.to:
            self.by_node[node(r.chain, r.to)].add(k)

    def rows_of(self, n):
        return [self.rows[k] for k in self.by_node.get(n, ())]

    def _range(self, chain):
        if chain not in self.blocks:
            self.blocks[chain] = (self.c.block_at(chain, self.t_from, "after"),
                                  self.c.block_at(chain, self.t_to, "before"))
        return self.blocks[chain]

    def _fetch(self, n):
        chain, addr = split(n)
        b0, b1 = self._range(chain)
        rows, txs, complete = self.c.rows(chain, addr, b0, b1)
        for r in rows:
            if self.t_from <= r.time < self.t_to:
                self._add(r)
        for h, t in txs.items():
            self.txs[chain + ":" + h] = t
        return complete, len(rows)

    def _significant(self, r):
        return tracked(r) and amount(r) >= _dec(FLOOR, r.chain, r.asset)

    # ---------- main loop ----------

    def run(self):
        for s in self.seeds:
            self.nodes[s] = {"depth": 0, "parents": [], "expanded": False}
        frontier = sorted(self.seeds)
        for d in range(self.depth + 1):
            self.log("layer %d: %d addresses to expand" % (d, len(frontier)))
            for i, n in enumerate(frontier):
                complete, k = self._fetch(n)
                self.nodes[n].update(expanded=True, complete=complete, rows=k)
                if i % 25 == 0:
                    self.log("  %d/%d calls=%d" % (i, len(frontier), self.c.calls))
            fset = set(frontier)
            layer = {k for n in frontier for k in self.by_node.get(n, ())}
            cps = set()
            for r in (self.rows[k] for k in layer):
                if not self._significant(r):
                    continue
                a, b = node(r.chain, r.frm), node(r.chain, r.to) if r.to else None
                if a in fset and b:
                    cps.add(b)
                if b in fset:
                    cps.add(a)
            self.log("  classifying %d counterparties" % len(cps - set(self.info)))
            self.classify(sorted(cps) + frontier)
            for n in frontier:
                senders = {r.frm for r in self.rows_of(n)
                           if node(r.chain, r.to) == n and self._significant(r)}
                self.nodes[n]["senders"] = len(senders)
                self.nodes[n]["hub"] = n not in self.seeds and len(senders) > self.hub_senders
            if d == self.depth:
                break
            nxt = []
            for r in sorted((self.rows[k] for k in layer), key=lambda x: (x.time, x.block, x.tx, x.idx)):
                a = node(r.chain, r.frm)
                if a not in fset or not tracked(r) or not r.to or self.nodes[a].get("hub"):
                    continue
                if amount(r) < _dec(THRESHOLDS, r.chain, r.asset):
                    continue
                b = node(r.chain, r.to)
                if b in self.nodes:
                    if a not in self.nodes[b]["parents"]:
                        self.nodes[b]["parents"].append(a)
                    continue
                self.nodes[b] = {"depth": d + 1, "parents": [a], "expanded": False}
                if self.expandable(b):
                    nxt.append(b)
            frontier = nxt
        self.log("first activity of expanded wallets")
        for n, v in self.nodes.items():
            if v.get("expanded"):
                try:
                    v["first_activity"] = self.first_activity(n)
                except RuntimeError as e:     # the explorer kept failing: record the gap, do not stop the run
                    v["first_activity"] = None
                    v["first_activity_error"] = str(e)[:200]
                    self.log("  first activity not available for %s" % n)
        self.log("done: nodes=%d rows=%d calls=%d" % (len(self.nodes), len(self.rows), self.c.calls))
        return self

    def first_activity(self, n):
        """Time of the earliest transaction or token transfer of the address in its whole history."""
        chain, addr = split(n)
        best = None
        for action in ("txlist", "tokentx", "txlistinternal"):
            d = self.c._rs(chain, module="account", action=action, address=addr, startblock=0,
                           endblock=99999999, page=1, offset=1, sort="asc")
            res = d.get("result")
            if isinstance(res, list) and res:
                t = int(res[0]["timeStamp"])
                best = t if best is None else min(best, t)
        return best

    # ---------- derived ----------

    def entry_times(self):
        """node -> time it first received traced funds (see module docstring)."""
        if getattr(self, "_entry", None) is not None:
            return self._entry
        core = {n for n, v in self.nodes.items() if v.get("expanded") and not v.get("hub")}
        entry, heap = {}, [(t, n) for n, t in self.seeds.items()]
        heapq.heapify(heap)
        while heap:
            t0, n = heapq.heappop(heap)
            if n in entry:
                continue
            entry[n] = t0
            for r in self.rows_of(n):
                b = node(r.chain, r.to) if r.to else None
                if (node(r.chain, r.frm) == n and b in core and b not in entry and r.time >= t0
                        and self._significant(r)):
                    heapq.heappush(heap, (r.time, b))
        self._entry = entry
        return entry

    def save(self, out_dir, meta):
        os.makedirs(out_dir, exist_ok=True)
        rows = sorted(self.rows.values(), key=lambda r: (r.chain, r.time, r.block, r.tx, r.idx))
        data = {"meta": meta, "seeds": self.seeds, "nodes": self.nodes, "info": self.info,
                "known": self.known, "labels": {n: self.label(n) for n in self.info},
                "kinds": {n: self.kind(n) for n in self.info}, "entry": self.entry_times(),
                "txs": self.txs, "rows": [list(r) for r in rows]}
        with open(os.path.join(out_dir, "trace.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return data


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    data["rows"] = [Row(*r) for r in data["rows"]]
    return data
