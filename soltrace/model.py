# -*- coding: utf-8 -*-
"""Normalized transfer rows and asset metadata."""
from collections import namedtuple
from datetime import datetime, timezone
from decimal import Decimal

from .helius import SOL_MINT, USDC_MINT, USDT_MINT

# Mints whose units we can compare against a threshold. Mint addresses:
# USDC — Circle, USDT — Tether (see README, "Sources").
ASSETS = {
    SOL_MINT: "SOL",
    USDC_MINT: "USDC",
    USDT_MINT: "USDT",
}

Transfer = namedtuple("Transfer", "sig slot time frm to mint raw decimals kind tx_idx ix_idx inner_idx")


def normalize(row):
    return Transfer(
        sig=row["signature"],
        slot=row["slot"],
        time=row["blockTime"],
        frm=row.get("fromUserAccount"),
        to=row.get("toUserAccount"),
        mint=row["mint"],
        raw=int(row["amount"]),
        decimals=int(row["decimals"]),
        kind=row["type"],
        tx_idx=row.get("transactionIdx"),
        ix_idx=row.get("instructionIdx"),
        inner_idx=row.get("innerInstructionIdx"),
    )


def key(t):
    """Unique id of one transfer row (the same row is seen from both ends)."""
    return (t.sig, t.ix_idx, t.inner_idx, t.mint, t.frm, t.to, t.raw)


def amount(t):
    return Decimal(t.raw) / (Decimal(10) ** t.decimals)


def symbol(mint):
    return ASSETS.get(mint, mint[:4] + "…" + mint[-4:])


def utc(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def short(addr):
    return addr[:4] + "…" + addr[-4:] if addr else "—"


def solscan_tx(sig):
    return "https://solscan.io/tx/" + sig


def solscan_account(addr):
    return "https://solscan.io/account/" + addr
