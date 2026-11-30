# -*- coding: utf-8 -*-
"""Thin Helius client: transfers, identity labels, account owners, transactions.

Standard library only. Every response is cached on disk, so a case can be
re-run and re-checked without spending API credits again.

API key lookup order: HELIUS_API_KEY env var, ./.env (HELIUS_API_KEY=...),
~/.helius_key. The key is never written to logs, cache files or errors.
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request

RPC_URL = "https://mainnet.helius-rpc.com/"
WALLET_API = "https://api.helius.xyz/v1/wallet/"

SOL_MINT = "So11111111111111111111111111111111111111111"  # native SOL in getTransfersByAddress
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
SYSTEM_PROGRAM = "11111111111111111111111111111111"


class HeliusError(RuntimeError):
    pass


def load_key():
    key = os.environ.get("HELIUS_API_KEY", "").strip()
    if not key and os.path.exists(".env"):
        for line in open(".env", encoding="utf-8"):
            if line.strip().startswith("HELIUS_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        path = os.path.expanduser("~/.helius_key")
        if os.path.exists(path):
            key = open(path, encoding="utf-8").read().strip()
    if not key:
        raise HeliusError("No API key: set HELIUS_API_KEY, add it to .env or ~/.helius_key")
    return key


class Helius:
    def __init__(self, cache_dir, key=None, rps=8.0, offline=False):
        self.key = None if offline else (key or load_key())
        self.cache_dir = cache_dir
        self.min_interval = 1.0 / rps
        self.offline = offline
        self._last = 0.0
        self.calls = 0          # network calls actually made
        self.credits = 0        # credits by Helius price list (docs, 30.11.2026)
        os.makedirs(cache_dir, exist_ok=True)

    # ---------- low level ----------

    def _cache_path(self, kind, payload):
        h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
        d = os.path.join(self.cache_dir, kind)
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, h + ".json")

    def _cached(self, kind, payload, fetch):
        path = self._cache_path(kind, payload)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)["response"]
        if self.offline:
            raise HeliusError("offline mode: no cache for %s %s" % (kind, payload))
        resp = fetch()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"request": payload, "fetched_at": int(time.time()), "response": resp}, f)
        os.replace(tmp, path)
        return resp

    def _http(self, url, body=None, headers=None, retries=6):
        hdrs = {"Content-Type": "application/json"}
        hdrs.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        delay = 1.0
        for attempt in range(retries):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(url, data=data, headers=hdrs)
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    self.calls += 1
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                status = e.code
                text = e.read().decode("utf-8", "replace")[:300]
                if status == 404:
                    self.calls += 1
                    return 404, None
                if status in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    time.sleep(delay)
                    delay = min(delay * 2, 30)
                    continue
                raise HeliusError("HTTP %s: %s" % (status, text))
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if attempt < retries - 1:
                    time.sleep(delay)
                    delay = min(delay * 2, 30)
                    continue
                raise HeliusError("network error: %s" % type(e).__name__)
        raise HeliusError("retries exhausted")

    def rpc(self, method, params, credits=1):
        body = {"jsonrpc": "2.0", "id": "1", "method": method, "params": params}
        status, resp = self._http(RPC_URL + "?api-key=" + self.key, body)
        self.credits += credits
        if resp is None or "error" in resp:
            raise HeliusError("%s failed: %s" % (method, (resp or {}).get("error")))
        return resp["result"]

    # ---------- transfers ----------

    def transfers(self, address, mint=None, t_from=None, t_to=None, max_pages=500):
        """All transfer rows of `address` (oldest first) for one mint or all mints.

        Returns (rows, complete). `complete` is False when max_pages was hit.
        """
        payload = {"address": address, "mint": mint, "t_from": t_from, "t_to": t_to,
                   "max_pages": max_pages, "v": 1}

        def fetch():
            rows, token, pages = [], None, 0
            while True:
                cfg = {"limit": 100, "sortOrder": "asc"}
                if mint:
                    cfg["mint"] = mint
                bt = {}
                if t_from is not None:
                    bt["gte"] = int(t_from)
                if t_to is not None:
                    bt["lt"] = int(t_to)
                if bt:
                    cfg["filters"] = {"blockTime": bt}
                if token:
                    cfg["paginationToken"] = token
                res = self.rpc("getTransfersByAddress", [address, cfg], credits=10)
                pages += 1
                rows.extend(res.get("data") or [])
                token = res.get("paginationToken")
                if not token:
                    return {"rows": rows, "complete": True, "pages": pages}
                if pages >= max_pages:
                    return {"rows": rows, "complete": False, "pages": pages}

        r = self._cached("transfers", payload, fetch)
        return r["rows"], r["complete"]

    # ---------- labels and accounts ----------

    def identities(self, addresses):
        """address -> identity dict (or None when Helius/Orb has no label)."""
        out, todo = {}, []
        for a in dict.fromkeys(addresses):
            path = self._cache_path("identity", {"address": a})
            if os.path.exists(path):
                out[a] = json.load(open(path, encoding="utf-8"))["response"]
            else:
                todo.append(a)
        if todo and self.offline:
            raise HeliusError("offline mode: %d identities not cached" % len(todo))
        for i in range(0, len(todo), 100):
            chunk = todo[i:i + 100]
            status, resp = self._http(WALLET_API + "batch-identity", {"addresses": chunk},
                                      headers={"X-Api-Key": self.key})
            self.credits += 100
            if status != 200 or not isinstance(resp, list):
                raise HeliusError("batch-identity failed: HTTP %s" % status)
            got = {x.get("address"): x for x in resp if x.get("address")}
            for a in chunk:
                ident = got.get(a)
                if ident and ident.get("type") in (None, "unknown") and not ident.get("name"):
                    ident = None
                out[a] = ident
                with open(self._cache_path("identity", {"address": a}), "w", encoding="utf-8") as f:
                    json.dump({"request": {"address": a}, "fetched_at": int(time.time()),
                               "response": ident}, f)
        return out

    def account_owners(self, addresses):
        """address -> {"exists", "owner", "lamports", "executable"} as of the query time."""
        out, todo = {}, []
        for a in dict.fromkeys(addresses):
            path = self._cache_path("account", {"address": a})
            if os.path.exists(path):
                out[a] = json.load(open(path, encoding="utf-8"))["response"]
            else:
                todo.append(a)
        if todo and self.offline:
            raise HeliusError("offline mode: %d accounts not cached" % len(todo))
        for i in range(0, len(todo), 100):
            chunk = todo[i:i + 100]
            res = self.rpc("getMultipleAccounts",
                           [chunk, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}])
            ctx_slot = res.get("context", {}).get("slot")
            for a, acc in zip(chunk, res["value"]):
                info = {"exists": acc is not None, "slot": ctx_slot}
                if acc:
                    info.update(owner=acc["owner"], lamports=acc["lamports"],
                                executable=acc["executable"])
                out[a] = info
                with open(self._cache_path("account", {"address": a}), "w", encoding="utf-8") as f:
                    json.dump({"request": {"address": a}, "fetched_at": int(time.time()),
                               "response": info}, f)
        return out

    def first_transfer(self, address):
        """Oldest transfer row ever recorded for `address` (None if there is none)."""
        payload = {"address": address, "first": True}

        def fetch():
            res = self.rpc("getTransfersByAddress", [address, {"limit": 1, "sortOrder": "asc"}],
                           credits=10)
            data = res.get("data") or []
            return data[0] if data else None
        return self._cached("first", payload, fetch)

    def transaction(self, signature):
        payload = {"signature": signature}
        return self._cached("tx", payload, lambda: self.rpc(
            "getTransaction", [signature, {"encoding": "jsonParsed",
                                           "maxSupportedTransactionVersion": 0}]))

    def balance(self, address):
        return self.rpc("getBalance", [address])["value"]
