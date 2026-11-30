# -*- coding: utf-8 -*-
"""Save a finished trace to disk (JSON + CSV) and load it back."""
import csv
import json
import os

from .model import ASSETS, Transfer, amount, solscan_tx, symbol, utc


def save(tr, out_dir, meta):
    os.makedirs(out_dir, exist_ok=True)
    data = {
        "meta": meta,
        "seeds": tr.seeds,
        "nodes": tr.nodes,
        "labels": tr.labels,
        "accounts": tr.accounts,
        "program_labels": tr.program_labels,
        "transfers": [list(t) for t in sorted(tr.transfers.values(), key=lambda x: (x.time, x.slot, x.tx_idx or 0, x.ix_idx or 0, x.inner_idx or 0))],
    }
    with open(os.path.join(out_dir, "trace.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    with open(os.path.join(out_dir, "transfers.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "signature", "from", "to", "asset", "mint", "amount", "type", "explorer"])
        for t in sorted(tr.transfers.values(), key=lambda x: (x.time, x.slot)):
            if t.mint not in ASSETS:
                continue
            w.writerow([utc(t.time), t.sig, t.frm or "", t.to or "", symbol(t.mint), t.mint,
                        str(amount(t)), t.kind, solscan_tx(t.sig)])

    with open(os.path.join(out_dir, "nodes.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["address", "depth", "kind", "label", "expanded", "complete", "hub",
                    "first_activity_utc", "parents"])
        for a, n in sorted(tr.nodes.items(), key=lambda x: (x[1]["depth"], x[0])):
            fa = n.get("first_activity")
            w.writerow([a, n["depth"], tr.kind(a), tr.label(a), n.get("expanded", False),
                        n.get("complete", ""), n.get("hub", ""), utc(fa) if fa else "",
                        " ".join(n.get("parents", []))])

    with open(os.path.join(out_dir, "edges.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["from", "to", "asset", "count", "total", "first_utc", "last_utc"])
        for (a, b, m), e in sorted(tr.edges().items(), key=lambda x: -x[1]["total"]):
            w.writerow([a or "", b or "", symbol(m), e["count"], str(e["total"]), utc(e["first"]), utc(e["last"])])


def load_transfers(path):
    data = json.load(open(path, encoding="utf-8"))
    return data, [Transfer(*t) for t in data["transfers"]]
