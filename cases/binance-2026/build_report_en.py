# -*- coding: utf-8 -*-
"""English PDF report for the case: translation of the Russian report, same figures and sources.

python3 cases/binance-2026/build_report_en.py <out dir with facts.json, cctp.json, replay.json> <solscan_checks.json> <out.pdf>

Russian legal texts are rendered as unofficial translations without quotation marks; the Russian report
quotes them verbatim (sources/norms_ru.md). FATF and Elliptic are quoted in the original English.
"""
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import KeepTogether, PageBreak, SimpleDocTemplate  # noqa: E402

import build_report_ru as RU  # noqa: E402
from soltrace import graph  # noqa: E402
from soltrace.pdf import NumberedCanvas, P, link, register_fonts, styles, table  # noqa: E402

AUTHOR = RU.AUTHOR and "Artem Rodimov"
PROJECT = RU.PROJECT
SEED, EZE, HVX, W1, W2, R1, R2, VICTIM = RU.SEED, RU.EZE, RU.HVX, RU.W1, RU.W2, RU.R1, RU.R2, RU.VICTIM
URL = RU.URL
D, short, tx, acc = RU.D, RU.short, RU.tx, RU.acc


def num(x, nd=0):
    q = D(x).quantize(Decimal(1) if nd == 0 else Decimal("1." + "0" * nd), rounding=ROUND_HALF_UP)
    return ("{:,.%df}" % nd).format(q)


def pct(a, b, nd=1):
    return num(D(a) * 100 / D(b), nd) + "%"


MONTH = {"10": "Oct", "11": "Nov"}


def day(s):
    """'2026-11-03 15:00:45' -> '3 Nov 15:00:45'"""
    return "%d %s %s" % (int(s[8:10]), MONTH[s[5:7]], s[11:])


def main(out_dir, checks_path, out_pdf):
    f = json.load(open(os.path.join(out_dir, "facts.json"), encoding="utf-8"))
    cc = json.load(open(os.path.join(out_dir, "cctp.json"), encoding="utf-8"))
    rp = json.load(open(os.path.join(out_dir, "replay.json"), encoding="utf-8"))
    checks = json.load(open(checks_path, encoding="utf-8"))
    assert rp["offline_replay_identical"] and not cc["unmatched"]
    register_fonts()
    st = styles()
    story = []
    W = A4[0] - 36 * mm

    nodes = f["nodes"]
    n_w = nodes["core_wallets"]
    assert max(int(k) for k in nodes["by_depth"]) == 3
    g = f["exits_by_group"]
    gsum = lambda gid, m: D(g.get(gid, {}).get(m, [0, "0"])[1])
    s2u = f["sol_to_usdc"]
    pc = f["privacy_cash"]
    hvx_in = sum(D(r[1]) for r in f["hvx"]["in"])
    hvx_pc = sum(D(r[1]) for r in f["hvx"]["out"] if "Privacy Cash" in (r[3] or ""))
    relay_out = [r for r in f["relay_signer"]["out"] if r[3] == "Relay"]
    fl = f["flags"]
    ell = f["elliptic"]
    hubs = nodes["hub_info"]
    hub_sw = f["sol_exits_in_swaps"]["hub"]
    wb = f["wallet_beyond_split"]
    lab = {x[0]: x for x in f["exits_by_label"]["SOL"]}
    raydium = lab["Raydium (WSOL-USDC) Market"]
    big_hub = max(hubs, key=lambda h: D(lab.get("hub wallet " + h["address"], [0, 0, "0"])[2]))
    big_hub_sol = D(lab["hub wallet " + big_hub["address"]][2])
    eth, avax = cc["by_chain"]["Ethereum"], cc["by_chain"]["Avalanche"]
    assert f["theft"]["count"] == 5
    big_back = [r for r in f["from_eze"] if D(r[1]) >= 1]
    to_eze = f["to_eze"]
    pc_usd = [D(pc["sol"]) * usd / sol for usd, sol in RU.ELLIPTIC_PRICES]
    w_day3 = f["w_cut_to_0907"]
    relay_sol = D(lab["Relay"][2])
    se = f["seed_empty"]
    nov3_part = D(w_day3["sol"]) - D(f["w_nov4_to_0907"]["sol"])

    # ------------------------------------------------------------------ page 1
    story.append(P("Funds stolen from Binance on 29 October 2026: movement of SOL and USDC on Solana", st["title"]))
    sub = ("Analytical report based on open blockchain data. Period: 29 Oct 2026 20:00 to 30 Nov 2026 00:00 UTC; "
           "address labels as of 30 Nov 2026.")
    if AUTHOR:
        sub += " Prepared by " + AUTHOR + "."
    sub += " Tool and data: repository %s; transactions retrieved via Helius. Translation of the Russian report." % PROJECT
    story.append(P(sub, st["subtitle"]))
    story.append(P("Summary", st["h1"]))
    bullets = [
        "On 29 October 2026, $6.43 billion in cryptoassets was stolen from Binance across 11 blockchains (Elliptic). "
        "On 31 October the FBI stated that North Korea was responsible, referred to the activity as TraderTraitor and "
        "published addresses that are holding or have held assets from the theft. The list contains one Solana "
        "address: " + acc(SEED, SEED) + ".",
        "This address received %s SOL in five transfers on 29 October between %s and %s UTC from an address labelled "
        "“%s” by Helius and “Binance 2” by Solscan. Lookonchain valued the amount at $95.9 million."
        % (num(f["theft"]["total_sol"], 1), f["theft"]["first"][11:16], f["theft"]["last"][11:16],
           f["theft"]["victim_label"]),
        "Through transfers of at least 100 SOL or 10,000 USDC (USDT) the funds reached %s traced wallets on three "
        "levels from the seed address. For %s of them the first transfer ever took place after the theft began. "
        "Wallets that received at least 99%% of their incoming SOL directly from traced wallets: %s of %s. %s of %s "
        "are in Elliptic's blocklist. The traced wallets do not include %s service wallets and %s wallets linked to "
        "the trace only by transfers made before the funds arrived (section 2)."
        % (num(n_w), num(f["fresh_expanded"]["count"]), num(f["source_share"]["ge_99pct"]), num(n_w),
           num(ell["wallets_in_list"]), num(ell["wallets"]), len(hubs), len(nodes["no_entry"])),
        "Most of the SOL was sold for USDC: %s SOL for %s USDC in %s swap transactions from 2 to 4 November, at an "
        "average of %s USDC per SOL. The counterparties were DEX pools (the largest, %s SOL, went to the Raydium "
        "WSOL-USDC pool), an address labelled Wintermute Liquidity Bot (Helius category Trading Firm) and unlabelled "
        "service wallets."
        % (num(s2u["sol"]), num(s2u["usdc"]), num(s2u["tx"]), num(s2u["avg_price"], 2), num(raydium[2])),
        "Through Circle's CCTP bridge, %s USDC were burned on Solana in %s transactions on %s and %s November with "
        "Ethereum (%s USDC) and Avalanche (%s USDC) as destination chains. Minting on those chains is outside the "
        "scope of the report. %s of the %s recipient addresses are in Elliptic's blocklist. According to Elliptic, USDC can be frozen by its "
        "issuer, Circle."
        % (num(cc["usdc_burned"]), num(cc["burns"]), int(cc["first"][8:10]), int(cc["last"][8:10]),
           num(eth[1]), num(avax[1]), num(cc["recipients_in_elliptic"]), num(cc["recipients"])),
        "%s SOL from %s wallets were deposited into the Privacy Cash pool on 3 and 4 November. As Elliptic describes "
        "it, funds can be withdrawn from Privacy Cash pools to a new address with no visible link to the deposit. "
        "%s SOL went to the Jupiter Lend vault, %s SOL to Relay, LayerSwap and ChainFlip (Helius category "
        "Cross-chain Bridge), and %s SOL to an address labelled Changelly (Helius category Centralized Exchange)."
        % (num(pc["sol"]), pc["wallets"], num(gsum("lending", "SOL")), num(gsum("bridge", "SOL")),
           num(gsum("exchange", "SOL"))),
        "12 claims by the FBI, Elliptic, Lookonchain, Onchain Lens, Whale Alert and Chainalysis were checked against "
        "the chain data (section 5). 9 match in full. Two match in part: Lookonchain on swapping the SOL for BTC (by "
        "Solana data %s SOL went through Relay and most was sold for USDC) and Elliptic's account of the outflows on "
        "3 and 4 November. Elliptic's Privacy Cash estimate does not match: by this report's data, the Solana pool "
        "alone received more than Elliptic estimated for its Ethereum and Solana pools together." % num(relay_sol),
        "The report's rules, built on the indicators of the FATF 2020 report and on Elliptic and Chainalysis, found "
        "series of large transfers to new wallets within 24 hours, one wallet funding many traced wallets, swaps of "
        "one asset for another, transfers into Privacy Cash (a mixing service according to Elliptic) and funds "
        "received from wallets linked to the theft (section 7).",
        "The blockchain holds no information on wallet owners. Customer data may be held by the services that "
        "received the funds, if the service has an operator that keeps customer records. Whether Changelly, "
        "Wintermute, Relay, LayerSwap and ChainFlip hold such records cannot be established from chain data. The "
        "list of the seed address and the traced wallets (wallets.csv) can serve as input for screening address identifiers in digital "
        "analysis under Article 35 of Russian Federal Law No. 282-FZ (section 8.4).",
    ]
    for b in bullets:
        story.append(P("• " + b, st["bullet"]))

    # ------------------------------------------------------------------ 1
    story.append(P("1. Scope and sources", st["h1"]))
    story.append(P("The report covers transfers of SOL, USDC and USDT on Solana starting from the FBI-listed address "
                   "between 29 Oct 2026 20:00 UTC and 30 Nov 2026 00:00 UTC, and USDC burned for transfer to other "
                   "chains through Circle CCTP. Movements on other chains (Ethereum, Bitcoin, Tron and others) are out "
                   "of scope.", st["p"]))
    rows = [["Source", "Used for", "Date"],
            ["FBI, " + link(URL["fbi"], "alert"), "Attribution; list of addresses (608 Ethereum, 19 Bitcoin, 1 Solana)",
             "31 Oct 2026"],
            ["Elliptic, " + link(URL["elliptic"], "laundering analysis"), "Amount stolen, Solana timeline and volumes, "
             "laundering techniques", "updated 26 Nov 2026"],
            ["Elliptic, " + link(URL["elliptic_bl"], "blocklist"), "%s addresses, %s of them in Solana format"
             % (num(52048), num(ell["solana_addresses_in_list"])), "file modified 30 Nov 2026"],
            ["Lookonchain, " + link(URL["lookon1"], "post"), "970,522 SOL; 486,970 SOL in an hour; swap via Relay",
             "1 Nov 2026"],
            ["Whale Alert via " + link(URL["cryptobriefing"], "Crypto Briefing"), "Transfer of 485,270 SOL", "1 Nov 2026"],
            ["Onchain Lens, " + link(URL["onchainlens"], "post"), "8,567 SOL into Privacy Cash, address HVxuFQ…",
             "3 Nov 2026"],
            ["Chainalysis, " + link(URL["chainalysis"], "post"), "Funds sent back to addresses used earlier",
             "30 Oct 2026"],
            ["Helius: " + link(URL["helius_tr"], "getTransfersByAddress") + ", Wallet Identity, getTransaction",
             "Transfers, address labels, account owners, transaction instructions", "queries 30 Nov 2026"],
            ["Circle CCTP docs: " + link(URL["cctp"], "Solana programs") + ", " + link(URL["cctp_domains"], "domains"),
             "TokenMessengerMinterV2 address, DepositForBurn parameters, domain numbers", "30 Nov 2026"],
            ["Solscan", "Check of three transactions and labels", "30 Nov 2026"],
            ["FATF, " + link(URL["fatf_rf"], "Red Flag Indicators (2020)") + ", "
             + link(URL["fatf_rec"], "Recommendations (June 2026)"), "Red flag rules; international standard",
             "Sep 2020; Jun 2026"],
            ["ConsultantPlus", "Texts of 282-FZ, 283-FZ, 115-FZ (as of 4 Aug 2026), Criminal Code (as of 4 Aug 2026), "
             "Criminal Procedure Code (as of 26 Jul 2026), Supreme Court Plenum ruling No. 32 (as amended 24 Nov 2026)",
             "downloaded 30 Nov 2026"]]
    story.append(table(rows, [W * 0.36, W * 0.44, W * 0.20], st))

    # ------------------------------------------------------------------ 2
    story.append(P("2. Tracing method", st["h1"]))
    meth = [
        "The trace proceeds level by level from the FBI-listed address. For each address, transfers of SOL, USDC "
        "and USDT in the period are loaded with getTransfersByAddress (Helius): up to 20,000 rows per asset for the "
        "seed address and up to 3,000 for other addresses. A recipient of 100 SOL or 10,000 USDC (USDT) or more "
        "joins the next level. The depth is three levels from the seed.",
        "The trace goes on to the next levels only from ordinary wallets (System Program accounts and closed accounts) "
        "and addresses labelled as the attacker. Exchanges, bridges, pools, vaults and other program accounts are end points. A "
        "wallet that received transfers of at least 1 SOL or 100 USDC (USDT) from more than 50 distinct senders (in "
        "its loaded history) is treated as a service wallet. Its "
        "recipients are not added to the trace, and its own transfers and swaps are not counted. Transfers into "
        "such a wallet count as funds leaving the trace. The criterion only shows that the wallet takes funds from "
        "many senders.",
        "A wallet enters the trace with the first transfer of at least 1 SOL or 100 USDC (USDT) it received from a "
        "wallet that had itself already received traced funds by then. For the seed address, the entry point is its "
        "first transfer in the period. Transfers and swaps of a wallet before its entry point are not counted. %s "
        "wallets linked to the trace only by such earlier transfers are excluded." % num(len(nodes["no_entry"])),
        "A transfer is counted in full: stolen and other funds inside a wallet are not separated. For each wallet "
        "the share of incoming SOL received directly from traced wallets is computed; SOL returned from a pool after "
        "a swap counts as another source. A wallet's first transfer is its earliest record in getTransfersByAddress. A "
        "wallet is new if its first transfer took place no earlier than 24 hours before it received the funds. Wallets "
        "whose first transfer took place after the theft began are counted separately; the start of the theft, 20:05 "
        "UTC on 29 October, is taken from Elliptic.",
        "A swap is a transaction after which the wallet's balance of one tracked asset fell and the balance of "
        "another rose; intermediate legs of a route inside one transaction cancel out. USDC burns were decoded from "
        "transaction instructions: the DepositForBurn call of Circle's TokenMessengerMinterV2 program contains the "
        "amount, the destination domain and the recipient. The amount in the instruction matched the burned amount "
        "in all %s transactions." % num(cc["decoded"]),
        "Address labels come from the Helius Wallet Identity database, shared with the Orb explorer, as of 30 Nov "
        "2026. Three transfers were checked against Solscan (Appendix A), which also gives the Solscan labels of the "
        "addresses involved. All "
        "figures can be reproduced offline from the saved API responses (Appendix C).",
    ]
    for m in meth:
        story.append(P(m, st["p"]))

    # ------------------------------------------------------------------ 3
    story.append(P("3. Timeline", st["h1"]))
    ev = [
        (f["theft"]["first"], day(f["theft"]["first"]) + "–" + f["theft"]["last"][11:],
         "Five transfers from the Binance hot wallet to %s, %s SOL in total" % (short(SEED), num(f["theft"]["total_sol"], 1)),
         tx(f["theft"]["rows"][0][2])),
        ("2026-10-31 23:59:59", "31 Oct", "FBI publishes its address list, including " + short(SEED), ""),
        (to_eze[0][0], day(to_eze[0][0]) + ", " + to_eze[1][0][11:],
         "%s and %s SOL to the new address %s" % (num(to_eze[0][1]), num(to_eze[1][1]), short(EZE)), tx(to_eze[1][2])),
        (f["relay_signer"]["in"][0][0], day(f["relay_signer"]["in"][0][0]),
         "%s SOL from %s (level 1) to the new address %s" % (num(f["relay_signer"]["in"][0][1]), short(R1), short(R2)),
         tx(f["relay_signer"]["in"][0][3])),
        (relay_out[0][0], day(relay_out[0][0]),
         "%s SOL from %s into Relay; per Lookonchain, swapped for BTC" % (num(relay_out[0][1], 2), short(R2)),
         tx(relay_out[0][4])),
        (s2u["first"], day(s2u["first"]), "First sale of SOL for USDC by a traced wallet", ""),
        (pc["first"], day(pc["first"]), "First deposit into the Privacy Cash pool", ""),
        (w_day3["first"], day(w_day3["first"]) + "–" + day(w_day3["last"]),
         "%s SOL from %s to %s addresses, %s of them new" % (num(w_day3["sol"]), short(SEED), w_day3["recipients"],
                                                           w_day3["new_within_24h"]), ""),
        (big_back[0][0], day(big_back[0][0]) + "–" + day(big_back[-1][0]),
         "Sent back from %s to %s: %s" % (short(EZE), short(SEED),
                                         "; ".join("%s SOL (%s)" % (num(r[1], 2), day(r[0])) for r in big_back)),
         tx(big_back[0][2])),
        (cc["first"], day(cc["first"]) + "–" + day(cc["last"]),
         "%s USDC burns via Circle CCTP, %s USDC in total (signature of the largest)" % (num(cc["burns"]),
                                                                                      num(cc["usdc_burned"])),
         tx(cc["largest"]["sig"])),
        (pc["last"], day(pc["last"]), "Last deposit into Privacy Cash", ""),
        (se["inflows_after"][0][0], day(se["inflows_after"][0][0]) + "–" + f["seed_last_big_out"][0][11:],
         "%s SOL arrive at %s and leave again (%s SOL at %s); balance by transfers on 5 Nov %s SOL"
         % (num(se["inflows_after"][0][1], 1), short(SEED), num(f["seed_last_big_out"][1], 2),
            f["seed_last_big_out"][0][11:], num(f["seed_balance_before"]["2026-11-05 00:00:00"], 2)),
         tx(f["seed_last_big_out"][2])),
        (se["at"], day(se["at"]), "Balance of %s by transfers falls to %s SOL" % (short(SEED), num(se["balance"], 2)), ""),
        (s2u["last"], day(s2u["last"]), "Last sale of SOL for USDC by a traced wallet", ""),
    ]
    rows = [["Time, UTC", "Event", "Signature"]] + [[a, b, c] for _, a, b, c in sorted(ev, key=lambda x: x[0])]
    story.append(table(rows, [W * 0.25, W * 0.57, W * 0.18], st))

    # ------------------------------------------------------------------ 4
    cols, edges = RU.scheme(f, cc, en=True)
    story.append(KeepTogether([P("4. Flow diagram", st["h1"]),
                               graph.to_drawing(cols, edges, W, font="Body", font_bold="Body-Bold", box_w=175, col_gap=108,
                                  title_size=14, sub_size=12.5),
                               P("Figures in boxes and on arrows are transfer totals for the period; the red arrow is SOL sent back "
                   "to the FBI-listed address. Arrows to services show funds leaving all traced wallets, not broken "
                   "down by level. The width of the arrow to Circle CCTP is converted from USDC to SOL at the average "
                   "sale price. Totals for every pair of addresses are in edges.csv.", st["small"])]))

    # ------------------------------------------------------------------ 5
    story.append(P("5. Reconciliation with published analyses", st["h1"]))
    lh = f["lookonchain_hour"]
    rows = [["Claim", "Chain data", "Result"],
            ["FBI: address " + short(SEED) + " is holding or has held assets from the theft",
             "%s SOL from the Binance hot wallet during the theft" % num(f["theft"]["total_sol"], 1), "Matches"],
            ["Lookonchain, 1 Nov 10:35 UTC: “The Binance hacker is swapping the stolen 970,522 $SOL ($95.9M) for $BTC. "
             "In the past hour, the hacker moved 486,970 $SOL ($46.4M) …”",
             "%s SOL received; %s SOL left between 09:35:19 and 10:35:19 (%s transfers). Over the whole period %s SOL "
             "went through Relay and %s SOL were sold for USDC"
             % (num(f["theft"]["total_sol"], 1), num(lh["sol"], 2), lh["transfers"], num(relay_sol), num(s2u["sol"])),
             "Partly. The amounts match. On Solana data %s SOL were sent to Relay; the swap for BTC is visible on "
             "Lookonchain's screenshot for one transaction of 299.95 SOL" % num(relay_sol)],
            ["Lookonchain: SOL swapped for BTC through Relay (screenshot of transaction 5q8uUz…ssNhpQ, 299.95 SOL, "
             "1 Nov 10:12:58 UTC)",
             "%s via %s into Relay; signature %s, %s SOL, %s" % (short(R1), short(R2), tx(relay_out[0][4]),
                                                               num(relay_out[0][1], 2), day(relay_out[0][0])),
             "Matches (the Bitcoin network is outside the scope)"],
            ["Whale Alert (via Crypto Briefing, 1 Nov): 485,270 SOL moved to an unknown address",
             "%s SOL to %s, %s" % (num(to_eze[1][1]), short(EZE), day(to_eze[1][0])), "Matches"],
            ["Elliptic: “On November 2 the attacker turned to Solana, selling batches of SOL for USDC …”",
             "First sale %s; sold on 2 Nov %s SOL, on 3 Nov %s SOL, on 4 Nov %s SOL"
             % (day(s2u["first"]), num(s2u["by_day_sol"]["2026-11-02"]), num(s2u["by_day_sol"]["2026-11-03"]),
                num(s2u["by_day_sol"]["2026-11-04"])), "Matches"],
            ["Elliptic: about 137,000 SOL left the theft wallet on 3 November; “Early on November 4 the attacker moved "
             "the other half of the SOL back into that wallet, which then sent out about 725,000 SOL ($67 million) to "
             "77 new wallets by 09:07 UTC”",
             "During the UTC day of 3 Nov, %s SOL went to %s addresses. Outflows on 3 Nov reach 137,000 SOL at %s; from "
             "then until 09:07 on 4 Nov, %s SOL went to %s addresses, %s of them new by the criterion of section 2, "
             "including %s SOL before midnight on 3 Nov. The return came in three transfers: %s"
             % (num(f["w_nov3_day"]["sol"]), f["w_nov3_day"]["recipients"], f["nov3_reaches_137k_at"][11:],
                num(w_day3["sol"]), w_day3["recipients"], w_day3["new_within_24h"], num(nov3_part),
                "; ".join("%s SOL, %s" % (num(r[1], 2), day(r[0])) for r in big_back)),
             "Partly. The number of recipients and the amount of about 725,000 SOL match if the boundary is set when "
             "outflows on 3 Nov reach 137,000 SOL (a boundary chosen in this report). More left during the calendar "
             "day of 3 Nov; the return began on the evening of 3 Nov"],
            ["Elliptic: “Much of this was sold for USDC through DEXs and market makers and bridged to Ethereum and "
             "other blockchains”",
             "%s SOL sold; counterparties: DEX pools, Wintermute Liquidity Bot (Helius category Trading Firm), service "
             "wallets. %s USDC burned via "
             "CCTP: %s to Ethereum, %s to Avalanche" % (num(s2u["sol"]), num(cc["usdc_burned"]), num(eth[1]),
                                                       num(avax[1])),
             "Matches. Elliptic gives no names of market makers. Helius puts the Wintermute Liquidity Bot address "
             "in the category Trading Firm"],
            ["Elliptic: “By the afternoon of November 4 the theft wallet was empty …”",
             "Balance by transfers falls to %s SOL on 4 Nov at %s. At %s, %s SOL arrived and at %s, %s SOL left; balance "
             "on 5 Nov %s SOL"
             % (num(se["balance"], 2), se["at"][11:], se["inflows_after"][0][0][11:], num(se["inflows_after"][0][1], 1),
                f["seed_last_big_out"][0][11:], num(f["seed_last_big_out"][1], 2),
                num(f["seed_balance_before"]["2026-11-05 00:00:00"], 2)), "Matches"],
            ["Onchain Lens, 3 Nov 17:19 UTC: “An address linked to the hacker deposited 8,567 $SOL (~$798K) into "
             "Privacy Cash” (screenshot shows HVxuFQ…Hk6VS7)",
             "%s received %s SOL from %s and %s and deposited %s SOL into the Privacy Cash pool"
             % (short(HVX), num(hvx_in, 2), short(W1), short(W2), num(hvx_pc, 2)), "Matches"],
            ["Elliptic: “On November 3 and 4 about $6.7 million was also deposited into Privacy Cash, a privacy "
             "protocol that runs shared pools on Ethereum and Solana …”",
             "Solana pool only: %s SOL from %s wallets, all of them in Elliptic's blocklist; %s to %s. At the prices "
             "implied by Elliptic's own figures ($%s to $%s per SOL) this is $%s to $%s million"
             % (num(pc["sol"]), pc["wallets"], day(pc["first"]), day(pc["last"]),
                num(min(u / s for u, s in RU.ELLIPTIC_PRICES), 2), num(max(u / s for u, s in RU.ELLIPTIC_PRICES), 2),
                num(min(pc_usd) / 1000000, 2), num(max(pc_usd) / 1000000, 2)),
             "Does not match: one pool exceeds Elliptic's estimate for two; the article does not say how the "
             "amount was computed"],
            ["Elliptic: after Privacy Cash reopened deposits on 5 November, “we saw no further deposits from addresses "
             "linked to the theft”", "Last deposit by a traced wallet %s" % day(pc["last"]),
             "Matches within the trace"],
            ["Chainalysis, 30 Oct: the attackers “repeatedly circulate them among addresses, often sending funds back "
             "to addresses involved earlier in the sequence”",
             "%s such transfers from %s wallets; the largest return is from %s" % (num(fl["round_trip"]["count"]),
                                                                                 fl["round_trip"]["wallets"], short(EZE)),
             "Matches"],
            ["Elliptic blocklist (file of 30 Nov 2026)",
             "%s of %s traced wallets and %s of %s USDC recipient addresses are listed. None of the %s service wallets "
             "is. The blocklist does not give the chain; addresses were matched as strings"
             % (num(ell["wallets_in_list"]), num(ell["wallets"]), cc["recipients_in_elliptic"], cc["recipients"],
                ell["hubs"]),
             "Matches for %s of traced wallets" % pct(ell["wallets_in_list"], ell["wallets"])]]
    story.append(table(rows, [W * 0.34, W * 0.42, W * 0.24], st))

    # ------------------------------------------------------------------ 6
    story.append(P("6. Recipients outside the trace", st["h1"]))
    story.append(P("The table shows outgoing transfers from traced wallets to addresses outside them: services, "
                   "service wallets and wallets where the trace stopped. In a swap, the asset sent into the pool is counted; the asset received from the pool is "
                   "not. USDC burned via CCTP is shown in a separate row.", st["p"]))
    names = [("dex", "DEX pools and aggregators (Raydium, Jupiter, Meteora and others)"),
             ("market_maker", "Address labelled Wintermute Liquidity Bot (Helius category Trading Firm)"),
             ("hub", "Service wallets: no label, more than 50 senders"),
             ("lending", "Jupiter Lend vault"),
             ("mixer", "Privacy Cash"),
             ("bridge", "Relay, LayerSwap, ChainFlip (Helius category Cross-chain Bridge)"),
             ("cctp", "Circle CCTP bridge (USDC burned)"),
             ("exchange", "Address labelled Changelly (Helius category Centralized Exchange)"),
             ("token_account", "Token accounts without a known owner"),
             ("other_program", "Accounts of the unidentified program mixpxD…"),
             ("other_service", "Other labelled addresses (Bitget Wallet, Bitget Fees 1, stabble Vault Authority)"),
             ("below_threshold", "Unlabelled wallets, transfers below the threshold"),
             ("beyond_depth", "Unlabelled wallets beyond level 3, transfers at or above the threshold")]
    rows = [["Recipients", "SOL", "USDC", "USDT", "Transfers"]]
    for gid, title in names:
        if gid == "cctp":
            rows.append([title, "", num(cc["usdc_burned"]), "", num(cc["burns"])])
            continue
        src = wb.get(gid) if gid in ("below_threshold", "beyond_depth") else g.get(gid)
        if not src:
            continue
        val = lambda m: num(D(src.get(m, [0, "0"])[1])) if m in src else ""
        rows.append([title, val("SOL"), val("USDC"), val("USDT"), num(sum(x[0] for x in src.values()))])
    story.append(table(rows, [W * 0.46, W * 0.14, W * 0.14, W * 0.14, W * 0.12], st))
    story.append(P("None of the %s service wallets has a Helius label. They received %s SOL and %s USDC from traced "
                   "wallets. In %s of %s SOL transfers into these wallets the sender received another asset in the "
                   "same transaction, so the service wallet was the other side of a swap. The largest, %s SOL, went to "
                   "%s; its first transfer was on %s, before the theft. Its share of SOL from traced wallets is %s%s. "
                   "None of these wallets is in Elliptic's blocklist. Their owners are not identified by Helius labels or "
                   "Elliptic's blocklist."
                   % (len(hubs), num(gsum("hub", "SOL")), num(gsum("hub", "USDC")), num(hub_sw["in_swaps"]),
                      num(hub_sw["transfers"]), num(big_hub_sol), acc(big_hub["address"]),
                      "%d %s %s" % (int(big_hub["first_activity"][8:10]),
                                    {"01": "Jan", "02": "Feb", "03": "Mar", "04": "Apr", "05": "May", "06": "Jun",
                                     "07": "Jul", "08": "Aug", "09": "Sep", "10": "Oct", "11": "Nov",
                                     "12": "Dec"}[big_hub["first_activity"][5:7]], big_hub["first_activity"][:4]),
                      pct(D(big_hub["source_share"]), 1, 0),
                      "" if big_hub["complete"] else ", computed on the loaded part of its history (the 3,000-row "
                      "limit per asset was reached)"), st["p"]))

    # ------------------------------------------------------------------ 7
    story.append(P("7. Red flags from FATF, Elliptic and Chainalysis", st["h1"]))
    story.append(P("The report's rules are built on the indicators of the FATF report Virtual Assets Red Flag Indicators "
                   "of Money Laundering and Terrorist Financing (2020) and on the techniques described by Elliptic and "
                   "Chainalysis. The FATF condition “with no logical business explanation” cannot be checked from chain "
                   "data, and the FATF report does not define a “large amount”. The thresholds are set in this report: "
                   "a large transfer is 100 SOL or 10,000 USDC (USDT) or more, a series is at least three such transfers "
                   "within 24 hours, splitting means funding at least five wallets. Swaps and transfers into services have "
                   "no amount threshold. FATF notes that “the existence of a single indicator does not necessarily indicate criminal "
                   "activity” (para. 10, p. 5).", st["p"]))
    fl_rows = [["Indicator", "Source of the rule", "Cases (wallets)", "Largest example"]]
    rules = [("theft_exposure", "Funds received from traced wallets (including %s service wallets)"
              % (fl["theft_exposure"]["count"] - n_w),
              "FATF, p. 10: “Funds deposited or withdrawn from a VA address or wallet with direct and indirect "
              "exposure links to known suspicious sources, including … theft reports”"),
             ("burst_to_new", "Three or more large transfers within 24 hours to new wallets",
              "FATF, pp. 5–6: “Making multiple high-value transactions – in short succession, such as within a 24-hour "
              "period; … or to a newly created or to a previously inactive account.” The rule here combines both "
              "conditions"),
             ("multiple_accounts", "One wallet funds five or more traced wallets",
              "Rule set in this report after FATF, p. 8: “Transactions involving the use of multiple VAs, or multiple accounts, with no logical "
              "business explanation”; Elliptic: splitting the funds across thousands of new addresses"),
             ("conversion", "Swap of one asset for another (no amount threshold)",
              "FATF, p. 8: converting “a large amount of one type of VA into other types of VAs, with no logical "
              "business explanation”; Elliptic: swapping between assets on DEXs"),
             ("mixer", "Transfer into Privacy Cash",
              "FATF, p. 10: “Transactions making use of mixing and tumbling services, suggesting an intent to obscure "
              "the flow of illicit funds between known wallet addresses and darknet marketplaces.” None of the Helius "
              "categories of traced addresses is a darknet category. Elliptic and Onchain Lens describe Privacy Cash as a mixing service"),
             ("vault_hop", "Transfer into a lending vault",
              "Elliptic: hopping through lending vaults and liquid-staking services, so that no direct transfer links "
              "the sending and receiving addresses"),
             ("bridge", "Transfer to a cross-chain service",
              "Elliptic: moving between blockchains through bridges and cross-chain swap services"),
             ("cctp", "USDC burned via Circle CCTP",
              "Elliptic: moving between blockchains through bridges and cross-chain swap services"),
             ("round_trip", "Funds sent back to an address used earlier",
              "Chainalysis, 30 Oct 2026: funds circulated among addresses, often sent back to addresses involved "
              "earlier in the sequence")]
    for k, title, src in rules:
        if k == "cctp":
            lg = cc["largest"]
            fl_rows.append([title, src, "%s (%s)" % (num(cc["burns"]), num(cc["wallets"])),
                            "%s USDC, %s" % (num(lg["usdc"], 2), tx(lg["sig"]))])
            continue
        r = fl[k]
        ex = r["examples"][0] if r["examples"] else None
        fl_rows.append([title, src, "%s (%s)" % (num(r["count"]), num(r["wallets"])),
                        ("%s %s, %s" % (num(ex[4], 2), ex[3], tx(ex[5]))) if ex else ""])
    story.append(table(fl_rows, [W * 0.26, W * 0.38, W * 0.13, W * 0.23], st))

    # ------------------------------------------------------------------ 8
    story.append(P("8. Legal assessment", st["h1"]))
    story.append(P("8.1. Facts established and how they are supported", st["h2"]))
    story.append(P("For every transfer the Solana blockchain records the sending and receiving address, the asset, "
                   "the amount, the block time and the transaction signature. A block explorer can check a transfer by "
                   "its signature; this report used Solscan. On this data the report establishes: receipt of %s SOL by the FBI-listed address "
                   "from an address labelled as a Binance hot wallet; the sequence of transfers between traced "
                   "wallets; the sale of SOL for USDC; USDC burned via Circle CCTP with the destination chain and "
                   "recipient; transfers into the Privacy Cash pool, the Jupiter Lend vault, and to the addresses of Relay, "
                   "LayerSwap, ChainFlip and Changelly. Three transfers were checked against Solscan (Appendix A)."
                   % num(f["theft"]["total_sol"], 1), st["p"]))
    story.append(P("8.2. Limits of blockchain data", st["h2"]))
    story.append(P("The blockchain holds no information on the persons controlling addresses. The attribution to "
                   "North Korea is the FBI's and is not tested in this report. Address labels come from Helius (Orb). On "
                   "the Solscan pages of the three checked transactions, two addresses have labels: 5tzFki… (“Binance "
                   "2”) and AffzFD… (“Binance Hot Wallet Exploiter 1”); Eze86N…, 9xwuN9… and HVxuFQ… have none there. Neither "
                   "the purpose of the operations nor common control of different addresses follows from chain data. "
                   "Funds are not traced after deposits into Privacy Cash, after exits through cross-chain services or "
                   "after USDC burns for transfer to Ethereum and Avalanche.", st["p"]))
    story.append(P("8.3. FATF Recommendations", st["h2"]))
    story.append(P("“For the purposes of applying the FATF Recommendations, countries should consider virtual assets "
                   "as “property,” “proceeds,” “funds,” “funds or other assets,” or other “corresponding value.” "
                   "Countries should apply the relevant measures under the FATF Recommendations to virtual assets and "
                   "virtual asset service providers (VASPs)” (Interpretive Note to Recommendation 15, para. 1, p. 78). "
                   "“To manage and mitigate the risks emerging from virtual assets, countries should ensure that "
                   "virtual asset service providers are regulated for AML/CFT purposes, and licensed or registered and "
                   "subject to effective systems for monitoring and ensuring compliance with the relevant measures "
                   "called for in the FATF Recommendations” (Recommendation 15, p. 17). “With respect to the "
                   "preventive measures, the requirements set out in Recommendations 10 to 21 apply to VASPs, subject "
                   "to the following qualifications” (Interpretive Note to Recommendation 15, para. 7, p. 79).",
                   st["p"]))
    story.append(P("“If a financial institution suspects or has reasonable grounds to suspect that funds are the "
                   "proceeds of a criminal activity, or are related to terrorist financing, it should be required, by "
                   "law, to report promptly its suspicions to the financial intelligence unit (FIU)” (Recommendation "
                   "20, p. 19). Among the red flags of the 2020 report is “depositing funds from VA addresses that "
                   "have been identified as holding stolen funds, or VA addresses linked to the holders of stolen "
                   "funds” (p. 6).", st["p"]))
    story.append(P("8.4. Russian law", st["h2"]))
    story.append(P("Russian legal texts below are unofficial translations. The Russian version of the report quotes "
                   "some of them verbatim and paraphrases the rest.", st["small"]))
    story.append(P("<b>Digital currencies.</b> Federal Law No. 282-FZ of 4 August 2026 “On Digital Currencies and "
                   "Digital Rights” entered into force on 1 September 2026, except for provisions for which Article 56 "
                   "sets other dates (Art. 56(1)). It defines digital currencies as property represented by a set of "
                   "electronic data (digital code or designation) contained in an information system, which is offered "
                   "and (or) may be accepted as a means of payment that is not the monetary unit of the Russian "
                   "Federation, of a foreign state and (or) an international monetary or settlement unit, and (or) as "
                   "an investment, and in respect of which there is no person liable to each holder of such property, "
                   "except the operator and (or) nodes of the information system obliged only to ensure that the "
                   "procedure for issuing it and for making (changing) entries about it in the information system "
                   "complies with the system's rules (Art. 2(1)(1)). Whether SOL, USDC and USDT are digital currencies "
                   "or foreign digital instruments (Art. 2(1)(20)) is not decided in this report. For the purposes of "
                   "Federal Law No. 115-FZ of 7 August 2001 “On Countering the Legalisation (Laundering) of Proceeds of "
                   "Crime and the Financing of Terrorism”, the provisions on digital currencies apply to foreign "
                   "digital instruments (Art. 3, part 8, of Law No. 115-FZ). This part was introduced by Federal Law "
                   "No. 283-FZ of 4 August 2026 and applies from 1 September 2026 (Art. 23(1) of Law No. 283-FZ).",
                   st["p"]))
    story.append(P("<b>Digital analysis.</b> Digital analysis is the set of measures to check digital currencies, the "
                   "digital rights specified in part 2 of the article, and the address identifiers used in transactions "
                   "and operations with digital currencies and digital rights, including assigning characteristics to "
                   "digital currencies, digital rights and address identifiers and assessing and assigning a risk level "
                   "to a transaction or operation, for links of digital currencies and digital rights to activity for "
                   "which Russian law establishes criminal or administrative liability, and for other circumstances "
                   "that prevent transactions and operations (Art. 35(1) of Law No. 282-FZ). Persons organising the "
                   "circulation of digital currencies, the clearing organisation and the operator, when making "
                   "transactions or operations with digital currencies or digital rights, must ensure digital analysis "
                   "of the digital currencies and digital rights that are the subject of these transactions or "
                   "operations and of the address identifiers used in them. The analysis is carried out before the "
                   "transaction or operation, or, if that is not practically possible, within the period set by the "
                   "digital analysis rules, but no later than three business days after the transaction or operation "
                   "(Art. 35(3)). The trade organiser, broker, trustee, organisation exchanging digital currencies and "
                   "clearing organisation carry out digital analysis only where obligations under the transactions and "
                   "operations are performed without address identifiers administered by digital depositories (Art. "
                   "35(9)). The same persons need not adopt digital analysis rules if the rules of organised trading, all "
                   "their contracts for the relevant services and the clearing rules allow transactions or operations "
                   "only with digital currencies or digital rights recorded on address identifiers administered by "
                   "digital depositories (Art. 35(10)). Digital analysis covers only those digital rights that are "
                   "recorded on address identifiers (Art. 35(2)). The persons specified in part 3 may engage a digital analysis service provider included in the register "
                   "kept by the authorised body designated by the Government, in the manner established by the "
                   "Government (Art. 35(11)). Liability for digital analysis carried out in breach of the Law and Bank "
                   "of Russia regulations, including with a provider, rests with these persons (Art. 35(12)).",
                   st["p"]))
    story.append(P("Article 1(3) of Law No. 282-FZ provides that only the persons specified in Articles 14 to 18 of "
                   "the Law, and clearing organisations, organise the circulation of digital currencies, in accordance "
                   "with the requirements of the Law, other federal laws, other regulations and Bank of Russia "
                   "regulations; for the persons specified in Articles 14 to 18 this part introduces the defined term persons "
                   "organising the circulation of digital currencies. Article 1(3) enters into force on 1 July 2027 "
                   "(Art. 56(2)). Article 35 is not named in parts 2 and 3 of Article 56, which set other dates, and "
                   "applies from 1 September 2026. How the obligation that Article 35(3) places on persons organising "
                   "the circulation of digital currencies applies before 1 July 2027 is not examined here. Of the "
                   "measures listed in Article 35(1), the trace performs the checking of address identifiers and the "
                   "assigning of characteristics to them: link to the FBI-listed address, trace level, share of funds "
                   "from traced wallets, presence in Elliptic's blocklist.",
                   st["p"]))
    story.append(P("<b>Anti-money laundering.</b> For the purposes of Law No. 115-FZ (as of 4 August 2026), "
                   "organisations exchanging digital currencies are among organisations carrying out operations with "
                   "funds or other property (Art. 5). This paragraph was introduced by Federal Law No. 283-FZ of 4 August "
                   "2026, which entered into force on 1 September 2026 (Art. 23(1) of Law No. 283-FZ); the other dates in "
                   "parts 2 to 5 of Article 23 concern amendments to other federal laws. For organisations included by "
                   "the Bank of Russia in the register of operators of digital financial asset exchange under Federal Law "
                   "No. 259-FZ of 31 July 2020 and the Bank of Russia regulations adopted under it on the day Law No. "
                   "283-FZ entered into force, the provisions of Law No. 115-FZ as worded before that day concerning "
                   "such operators apply until 1 March 2027, and the same applies to Federal Law No. 161-FZ “On the "
                   "National Payment System” and the acts adopted under these laws (Art. 23(14) of Law No. 283-FZ). Under Article 7(3) of Law No. 115-FZ, if employees of an "
                   "organisation carrying out operations with funds or other property, applying the internal control "
                   "rules referred to in Article 7(2), suspect that any single operation, or a set of operations and "
                   "(or) actions of a client related to any operations, or of the client's representative in the course "
                   "of serving the client, are carried out for the purpose of legalising (laundering) proceeds of crime "
                   "or financing terrorism, the organisation must, no later than three business days following the day "
                   "such operations and (or) actions are detected, send information about them to the authorised body, "
                   "whether or not such operations fall under Article 6, Article 7.4(6) and Article 7.5(1) of the Law. "
                   "The information includes the available data on the beneficial owner.", st["p"]))
    story.append(P("<b>Criminal law.</b> Articles 174 and 174.1 of the Russian Criminal Code (as of 4 August 2026) establish liability for "
                   "financial operations and other transactions with funds or other property knowingly acquired by "
                   "others through crime (Art. 174(1)) or acquired by the person as a result of their own crime (Art. "
                   "174.1(1)), for the purpose of giving a lawful appearance to the possession, use and disposal of "
                   "such funds or other property. Ruling No. 32 of the Plenum of the Supreme Court of 7 July 2015 “On "
                   "Judicial Practice in Cases of Legalisation (Laundering) of Funds or Other Property Acquired by "
                   "Criminal Means and of Acquisition or Sale of Property Knowingly Obtained by Criminal Means” (as "
                   "amended on 24 November 2026) includes digital currency in other property (para. 1). For Articles "
                   "174 and 174.1, financial operations may include operations with digital currencies and digital "
                   "rights (para. 6). The purpose of giving a lawful appearance means concealing the criminal origin, "
                   "location, placement or movement of property or rights to it. Such a purpose may appear, among "
                   "other things, in converting digital currency obtained by crime into money and (or) money obtained "
                   "from criminal activity into digital currency, as well as in converting one digital currency into "
                   "another (para. 10). The use of digital "
                   "technologies that make operations with digital currencies and digital financial assets hard to "
                   "trace, or that mask their senders (recipients), may indicate this purpose (ibid.).", st["p"]))
    story.append(P("The same paragraph states that such financial operations or transactions in themselves cannot "
                   "predetermine the court's conclusion that a person is guilty of laundering. As an example, it gives "
                   "moving the same digital currency between address identifiers belonging to the offender, which does "
                   "not indicate a financial "
                   "operation (transaction) aimed at laundering if there are no other circumstances showing the special "
                   "purpose of laundering. In each case it must be established, taking into account all circumstances "
                   "of the case, that the person knowingly carried out the financial operation or transaction for the "
                   "purpose of giving a lawful appearance to the possession, use and disposal of the property "
                   "(para. 10).", st["p"]))
    story.append(P("Applying paragraph 10 to the data in this report. If it is established that the traced wallets "
                   "belong to one person, moving SOL between them does not in itself indicate the purpose of "
                   "laundering in the absence of other circumstances showing that purpose. Deposits into the Privacy "
                   "Cash pool, from which, as Elliptic describes it, funds can be withdrawn to a new address with no "
                   "visible link to the deposit, may be viewed as use of a digital technology that makes operations "
                   "with digital currencies hard to trace. The sale of SOL for USDC may be viewed as converting one "
                   "digital currency into another if SOL and USDC are classed as digital currencies and the SOL is found to "
                   "have been acquired by crime. Ownership of the "
                   "addresses and intent are established by evidence outside the blockchain. Whether the Russian "
                   "Criminal Code applies to a theft from a foreign exchange is not considered in this report.",
                   st["p"]))
    story.append(P("<b>Procedure.</b> Evidence in a criminal case is any information on the basis of which the court, "
                   "prosecutor, investigator or inquiry officer, in the manner set by the Criminal Procedure Code (as of 26 "
                   "July 2026), "
                   "establishes whether the circumstances to be proved in the proceedings, and other circumstances "
                   "relevant to the case, exist (Art. 74(1) of the Criminal Procedure Code). Admissible evidence "
                   "includes, among other things, the opinion and testimony of a specialist and other documents (Art. "
                   "74(2)(3.1) and (6)). Other documents are admissible as evidence if the information in them is "
                   "relevant to establishing the circumstances listed in Article 73 (Art. 84(1)). A specialist's "
                   "opinion is a written judgement on questions put to the specialist by the parties (Art. 80(3)).",
                   st["p"]))
    story.append(P("If information about clients of a foreign service has to be obtained through procedural actions "
                   "on the territory of a foreign state, Article 453(1) applies: where interrogation, inspection, "
                   "seizure, search, forensic examination or other procedural actions under the Code are needed on the "
                   "territory of a foreign state, the court, prosecutor, investigator, head of the investigative body "
                   "or inquiry officer sends a request for them to the competent authority or official of the foreign "
                   "state in accordance with an international treaty of the Russian Federation, an international "
                   "agreement or on the basis of reciprocity.", st["p"]))

    # ------------------------------------------------------------------ 9
    story.append(P("9. Limitations", st["h1"]))
    sol_b = D(wb["below_threshold"]["SOL"][1])
    sol_d, usdc_d = D(wb["beyond_depth"]["SOL"][1]), D(wb["beyond_depth"].get("USDC", [0, "0"])[1])
    lim = ["The trace is limited to three levels and to the threshold of 100 SOL or 10,000 USDC (USDT). Transfers "
           "below the threshold took %s SOL out of traced wallets. Level-3 wallets passed on %s SOL and %s USDC in "
           "transfers at or above the threshold; those recipients were not followed (section 6)."
           % (num(sol_b), num(sol_d), num(usdc_d)),
           "%s traced wallets reached the limit of 3,000 rows per asset, so their transfers are incomplete: %s."
           % (len(nodes["incomplete_core"]), ", ".join(acc(a) for a in nodes["incomplete_core"])),
           "Tokens other than SOL, USDC and USDT are not traced. Elliptic describes a close variant of the scheme with "
           "home-made tokens on Solana; it is not examined here.",
           "getTransfersByAddress does not return failed transactions or SOL movements visible only as balance "
           "changes (Helius documentation, Limitations). The balance of the seed address is computed from transfers, "
           "without network fees.",
           "Service labels and the program-account flag are as of the query date, 30 Nov 2026. The owner of an "
           "account may have been different on the date of a transfer.",
           "Operations of service wallets are not counted. If one of them belongs to the attacker, part of the "
           "movement of funds is missing from the report.",
           "Dollar values are taken from the sources (Elliptic, Lookonchain) or computed from Elliptic's figures; the "
           "average SOL/USDC sale price is computed from the trace data."]
    for x in lim:
        story.append(P("• " + x, st["bullet"]))

    # ------------------------------------------------------------------ appendices
    story.append(PageBreak())
    story.append(P("Appendix A. Three transactions checked on Solscan", st["h1"]))
    rows = [["Signature", "Block, time (Solscan)", "From, to", "Amount"]]
    for c in checks["checks"]:
        s = c["solscan"]
        rows.append([tx(c["signature"]), "%s, %s" % (s["block"], s["time_utc"]),
                     "%s to %s" % (short(s["from"]), short(s["to"])), "%s %s" % (s["amount"], s["asset"])])
    story.append(table(rows, [W * 0.22, W * 0.30, W * 0.30, W * 0.18], st))
    labs = {}
    for c in checks["checks"]:
        for side in ("from", "to"):
            labs.setdefault(c["solscan"][side], c["solscan"][side + "_label"])
    story.append(P("For all three transactions the block, time, sender, recipient and amount on Solscan matched the "
                   "Helius data. Solscan labels on these pages: %s. Full values are in solscan_checks.json."
                   % "; ".join("%s “%s”" % (short(a), l) if l else "%s no label" % short(a) for a, l in labs.items()),
                   st["small"]))
    story.append(P("Appendix B. Key addresses", st["h1"]))
    rows = [["Address", "Role in the report", "Helius label"],
            [acc(VICTIM, VICTIM), "Source: Binance hot wallet", "Binance Hot Wallet 2"],
            [acc(SEED, SEED), "FBI-listed address", "Binance Exploiter (AffzFD)"],
            [acc(EZE, EZE), "Received and sent back about half of the SOL", "Binance Exploiter (Eze86N)"],
            [acc(R1, R1), "Level 1, path to Relay", "Binance Exploiter (7SDuVQ)"],
            [acc(R2, R2), "Level 2, sender into Relay (Lookonchain)", ""],
            [acc(W1, W1), "Level 1, path to Privacy Cash", "Binance Exploiter (9xwuN9)"],
            [acc(W2, W2), "Level 1, path to Privacy Cash", ""],
            [acc(HVX, HVX), "Level 2, Privacy Cash deposits (Onchain Lens)", "Binance Exploiter (HVxuFQ)"],
            [acc(big_hub["address"], big_hub["address"]), "Service wallet, swap counterparty", ""],
            [acc(cc["program"], cc["program"]), "Circle CCTP TokenMessengerMinterV2 program", ""]]
    story.append(table(rows, [W * 0.52, W * 0.30, W * 0.18], st))
    story.append(P("Appendix C. Reproduction", st["h1"]))
    meta = f["meta"]
    story.append(P("Trace command: <font name='Courier' size='8'>python3 -m soltrace trace %s --depth %s --from "
                   "2026-10-29T20:00 --to 2026-11-30T00:00 --cache cases/binance-2026/cache --out "
                   "cases/binance-2026/out_d3</font>. API responses are cached. An offline re-run gave the same result: "
                   "%s addresses, %s transfers, the same levels (checked %s UTC, replay.json). Collecting the same data "
                   "from an empty cache takes %s requests, about %s credits by the Helius price list. Decoding the "
                   "USDC burns loaded another %s transactions with getTransaction. Figures: analyze.py builds "
                   "facts.json, cctp.py builds cctp.json, and this PDF is built from them. Files: trace.json, "
                   "transfers.csv, nodes.csv, edges.csv, wallets.csv, facts.json, cctp.json, replay.json, "
                   "solscan_checks.json, sources/norms_ru.md, sources/fatf.md, sources/fbi_addresses_2026-10-31.txt."
                   % (SEED, meta["args"]["depth"], num(rp["nodes"]), num(rp["transfers"]), rp["checked_at_utc"],
                      num(rp["requests_from_empty_cache"]), num(rp["credits_from_empty_cache"]), num(cc["burns"])),
                   st["p"]))

    NumberedCanvas.footer_text = "Report on funds stolen from Binance on 29 Oct 2026 (Solana)"
    doc = SimpleDocTemplate(out_pdf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title="Funds stolen from Binance on 29 Oct 2026: Solana",
                            author=AUTHOR or PROJECT)
    doc.build(story, canvasmaker=NumberedCanvas)
    print("saved", out_pdf)


if __name__ == "__main__":
    main(*sys.argv[1:4])
