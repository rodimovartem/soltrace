# -*- coding: utf-8 -*-
"""Data for EVM chains (Ethereum, Avalanche C-Chain) from free public explorers.

* Routescan (routescan.io), Etherscan-compatible API, no key: token transfers (`tokentx`),
  normal transactions (`txlist`) and internal transactions (`txlistinternal`) of an address.
  The keyless tier allows 2 requests per second and 10,000 per day.
* Blockscout (eth.blockscout.com), API v2: what an Ethereum address is (contract or not,
  verified contract name, creator, public name tags). Used for labels only.

Every response is cached on disk under its URL hash, so a run can be repeated offline.
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import namedtuple
from datetime import datetime, timezone
from decimal import Decimal

CHAINS = {
    "Ethereum": {"id": 1, "native": "ETH", "explorer": "https://etherscan.io"},
    "Avalanche": {"id": 43114, "native": "AVAX", "explorer": "https://snowtrace.io"},
}
NATIVE = "native"

# Assets whose amounts are compared with a threshold. Token contracts are matched by address,
# never by symbol: fake tokens with look-alike symbols are sent to these wallets.
ASSETS = {
    "Ethereum": {
        NATIVE: "ETH",
        "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": "WETH",
        "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": "USDC",
        "0xdac17f958d2ee523a2206206994597c13d831ec7": "USDT",
        "0x6b175474e89094c44da98b954eedeac495271d0f": "DAI",
        "0xdc035d45d973e3ec169d2276ddab16f1e407384f": "USDS",
        "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599": "WBTC",
        # Velora "Delta Wrapped Native" (velora.xyz/docs/resources/chains-and-contracts.md): ETH wrapped for a Delta order
        "0x0a0d53b6684c7b32b4cbef5fe8483bfcc8406742": "dETH",
    },
    "Avalanche": {
        NATIVE: "AVAX",
        "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7": "WAVAX",
        "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e": "USDC",
        "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7": "USDT",
        "0x152b9d0fdc40c096757f570a51e494bd4b943e50": "BTC.b",
        "0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab": "WETH.e",
    },
}
STABLE = {"USDC", "USDT", "DAI", "USDS"}

ROUTESCAN = "https://api.routescan.io/v2/network/mainnet/evm/%d/etherscan/api"
BLOCKSCOUT = "https://eth.blockscout.com/api/v2"
CHAINFLIP_GQL = "https://explorer-service-processor.chainflip.io/graphql"
UA = {"User-Agent": "soltrace/0.2 (+https://github.com/rodimovartem/soltrace)"}

Row = namedtuple("Row", "chain tx idx block time frm to asset raw decimals kind method")


def amount(r):
    return Decimal(r.raw) / (Decimal(10) ** r.decimals)


def symbol(chain, asset):
    return ASSETS[chain].get(asset, asset[:6] + "…" + asset[-4:])


def tracked(r):
    return r.asset in ASSETS[r.chain]


def utc(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def node(chain, addr):
    return chain + ":" + addr.lower()


def split(n):
    chain, addr = n.split(":", 1)
    return chain, addr


def explorer_tx(chain, tx):
    return CHAINS[chain]["explorer"] + "/tx/" + tx


def explorer_address(chain, addr):
    return CHAINS[chain]["explorer"] + "/address/" + addr


class Offline(Exception):
    pass


class Client:
    def __init__(self, cache_dir, offline=False, interval=0.55, log=print):
        self.cache = cache_dir
        self.offline = offline
        self.interval = interval
        self.log = log
        self.calls = 0                    # network requests made
        self.used = set()                 # cache files read or written in this run (= requests from an empty cache)
        self._last = 0.0
        os.makedirs(cache_dir, exist_ok=True)

    # ---------- transport ----------

    def _get(self, url):
        path = os.path.join(self.cache, hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")
        self.used.add(path)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)["body"]
        if self.offline:
            raise Offline(url)
        for attempt in range(8):
            wait = self.interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                    body = json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(3 * (attempt + 1))
                    continue
                if e.code == 404:
                    body = {"_http": 404}
                else:
                    raise
            except (urllib.error.URLError, OSError):  # OSError covers socket.timeout on Python 3.9
                time.sleep(3 * (attempt + 1))
                continue
            if isinstance(body, dict) and "rate limit" in str(body.get("result", "")).lower():
                time.sleep(3 * (attempt + 1))
                continue
            self.calls += 1
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"url": url, "fetched_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
                           "body": body}, f, ensure_ascii=False)
            return body
        raise RuntimeError("giving up: " + url)

    def post_json(self, url, payload):
        """POST with the same cache (key = URL + body); used for Chainflip's explorer GraphQL API."""
        body = json.dumps(payload, sort_keys=True)
        path = os.path.join(self.cache, hashlib.sha256((url + "\n" + body).encode()).hexdigest()[:32] + ".json")
        self.used.add(path)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)["body"]
        if self.offline:
            raise Offline(url)
        for attempt in range(6):
            wait = self.interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                req = urllib.request.Request(url, data=body.encode(), headers=dict(UA, **{"content-type": "application/json"}))
                with urllib.request.urlopen(req, timeout=90) as r:
                    res = json.loads(r.read().decode("utf-8"))
            except (urllib.error.URLError, OSError):  # OSError covers socket.timeout on Python 3.9
                time.sleep(3 * (attempt + 1))
                continue
            self.calls += 1
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"url": url, "request": payload, "fetched_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
                           "body": res}, f, ensure_ascii=False)
            return res
        raise RuntimeError("giving up: " + url)

    def chainflip_swap(self, deposit_tx):
        """Chainflip swap request opened by a deposit transaction: source and destination asset,
        destination address, deposited amount (explorer-service-processor.chainflip.io, the API of
        scan.chainflip.io)."""
        q = ("query($r:String!){ txRef: transactionRefByRef(ref:$r){ ref swap: swapRequestBySwapRequestId "
             "{ nativeId sourceAsset destinationAsset destinationAddress depositAmount } "
             "failedDeposit: failedDepositByFailedDepositId { reason } } }")
        d = self.post_json(CHAINFLIP_GQL, {"query": q, "variables": {"r": deposit_tx}})
        ref = ((d.get("data") or {}).get("txRef")) or {}
        if ref.get("swap"):
            return ref["swap"]
        if ref.get("failedDeposit"):
            return {"failed": ref["failedDeposit"].get("reason")}
        return None

    def chainflip_outcome(self, native_id):
        """What a Chainflip swap request paid out: the egress of the destination asset and the refund
        egress of the source asset (amounts in base units), from the same explorer API."""
        q = ("query($id:BigInt!){ allSwapRequests(condition:{nativeId:$id}){ nodes { nativeId depositAmount "
             "egressId refundEgressId egress: egressByEgressId { amount asset } "
             "refund: egressByRefundEgressId { amount asset } } } }")
        d = self.post_json(CHAINFLIP_GQL, {"query": q, "variables": {"id": str(native_id)}})
        nodes = (((d.get("data") or {}).get("allSwapRequests")) or {}).get("nodes") or []
        return nodes[0] if nodes else None

    def _rs(self, chain, **params):
        return self._get(ROUTESCAN % CHAINS[chain]["id"] + "?" + urllib.parse.urlencode(params))

    # ---------- Routescan ----------

    def block_at(self, chain, ts, closest="after"):
        d = self._rs(chain, module="block", action="getblocknobytime", timestamp=int(ts), closest=closest)
        return int(d["result"])

    def account(self, chain, action, addr, start_block, end_block, max_rows=20000, key="address"):
        """All rows of `action` (tokentx | txlist | txlistinternal | tokennfttx) for `addr` in the
        block range; key="contractaddress" lists all transfers of one token contract instead.
        The API returns at most 10,000 rows per query, so after 10 pages of 1,000 the range
        restarts at the last block seen. Returns (rows, complete)."""
        rows, seen, start = [], set(), start_block
        while True:
            last_block, got = None, 0
            for page in range(1, 11):
                params = {"module": "account", "action": action, key: addr, "startblock": start,
                          "endblock": end_block, "page": page, "offset": 1000, "sort": "asc"}
                d = self._rs(chain, **params)
                res = d.get("result")
                if not isinstance(res, list):
                    if "No transactions found" in str(d.get("message", "")) or res in ([], None, ""):
                        res = []
                    else:
                        raise RuntimeError("%s %s %s: %s" % (chain, action, addr, str(d)[:300]))
                for x in res:
                    k = (x.get("hash"), x.get("logIndex"), x.get("traceId"), x.get("from"), x.get("to"), x.get("value"), x.get("tokenID"))
                    if k not in seen:
                        seen.add(k)
                        rows.append(x)
                got += len(res)
                if res:
                    last_block = int(res[-1]["blockNumber"])
                if len(res) < 1000:
                    return rows, True
                if len(rows) >= max_rows:
                    return rows, False
            if last_block is None or last_block == start:
                return rows, False
            start = last_block

    def code(self, chain, addr):
        d = self._rs(chain, module="proxy", action="eth_getCode", address=addr, tag="latest")
        return d.get("result") or "0x"

    def source_name(self, chain, addr):
        d = self._rs(chain, module="contract", action="getsourcecode", address=addr)
        res = d.get("result")
        if isinstance(res, list) and res:
            return res[0].get("ContractName") or None
        return None

    def contract_creation(self, chain, addr):
        d = self._rs(chain, module="contract", action="getcontractcreation", contractaddresses=addr)
        res = d.get("result")
        if isinstance(res, list) and res:
            return res[0].get("contractCreator", "").lower() or None
        return None

    # ---------- Blockscout (labels, Ethereum only) ----------

    def blockscout_address(self, addr):
        return self._get(BLOCKSCOUT + "/addresses/" + addr)

    # ---------- normalized view ----------

    def rows(self, chain, addr, start_block, end_block):
        """Value transfers touching `addr`: ERC-20 transfers, native value of successful normal
        transactions and successful internal transactions. Returns (rows, txs, complete); `txs`
        maps hash -> {to, method, input, value} for transactions sent by `addr`."""
        addr = addr.lower()
        out, txs, complete = [], {}, True
        tok, ok = self.account(chain, "tokentx", addr, start_block, end_block)
        complete &= ok
        for x in tok:
            out.append(Row(chain, x["hash"], "t" + str(x.get("logIndex", "")), int(x["blockNumber"]),
                           int(x["timeStamp"]), x["from"].lower(), (x["to"] or "").lower(),
                           x["contractAddress"].lower(), int(x["value"] or 0), int(x.get("tokenDecimal") or 0),
                           "token", (x.get("functionName") or "").split("(")[0]))
        txl, ok = self.account(chain, "txlist", addr, start_block, end_block)
        complete &= ok
        for x in txl:
            if x["from"].lower() == addr:
                txs[x["hash"]] = {"from": addr, "to": (x.get("to") or "").lower(), "value": x["value"],
                                  "method": (x.get("functionName") or "").split("(")[0],
                                  "input": x.get("input", "")[:4000], "error": x.get("isError") == "1",
                                  "time": int(x["timeStamp"])}
            if x.get("isError") == "1" or int(x["value"] or 0) == 0:
                continue
            out.append(Row(chain, x["hash"], "n", int(x["blockNumber"]), int(x["timeStamp"]), x["from"].lower(),
                           (x.get("to") or "").lower(), NATIVE, int(x["value"]), 18, "native",
                           (x.get("functionName") or "").split("(")[0]))
        itx, ok = self.account(chain, "txlistinternal", addr, start_block, end_block)
        complete &= ok
        for x in itx:
            if x.get("isError") == "1" or int(x["value"] or 0) == 0:
                continue
            out.append(Row(chain, x["hash"], "i" + str(x.get("traceId", "")), int(x["blockNumber"]),
                           int(x["timeStamp"]), x["from"].lower(), (x.get("to") or "").lower(), NATIVE,
                           int(x["value"]), 18, "internal", ""))
        return out, txs, complete
