# soltrace

Tracing of stolen funds from open blockchain data across Solana, Ethereum and Avalanche, with reports written for compliance teams and investigators. The case in this repository: the funds stolen from Binance on 29 October 2026 that passed through Solana.

Reports:
- part 1, Solana: [English](cases/binance-2026/report/report_en.pdf), [Russian](cases/binance-2026/report/report_ru.pdf);
- part 2, Ethereum and Avalanche: [English](cases/binance-2026/report/report_evm_en.pdf), [Russian](cases/binance-2026/report/report_evm_ru.pdf).

Russian version of this page: [README.ru.md](README.ru.md).

## Task

Start from an address published by law enforcement, follow the funds through new wallets, swaps and bridges, and show where they left each network: which services received them, how much, when, with a transaction for every claim. Then check the result against published analyses and address lists and set out what the data does and does not establish in legal terms.

## Method

Part 1 (Solana):

- Transfers come from Helius (`getTransfersByAddress`); every API response is cached, so the whole analysis re-runs offline.
- Breadth-first trace from the seed: a recipient of 100 SOL or 10,000 USDC/USDT or more joins the next level; depth 3.
- Only ordinary wallets and addresses labelled as the attacker are followed. Exchanges, bridges, pools, vaults and other program accounts are end points. A wallet with more than 50 distinct senders is treated as a service: transfers into it count as an exit, its own activity is not attributed to the traced funds.
- A wallet enters the trace with the first transfer it received from a wallet that already held traced funds; anything it did before that is left out.
- Swaps are detected from net balance changes inside one transaction. USDC burns are decoded from the Circle CCTP `DepositForBurn` instruction (amount, destination chain, recipient).
- Red flags follow the FATF report on virtual asset red flag indicators (2020); every hit links to a transaction.

Part 2 (Ethereum, Avalanche) uses the same rules from the 211 (chain, address) pairs that received USDC minted after the CCTP burns:

- Transfers come from the free Routescan API (ERC-20 transfers, transactions, internal transactions), address labels from Blockscout. Every response is cached; an offline re-run gives the same trace.
- Tokens are matched by contract address, never by symbol: the traced wallets receive fake look-alike tokens and zero-value transfers (address poisoning).
- Contracts are end points; each key service is identified from its own documentation or on-chain registry: Circle CCTP V2, Chainflip Vault and its deposit channels, THORChain routers (`inbound_addresses`), Velora Delta and Augustus v6.2, Sky LitePSM (ChainLog).
- THORChain deposit memos are decoded (destination asset and address), router refunds (`REFUND`) are netted out; Chainflip swaps, their payouts and refunds are resolved through the Chainflip explorer API from the deposit transaction hash; refunds are netted out.
- Lists for comparison: Elliptic's blocklist and the Living List published under the ADGM court order in case ADGMCFI-PCA-2026-007.

## Result (Binance case)

Part 1. From the FBI-listed address `AffzFD…BEaU`, which received 970,521.9 SOL from the Binance hot wallet on 29 October:

- 760 wallets on three levels received the funds; 745 of them (98.0 %) are in Elliptic's blocklist;
- 582,294 SOL were sold for 54,005,927 USDC in 666 swaps on 2 to 4 November;
- 53,668,235 USDC were burned on Solana in 610 Circle CCTP transfers, with Ethereum (49,599,075 USDC) and Avalanche (4,069,160 USDC) as destination chains;
- 78,594 SOL from 45 wallets went into the Privacy Cash pool; 106,911 SOL into the Jupiter Lend vault; 14,313 SOL to Relay, LayerSwap and ChainFlip; 2,160 SOL to Changelly.

Of 12 claims from the FBI, Elliptic, Lookonchain, Onchain Lens, Whale Alert and Chainalysis, 9 match the chain data in full, 2 in part and 1 does not.

Part 2. On Ethereum and Avalanche:

- every one of the 610 burns has its USDC mint on the destination chain (median delay 28 s); the USDC left the recipient addresses after a median of 60 s;
- 467 swaps: on Ethereum 39,408,644 USDC for 17,155 ETH in 352 swaps through Velora Delta (18,290 ETH from all stablecoin swaps); on Avalanche 3,967,120 USDC for 462,620 AVAX through Velora Augustus v6.2;
- THORChain received 18,081 ETH and 380,044 AVAX net of refunds, every memo naming BTC; Chainflip channels accepted 8,775,279 USDC and, net of refunds of 531,050 USDC, swapped 8,244,228 USDC for BTC; its broker rejected 10 deposits of 1,031,747 USDC;
- the THORChain memos and the Chainflip swaps name 52 Bitcoin addresses for the BTC payouts, all of them in Elliptic's blocklist and in the Living List; of the 256 traced wallets 252 are in Elliptic's blocklist and 254 in the Living List;
- 2 of the 210 recipient addresses were put on the USDC blacklist, both after the USDC had left them;
- 226 of the 228 traced wallets on Ethereum received a "Court Notice" NFT with the ADGM case number on 1 December; its SHA-256 equals the hash of the published court document bundle.

Reconciliation with Elliptic: the route SOL → USDC → Ethereum → ETH → bitcoin matches; "each batch taking about an hour" matches in part (of 366 deposits, 326 came within an hour of the latest burn before them and 135 within an hour of the earliest); "about 12,200 ETH by the evening of November 4" does not match (the traced wallets alone deposited 17,094 ETH net by 18:00 UTC).

The reports cover the method, chronology, flow diagram, reconciliation, FATF red flags and a legal section: part 1 on FATF Recommendations 15 and 20 and Russian law (Federal Laws 282-FZ and 115-FZ, Criminal Code arts. 174 and 174.1 with Supreme Court Plenum ruling No. 32, Criminal Procedure Code arts. 74, 80, 84, 453); part 2 on the ADGM freezing and proprietary orders, service of documents through the blockchain and stablecoin freezes by the issuer.

## How to run

Python 3.9+. The tracers use only the standard library; reports need `reportlab` (`pip install -r requirements.txt`).

Part 1 needs a Helius API key: environment variable `HELIUS_API_KEY`, a `.env` file with `HELIUS_API_KEY=...`, or `~/.helius_key`. `getTransfersByAddress` and Wallet Identity need a paid Helius plan. Part 2 needs no key. Keys are never written to logs or the cache.

```sh
# part 1: trace (about 54,000 Helius credits from an empty cache; free when the cache is present)
python3 -m soltrace trace AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU --depth 3 \
  --from 2026-10-29T20:00 --to 2026-11-30T00:00 \
  --cache cases/binance-2026/cache --out cases/binance-2026/out_d3
python3 cases/binance-2026/analyze.py cases/binance-2026/out_d3/trace.json \
  cases/binance-2026/elliptic_solana_2026-11-30.txt cases/binance-2026/out_d3/facts.json
python3 cases/binance-2026/cctp.py cases/binance-2026/out_d3/trace.json \
  path/to/binance-hack-blocklist.csv cases/binance-2026/sources/fbi_addresses_2026-10-31.txt \
  cases/binance-2026/out_d3/cctp.json
python3 cases/binance-2026/replay_check.py cases/binance-2026/out_d3/trace.json cases/binance-2026/out_d3/replay.json
python3 cases/binance-2026/build_report_ru.py cases/binance-2026/out_d3 cases/binance-2026/solscan_checks.json report_ru.pdf graph.svg
python3 cases/binance-2026/build_report_en.py cases/binance-2026/out_d3 cases/binance-2026/solscan_checks.json report_en.pdf

# part 2: about 3,900 requests from an empty cache (Routescan's free tier allows 10,000 a day);
# evm_analyze.py expects the Elliptic blocklists, the Living List and the ADGM bundle under sources/raw (see sources/evm_sources.md)
python3 cases/binance-2026/evm_trace.py          # -> out_evm/trace.json
python3 cases/binance-2026/evm_analyze.py        # -> report/evm_facts.json and report/evm_*.csv
python3 cases/binance-2026/evm_replay_check.py   # offline re-run of the trace -> report/evm_replay.json
python3 cases/binance-2026/build_report_evm.py ru cases/binance-2026/report/report_evm_ru.pdf cases/binance-2026/report/graph_evm.svg
python3 cases/binance-2026/build_report_evm.py en cases/binance-2026/report/report_evm_en.pdf
# add --offline to evm_trace.py / evm_analyze.py to re-run from the cache only

# tests
python3 -m unittest discover -s tests
```

The blocklist is Elliptic's free data feed for this theft ([elliptic.co/binance-hack-2026-blocklist](https://www.elliptic.co/binance-hack-2026-blocklist/), CSV at `https://data-cdn.elliptic.co/blocklists/binance-hack-blocklist.csv`). Elliptic serves the latest version at the same link, so a later download can differ from the copies of 30 November and 9 December 2026 used here. The Solana addresses from the first copy are in `cases/binance-2026/elliptic_solana_2026-11-30.txt`.

## Repository

```
soltrace/            part 1: Helius client with cache, trace, red flags, graph, PDF helpers
  evm.py             part 2: Routescan / Blockscout / Chainflip client with cache
  evmtrace.py        part 2: EVM tracer (same rules as part 1)
tests/               offline tests on hand-made transfer graphs
cases/binance-2026/
  analyze.py, cctp.py, replay_check.py, build_report_{ru,en}.py   part 1
  evm_trace.py, evm_analyze.py, evm_replay_check.py, build_report_evm.py   part 2
  report/            reports, diagrams, facts and CSV files of both parts
  sources/           extracts of the norms and FATF texts, FBI address list, part 2 source registry (evm_sources.md)
  solscan_checks.json  part 1: three transactions checked by hand on Solscan
```

## Limits

The traces stop at depth 3 and the thresholds above. The amount on an edge is the whole transfer: funds inside a wallet are not split into stolen and other, so the share of SOL sale proceeds in any single THORChain deposit is not established. BTC payouts on the Bitcoin network were not checked; payout addresses come from THORChain memos and the Chainflip API. The blockchain shows addresses, not their owners: who controls a wallet is established outside the chain, for example by a request to the service that received the funds.
