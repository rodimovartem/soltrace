# -*- coding: utf-8 -*-
"""Command line: python3 -m soltrace trace <address> [options]"""
import argparse
import calendar
import sys
import time
from decimal import Decimal

from . import store
from .helius import Helius, SOL_MINT, USDC_MINT, USDT_MINT
from .trace import Tracer


def ts(s):
    if s is None:
        return None
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M"))


def main(argv=None):
    p = argparse.ArgumentParser(prog="soltrace", description="Trace SOL/USDC/USDT transfers on Solana via Helius")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trace", help="trace transfers from seed addresses")
    t.add_argument("seeds", nargs="+")
    t.add_argument("--depth", type=int, default=2)
    t.add_argument("--min-sol", default="100")
    t.add_argument("--min-usd", default="10000", help="threshold for USDC and USDT")
    t.add_argument("--from", dest="t_from", help="UTC, YYYY-MM-DDTHH:MM")
    t.add_argument("--to", dest="t_to", help="UTC, YYYY-MM-DDTHH:MM (exclusive)")
    t.add_argument("--max-pages", type=int, default=30, help="pages of 100 rows per non-seed address")
    t.add_argument("--stop", nargs="*", default=[], help="addresses never expanded")
    t.add_argument("--cache", default="cache")
    t.add_argument("--out", default="out")
    t.add_argument("--offline", action="store_true", help="use cached responses only")
    a = p.parse_args(argv)

    if a.cmd == "trace":
        c = Helius(a.cache, offline=a.offline)
        thr = {SOL_MINT: Decimal(a.min_sol), USDC_MINT: Decimal(a.min_usd), USDT_MINT: Decimal(a.min_usd)}
        tr = Tracer(c, a.seeds, depth=a.depth, thresholds=thr, t_from=ts(a.t_from), t_to=ts(a.t_to),
                    max_pages=a.max_pages, stop=a.stop).run()
        meta = {"args": {k: v for k, v in vars(a).items() if k not in ("cmd",)},
                "run_at_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
                "api_calls": c.calls, "credits_estimate": c.credits}
        store.save(tr, a.out, meta)
        print("saved to", a.out)


if __name__ == "__main__":
    sys.exit(main())
