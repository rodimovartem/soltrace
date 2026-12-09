# -*- coding: utf-8 -*-
"""Re-run the stage 2 trace offline from the cache, compare it with out_evm/trace.json and count
the requests a run from an empty cache would make (trace plus analysis).

python3 cases/binance-2026/evm_analyze.py --offline   # writes out_evm/analysis_cache_used.txt
python3 cases/binance-2026/evm_replay_check.py         # -> report/evm_replay.json
"""
import json
import os
import sys
import tempfile
import time
from collections import Counter
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from soltrace.evm import Client  # noqa: E402
from soltrace.evmtrace import EvmTracer  # noqa: E402
import evm_trace  # noqa: E402

CACHE = os.path.join(HERE, "cache", "evm")
OUT = os.path.join(HERE, "out_evm")


def main():
    saved = json.load(open(os.path.join(OUT, "trace.json"), encoding="utf-8"))
    c = Client(CACHE, offline=True, log=lambda *a: None)
    tr = EvmTracer(c, evm_trace.seeds(), evm_trace.T_FROM, evm_trace.T_TO, depth=3, known=evm_trace.KNOWN,
                   log=lambda *a: None).run()
    with tempfile.TemporaryDirectory() as tmp:
        tr.save(tmp, {})
        again = json.load(open(os.path.join(tmp, "trace.json"), encoding="utf-8"))
    keys = sorted(k for k in saved if k != "meta")
    same = all(json.dumps(saved[k], sort_keys=True) == json.dumps(again[k], sort_keys=True) for k in keys)
    trace_files = {os.path.basename(p) for p in c.used}
    analysis_files = {l.strip() for l in open(os.path.join(OUT, "analysis_cache_used.txt"), encoding="utf-8") if l.strip()}
    hosts = Counter()
    for name in trace_files | analysis_files:
        hosts[urlparse(json.load(open(os.path.join(CACHE, name), encoding="utf-8"))["url"]).netloc] += 1
    out = {"checked_at_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "offline_replay_identical": same,
           "compared_keys": keys, "nodes": len(again["nodes"]), "rows": len(again["rows"]), "network_calls": c.calls,
           "requests_trace": len(trace_files), "requests_analysis": len(analysis_files - trace_files),
           "requests_from_empty_cache": len(trace_files | analysis_files), "by_host": dict(hosts.most_common())}
    json.dump(out, open(os.path.join(HERE, "report", "evm_replay.json"), "w", encoding="utf-8"), indent=1)
    print(out)


if __name__ == "__main__":
    main()
