# soltrace

Tracing of SOL, USDC and USDT transfers on Solana from open blockchain data, with a report written for compliance teams and investigators. The case in this repository: the Solana leg of the theft from Binance on 29 October 2026.

Report: [English](cases/binance-2026/report/report_en.pdf), [Russian](cases/binance-2026/report/report_ru.pdf). Russian version of this page: [README.ru.md](README.ru.md).

## Task

Start from an address published by law enforcement, follow the funds through new wallets, swaps and bridges, and show where they left the network: which services received them, how much, when, with a transaction signature for every claim. Then check the result against published analyses and set out what the data does and does not establish in legal terms.

## Method

- Transfers come from Helius (`getTransfersByAddress`); every API response is cached, so the whole analysis re-runs offline.
- Breadth-first trace from the seed: a recipient of 100 SOL or 10,000 USDC/USDT or more joins the next level; depth 3.
- Only ordinary wallets and addresses labelled as the attacker are followed. Exchanges, bridges, pools, vaults and other program accounts are end points. A wallet with more than 50 distinct senders is treated as a service: transfers into it count as an exit, its own activity is not attributed to the traced funds.
- A wallet enters the trace with the first transfer it received from a wallet that already held traced funds; anything it did before that is left out.
- Swaps are detected from net balance changes inside one transaction. USDC burns are decoded from the Circle CCTP `DepositForBurn` instruction (amount, destination chain, recipient).
- Red flags follow the FATF report on virtual asset red flag indicators (2020) and the techniques described by Elliptic and Chainalysis; every hit links to a transaction.
- Address labels: Helius Wallet Identity (Orb); three transactions and key labels checked against Solscan.

## Result (Binance case)

From the FBI-listed address `AffzFD…BEaU`, which received 970,521.9 SOL from the Binance hot wallet on 29 October:

- 760 wallets on three levels received the funds; 745 of them (98.0 %) are in Elliptic's blocklist;
- 582,294 SOL were sold for 54,005,927 USDC in 666 swaps on 2 to 4 November; the counterparties were DEX pools, an address labelled Wintermute Liquidity Bot and unlabelled service wallets;
- 53,668,235 USDC were burned on Solana in 610 Circle CCTP transfers, with Ethereum (49,599,075 USDC) and Avalanche (4,069,160 USDC) as destination chains; 209 of the 210 recipient addresses are in Elliptic's blocklist;
- 78,594 SOL from 45 wallets went into the Privacy Cash pool; 106,911 SOL into the Jupiter Lend vault; 14,313 SOL to Relay, LayerSwap and ChainFlip; 2,160 SOL to Changelly.

Of 12 claims from the FBI, Elliptic, Lookonchain, Onchain Lens, Whale Alert and Chainalysis, 9 match the chain data in full and 2 in part (Lookonchain on swapping the SOL for BTC, Elliptic on the outflows of 3 and 4 November). One does not: the Solana Privacy Cash pool alone received more than Elliptic's estimate for its Ethereum and Solana pools together.

The report (in Russian) covers the method, chronology, flow diagram, reconciliation with published analyses, red flags, and a legal section: FATF Recommendations 15 and 20, and Russian law (Federal Laws 282-FZ and 115-FZ, Criminal Code arts. 174 and 174.1 with the Supreme Court Plenum ruling No. 32, Criminal Procedure Code arts. 74, 80, 84, 453). An English version of the report is in `cases/binance-2026/report/`.

## How to run

Python 3.9+. The tracer uses only the standard library; reports need `reportlab` (`pip install -r requirements.txt`).

Helius API key: environment variable `HELIUS_API_KEY`, a `.env` file with `HELIUS_API_KEY=...`, or `~/.helius_key`. `getTransfersByAddress` and Wallet Identity need a paid Helius plan. The key is never written to logs or the cache.

```sh
# 1. trace (about 54,000 Helius credits from an empty cache; free when the cache is present)
python3 -m soltrace trace AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU --depth 3 \
  --from 2026-10-29T20:00 --to 2026-11-30T00:00 \
  --cache cases/binance-2026/cache --out cases/binance-2026/out_d3

# 2. figures for the report
python3 cases/binance-2026/analyze.py cases/binance-2026/out_d3/trace.json \
  cases/binance-2026/elliptic_solana_2026-11-30.txt cases/binance-2026/out_d3/facts.json

# 3. USDC burns via Circle CCTP (one getTransaction per burn); needs the Elliptic blocklist CSV
python3 cases/binance-2026/cctp.py cases/binance-2026/out_d3/trace.json \
  path/to/binance-hack-blocklist.csv cases/binance-2026/sources/fbi_addresses_2026-10-31.txt \
  cases/binance-2026/out_d3/cctp.json

# 4. offline replay check and cost estimate
python3 cases/binance-2026/replay_check.py cases/binance-2026/out_d3/trace.json cases/binance-2026/out_d3/replay.json

# 5. reports
python3 cases/binance-2026/build_report_ru.py cases/binance-2026/out_d3 cases/binance-2026/solscan_checks.json report_ru.pdf graph.svg
python3 cases/binance-2026/build_report_en.py cases/binance-2026/out_d3 cases/binance-2026/solscan_checks.json report_en.pdf

# tests
python3 -m unittest discover -s tests
```

The blocklist is Elliptic's free data feed for this theft ([elliptic.co/binance-hack-2026-blocklist](https://www.elliptic.co/binance-hack-2026-blocklist/), CSV at `https://data-cdn.elliptic.co/blocklists/binance-hack-blocklist.csv`). Elliptic serves the latest version at the same link, so a later download can differ from the copy of 30 November 2026 used here. The Solana addresses from that copy are in `cases/binance-2026/elliptic_solana_2026-11-30.txt`.

## Repository

```
soltrace/            tracer: Helius client with cache, trace, red flags, graph, PDF helpers
tests/               offline tests on a hand-made transfer graph
cases/binance-2026/
  analyze.py         all figures of the report -> facts.json
  cctp.py            USDC burns through Circle CCTP -> cctp.json
  replay_check.py    offline re-run and credit estimate -> replay.json
  build_report_*.py  PDF reports from the JSON files
  report/            reports, diagram, facts.json, cctp.json, wallets.csv
  sources/           verbatim extracts of the norms and FATF texts, Circle CCTP notes, FBI address list
  solscan_checks.json  three transactions checked by hand on Solscan
```

## Limits

Helius covers Solana only; movements on other chains are out of scope. The trace stops at depth 3 and the thresholds above, and follows SOL, USDC and USDT only. The blockchain shows addresses, not their owners: who controls a wallet is established outside the chain, for example by a request to the service that received the funds.
