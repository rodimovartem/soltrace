# Stage 2 (Ethereum, Avalanche): sources

Opened on 9 December 2026. Raw copies are in `sources/raw/evm`, `sources/raw/adgm` and `sources/raw` (not in git: size and third-party files); this file records what each source establishes.

## Data

| Source | What it gives | How it is used |
|---|---|---|
| Routescan Etherscan-compatible API, `api.routescan.io/v2/network/mainnet/evm/{1,43114}/etherscan/api`, keyless tier (2 req/s, 10,000/day, routescan.io/docs/plans-and-limits/rate-limits) | `tokentx`, `txlist`, `txlistinternal`, `getblocknobytime`, `eth_getCode`, `getsourcecode`, `getcontractcreation`, `eth_call`, `eth_getTransactionByHash`, `tokennfttx` | all transfers of the trace; contract or wallet; contract names on Avalanche |
| Blockscout API v2, `eth.blockscout.com/api/v2` | address info: contract flag, verified name, creator, public name tags | labels of Ethereum counterparties. Not used for transfers: on 9.12.2026 its per-address internal-transaction list returned "Some internal transactions within this block range have not yet been processed" |
| Chainflip explorer API, `explorer-service-processor.chainflip.io/graphql` (the API behind scan.chainflip.io), query `transactionRefByRef` | swap request opened by a deposit transaction: source and destination asset, destination address, deposited amount; query `allSwapRequests(condition:{nativeId})`: payout egress and refund egress (`egressByEgressId`, `egressByRefundEgressId`, amounts in base units); for rejected deposits `failedDepositByFailedDepositId { reason refundEgressId }` | where USDC/ETH sent into Chainflip deposit channels was paid out; refunds netted out (5 of 64 swaps, 531,050.452001 USDC, checked 9.12.2026) |
| CoinGecko `/api/v3/coins/{ethereum,avalanche-2,bitcoin}/history?date=04-11-2026` | daily prices of 4 Nov 2026: ETH 2,273.63; AVAX 8.51; BTC 77,384.59 USD | thresholds (about 10,000 USD) and USD estimates in summaries |

## Identification of contracts

| Contract | Address | Primary source |
|---|---|---|
| USDC, USDT, DAI, USDS, WETH, WBTC (Ethereum); USDC, USDt, WAVAX, BTC.b, WETH.e (Avalanche) | see `soltrace/evm.py`, `ASSETS` | token name, symbol and decimals read from the contracts (Blockscout token API, Routescan `tokentx`), 9.12.2026 |
| Circle CCTP V2: TokenMessengerV2, TokenMessengerWithFees, MessageTransmitterV2, TokenMinterV2 | same on both chains, see `evm_trace.py` | developers.circle.com/cctp/references/contract-addresses (`raw/evm/circle_cctp_addresses.html`) |
| Chainflip Vault (Ethereum) | 0xF5e10380213880111522dd0efD3dbb45b9f62Bcc | docs.chainflip.io/protocol/supported-chains-assets/mainnet-addresses, "Last updated on September 21, 2026"; deposit channels are `Deposit` contracts created by the Vault (verified source `Vault.sol`, `Deposit.sol`) |
| THORChain Router | Ethereum 0xD37BbE5744D730a1d98d8DC97c42F0Ca46aD7146; Avalanche 0x00dc6100103BC402d490aEE3F9a5560cBd91f1d4 | THORChain `/thorchain/inbound_addresses` through gateway.liquify.com, the endpoint named in dev.thorchain.org/concepts/querying-thorchain.html (`raw/evm/thor_inbound_addresses_2026-12-09.json`). On 9.12.2026 both chains were reported as `halted: true` |
| Velora Delta; Velora Augustus v6.2 | 0x0000000000bbf5c5fd284e657f01bd000933c96d; 0x6a000f20005980200259b80c5102003040001068 | velora.xyz/docs/resources/chains-and-contracts.md (`raw/evm/velora_chains_and_contracts.md`) |
| Sky LitePSM USDC (USDC ⇄ DAI at 1:1) | 0xf6e72db5454dd049d0788e411b06cfaf16853042 | Sky ChainLog 0xdA0Ab1e0017DEbCd72Be8599041a2aa3bA7e740F, `getAddress("MCD_LITE_PSM_USDC_A")`, eth_call 9.12.2026 |

## Lists

| List | Copy | Note |
|---|---|---|
| Elliptic blocklist for the theft | `raw/elliptic_blocklist_2026-11-30.csv` (stage 1) and `raw/elliptic_blocklist_2026-12-09.csv` (Last-Modified 09 Dec 2026 07:59:29 GMT) | data-cdn.elliptic.co/blocklists/binance-hack-blocklist.csv |
| Living List of the ADGM proceedings | `raw/adgm/living_list_2026-12-09.csv`, 70,033 rows | published by the Applicant under para 11 of the Proprietary Injunction and Delivery Up Order of 18.11.2026 at exploiter-api.investigation.hashdit.io/v1/export?format=csv; columns incident, version, chain, address, role, status, hop, first_seen_tx, first_seen_at, reason_code, delist_reason, added_version, updated_version, tier, sources |
| FBI addresses | `sources/fbi_addresses_2026-10-31.txt` (stage 1) | |

## ADGM proceedings ADGMCFI-PCA-2026-007

`raw/adgm/Combined_Service_Orders_and_Claim.pdf`, 160 pages, public.bnbstatic.com/static/pdf/Combined_Service_Orders_and_Claim.pdf (Last-Modified 30 Nov 2026 09:50:39 GMT). Read in the PDF:

- p. 1: service notice: Worldwide Freezing Injunction and Information Order and Proprietary Injunction and Delivery Up Order, both dated 18 November 2026, Court of First Instance of the ADGM Courts, proceedings ADGMCFI-PCA 2026-007; Return Date hearing 1 December 2026.
- pp. 3–: Proprietary Injunction and Delivery Up Order. Applicant: Nest Clearing and Custody Limited. Para 11: Living List, published daily, "verified against prevailing Elliptic data at the point of publication". Para 32 (PDF p. 10): alternative service, incl. "by delivering to each of the addresses listed in Schedule C (the "Service Addresses") a transaction of nil value carrying a notice in English, Korean and Chinese in respect of the documents being served, and containing a link to the Service Website".
- p. 4: para 1(b), Category B Respondents are persons unknown "other than persons in Category A or Category C, or the Freezing Respondents". p. 6: para 9, the Freezing Respondents "must not lift, suspend or release any freeze, blocklisting or other restriction…". p. 8: para 19, delivery up orders against the Freezing Respondents adjourned to the Return Date. p. 15: Schedule B, "Freezing Defendants" = Fourth to Tenth and Twelfth to Twenty-Second Defendants, Circle Internet Financial, LLC first, Chainflip Labs GmbH among them.
- pp. 121–: Particulars of Claim (issued 29 November 2026, service notice p. 89). Para 30.1 (p. 133): Frozen Tokens "as identified by Binance and detailed in the Frozen Assets Tracker … as at 26 November 2026", first entry "Circle. 824,842,425.427942 USDC on Ethereum as frozen across five wallets".
- pp. 59–: Worldwide Freezing Injunction and Information Order, Justice William Stone SBS KC, 18 November 2026, case number ADGMCFI-PCA-2026-007; para 24 (PDF p. 64): a nil-value transaction with a notice to the Service Addresses listed in Schedule B of that order, for service on the Identified Respondents, who are "only the First Respondents, being the persons unknown who, on or about 29 October 2026, caused or procured the transfer of the Misappropriated Assets from the Identified Wallets" (para 1(c), p. 60). Case number: "ADGMCFI-PCA 2026-007" on pp. 1 and 3, "ADGMCFI-PCA-2026-007" on p. 59.

"Court Notice" NFT: ERC-721 contract 0x18e3B8A95ce287023158739AB692905B360C6131, name and symbol "ADGMCFI-PCA-2026-007", unverified source, created by 0xb602DC5c976eF38cd051f584D0DF8e5b3C5e12f7 (no public tag on Blockscout). Token metadata: "Court Notice", "ADGM Courts", case number, "Served To" the holder's address, a link and a SHA-256. On 9.12.2026 the link (safu.im/r1mUOyLF) answered GET with HTTP 302 to public.bnbstatic.com/static/pdf/Combined_Service_Orders_and_Claim.pdf (a HEAD request returned 404), and the SHA-256 in the metadata equals the SHA-256 of that PDF (report/evm_nft_check.json). Who sent the NFT cannot be established from the blockchain.

## USDC blacklist

`usdc_impl_source.sol` (FiatTokenV2_2): `blacklist` and `unBlacklist` are `onlyBlacklister`, `updateBlacklister` is `onlyOwner`; transfer functions carry `notBlacklisted(from) notBlacklisted(to)` (and `msg.sender`). On 9.12.2026 `blacklister()` (eth_call 0xbd102430) returned 0x0a06be16275b95a7d2567fbdae118b36c7da78f9 on Ethereum, the sender of both blacklisting transactions in the report (evm_facts.json, `usdc_blacklisted`). The saved sources contain no label tying that address to Circle; the report names the role and does not name the operator of the address.
