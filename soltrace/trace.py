# -*- coding: utf-8 -*-
"""Breadth-first trace of value transfers from seed addresses.

Method (also stated in every report):
  * a node is expanded when it is an ordinary wallet (System Program account or
    a closed account) or carries a malicious label; services (exchanges,
    bridges, DeFi programs, program-owned accounts) are end points;
  * an outgoing transfer of a tracked asset (SOL, USDC, USDT) at or above the
    threshold adds its recipient to the next layer;
  * the amount on an edge is the whole transfer: the tool does not apportion
    "stolen" and "clean" value inside a wallet. Each expanded wallet gets a
    source share instead: the part of its incoming tracked value that came from
    already traced nodes.
"""
from collections import defaultdict
from decimal import Decimal

from .helius import SOL_MINT, USDC_MINT, USDT_MINT, SYSTEM_PROGRAM
from .model import ASSETS, amount, key, normalize

DEFAULT_THRESHOLDS = {SOL_MINT: Decimal("100"), USDC_MINT: Decimal("10000"),
                      USDT_MINT: Decimal("10000")}
# transfers below these amounts are kept in the data but their counterparties
# are not labelled (spam and dust)
DISPLAY_FLOOR = {SOL_MINT: Decimal("1"), USDC_MINT: Decimal("100"), USDT_MINT: Decimal("100")}

SERVICE_CATEGORIES = {
    "Centralized Exchange": "exchange",
    "Cross-chain Bridge": "bridge",
}
MALICIOUS_CATEGORIES = {"Exploiter, Hackers & Scams", "Hacker", "Rugger", "Scammer"}


class Tracer:
    def __init__(self, client, seeds, depth=2, thresholds=None, t_from=None, t_to=None,
                 max_pages_seed=200, max_pages=30, other_pages=5, hub_senders=50, stop=None,
                 log=print):
        self.c = client
        self.seeds = list(seeds)
        self.depth = depth
        self.thr = dict(DEFAULT_THRESHOLDS)
        self.thr.update(thresholds or {})
        self.t_from, self.t_to = t_from, t_to
        self.max_pages_seed, self.max_pages = max_pages_seed, max_pages
        self.other_pages = other_pages
        self.hub_senders = hub_senders
        self.stop = set(stop or [])        # addresses never expanded (e.g. known services)
        self.log = log
        self.nodes = {}                    # addr -> info dict
        self.transfers = {}                # key -> Transfer
        self.by_addr = defaultdict(set)    # addr -> keys of its transfers
        self.labels = {}                   # addr -> identity or None
        self.accounts = {}                 # addr -> account info
        self.program_labels = {}           # owner program -> identity or None

    # ---------- classification ----------

    def classify(self, addrs):
        addrs = [a for a in dict.fromkeys(addrs) if a and a not in self.labels]
        if not addrs:
            return
        self.labels.update(self.c.identities(addrs))
        self.accounts.update(self.c.account_owners(addrs))
        owners = {self.accounts[a].get("owner") for a in addrs if self.accounts[a].get("exists")}
        owners = [o for o in owners if o and o != SYSTEM_PROGRAM and o not in self.program_labels]
        if owners:
            self.program_labels.update(self.c.identities(owners))

    def kind(self, a):
        """wallet | flagged | exchange | bridge | service | program"""
        ident = self.labels.get(a)
        acc = self.accounts.get(a) or {}
        cat = (ident or {}).get("category")
        if cat in MALICIOUS_CATEGORIES:
            return "flagged"
        if cat in SERVICE_CATEGORIES:
            return SERVICE_CATEGORIES[cat]
        if ident and ident.get("type") not in (None, "unknown", "wallet"):
            return "service"
        if acc.get("exists") and acc.get("owner") != SYSTEM_PROGRAM:
            return "program"
        if ident and cat:
            return "service"       # a labelled wallet of a known entity
        return "wallet"

    def label(self, a):
        ident = self.labels.get(a)
        if ident and ident.get("name"):
            return ident["name"]
        acc = self.accounts.get(a) or {}
        if acc.get("exists") and acc.get("owner") not in (None, SYSTEM_PROGRAM):
            pl = self.program_labels.get(acc["owner"])
            return "account of " + (pl["name"] if pl and pl.get("name") else "program " + acc["owner"][:6] + "…")
        return ""

    def expandable(self, a):
        return a not in self.stop and self.kind(a) in ("wallet", "flagged")

    # ---------- helpers ----------

    def _tracked(self, t):
        return t.mint in ASSETS and t.kind == "transfer"

    def rows_of(self, a):
        return [self.transfers[k] for k in self.by_addr.get(a, ())]

    def _add(self, t):
        k = key(t)
        self.transfers[k] = t
        if t.frm:
            self.by_addr[t.frm].add(k)
        if t.to:
            self.by_addr[t.to].add(k)

    def _fetch(self, a, seed):
        """Tracked mints are fetched one by one (complete up to the page cap);
        other tokens come from one capped all-mint query and are kept for the
        overview only."""
        cap = self.max_pages_seed if seed else self.max_pages
        complete, n = True, 0
        for mint in ASSETS:
            rows, ok = self.c.transfers(a, mint, self.t_from, self.t_to, cap)
            complete = complete and ok
            n += len(rows)
            for r in rows:
                self._add(normalize(r))
        rows, ok = self.c.transfers(a, None, self.t_from, self.t_to, self.other_pages)
        self.nodes[a]["other_complete"] = ok
        for r in rows:
            t = normalize(r)
            if t.mint not in ASSETS:
                self._add(t)
        return complete, n

    # ---------- main loop ----------

    def run(self):
        for s in self.seeds:
            self.nodes[s] = {"depth": 0, "parents": [], "expanded": False}
        frontier = list(self.seeds)
        for d in range(self.depth + 1):
            self.log("layer %d: %d addresses to expand" % (d, len(frontier)))
            for i, a in enumerate(frontier):
                complete, n = self._fetch(a, d == 0)
                self.nodes[a].update(expanded=True, complete=complete, rows=n)
                if i % 25 == 0:
                    self.log("  %d/%d  calls=%d credits~%d" % (i, len(frontier), self.c.calls, self.c.credits))
            fset = set(frontier)
            # label counterparties of tracked transfers above the display floor
            cps = set()
            layer = {k for a in frontier for k in self.by_addr.get(a, ())}
            for t in (self.transfers[k] for k in layer):
                if not self._tracked(t) or amount(t) < DISPLAY_FLOOR[t.mint]:
                    continue
                if t.frm in fset and t.to:
                    cps.add(t.to)
                if t.to in fset and t.frm:
                    cps.add(t.frm)
            self.classify(list(cps) + frontier)
            # service-like wallets: many distinct senders -> do not go further
            for a in frontier:
                senders = {t.frm for t in self.rows_of(a)
                           if t.to == a and self._tracked(t) and t.frm
                           and amount(t) >= DISPLAY_FLOOR[t.mint]}
                self.nodes[a]["senders"] = len(senders)
                self.nodes[a]["hub"] = a not in self.seeds and len(senders) > self.hub_senders
            if d == self.depth:
                break
            nxt = []
            for t in sorted((self.transfers[k] for k in layer), key=lambda x: (x.time, x.slot)):
                if t.frm not in fset or not self._tracked(t) or not t.to:
                    continue
                if self.nodes[t.frm].get("hub"):
                    continue
                if amount(t) < self.thr[t.mint]:
                    continue
                if t.to in self.nodes:
                    if t.frm not in self.nodes[t.to]["parents"]:
                        self.nodes[t.to]["parents"].append(t.frm)
                    continue
                self.nodes[t.to] = {"depth": d + 1, "parents": [t.frm], "expanded": False}
                if self.expandable(t.to):
                    nxt.append(t.to)
            frontier = nxt
        # freshness of expanded wallets
        for a, n in self.nodes.items():
            if n.get("expanded"):
                first = self.c.first_transfer(a)
                n["first_activity"] = first["blockTime"] if first else None
        self.log("done: nodes=%d transfers=%d calls=%d credits~%d" % (
            len(self.nodes), len(self.transfers), self.c.calls, self.c.credits))
        return self

    # ---------- aggregates ----------

    def edges(self, only_tracked=True):
        """(from, to, mint) -> {count, total, first, last, sigs}"""
        agg = defaultdict(lambda: {"count": 0, "total": Decimal(0), "first": None, "last": None, "sigs": []})
        for t in self.transfers.values():
            if only_tracked and not self._tracked(t):
                continue
            e = agg[(t.frm, t.to, t.mint)]
            e["count"] += 1
            e["total"] += amount(t)
            e["first"] = t.time if e["first"] is None else min(e["first"], t.time)
            e["last"] = t.time if e["last"] is None else max(e["last"], t.time)
            e["sigs"].append(t.sig)
        return agg

    def entry_times(self):
        """addr -> block time at which the wallet first received traced funds.

        Seeds start at their first row. Any other expanded wallet (hubs excluded)
        gets the time of the earliest tracked transfer of at least DISPLAY_FLOOR it
        received from a wallet that already had an entry time by then. Wallets
        reached only by transfers made before their sender received traced funds
        get no entry time: their activity is not movement of the traced funds."""
        if getattr(self, "_entry", None) is not None:
            return self._entry
        import heapq
        core = {a for a, n in self.nodes.items() if n.get("expanded") and not n.get("hub")}
        entry, heap = {}, []
        for s in self.seeds:
            rows = self.rows_of(s)
            if rows:
                heapq.heappush(heap, (min(t.time for t in rows), s))
        while heap:
            t0, a = heapq.heappop(heap)
            if a in entry:
                continue
            entry[a] = t0
            for t in self.rows_of(a):
                if (t.frm == a and t.to in core and t.to not in entry and t.time >= t0
                        and self._tracked(t) and amount(t) >= DISPLAY_FLOOR[t.mint]):
                    heapq.heappush(heap, (t.time, t.to))
        self._entry = entry
        return entry

    def entry_time(self, a):
        return self.entry_times().get(a)

    def from_traced(self, t):
        """`t` was sent by a traced wallet after that wallet received traced funds."""
        e = self.entry_times().get(t.frm)
        return e is not None and t.time >= e

    def source_share(self, a, mint=SOL_MINT):
        """Share of incoming `mint` value received directly from traced wallets
        (see from_traced). Value coming back from services, e.g. a DEX pool after
        a swap, counts as another source, so the share is a lower bound."""
        inc = [t for t in self.rows_of(a) if t.to == a and t.mint == mint and t.kind == "transfer"]
        tot = sum((amount(t) for t in inc), Decimal(0))
        if not tot:
            return None
        traced = sum((amount(t) for t in inc if self.from_traced(t)), Decimal(0))
        return traced / tot

    def swaps(self, a):
        """Transactions in which the net balance of `a` fell in one tracked asset and rose
        in another (intermediate legs of a multi-hop route cancel out)."""
        by_sig = defaultdict(lambda: {"net": defaultdict(Decimal), "time": None})
        for t in self.rows_of(a):
            if t.mint not in ASSETS or t.kind != "transfer":
                continue
            s = by_sig[t.sig]
            s["time"] = t.time
            if t.frm == a:
                s["net"][t.mint] -= amount(t)
            if t.to == a:
                s["net"][t.mint] += amount(t)
        res = []
        for sig, s in by_sig.items():
            out = {m: -x for m, x in s["net"].items() if x < 0}
            inc = {m: x for m, x in s["net"].items() if x > 0}
            if out and inc:
                res.append((sig, s["time"], out, inc))
        return sorted(res, key=lambda x: x[1])
