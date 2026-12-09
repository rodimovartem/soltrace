# -*- coding: utf-8 -*-
"""Stage-2 report (Ethereum and Avalanche), Russian or English. Every number is read from
report/evm_facts.json, report/evm_checks.json, report/evm_replay.json and report/cctp.json;
sources are listed in sources/evm_sources.md.

python3 cases/binance-2026/build_report_evm.py ru|en <out.pdf> [graph.svg]
"""
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import KeepTogether, PageBreak, SimpleDocTemplate  # noqa: E402

from soltrace import graph  # noqa: E402
from soltrace.pdf import NumberedCanvas, P, link, register_fonts, styles, table  # noqa: E402

AUTHOR = {"ru": "Артём Родимов", "en": "Artem Rodimov"}
PROJECT = "soltrace"
NB = "\u00a0"
URL = {
    "elliptic": "https://www.elliptic.co/insights/how-north-korea-is-laundering-the-6-4-billion-stolen-from-binance/",
    "elliptic_bl": "https://www.elliptic.co/binance-hack-2026-blocklist/",
    "adgm": "https://public.bnbstatic.com/static/pdf/Combined_Service_Orders_and_Claim.pdf",
    "living": "https://exploiter-api.investigation.hashdit.io/v1/export?format=csv",
    "routescan": "https://routescan.io/docs/plans-and-limits/rate-limits",
    "blockscout": "https://eth.blockscout.com/api-docs",
    "cctp": "https://developers.circle.com/cctp/references/contract-addresses",
    "chainflip": "https://docs.chainflip.io/protocol/supported-chains-assets/mainnet-addresses",
    "chainflip_scan": "https://scan.chainflip.io",
    "thor_api": "https://dev.thorchain.org/concepts/querying-thorchain.html",
    "thor_short": "https://dev.thorchain.org/concepts/memo-length-reduction.html",
    "velora": "https://www.velora.xyz/docs/resources/chains-and-contracts.md",
    "fatf_rf": "https://www.fatf-gafi.org/en/publications/Methodsandtrends/Virtual-assets-red-flag-indicators.html",
}
ETH_EXPL, AVAX_EXPL = "https://etherscan.io", "https://snowtrace.io"


def D(x):
    return Decimal(str(x))


class L:
    def __init__(self, lang):
        self.lang = lang

    def t(self, ru, en):
        return ru if self.lang == "ru" else en

    def num(self, x, nd=0):
        q = D(x).quantize(Decimal(1) if nd == 0 else Decimal("1." + "0" * nd), rounding=ROUND_HALF_UP)
        if self.lang == "en":
            return ("{:,.%df}" % nd).format(q)
        sign = "-" if q < 0 else ""
        ip, _, fp = ("%s" % abs(q)).partition(".")
        groups = []
        while len(ip) > 3:
            groups.insert(0, ip[-3:])
            ip = ip[:-3]
        groups.insert(0, ip)
        return sign + NB.join(groups) + ("," + fp if fp else "")

    def mln(self, x, nd=2):
        return self.num(D(x) / D(10 ** 6), nd) + self.t(" млн", " million")

    def pct(self, a, b, nd=1):
        return self.num(D(a) * 100 / D(b), nd) + (" %" if self.lang == "ru" else "%")

    def dur(self, s):
        s = int(D(s))
        h, m = divmod(s // 60, 60)
        if h:
            return self.t("%d ч %02d мин" % (h, m), "%d h %02d min" % (h, m))
        if s % 60 == 0:
            return self.t("%d мин" % (s // 60), "%d min" % (s // 60))
        return self.t("%d мин %02d с" % (s // 60, s % 60), "%d min %02d s" % (s // 60, s % 60))

    def day(self, s):
        """'2026-11-04 08:20:35' -> '04.11 08:20:35' / 'Nov 4, 08:20:35'"""
        if self.lang == "ru":
            return s[8:10] + "." + s[5:7] + " " + s[11:]
        return "Nov %d, %s" % (int(s[8:10]), s[11:]) if s[5:7] == "11" else "Dec %d, %s" % (int(s[8:10]), s[11:])


def short(a):
    return a[:6] + "…" + a[-4:]


def tx(chain, h):
    return link((ETH_EXPL if chain == "Ethereum" else AVAX_EXPL) + "/tx/" + h, h[:10] + "…")


def acc(chain, a, text=None):
    if chain == "Bitcoin":
        return link("https://mempool.space/address/" + a, text or short(a))
    if chain == "Solana":
        return link("https://solscan.io/account/" + a, text or short(a))
    return link((ETH_EXPL if chain == "Ethereum" else AVAX_EXPL) + "/address/" + a, text or short(a))


def load():
    R = os.path.join(HERE, "report")
    j = lambda n: json.load(open(os.path.join(R, n), encoding="utf-8"))
    return j("evm_facts.json"), j("evm_checks.json"), j("evm_replay.json"), j("cctp.json")


def facts(f, ck, rp, cc):
    """Everything the text states, with the checks that tie the wording to the data."""
    g = {}
    br = f["bridge"]
    assert br["matched"] == br["burns"] == 610 and not br["unmatched"], "every burn must have its mint"
    nd = f["nodes"]
    assert not nd["hubs"] and not nd["incomplete"] and nd["with_first"] == nd["core"]
    assert max(int(k) for k in nd["by_depth"]) == 3
    pairs = {r[0]: r for r in f["swaps"]["by_pair_venue"]}
    g["p_eth"] = pairs["Ethereum: USDC -> ETH | GenericSwapExecutor"]
    g["p_avax"] = pairs["Avalanche: USDC -> AVAX | unverified contract"]
    called = {(r[0], r[1]): r[2] for r in f["swap_tx_called"]}
    g["n_delta"], g["n_aug"] = called[("Ethereum", "Velora Delta")], called[("Avalanche", "Velora Augustus v6.2")]
    g["stable_to_eth"] = sum(D(r[2]) for r in f["swaps"]["by_pair_venue"] if r[0].startswith("Ethereum:")
                             and r[0].split("|")[0].split("->")[1].strip() == "ETH"
                             and r[0].split(":")[1].split("->")[0].strip() in ("USDC", "DAI", "USDT"))
    g["usdc_to_dai"] = pairs["Ethereum: USDC -> DAI | GenericSwapExecutor"]
    th = f["thorchain"]
    assert th["no_memo"] == 0 and {r[2] for r in th["by_target"]} == {"b"}, "text: every memo names b (BTC.BTC)"
    g["th_eth"] = [r for r in th["by_target"] if r[0] == "Ethereum"][0]
    g["th_avax"] = [r for r in th["by_target"] if r[0] == "Avalanche"][0]
    back = {(r[0], r[1], r[2]): r for r in f["thorchain_back"]}
    g["ref_eth"] = back[("Ethereum", "REFUND", "after entry")]
    g["ref_avax"] = back[("Avalanche", "REFUND", "after entry")]
    g["out_before"] = back[("Ethereum", "OUT", "before entry")]
    g["out_after"] = back.get(("Ethereum", "OUT", "after entry"), [0, 0, 0, 0, "0"])
    cum = th["eth_cumulative"]
    assert cum["2026-11-04 18:00"] == cum["2026-11-05 00:00"], "text: no deposits between 18:00 and 24:00 on Nov 4"
    cf, cfr = f["chainflip"], f["chainflip_rejected"]
    g["cf_btc"] = [r for r in cf["by_target"] if r[2] == "Btc"][0]
    assert cf["resolved"] + cfr["n"] == cf["deposits"] and cf["amount_mismatch"] == 0
    assert cfr["fetched_to_vault_same_amount"] == cfr["n"] and D(cfr["paid_back_total"]) == 0
    assert list(cfr["reasons"]) == ["TRANSACTION_REJECTED_BY_BROKER"]
    bt = f["btc_destinations"]
    assert bt["in_elliptic_09"] == bt["addresses"] == bt["in_living"] and bt["in_fbi"] == 0
    bl = f["usdc_blacklisted"]
    assert len(bl["detail"]) == 2 and all(d["gap_s"] > 0 for d in bl["detail"]), "text: two freezes, both after the USDC left"
    ow = {(r[0], r[1]): r for r in f["cctp_onward"]}
    assert set(ow) == {("Avalanche", "Ethereum"), ("Ethereum", "Solana"), ("Avalanche", "Solana")}
    g["ow"] = ow
    g["ow_total"] = sum(D(r[3]) for r in f["cctp_onward"])
    eg = f["exits_usd_by_group"]
    assert set(eg) <= {"Ethereum | THORChain", "Ethereum | Chainflip", "Avalanche | THORChain", "Avalanche | other service",
                       "Ethereum | wallet beyond depth", "Ethereum | other service", "Ethereum | Circle CCTP"}, sorted(eg)
    ls = f["lists"]
    g["seeds_eth"] = len({r["recipient"] for r in cc["rows"] if r["chain"] == "Ethereum"})
    g["seeds_avax"] = len({r["recipient"] for r in cc["rows"] if r["chain"] == "Avalanche"})
    assert g["seeds_eth"] + g["seeds_avax"] == ls["seeds"] == 211
    assert all(c["block_time_match"] for c in ck["checks"])
    assert rp["offline_replay_identical"] and rp["network_calls"] == 0
    assert f["court_nft"]["first"][:10] == f["court_nft"]["last"][:10] == "2026-12-01"
    return g


def ru_plural(n, one, few, many):
    n = int(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def addr_word(n):
    n = int(n)
    if n % 10 == 1 and n % 100 != 11:
        return "адрес"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "адреса"
    return "адресов"


def scheme(f, g, l):
    t, num, mln = l.t, l.num, l.mln
    pr = f["meta"]["prices_usd_2026_11_04"]
    tn = f["thorchain"]["net"]
    br = f["bridge"]["by_chain"]
    eth_usd = D(tn["Ethereum"]["net"]) * D(pr["ETH"])
    avax_usd = D(tn["Avalanche"]["net"]) * D(pr["AVAX"])
    cf_ok = D(g["cf_btc"][4])
    cfr = D(f["chainflip_rejected"]["usdc"])
    nb = f["btc_destinations"]["addresses"]
    cols = [
        [{"id": "eth", "title": t("Ethereum: %s %s", "Ethereum: %s addresses") % ((g["seeds_eth"], addr_word(g["seeds_eth"])) if l.lang == "ru" else (g["seeds_eth"],)),
          "subtitle": t("%s USDC из Solana", "%s USDC from Solana") % num(br["Ethereum"][1]), "kind": "wallet"},
         {"id": "avax", "title": t("Avalanche: %s %s", "Avalanche: %s addresses") % ((g["seeds_avax"], addr_word(g["seeds_avax"])) if l.lang == "ru" else (g["seeds_avax"],)),
          "subtitle": t("%s USDC из Solana", "%s USDC from Solana") % num(br["Avalanche"][1]), "kind": "wallet"}],
        [{"id": "ve", "title": t("Обмен на ETH (Velora)", "Swap to ETH (Velora)"),
          "subtitle": t("получено %s ETH", "%s ETH received") % num(f["eth_accounting"]["eth_from_swaps_of_stablecoins"]), "kind": "service"},
         {"id": "va", "title": t("Обмен на AVAX (Velora)", "Swap to AVAX (Velora)"),
          "subtitle": t("получено %s AVAX", "%s AVAX received") % num(g["p_avax"][3]), "kind": "service"},
         {"id": "cf", "title": t("Каналы Chainflip", "Chainflip channels"), "subtitle": t("депозиты %s USDC", "%s USDC deposited") % mln(cf_ok + cfr),
          "kind": "service"},
         {"id": "cc", "title": t("Повторно через CCTP", "CCTP again"), "subtitle": "%s USDC" % num(g["ow_total"]), "kind": "service"}],
        [{"id": "thor", "title": "THORChain", "subtitle": t("%s ETH, %s AVAX нетто", "%s ETH, %s AVAX net")
          % (num(tn["Ethereum"]["net"]), num(tn["Avalanche"]["net"])), "kind": "service"},
         {"id": "cf2", "title": t("Chainflip: обмен на BTC", "Chainflip: swap to BTC"),
          "subtitle": t("%s USDC, отклонено %s", "%s USDC, %s rejected") % (mln(cf_ok), mln(cfr)), "kind": "service"}],
        [{"id": "btc", "title": t("Bitcoin: %s %s", "Bitcoin: %s addresses") % ((nb, addr_word(nb)) if l.lang == "ru" else (nb,)),
          "subtitle": t("все в Elliptic и Living List", "all in Elliptic and Living List"), "kind": "flagged"}],
    ]
    w = lambda usd_: float(D(usd_) / D(10 ** 6))
    ow = g["ow"]
    edges = [
        {"src": "eth", "dst": "ve", "label": "", "weight": w(g["stable_to_eth"])},
        {"src": "eth", "dst": "cf", "label": "", "weight": w(cf_ok + cfr)},
        {"src": "eth", "dst": "cc", "label": "", "weight": w(ow[("Ethereum", "Solana")][3])},
        {"src": "avax", "dst": "va", "label": "", "weight": w(g["p_avax"][2])},
        {"src": "avax", "dst": "cc", "label": "", "weight": w(D(ow[("Avalanche", "Ethereum")][3]) + D(ow[("Avalanche", "Solana")][3]))},
        {"src": "ve", "dst": "thor", "label": "", "weight": w(eth_usd)},
        {"src": "va", "dst": "thor", "label": "", "weight": w(avax_usd)},
        {"src": "thor", "dst": "btc", "label": "", "weight": w(eth_usd + avax_usd)},
        {"src": "cf", "dst": "cf2", "label": "", "weight": w(cf_ok + cfr)},
        {"src": "cf2", "dst": "btc", "label": "", "weight": w(cf_ok)},
    ]
    return cols, edges


def main(lang, out_pdf, svg_out=None):
    f, ck, rp, cc = load()
    g = facts(f, ck, rp, cc)
    l = L(lang)
    t, num, mln, pct, dur, day = l.t, l.num, l.mln, l.pct, l.dur, l.day
    br, dw, nd, th, ea = f["bridge"], f["usdc_dwell"], f["nodes"], f["thorchain"], f["eth_accounting"]
    tn, cf, cfr, bt, ls, nft = th["net"], f["chainflip"], f["chainflip_rejected"], f["btc_destinations"], f["lists"], f["court_nft"]
    x, ch, bl, pr = f["burn_to_crosschain"], f["chronology"], f["usdc_blacklisted"]["detail"], f["meta"]["prices_usd_2026_11_04"]
    e18 = th["eth_cumulative"]["2026-11-04 18:00"]
    ow = g["ow"]
    eg = f["exits_by_group"]
    egu = {k: D(v) for k, v in f["exits_usd_by_group"].items()}
    bl_sorted = sorted(bl, key=lambda d: d["gap_s"])
    register_fonts()
    st = styles()
    story = []
    W = A4[0] - 36 * mm
    E = "Ethereum"

    # ---------------------------------------------------------------- page 1
    story.append(P(t("Средства, похищенные у Binance 29 октября 2026 г.: USDC из сети Solana в сетях Ethereum и Avalanche",
                     "Funds stolen from Binance on 29 October 2026: USDC from Solana on Ethereum and Avalanche"), st["title"]))
    story.append(P(t("Аналитическая справка по открытым данным блокчейна, часть 2. Период: с 29.10.2026 20:00 по "
                     "30.11.2026 00:00 UTC; списки адресов, сведения о заморозке USDC и судебные документы — на 09.12.2026. "
                     "Подготовил %s. Инструмент и данные: репозиторий %s; транзакции получены через API Routescan, "
                     "метки адресов Ethereum — через API Blockscout. Часть 1 (сеть Solana) — отдельная справка."
                     % (AUTHOR["ru"], PROJECT),
                     "Analytical report based on open blockchain data, part 2. Period: 29.10.2026 20:00 to 30.11.2026 "
                     "00:00 UTC; address lists, USDC freezes and court documents as of 09.12.2026. Prepared by %s. Tool "
                     "and data: the %s repository; transactions from the Routescan API, Ethereum address labels from the "
                     "Blockscout API. Part 1 (Solana) is a separate report." % (AUTHOR["en"], PROJECT)), st["subtitle"]))
    story.append(P(t("Краткое содержание", "Summary"), st["h1"]))
    bullets = [
        t("По данным части 1, из кошельков трассировки в Solana через мост Circle CCTP отправлено %s USDC в %s "
          "транзакциях: в Ethereum %s USDC, в Avalanche %s USDC, на %s адресов (%s в Ethereum, %s в Avalanche; один адрес "
          "получал в обеих сетях). Каждому сжиганию USDC в Solana найден выпуск USDC на тот же адрес в сети назначения "
          "через %s–%s с, медиана %s с. Выпущено на %s USDC меньше, чем сожжено."
          % (num(cc["usdc_burned"]), num(br["burns"]), num(br["by_chain"][E][1]), num(br["by_chain"]["Avalanche"][1]),
             num(cc["recipients"]), g["seeds_eth"], g["seeds_avax"], br["lag_min_s"], br["lag_max_s"],
             num(br["lag_median_s"]), num(br["fee_usdc"], 2)),
          "Part 1 found that %s USDC left the traced Solana wallets through the Circle CCTP bridge in %s transactions: "
          "%s USDC to Ethereum and %s USDC to Avalanche, to %s addresses (%s on Ethereum, %s on Avalanche; one address "
          "received on both). Every USDC burn on Solana has a USDC mint to the same address on the destination chain "
          "%s to %s s later, median %s s. %s USDC less was minted than burned."
          % (num(cc["usdc_burned"]), num(br["burns"]), num(br["by_chain"][E][1]), num(br["by_chain"]["Avalanche"][1]),
             num(cc["recipients"]), g["seeds_eth"], g["seeds_avax"], br["lag_min_s"], br["lag_max_s"],
             num(br["lag_median_s"]), num(br["fee_usdc"], 2))),
        t("От выпуска USDC до первого исходящего перевода USDC с адреса-получателя прошло в медиане %s с; у %s из %s "
          "выпусков не более 10 минут, самое большее %s. Circle внесла в чёрный список USDC 2 из %s адресов-получателей. "
          "Оба адреса внесены после того, как USDC с них ушёл: через %s и через %s после последнего исходящего перевода."
          % (num(dw["median_s"]), num(dw["within_10min"]), num(dw["n"]), dur(dw["max_s"]), num(cc["recipients"]),
             dur(bl_sorted[0]["gap_s"]), dur(bl_sorted[1]["gap_s"])),
          "The median time from a USDC mint to the first outgoing USDC transfer from the recipient was %s s; %s of %s "
          "mints left within 10 minutes, the longest after %s. Circle blacklisted 2 of the %s recipient addresses. Both "
          "were blacklisted after the USDC had left them: %s and %s after the last outgoing transfer."
          % (num(dw["median_s"]), num(dw["within_10min"]), num(dw["n"]), dur(dw["max_s"]), num(cc["recipients"]),
             dur(bl_sorted[0]["gap_s"]), dur(bl_sorted[1]["gap_s"]))),
        t("Кошельки трассировки обменяли стейблкоины на ETH и AVAX. В Ethereum %s USDC, DAI и USDT обменяны на %s ETH, в "
          "том числе %s USDC на %s ETH в %s обменах. %s транзакций обмена в Ethereum вызывали контракт Velora Delta, "
          "адрес которого указан в документации Velora: кошелёк подписывает заявку, транзакцию отправляет исполнитель. "
          "В Avalanche %s USDC обменяны на %s AVAX в %s обменах через Velora Augustus v6.2."
          % (num(g["stable_to_eth"]), num(ea["eth_from_swaps_of_stablecoins"]), num(g["p_eth"][2]), num(g["p_eth"][3]),
             num(g["p_eth"][1]), num(g["n_delta"]), num(g["p_avax"][2]), num(g["p_avax"][3]), num(g["p_avax"][1])),
          "The traced wallets swapped stablecoins for ETH and AVAX. On Ethereum %s USDC, DAI and USDT were swapped for "
          "%s ETH, including %s USDC for %s ETH in %s swaps. %s swap transactions on Ethereum called the Velora Delta "
          "contract listed in Velora's documentation: the wallet signs an order and a solver sends the transaction. On "
          "Avalanche %s USDC were swapped for %s AVAX in %s swaps through Velora Augustus v6.2."
          % (num(g["stable_to_eth"]), num(ea["eth_from_swaps_of_stablecoins"]), num(g["p_eth"][2]), num(g["p_eth"][3]),
             num(g["p_eth"][1]), num(g["n_delta"]), num(g["p_avax"][2]), num(g["p_avax"][3]), num(g["p_avax"][1]))),
        t("Основная часть средств выведена в сеть Bitcoin через сервисы межсетевого обмена THORChain и Chainflip. В "
          "THORChain внесено %s ETH (%s депозита) и %s AVAX (%s депозитов). THORChain вернул в кошельки трассировки %s ETH "
          "и %s AVAX; за вычетом возвратов внесено %s ETH и %s AVAX. Во всех %s депозитах в memo указан актив "
          "назначения b; по документации THORChain это BTC.BTC. Через депозитные каналы Chainflip %s USDC обменяны на "
          "BTC в %s обменах."
          % (num(g["th_eth"][4], 1), g["th_eth"][3], num(g["th_avax"][4]), g["th_avax"][3], num(g["ref_eth"][4], 1),
             num(g["ref_avax"][4]), num(tn[E]["net"], 1), num(tn["Avalanche"]["net"]), th["deposits"],
             mln(g["cf_btc"][4]), g["cf_btc"][3]),
          "Most of the funds left for the Bitcoin network through the cross-chain swap services THORChain and Chainflip. "
          "%s ETH (%s deposits) and %s AVAX (%s deposits) went into THORChain. THORChain refunded %s ETH and %s AVAX to "
          "the traced wallets; net of refunds, %s ETH and %s AVAX were deposited. The memo of all %s deposits names the "
          "destination asset b, which THORChain's documentation defines as BTC.BTC. Through Chainflip deposit channels "
          "%s USDC were swapped for BTC in %s swaps."
          % (num(g["th_eth"][4], 1), g["th_eth"][3], num(g["th_avax"][4]), g["th_avax"][3], num(g["ref_eth"][4], 1),
             num(g["ref_avax"][4]), num(tn[E]["net"], 1), num(tn["Avalanche"]["net"]), th["deposits"],
             mln(g["cf_btc"][4]), g["cf_btc"][3])),
        t("THORChain и Chainflip указали для выплаты BTC %s адреса в сети Bitcoin. Все %s есть в блок-листе Elliptic и "
          "в Living List, списке адресов, который заявитель публикует по приказу суда ADGM. В перечне ФБР от 31.10.2026 "
          "их нет. Из %s кошельков трассировки в Ethereum и Avalanche в блок-листе Elliptic %s, в Living List %s."
          % (bt["addresses"], bt["addresses"], nd["core"], ls["core_in_e09"], ls["core_in_living"]),
          "THORChain and Chainflip were instructed to pay BTC to %s Bitcoin addresses. All %s are in Elliptic's "
          "blocklist and in the Living List, the list of addresses the applicant publishes under the ADGM court order. "
          "None is in the FBI list of 31.10.2026. Of the %s traced wallets on Ethereum and Avalanche, %s are in "
          "Elliptic's blocklist and %s in the Living List."
          % (bt["addresses"], bt["addresses"], nd["core"], ls["core_in_e09"], ls["core_in_living"])),
        t("Брокер Chainflip отклонил %s депозитов на %s USDC (причина в API Chainflip: TRANSACTION_REJECTED_BY_BROKER). "
          "Средства из этих каналов перенесены в Vault Chainflip. На кошельки, сделавшие депозиты, до 30.11.2026 они не "
          "возвращены." % (cfr["n"], num(cfr["usdc"])),
          "The Chainflip broker rejected %s deposits of %s USDC (reason in Chainflip's API: "
          "TRANSACTION_REJECTED_BY_BROKER). The funds were moved from these channels into the Chainflip Vault. They were "
          "not paid back to the depositing wallets by 30.11.2026." % (cfr["n"], num(cfr["usdc"]))),
        t("С данными сверены утверждения Elliptic (раздел 8). Маршрут «SOL продан за USDC, USDC переведён в Ethereum, "
          "обменян на ETH и затем на биткоин» подтверждается. Описание «each batch taking about an hour» совпало "
          "частично: от сжигания USDC в Solana до депозита в THORChain или Chainflip прошло не более часа в %s из %s "
          "случаев, медиана %s. Оценка «к вечеру 4 ноября около 12 200 ETH, в основном от продажи SOL, прошло через "
          "THORChain в биткоин» не совпала: кошельки трассировки к 18:00 UTC 4 ноября внесли в THORChain %s ETH за "
          "вычетом возвратов." % (x["within_1h"], x["n"], dur(x["median_s"]), num(e18["net"])),
          "Elliptic's statements were checked against the data (section 8). The route \"SOL sold for USDC, USDC bridged "
          "to Ethereum, swapped for ETH and then for bitcoin\" is confirmed. \"Each batch taking about an hour\" matches "
          "partly: from the USDC burn on Solana to a deposit into THORChain or Chainflip took up to an hour in %s of %s "
          "cases, median %s. The estimate \"by the evening of November 4 about 12,200 ETH, most of it from the sale of "
          "SOL, had gone through THORChain into bitcoin\" does not match: by 18:00 UTC on November 4 the traced wallets "
          "had deposited %s ETH net of refunds into THORChain." % (x["within_1h"], x["n"], dur(x["median_s"]), num(e18["net"]))),
        t("18 ноября 2026 г. суд первой инстанции ADGM (Абу-Даби) по заявлению Nest Clearing and Custody Limited вынес "
          "приказ о всемирном замораживании активов и приказ о запрете распоряжения похищенными активами с обязанностью "
          "их передачи. Пункт 32 второго приказа разрешает вручать документы неизвестным ответчикам транзакцией нулевой "
          "стоимости с уведомлением и ссылкой. 1 декабря с %s по %s UTC на %s из %s кошельков трассировки в Ethereum "
          "пришёл NFT «Court Notice» с номером дела ADGMCFI-PCA-2026-007 и хэшем опубликованного пакета документов суда. "
          "Отправителя NFT по данным блокчейна установить нельзя (раздел 10)." % (nft["first"][11:16], nft["last"][11:16], nft["core_received"], nft["core_eth"]),
          "On 18 November 2026 the ADGM Court of First Instance (Abu Dhabi), on the application of Nest Clearing and "
          "Custody Limited, made a worldwide freezing injunction and a proprietary injunction and delivery up order. "
          "Para 32 of the latter permits serving persons unknown by a transaction of nil value carrying a notice and a "
          "link. On 1 December between %s and %s UTC, %s of the %s traced wallets on Ethereum received a \"Court Notice\" "
          "NFT bearing case number ADGMCFI-PCA-2026-007 and the hash of the published court document bundle. The sender "
          "of the NFT cannot be established from blockchain data (section 10)." % (nft["first"][11:16], nft["last"][11:16], nft["core_received"], nft["core_eth"])),
    ]
    for b in bullets:
        story.append(P("• " + b, st["bullet"]))

    # ---------------------------------------------------------------- 1. scope and sources
    story.append(P(t("1. Предмет справки и источники", "1. Scope and sources"), st["h1"]))
    story.append(P(t(
        "Предмет справки составляют переводы в сетях Ethereum и Avalanche C-Chain начиная с %s адресов, на которые выпущен "
        "USDC после сжигания в Solana (часть 1, раздел о мосте Circle CCTP), за период с 29.10.2026 20:00 UTC по "
        "30.11.2026 00:00 UTC. Источники справки приведены в таблице. Копии источников и даты их открытия указаны "
        "в файле sources/evm_sources.md репозитория." % num(ls["seeds"]),
        "The report covers transfers on Ethereum and Avalanche C-Chain starting from the %s addresses that received "
        "USDC minted after the burns on Solana (part 1, the Circle CCTP section), from 29.10.2026 20:00 UTC to "
        "30.11.2026 00:00 UTC. It relies on the sources in the table. Copies and access dates are listed in "
        "sources/evm_sources.md in the repository." % num(ls["seeds"])), st["p"]))
    rows = [[t("Источник", "Source"), t("Сведения", "Data"), t("Использование", "Use")],
            [link(URL["routescan"], "Routescan API"),
             t("переводы токенов, транзакции, внутренние транзакции, код и имена контрактов",
               "token transfers, transactions, internal transactions, contract code and names"),
             t("данные трассировки", "trace data")],
            [link(URL["blockscout"], "Blockscout API v2"),
             t("контракт или кошелёк, верифицированное имя, создатель, публичные метки (Ethereum)",
               "contract or wallet, verified name, creator, public tags (Ethereum)"),
             t("метки контрагентов; сверка трёх транзакций (прил. А)", "counterparty labels; check of three transactions (app. A)")],
            [link(URL["cctp"], t("Circle, адреса CCTP", "Circle, CCTP addresses")),
             t("адреса контрактов CCTP V2", "CCTP V2 contract addresses"),
             t("опознание выпуска и сжигания USDC", "identifying USDC mints and burns")],
            [link(URL["chainflip"], t("Chainflip, адреса", "Chainflip, addresses")), t("адрес Vault в Ethereum", "Vault address on Ethereum"),
             t("опознание депозитных каналов", "identifying deposit channels")],
            [link(URL["chainflip_scan"], t("API обозревателя Chainflip", "Chainflip explorer API")),
             t("обмен по хэшу депозита: актив и адрес назначения, отказ брокера",
               "swap by deposit hash: destination asset and address, broker rejection"),
             t("куда выплачены средства из каналов", "where channel deposits were paid out")],
            [link(URL["thor_api"], "THORChain API"), t("адреса роутеров (inbound_addresses)", "router addresses (inbound_addresses)"),
             t("опознание депозитов и возвратов", "identifying deposits and refunds")],
            [link(URL["velora"], t("Velora, адреса", "Velora, addresses")), t("адреса Delta, dETH и Augustus v6.2", "Delta, dETH and Augustus v6.2 addresses"),
             t("опознание обменов", "identifying swaps")],
            [link(URL["elliptic"], "Elliptic"),
             t("статья о хищении в редакции от 03.12.2026; блок-лист от 09.12.2026",
               "article on the theft as updated on 03.12.2026; blocklist of 09.12.2026"),
             t("сверка (раздел 8)", "reconciliation (section 8)")],
            [link(URL["adgm"], t("Документы суда ADGM", "ADGM court documents")),
             t("приказы от 18.11.2026 по делу ADGMCFI-PCA-2026-007", "orders of 18.11.2026 in ADGMCFI-PCA-2026-007"),
             t("правовая часть (раздел 10)", "legal part (section 10)")],
            [link(URL["living"], "Living List"), t("%s строк на 09.12.2026" % num(ls["living_rows"]), "%s rows as of 09.12.2026" % num(ls["living_rows"])),
             t("сверка (раздел 8)", "reconciliation (section 8)")]]
    story.append(table(rows, [W * 0.26, W * 0.44, W * 0.30], st))

    # ---------------------------------------------------------------- 2. method
    story.append(P(t("2. Метод трассировки", "2. Tracing method"), st["h1"]))
    story.append(P(t(
        "Правила те же, что в части 1. Обход идёт от %s адресов-получателей (уровень 0) на три уровня. Исходящий перевод "
        "отслеживаемого актива не меньше порога добавляет получателя в следующий уровень. Пороги соответствуют примерно "
        "10 000 долларов США по дневным курсам CoinGecko на 04.11.2026 (ETH %s, AVAX %s, BTC %s доллара): 10 000 USDC, "
        "USDT, DAI или USDS; 4 ETH, WETH или dETH; 1 000 AVAX или WAVAX; 0,1 WBTC или BTC.b. Сумма на ребре равна сумме "
        "перевода; средства внутри кошелька на похищенные и прочие не делятся."
        % (num(ls["seeds"]), num(pr["ETH"], 2), num(pr["AVAX"], 2), num(pr["BTC"], 2)),
        "The rules are those of part 1. The walk starts at the %s recipient addresses (level 0) and goes three levels "
        "deep. An outgoing transfer of a tracked asset at or above the threshold adds its recipient to the next level. "
        "Thresholds equal about 10,000 US dollars at CoinGecko daily prices of 04.11.2026 (ETH %s, AVAX %s, BTC %s "
        "dollars): 10,000 USDC, USDT, DAI or USDS; 4 ETH, WETH or dETH; 1,000 AVAX or WAVAX; 0.1 WBTC or BTC.b. The "
        "amount on an edge is the amount of the transfer: the report does not split funds inside a wallet into stolen "
        "and other." % (num(ls["seeds"]), num(pr["ETH"], 2), num(pr["AVAX"], 2), num(pr["BTC"], 2))), st["p"]))
    story.append(P(t(
        "Дальше по цепочке идут только обычные кошельки: адреса без кода контракта и адреса с делегированием EIP-7702. "
        "Контракты (децентрализованные биржи, мосты, депозитные каналы) считаются конечными точками. Кошелёк, получивший "
        "отслеживаемые активы от более чем 50 отправителей, считается сервисом; в этой трассировке таких нет. Действия "
        "кошелька учитываются с момента поступления средств трассировки (время входа). Токены распознаются по адресу "
        "контракта без учёта названия и символа. На кошельки трассировки приходят поддельные токены с похожими символами "
        "(например, «ÚЅDС») и переводы на 0 или доли цента с адресов, похожих на адреса настоящих контрагентов. Такой "
        "приём называют отравлением адресов; эти переводы трассировку не продолжают.",
        "Only ordinary wallets are followed further: addresses without contract code and EIP-7702 delegated accounts. "
        "Contracts (decentralised exchanges, bridges, deposit channels) are end points. A wallet that received tracked "
        "assets from more than 50 senders is treated as a service; there are none in this trace. A wallet's activity "
        "counts from the moment traced funds reached it (entry time). Tokens are recognised by contract address, "
        "regardless of name and symbol. The traced wallets receive fake tokens with look-alike symbols (for example "
        "\"ÚЅDС\") and zero or sub-cent transfers from addresses resembling real counterparties. This technique is known "
        "as address poisoning; such transfers do not extend the trace."), st["p"]))
    story.append(P(t(
        "Получено %s адресов, развёрнуто %s кошельков. Время входа есть у %s: уровень 0 — %s, уровень 1 — %s, уровень 2 — "
        "%s, уровень 3 — %s; в Ethereum %s, в Avalanche %s. Это кошельки трассировки. Остальные %s развёрнутых кошельков "
        "связаны с трассировкой только переводами, совершёнными до поступления средств. История каждого развёрнутого "
        "кошелька за период получена полностью. У %s из %s кошельков трассировки первая транзакция за всю историю "
        "совершена после начала хищения (29.10.2026 20:05 UTC по Elliptic)."
        % (num(nd["all_nodes"]), num(nd["expanded"]), num(nd["core"]), nd["by_depth"]["0"], nd["by_depth"]["1"],
           nd["by_depth"]["2"], nd["by_depth"]["3"], nd["chains"][E], nd["chains"]["Avalanche"], nd["expanded"] - nd["core"],
           num(nd["fresh"]), num(nd["core"])),
        "The trace has %s addresses; %s wallets were expanded. %s have an entry time: level 0: %s, level 1: %s, "
        "level 2: %s, level 3: %s; %s on Ethereum, %s on Avalanche. These are the traced wallets. The other %s expanded "
        "wallets are linked to the trace only by transfers made before the traced funds arrived. The full history of "
        "every expanded wallet for the period was retrieved. %s of the %s traced wallets made their first transaction "
        "ever after the theft began (29.10.2026 20:05 UTC according to Elliptic)."
        % (num(nd["all_nodes"]), num(nd["expanded"]), num(nd["core"]), nd["by_depth"]["0"], nd["by_depth"]["1"],
           nd["by_depth"]["2"], nd["by_depth"]["3"], nd["chains"][E], nd["chains"]["Avalanche"], nd["expanded"] - nd["core"],
           num(nd["fresh"]), num(nd["core"]))), st["p"]))

    # ---------------------------------------------------------------- 3. chronology
    story.append(P(t("3. Хронология", "3. Timeline"), st["h1"]))
    ev = [
        (ch["first_burn"], t("Первое сжигание USDC в Solana с назначением Avalanche (часть 1)",
                             "First USDC burn on Solana bound for Avalanche (part 1)")),
        (ch["first_mint"], t("Первый выпуск USDC в сети назначения", "First USDC mint on a destination chain")),
        (ch["first_swap"], t("Первый обмен в кошельках трассировки", "First swap in the traced wallets")),
        (ch["thor_first"]["Avalanche"], t("Первый депозит AVAX в THORChain", "First AVAX deposit into THORChain")),
        (ch["thor_first"][E], t("Первый депозит ETH в THORChain", "First ETH deposit into THORChain")),
        (bl[0]["blacklisted_utc"], t("Circle вносит в чёрный список USDC адрес %s", "Circle blacklists %s for USDC")
         % acc(E, bl[0]["node"].split(":")[1])),
        (ch["cf_first"], t("Первый депозит в канал Chainflip", "First deposit into a Chainflip channel")),
        (cfr["first"], t("Первый депозит, отклонённый брокером Chainflip", "First deposit rejected by the Chainflip broker")),
        (cfr["last"], t("Последний депозит в канал Chainflip (отклонён брокером)", "Last deposit into a Chainflip channel (rejected by the broker)")),
        (ch["last_burn"], t("Последнее сжигание USDC в Solana (часть 1)", "Last USDC burn on Solana (part 1)")),
        (ch["last_mint"], t("Последний выпуск USDC в сети назначения", "Last USDC mint on a destination chain")),
        (bl[1]["blacklisted_utc"], t("Circle вносит в чёрный список USDC адрес %s", "Circle blacklists %s for USDC")
         % acc(E, bl[1]["node"].split(":")[1])),
        (e18 and "2026-11-04 18:00:00", t("К этому моменту в THORChain внесено %s ETH за вычетом возвратов",
                                           "By this time %s ETH net of refunds had been deposited into THORChain") % num(e18["net"])),
        (ch["last_swap"], t("Последний обмен в кошельках трассировки", "Last swap in the traced wallets")),
        (ch["thor_last"][E], t("Последний депозит ETH в THORChain", "Last ETH deposit into THORChain")),
        (ch["thor_last"]["Avalanche"], t("Последний депозит AVAX в THORChain", "Last AVAX deposit into THORChain")),
        (nft["first"], t("Первый NFT «Court Notice» на кошельке трассировки", "First \"Court Notice\" NFT on a traced wallet")),
        (nft["last"], t("Последний NFT «Court Notice» на кошельке трассировки", "Last \"Court Notice\" NFT on a traced wallet")),
    ]
    rows = [[t("Время, UTC", "Time, UTC"), t("Событие", "Event")]] + [[day(a), b] for a, b in sorted(ev, key=lambda e: e[0])]
    story.append(table(rows, [W * 0.24, W * 0.76], st))

    # ---------------------------------------------------------------- 4. bridge
    story.append(P(t("4. Переход через мост Circle CCTP", "4. The Circle CCTP crossing"), st["h1"]))
    mint_ck = [c for c in ck["checks"] if c["check"] == "CCTP mint"][0]
    fee_row = [r for r in mint_ck["blockscout"]["transfers"] if r[3] != mint_ck["ours"]["to"]][0]
    story.append(P(t(
        "Сжигание USDC в Solana сопоставлено с выпуском USDC в сети назначения по трём условиям: тот же адрес "
        "получателя, выпуск не раньше сжигания и не позже чем через 6 часов, выпущенная сумма не больше сожжённой и не "
        "меньше 99,5 %% от неё. Пара найдена для всех %s сжиганий, ни один выпуск не использован дважды. Выпуск USDC "
        "происходит в транзакции вызова receiveMessage контракта MessageTransmitterV2 (адрес по документации Circle); "
        "%s из %s таких транзакций отправил сам адрес-получатель. Задержка от сжигания до выпуска — от %s до %s с, "
        "медиана %s с. Выпущено %s USDC, на %s USDC меньше, чем сожжено. В транзакции из приложения А, кроме %s USDC "
        "получателю, выпущено %s USDC на адрес %s."
        % (num(br["burns"]), br["mint_tx_sent_by_recipient"], br["matched"], br["lag_min_s"], br["lag_max_s"],
           num(br["lag_median_s"]), num(D(br["by_chain"][E][2]) + D(br["by_chain"]["Avalanche"][2]), 2),
           num(br["fee_usdc"], 2), num(mint_ck["ours"]["amount"], 2), num(fee_row[1], 2), acc(E, fee_row[3])),
        "A USDC burn on Solana was paired with a USDC mint on the destination chain under three conditions: the same "
        "recipient address, the mint no earlier than the burn and no later than 6 hours after it, the minted amount not "
        "above the burned amount and not below 99.5%% of it. All %s burns found a pair, and no mint was used twice. USDC "
        "is minted in a transaction calling receiveMessage on the MessageTransmitterV2 contract (address per Circle's "
        "documentation); the recipient address sent %s of %s such transactions itself. The delay from burn to mint was %s to %s "
        "s, median %s s. %s USDC were minted, %s USDC less than burned. In the transaction in appendix A, besides %s "
        "USDC to the recipient, %s USDC were minted to %s."
        % (num(br["burns"]), br["mint_tx_sent_by_recipient"], br["matched"], br["lag_min_s"], br["lag_max_s"],
           num(br["lag_median_s"]), num(D(br["by_chain"][E][2]) + D(br["by_chain"]["Avalanche"][2]), 2),
           num(br["fee_usdc"], 2), num(mint_ck["ours"]["amount"], 2), num(fee_row[1], 2), acc(E, fee_row[3]))), st["p"]))
    extra_addr = sorted({e[0].split(":")[1] for e in br["extra_list"]})
    story.append(P(t(
        "На два адреса-получателя пришли ещё %s выпусков на %s USDC, которым нет пары среди сжиганий из части 1 (%s). "
        "Они получены от сжиганий за пределами трассировки части 1 и учтены как поступления из другого источника."
        % (br["extra_mints"], num(br["extra_usdc"], 2), ", ".join(acc(E, a) for a in extra_addr)),
        "Two recipient addresses received %s more mints of %s USDC with no matching burn in part 1 (%s). They come "
        "from burns outside the part 1 trace and are counted as inflows from another source."
        % (br["extra_mints"], num(br["extra_usdc"], 2), ", ".join(acc(E, a) for a in extra_addr))), st["p"]))
    story.append(P(t(
        "От выпуска до первого исходящего перевода USDC с того же адреса прошло: медиана %s с, у 90 %% выпусков не более "
        "%s с, у %s из %s не более 10 минут, самое большее %s. Контракт USDC в Ethereum (реализация FiatTokenV2_2, "
        "исходный код верифицирован) содержит функцию blacklist, которой Circle запрещает адресу переводы USDC, и "
        "функцию isBlacklisted для проверки. Проверка всех %s адресов-получателей на блоке %s Ethereum и блоке %s "
        "Avalanche дала два адреса в чёрном списке:"
        % (num(dw["median_s"]), num(dw["p90_s"]), num(dw["within_10min"]), num(dw["n"]), dur(dw["max_s"]),
           num(cc["recipients"]), f["usdc_blacklisted"]["blocks_at_check"][E], f["usdc_blacklisted"]["blocks_at_check"]["Avalanche"]),
        "From the mint to the first outgoing USDC transfer from the same address: median %s s, 90%% of mints within %s "
        "s, %s of %s within 10 minutes, the longest %s. The USDC contract on Ethereum (implementation FiatTokenV2_2, "
        "verified source) has a blacklist function with which Circle bars an address from transferring USDC, and an "
        "isBlacklisted function to check it. Checking all %s recipient addresses at Ethereum block %s and Avalanche "
        "block %s found two blacklisted addresses:"
        % (num(dw["median_s"]), num(dw["p90_s"]), num(dw["within_10min"]), num(dw["n"]), dur(dw["max_s"]),
           num(cc["recipients"]), f["usdc_blacklisted"]["blocks_at_check"][E], f["usdc_blacklisted"]["blocks_at_check"]["Avalanche"])), st["p"]))
    rows = [[t("Адрес", "Address"), t("Последний исходящий USDC", "Last outgoing USDC"), t("Внесён в чёрный список", "Blacklisted"),
             t("Разница", "Gap")]]
    for d_ in bl:
        rows.append([acc(E, d_["node"].split(":")[1]), day(d_["last_usdc_out_utc"]),
                     link(ETH_EXPL + "/tx/" + d_["tx"], day(d_["blacklisted_utc"])), dur(d_["gap_s"])])
    story.append(table(rows, [W * 0.30, W * 0.25, W * 0.27, W * 0.18], st))
    story.append(P(t(
        "Время внесения взято из события Blacklisted контракта USDC. На момент проверки на обоих адресах USDC нет. "
        "Часть USDC в Ethereum обменяна на DAI: %s обменов, %s USDC на %s DAI. В исходном коде контракта DAI (Dai.sol, "
        "верифицирован) в функциях перевода между держателями проверяются только баланс и разрешение на списание; функции rely и deny "
        "меняют список администраторов. Функции, которая запрещает переводы с адреса держателя, в этом коде нет."
        % (g["usdc_to_dai"][1], num(g["usdc_to_dai"][2]), num(g["usdc_to_dai"][3])),
        "The time comes from the Blacklisted event of the USDC contract. At the time of the check neither address held "
        "USDC. Part of the USDC on Ethereum was swapped for DAI: %s swaps, %s USDC for %s DAI. In the source code of the "
        "DAI contract (Dai.sol, verified) transfers between holders check only the balance and the allowance; the rely "
        "and deny functions change the list of administrators. That code has no function barring a holder's address "
        "from transferring." % (g["usdc_to_dai"][1], num(g["usdc_to_dai"][2]), num(g["usdc_to_dai"][3]))), st["p"]))

    # ---------------------------------------------------------------- 5. swaps
    story.append(P(t("5. Обмены", "5. Swaps"), st["h1"]))
    story.append(P(t(
        "Обменом считается транзакция, в которой у кошелька трассировки уменьшился остаток одного отслеживаемого актива "
        "и увеличился остаток другого. Таких транзакций %s. Транзакцию отправил сам кошелёк в %s случаях, в остальных "
        "её отправило третье лицо. %s транзакций в Ethereum вызывали контракт Velora Delta: кошелёк подписывает заявку "
        "на обмен, исполнитель заявки отправляет транзакцию и платит комиссию сети. %s в Avalanche %s "
        "контракт Velora Augustus v6.2. Адреса обоих контрактов указаны в документации Velora."
        % (num(f["swaps"]["count"]), num(f["swaps_signed_by_wallet"]), num(g["n_delta"]),
           "%s %s" % (g["n_aug"], ru_plural(g["n_aug"], "транзакция", "транзакции", "транзакций")),
           "вызывала" if ru_plural(g["n_aug"], 1, 2, 2) == 1 else "вызывали"),
        "A swap is a transaction in which a traced wallet's balance of one tracked asset fell and of another rose. "
        "There are %s such transactions. The wallet sent the transaction itself in %s cases; in the rest a third party "
        "sent it. %s transactions on Ethereum called the Velora Delta contract: the wallet signs a swap order, a solver "
        "sends the transaction and pays the network fee. %s transactions on Avalanche called the Velora Augustus v6.2 "
        "contract. Both addresses are listed in Velora's documentation."
        % (num(f["swaps"]["count"]), num(f["swaps_signed_by_wallet"]), num(g["n_delta"]), num(g["n_aug"]))), st["p"]))
    VENUE = {"GenericSwapExecutor": t("Velora Delta (исполнитель GenericSwapExecutor)", "Velora Delta (GenericSwapExecutor)"),
             "GPv2Settlement": "CoW Protocol (GPv2Settlement)", "AugustusV6": "Velora Augustus v6.2",
             "PoolManager, UniswapV3Pool": "Uniswap", "unverified contract": t("неверифицированный контракт", "unverified contract"),
             "Adapter": "Velora Delta", "zero address (mint/burn)": "Velora Delta"}
    rows = [[t("Сеть", "Chain"), t("Обмен", "Swap"), t("Через", "Via"), t("Число", "Count"), t("Отдано", "Given"), t("Получено", "Received")]]
    srt = []
    for r in f["swaps"]["by_pair_venue"]:
        chain, rest = r[0].split(": ", 1)
        pair, venue = rest.split(" | ")
        a_out, a_in = [s.strip() for s in pair.split("->")]
        if chain == "Avalanche" and venue == "unverified contract" and a_in == "AVAX":
            venue_txt = t("Velora Augustus v6.2 (неверифицированный исполнитель)", "Velora Augustus v6.2 (unverified executor)")
        else:
            venue_txt = VENUE.get(venue, venue)
        usd_ = D(r[2]) if a_out in ("USDC", "USDT", "DAI") else D(r[3]) if a_in in ("USDC", "USDT", "DAI") else \
            D(r[2]) * D(pr["ETH"]) if a_out in ("ETH", "dETH") else D(r[2]) * D(pr["AVAX"])
        srt.append((usd_, [chain, t("%s на %s", "%s for %s") % (a_out, a_in), venue_txt, str(r[1]), num(r[2], 2), num(r[3], 2)]))
    rows += [x[1] for x in sorted(srt, key=lambda x: -x[0])]
    story.append(table(rows, [W * 0.13, W * 0.15, W * 0.30, W * 0.08, W * 0.17, W * 0.17], st))
    story.append(P(t(
        "Обмены ETH на dETH и dETH на DAI — два шага одного обратного обмена ETH на DAI через Velora Delta: ETH сначала "
        "обёрнут в dETH (Delta Wrapped Native по документации Velora), затем dETH обменян на DAI. Имена прочих "
        "контрактов в столбце «Через» даны по Blockscout.",
        "The ETH for dETH and dETH for DAI swaps are two steps of one reverse swap of ETH for DAI through Velora Delta: "
        "ETH was first wrapped into dETH (Delta Wrapped Native per Velora's documentation), then dETH was swapped for "
        "DAI. Other contract names in the \"Via\" column are Blockscout's."), st["small"]))

    # ---------------------------------------------------------------- 6. exits
    story.append(P(t("6. Выход средств из сетей Ethereum и Avalanche", "6. Funds leaving Ethereum and Avalanche"), st["h1"]))
    story.append(P(t(
        "Выходом считается перевод из кошелька трассировки после времени входа на адрес вне трассировки, если это не "
        "часть обмена. Оценка в долларах дана по дневным курсам CoinGecko на 04.11.2026 и служит только для сравнения "
        "направлений.",
        "An exit is a transfer from a traced wallet after its entry time to an address outside the trace, unless it is "
        "part of a swap. The US dollar estimate uses CoinGecko daily prices of 04.11.2026 and serves only to compare "
        "destinations."), st["p"]))
    lab = {(r[0], r[2]): r for r in f["exits_by_label"]}
    aug_avax = lab[("Avalanche", "AugustusV6")]
    cow = lab[(E, "CoWSwapEthFlow")]
    bey = eg.get(E + " | wallet beyond depth", {})
    rows = [[t("Направление", "Destination"), t("Переводов", "Transfers"), t("Сумма", "Amount"), t("Около, долл.", "About, USD")],
            [t("THORChain, Ethereum (депозиты)", "THORChain, Ethereum (deposits)"), str(g["th_eth"][3]), "%s ETH" % num(g["th_eth"][4], 2),
             num(egu[E + " | THORChain"])],
            [t("  возвраты THORChain (REFUND)", "  THORChain refunds (REFUND)"), str(g["ref_eth"][3]), "−%s ETH" % num(g["ref_eth"][4], 2), ""],
            [t("THORChain, Avalanche (депозиты)", "THORChain, Avalanche (deposits)"), str(g["th_avax"][3]), "%s AVAX" % num(g["th_avax"][4], 2),
             num(egu["Avalanche | THORChain"])],
            [t("  возвраты THORChain (REFUND)", "  THORChain refunds (REFUND)"), str(g["ref_avax"][3]), "−%s AVAX" % num(g["ref_avax"][4], 2), ""],
            [t("Chainflip: обмен на BTC", "Chainflip: swap to BTC"), str(g["cf_btc"][3]), "%s USDC" % num(g["cf_btc"][4], 2), num(g["cf_btc"][4])],
            [t("Chainflip: отклонено брокером", "Chainflip: rejected by broker"), str(cfr["n"]), "%s USDC" % num(cfr["usdc"], 2), num(cfr["usdc"])],
            [t("CCTP: из Avalanche в Ethereum", "CCTP: Avalanche to Ethereum"), str(ow[("Avalanche", E)][2]), "%s USDC" % num(ow[("Avalanche", E)][3], 2),
             num(ow[("Avalanche", E)][3])],
            [t("CCTP: из Ethereum в Solana", "CCTP: Ethereum to Solana"), str(ow[(E, "Solana")][2]), "%s USDC" % num(ow[(E, "Solana")][3], 2),
             num(ow[(E, "Solana")][3])],
            [t("CCTP: из Avalanche в Solana", "CCTP: Avalanche to Solana"), str(ow[("Avalanche", "Solana")][2]), "%s USDC" % num(ow[("Avalanche", "Solana")][3], 2),
             num(ow[("Avalanche", "Solana")][3])],
            [t("Velora Augustus v6.2, Avalanche (AVAX без обратного перевода в той же транзакции)",
               "Velora Augustus v6.2, Avalanche (AVAX with nothing back in the same transaction)"), str(aug_avax[3]),
             "%s AVAX" % num(eg["Avalanche | other service"]["AVAX"][1], 2), num(aug_avax[4])],
            ["CoW Protocol (CoWSwapEthFlow), Ethereum", str(cow[3]), "%s ETH" % num(D(cow[4]) / D(pr["ETH"]), 2), num(cow[4])],
            [t("Кошельки за пределами трёх уровней", "Wallets beyond three levels"), str(sum(v[0] for v in bey.values())),
             ", ".join("%s %s" % (num(v[1], 2), k) for k, v in sorted(bey.items())), num(egu[E + " | wallet beyond depth"])]]
    story.append(table(rows, [W * 0.46, W * 0.11, W * 0.27, W * 0.16], st))
    left = f["left_on_traced"]
    story.append(P(t(
        "В memo всех %s депозитов в THORChain указаны актив назначения b (BTC.BTC по документации THORChain) и адрес "
        "в сети Bitcoin; адресов %s. Через Chainflip USDC обменяны на BTC с выплатой на %s адресов: актив и адрес "
        "назначения получены из API обозревателя Chainflip по хэшу каждого депозита, сумма депозита в API совпала с "
        "суммой перевода во всех %s случаях. Остаток отслеживаемых активов на кошельках трассировки на 30.11.2026: %s."
        % (th["deposits"], th["dest_addresses"], cf["dest_addresses"], cf["resolved"],
           ", ".join("%s %s" % (num(v, 2), k.split(" ")[1]) for k, v in sorted(left.items()))),
        "The memo of all %s THORChain deposits names the destination asset b (BTC.BTC per THORChain's documentation) and "
        "a Bitcoin address; there are %s such addresses. Through Chainflip USDC was swapped for BTC paid to %s addresses: "
        "the destination asset and address come from the Chainflip explorer API for the hash of each deposit, and the "
        "deposit amount in the API equals the transfer amount in all %s cases. Tracked assets left on the traced wallets "
        "on 30.11.2026: %s." % (th["deposits"], th["dest_addresses"], cf["dest_addresses"], cf["resolved"],
                                ", ".join("%s %s" % (num(v, 2), k.split(" ")[1]) for k, v in sorted(left.items())))), st["p"]))
    story.append(P(t(
        "Сумма депозитов в THORChain относится к кошелькам трассировки целиком. Из стейблкоинов в Ethereum получено %s ETH, "
        "за вычетом возвратов в THORChain внесено %s ETH. Те же кошельки до времени входа получили %s ETH, из них %s ETH — "
        "выплаты THORChain с memo OUT, то есть результаты более ранних обменов через THORChain; после времени входа %s ETH "
        "пришли с адресов вне трассировки, в том числе с адресов-получателей повторного перехода через CCTP из Avalanche. "
        "Поэтому доля ETH от продажи SOL в каждом отдельном депозите не установлена."
        % (num(ea["eth_from_swaps_of_stablecoins"], 2), num(tn[E]["net"], 2), num(ea["eth_received_before_entry"], 2),
           num(g["out_before"][4], 2), num(ea["eth_from_untraced_after_entry"], 2)),
        "The THORChain deposit total is attributed to the traced wallets as a whole. %s ETH were obtained from stablecoins "
        "on Ethereum and %s ETH were deposited into THORChain net of refunds. Before their entry time the same wallets "
        "received %s ETH, of which %s ETH were THORChain payments with memo OUT, i.e. results of earlier swaps through "
        "THORChain; after the entry time %s ETH came from addresses outside the trace, including recipients of the "
        "onward CCTP crossing from Avalanche. The share of ETH from the sale of SOL in each individual deposit is "
        "therefore not established." % (num(ea["eth_from_swaps_of_stablecoins"], 2), num(tn[E]["net"], 2),
                                        num(ea["eth_received_before_entry"], 2), num(g["out_before"][4], 2),
                                        num(ea["eth_from_untraced_after_entry"], 2))), st["p"]))

    # ---------------------------------------------------------------- 7. scheme
    cols, edges = scheme(f, g, l)
    story.append(KeepTogether([P(t("7. Схема движения средств", "7. Flow diagram"), st["h1"]),
                               graph.to_drawing(cols, edges, W, font="Body", font_bold="Body-Bold", box_w=222, col_gap=40,
                                                title_size=15, sub_size=13),
                               P(t("Толщина стрелок пропорциональна сумме в долларах США по курсам на 04.11.2026. Блоки "
                                   "«Обмен на ETH» и «Обмен на AVAX» показывают смену актива в тех же кошельках. Сумма "
                                   "THORChain дана за вычетом возвратов. Переводы между кошельками трассировки и мелкие "
                                   "направления (раздел 6) на схеме не показаны.",
                                   "Arrow width is proportional to the US dollar amount at prices of 04.11.2026. The \"Swap "
                                   "to ETH\" and \"Swap to AVAX\" boxes show the change of asset inside the same wallets. "
                                   "The THORChain amount is net of refunds. Transfers between traced wallets and minor "
                                   "destinations (section 6) are not shown."), st["small"])]))
    if svg_out:
        open(svg_out, "w", encoding="utf-8").write(
            graph.to_svg(*scheme(f, g, L("en")), title="Binance hack 2026: USDC from Solana on Ethereum and Avalanche",
                         box_w=230, col_gap=60))

    # ---------------------------------------------------------------- 8. reconciliation
    story.append(P(t("8. Сверка с опубликованным разбором и списками адресов", "8. Reconciliation with the published "
                     "analysis and address lists"), st["h1"]))
    story.append(P(t("Утверждения Elliptic взяты из статьи в редакции от 03.12.2026; формулировки этих утверждений "
                     "совпадают с редакцией от 26.11.2026, использованной в части 1.",
                     "Elliptic's statements are taken from the article as updated on 03.12.2026; their wording is the "
                     "same as in the version of 26.11.2026 used in part 1."), st["p"]))
    rows = [[t("Утверждение Elliptic", "Elliptic's statement"), t("Данные справки", "Report data"), t("Результат", "Result")],
            ["“On November 2 the attacker turned to Solana, selling batches of SOL for USDC, bridging it to Ethereum, "
             "swapping it for ETH and then swapping that into bitcoin”",
             t("Через CCTP в Ethereum переведено %s USDC (первое сжигание %s UTC); %s USDC, DAI и USDT обменяны на %s ETH; "
               "ETH внесён в THORChain с memo b (BTC.BTC). Дополнительно %s USDC обменяны на BTC через Chainflip напрямую; "
               "часть USDC шла через Avalanche."
               % (mln(br["by_chain"][E][1]), day(ch["first_burn"]), mln(g["stable_to_eth"]), num(ea["eth_from_swaps_of_stablecoins"]),
                  mln(g["cf_btc"][4])),
               "%s USDC bridged to Ethereum via CCTP (first burn %s UTC); %s USDC, DAI and USDT swapped for %s ETH; ETH "
               "deposited into THORChain with memo b (BTC.BTC). In addition %s USDC swapped for BTC through Chainflip "
               "directly; part of the USDC went through Avalanche."
               % (mln(br["by_chain"][E][1]), day(ch["first_burn"]), mln(g["stable_to_eth"]), num(ea["eth_from_swaps_of_stablecoins"]),
                  mln(g["cf_btc"][4]))),
             t("Совпадает (маршрут)", "Matches (route)")],
            ["“with each batch taking about an hour”",
             t("От сжигания в Solana до депозита в THORChain или Chainflip: не более часа в %s из %s случаев, не более двух "
               "часов в %s; медиана %s, середина распределения от %s до %s. Отсчёт идёт от сжигания USDC, продажа SOL "
               "была раньше."
               % (x["within_1h"], x["n"], x["within_2h"], dur(x["median_s"]), dur(x["p25_s"]), dur(x["p75_s"])),
               "From the burn on Solana to a deposit into THORChain or Chainflip: up to an hour in %s of %s cases, up to "
               "two hours in %s; median %s, middle half from %s to %s. The count starts at the USDC burn; the SOL sale "
               "came earlier."
               % (x["within_1h"], x["n"], x["within_2h"], dur(x["median_s"]), dur(x["p25_s"]), dur(x["p75_s"]))),
             t("Частично", "Partly")],
            ["“by the evening of November 4 about 12,200 ETH ($29 million), most of it from the sale of SOL, had gone "
             "through THORChain into bitcoin”",
             t("Кошельки трассировки к 18:00 UTC 4 ноября внесли в THORChain %s ETH, за вычетом возвратов %s ETH; с 18:00 "
               "до конца суток депозитов нет. Возможные причины расхождения (момент оценки Elliptic, учёт только "
               "исполненных обменов) по открытым данным не проверяются."
               % (num(e18["gross"]), num(e18["net"])),
               "By 18:00 UTC on November 4 the traced wallets had deposited %s ETH into THORChain, %s ETH net of refunds; "
               "there were no deposits from 18:00 to the end of the day. Possible reasons for the difference (the time of "
               "Elliptic's estimate, counting only executed swaps) cannot be checked with open data."
               % (num(e18["gross"]), num(e18["net"]))),
             t("Не совпадает", "Does not match")],
            ["“about $6.7 million was also deposited into Privacy Cash, a privacy protocol that runs shared pools on "
             "Ethereum and Solana”",
             t("Среди получателей исходящих переводов кошельков трассировки в Ethereum и Avalanche (раздел 6) нет адресов "
               "с меткой или именем Privacy Cash. Расхождение части 1 (в пул на Solana внесено больше, чем Elliptic насчитал по двум сетям) "
               "остаётся.",
               "No recipient of outgoing transfers from the traced wallets on Ethereum and Avalanche (section 6) carries a "
               "Privacy Cash label or name. The part 1 difference (more went into the Solana pool than Elliptic counted for both chains) "
               "remains."),
             t("Не совпадает (как в части 1)", "Does not match (as in part 1)")]]
    story.append(table(rows, [W * 0.34, W * 0.48, W * 0.18], st))
    neither = ls["core_in_neither"]
    rows = [[t("Список", "List"), t("Кошельки трассировки (%s)", "Traced wallets (%s)") % nd["core"],
             t("Биткоин-адреса выплат (%s)", "Bitcoin payout addresses (%s)") % bt["addresses"]],
            [link(URL["elliptic_bl"], t("Блок-лист Elliptic, 30.11.2026", "Elliptic blocklist, 30.11.2026")), str(ls["core_in_e30"]), "—"],
            [link(URL["elliptic_bl"], t("Блок-лист Elliptic, 09.12.2026", "Elliptic blocklist, 09.12.2026")), str(ls["core_in_e09"]),
             str(bt["in_elliptic_09"])],
            [link(URL["living"], t("Living List (ADGM), 09.12.2026", "Living List (ADGM), 09.12.2026")), str(ls["core_in_living"]),
             str(bt["in_living"])],
            [t("Перечень ФБР, 31.10.2026", "FBI list, 31.10.2026"), str(ls["core_in_fbi"]), str(bt["in_fbi"])]]
    story.append(table(rows, [W * 0.44, W * 0.28, W * 0.28], st))
    story.append(P(t(
        "Ни в одном из списков нет %s кошельков трассировки: %s. Перечень ФБР опубликован 31 октября, до переводов "
        "через мост 3 и 4 ноября. Списки Elliptic и Living List использованы только для сравнения: трассировка шла от "
        "адресов-получателей по правилам раздела 2." % (len(neither), ", ".join(acc(E, n.split(":")[1]) for n in neither)),
        "%s traced wallets are in none of the lists: %s. The FBI list was published on 31 October, before the bridge "
        "transfers of 3 and 4 November. The Elliptic lists and the Living List were used for comparison only: the trace "
        "started from the recipient addresses under the rules of section 2."
        % (len(neither), ", ".join(acc(E, n.split(":")[1]) for n in neither))), st["p"]))

    # ---------------------------------------------------------------- 9. FATF indicators
    story.append(P(t("9. Признаки отмывания по FATF", "9. FATF red flags"), st["h1"]))
    story.append(P(t(
        "Признаки взяты из отчёта FATF «Virtual Assets Red Flag Indicators of Money Laundering and Terrorist Financing» "
        "(2020), как в части 1. По п. 10 отчёта наличие одного признака не обязательно указывает на преступную "
        "деятельность.",
        "The indicators come from the FATF report \"Virtual Assets Red Flag Indicators of Money Laundering and Terrorist "
        "Financing\" (2020), as in part 1. Under para 10 of the report, a single indicator does not necessarily indicate "
        "criminal activity."), st["p"]))
    ckd = {c["check"]: c for c in ck["checks"]}
    rows = [[t("Признак FATF", "FATF indicator"), t("Данные справки", "Report data"), t("Пример", "Example")],
            ["“Making multiple high-value transactions – in short succession, such as within a 24-hour period "
             "[…] to a newly created or to a previously inactive account” (p. 5–6)",
             t("%s выпусков USDC на %s адресов с %s по %s UTC; у %s из %s кошельков трассировки первая транзакция после "
               "начала хищения" % (num(br["burns"]), num(cc["recipients"]), day(ch["first_mint"]), day(ch["last_mint"]),
                                   num(nd["fresh"]), num(nd["core"])),
               "%s USDC mints to %s addresses from %s to %s UTC; %s of %s traced wallets made their first transaction "
               "after the theft began" % (num(br["burns"]), num(cc["recipients"]), day(ch["first_mint"]), day(ch["last_mint"]),
                                         num(nd["fresh"]), num(nd["core"]))),
             tx(E, ckd["CCTP mint"]["tx"])],
            ["“Converting […] a large amount of one type of VA into other types of VAs, with no logical business "
             "explanation” (p. 8)",
             t("%s обменов: USDC на ETH, AVAX и DAI, затем ETH и AVAX на BTC через THORChain, USDC на BTC через Chainflip"
               % num(f["swaps"]["count"]),
               "%s swaps: USDC for ETH, AVAX and DAI, then ETH and AVAX for BTC through THORChain, USDC for BTC through "
               "Chainflip" % num(f["swaps"]["count"])),
             tx(E, ckd["Velora Delta swap"]["tx"])],
            ["“Transactions involving the use of multiple VAs, or multiple accounts, with no logical business "
             "explanation” (p. 8)",
             t("Четыре сети (Solana, Ethereum, Avalanche, Bitcoin), %s кошельков трассировки, %s биткоин-адреса выплат"
               % (num(nd["core"]), bt["addresses"]),
               "Four networks (Solana, Ethereum, Avalanche, Bitcoin), %s traced wallets, %s Bitcoin payout addresses"
               % (num(nd["core"]), bt["addresses"])),
             tx(E, ckd["THORChain deposit"]["tx"])]]
    story.append(table(rows, [W * 0.38, W * 0.46, W * 0.16], st))
    story.append(P(t(
        "Elliptic описывает цель таких обменов так: “The attacker's first priority was therefore to swap the "
        "stablecoins for assets that cannot be frozen, such as ETH and TRX.” Фраза относится к стейблкоинам, "
        "похищенным у Binance. USDC, полученный от продажи SOL, по данным раздела 4 уходил с адресов-получателей в "
        "медиане через %s с." % num(dw["median_s"]),
        "Elliptic describes the purpose of such swaps as follows: “The attacker's first priority was therefore to "
        "swap the stablecoins for assets that cannot be frozen, such as ETH and TRX.” The sentence concerns the "
        "stablecoins stolen from Binance. The USDC obtained from the sale of SOL left the recipient addresses after a "
        "median of %s s (section 4)." % num(dw["median_s"])), st["p"]))

    # ---------------------------------------------------------------- 10. legal
    story.append(P(t("10. Правовая часть", "10. Legal part"), st["h1"]))
    story.append(P(t("10.1. Производство в судах ADGM", "10.1. Proceedings in the ADGM Courts"), st["h2"]))
    story.append(P(t(
        "Сведения взяты из пакета документов, опубликованного на сервере Binance (160 страниц; страницы указаны по PDF). "
        "18 ноября 2026 г. суд первой инстанции судов Abu Dhabi Global Market (ADGM) по заявлению Nest Clearing and "
        "Custody Limited вынес два приказа по делу ADGMCFI-PCA-2026-007: Proprietary Injunction and Delivery Up Order "
        "(с. 3) и Worldwide Freezing Injunction and Information Order (судья William Stone SBS KC, с. 59). По "
        "уведомлению о вручении, дело касается перевода цифровых активов без разрешения около 29 октября 2026 г. из "
        "кошельков, которыми заявитель управляет на Binance (\u201con or about 29 October 2026\u201d, \u201cwallets "
        "operated by our client on Binance\u201d, с. 1).",
        "The facts come from the document bundle published on a Binance server (160 pages; PDF page numbers). On 18 "
        "November 2026 the Court of First Instance of the Abu Dhabi Global Market (ADGM) Courts, on the application of "
        "Nest Clearing and Custody Limited, made two orders in case ADGMCFI-PCA-2026-007: a Proprietary Injunction and "
        "Delivery Up Order (p. 3) and a Worldwide Freezing Injunction and Information Order (Justice William Stone SBS "
        "KC, p. 59). According to the service notice, the proceedings concern the unauthorised transfer, on or about 29 "
        "October 2026, of digital assets from wallets operated by the applicant on Binance (p. 1)."), st["p"]))
    story.append(P(t(
        "По п. 1(b) первого приказа ответчиками категории B являются неизвестные лица, которые “hold or control, or "
        "have held or controlled, or who may in the future hold or control, any of the Misappropriated Assets or their "
        "traceable proceeds, including at any of the addresses listed in Schedule C to this Order, or on the Living "
        "List” (с. 4). По п. 11 заявитель ежедневно публикует Living List: адреса, которые его собственная "
        "трассировка выявила как держащие похищенные активы или полученное от них, “as verified against prevailing "
        "Elliptic data at the point of publication” (с. 7). В Living List на 09.12.2026 есть %s из %s кошельков "
        "трассировки и все %s биткоин-адреса выплат (раздел 8)."
        % (ls["core_in_living"], nd["core"], bt["addresses"]),
        "Under para 1(b) of the first order, Category B Respondents are persons unknown who “hold or control, or "
        "have held or controlled, or who may in the future hold or control, any of the Misappropriated Assets or their "
        "traceable proceeds, including at any of the addresses listed in Schedule C to this Order, or on the Living "
        "List” (p. 4). Under para 11 the applicant publishes the Living List daily: addresses identified by its own "
        "tracing as holding the misappropriated assets or their traceable proceeds, “as verified against prevailing "
        "Elliptic data at the point of publication” (p. 7). As of 09.12.2026 the Living List contains %s of the %s "
        "traced wallets and all %s Bitcoin payout addresses (section 8)." % (ls["core_in_living"], nd["core"], bt["addresses"])), st["p"]))
    story.append(P(t(
        "Среди ответчиков, к которым предъявлены требования о заморозке, первым в приложении B к первому приказу назван "
        "Circle Internet Financial, LLC (с. 15). В приказе эмитенты стейблкоинов выделены в отдельную группу: "
        "“Issuer Freezing Respondents” means those Freezing Respondents who are issuers of stablecoin and thus "
        "capable of freezing, burning and reissuing tokens that they have issued” (п. 1(f), с. 5).",
        "Among the respondents subject to the freezing relief, Schedule B to the first order lists Circle Internet "
        "Financial, LLC first (p. 15). The order treats stablecoin issuers as a separate group: “‘Issuer "
        "Freezing Respondents’ means those Freezing Respondents who are issuers of stablecoin and thus capable of "
        "freezing, burning and reissuing tokens that they have issued” (para 1(f), p. 5)."), st["p"]))
    story.append(P(t("10.2. Вручение документов через блокчейн", "10.2. Service of documents through the blockchain"), st["h2"]))
    story.append(P(t(
        "Пунктом 32 первого приказа заявителю разрешено вручать документы неизвестным ответчикам альтернативными способами, "
        "в том числе “by delivering to each of the addresses listed in Schedule C (the ‘Service Addresses’) a "
        "transaction of nil value carrying a notice in English, Korean and Chinese in respect of the documents being "
        "served, and containing a link to the Service Website” (с. 10). Такой же способ предусмотрен п. 24 второго "
        "приказа (с. 64). Слушание о сохранении приказов (Return Date hearing) назначено на 1 декабря 2026 г., 12:00 "
        "по времени Персидского залива, то есть 08:00 UTC (с. 1).",
        "Para 32 of the first order permits the applicant to serve persons unknown by alternative means, including "
        "“by delivering to each of the addresses listed in Schedule C (the ‘Service Addresses’) a transaction "
        "of nil value carrying a notice in English, Korean and Chinese in respect of the documents being served, and "
        "containing a link to the Service Website” (p. 10). Para 24 of the second order provides for the same method "
        "(p. 64). The Return Date hearing on the continuation of the orders was set for 1 December 2026, 12:00 Gulf "
        "Standard Time, i.e. 08:00 UTC (p. 1)."), st["p"]))
    story.append(P(t(
        "1 декабря 2026 г. с %s по %s UTC на %s из %s кошельков трассировки в Ethereum, включая %s "
        "USDC, пришёл NFT стандарта ERC-721 из контракта %s с именем и символом «ADGMCFI-PCA-2026-007». В метаданных "
        "токена указаны «Court Notice», «ADGM Courts», номер дела, адрес получателя («Served To»), ссылка и хэш SHA-256; "
        "текст уведомления дан на английском, китайском и корейском языках. У контракта %s держателей и %s переводов. "
        "Исходный код контракта не верифицирован, создавший его адрес %s публичных меток в Blockscout не имеет. Ссылка "
        "из метаданных на 09.12.2026 переадресует на пакет документов суда на сервере Binance, хэш SHA-256 из "
        "метаданных совпадает с хэшем этого PDF-файла. По данным блокчейна нельзя установить, что NFT отправил "
        "заявитель и что это вручение по п. 32. Форма совпадает: транзакция без передачи стоимости, уведомление с "
        "номером дела и ссылка на документы."
        % (nft["first"][11:], nft["last"][11:], nft["core_received"], nft["core_eth"],
           "%s %s" % (nft["seeds_received"], ru_plural(nft["seeds_received"], "адрес-получатель", "адреса-получателя", "адресов-получателей")),
           acc(E, nft["contract"]), num(nft["holders"]), num(nft["transfers"]), acc(E, "0xb602dc5c976ef38cd051f584d0df8e5b3c5e12f7")),
        "On 1 December 2026 between %s and %s UTC, %s of the %s traced wallets on Ethereum, including %s USDC recipient "
        "addresses, received an ERC-721 NFT from contract %s named \"ADGMCFI-PCA-2026-007\". The token metadata reads "
        "\"Court Notice\", \"ADGM Courts\", the case number, the recipient's address (\"Served To\"), a link and a SHA-256 "
        "hash; the notice text is in English, Chinese and Korean. The contract has %s holders and %s transfers. Its "
        "source code is not verified, and the address that created it (%s) has no public tags on Blockscout. On "
        "09.12.2026 the link in the metadata redirects to the court document bundle on a Binance server, and the SHA-256 "
        "in the metadata equals the hash of that PDF file. Blockchain data cannot show that the applicant sent the NFT "
        "or that it is service under para 32. The form matches: a transaction transferring no value, a notice with the "
        "case number and a link to the documents."
        % (nft["first"][11:], nft["last"][11:], nft["core_received"], nft["core_eth"], nft["seeds_received"],
           acc(E, nft["contract"]), num(nft["holders"]), num(nft["transfers"]), acc(E, "0xb602dc5c976ef38cd051f584d0df8e5b3c5e12f7"))), st["p"]))
    story.append(P(t("10.3. Заморозка стейблкоинов эмитентом", "10.3. Stablecoin freezes by the issuer"), st["h2"]))
    story.append(P(t(
        "Circle может запретить адресу переводы USDC функцией blacklist контракта USDC (раздел 4). Из %s адресов, "
        "получивших USDC от продажи SOL, Circle внесла в чёрный список два, через %s и %s после последнего исходящего "
        "перевода USDC; к этому времени USDC на них уже был обменян. В медиане USDC находился на адресе-получателе %s с. "
        "Часть USDC обменяна на DAI, в контракте которого функции запрета переводов для держателя нет, остальное на ETH "
        "и AVAX. Брокер Chainflip отклонил %s депозитов на %s USDC; данных о мере, принятой к этим средствам после их "
        "переноса в Vault Chainflip, в открытых источниках справки нет."
        % (num(cc["recipients"]), dur(bl_sorted[0]["gap_s"]), dur(bl_sorted[1]["gap_s"]), num(dw["median_s"]),
           cfr["n"], num(cfr["usdc"])),
        "Circle can bar an address from transferring USDC with the blacklist function of the USDC contract (section 4). "
        "Of the %s addresses that received USDC from the sale of SOL, Circle blacklisted two, %s and %s after the last "
        "outgoing USDC transfer; by then the USDC on them had already been swapped. The median time USDC stayed on a "
        "recipient address was %s s. Part of the USDC was swapped for DAI, whose contract has no function barring a "
        "holder from transferring, the rest for ETH and AVAX. The Chainflip broker rejected %s deposits of %s USDC; the "
        "open sources of this report hold no data on what was done with these funds after they were moved into the "
        "Chainflip Vault." % (num(cc["recipients"]), dur(bl_sorted[0]["gap_s"]), dur(bl_sorted[1]["gap_s"]),
                              num(dw["median_s"]), cfr["n"], num(cfr["usdc"]))), st["p"]))
    story.append(P(t("10.4. Российское право", "10.4. Russian law"), st["h2"]))
    story.append(P(t(
        "Нормы российского права, к которым относятся данные о движении похищенных средств (Федеральные законы № 115-ФЗ и "
        "№ 282-ФЗ, ст. 174 и 174.1 УК РФ, постановление Пленума Верховного Суда РФ № 32, нормы УПК РФ о доказательствах и "
        "международной правовой помощи), разобраны в части 1, раздел 8. Другие нормы в части 2 не рассматриваются.",
        "The Russian legal provisions relevant to data on the movement of stolen funds (Federal Laws No. 115-FZ and No. "
        "282-FZ, Articles 174 and 174.1 of the Criminal Code, Resolution No. 32 of the Plenum of the Supreme Court, the "
        "Code of Criminal Procedure on evidence and mutual legal assistance) are discussed in part 1, section 8. No "
        "further provisions are considered in part 2."), st["p"]))

    # ---------------------------------------------------------------- 11. limitations
    story.append(P(t("11. Ограничения справки", "11. Limitations"), st["h1"]))
    lim = [
        t("Сумма на ребре равна сумме перевода. Кошельки трассировки получали и другой ETH (раздел 6), поэтому доля "
          "средств от продажи SOL в отдельном депозите в THORChain не установлена.",
          "The amount on an edge is the amount of the transfer. The traced wallets also received other ETH (section 6), "
          "so the share of funds from the sale of SOL in an individual THORChain deposit is not established."),
        t("Выплаты BTC в сети Bitcoin не проверялись: адреса выплат взяты из memo депозитов THORChain и из API "
          "обозревателя Chainflip.",
          "BTC payouts on the Bitcoin network were not checked: payout addresses come from the memos of THORChain "
          "deposits and from the Chainflip explorer API."),
        t("Повторные переходы через CCTP (%s USDC) разобраны до адреса получателя в сети назначения; дальше трассировка "
          "по ним не шла." % num(g["ow_total"]),
          "Onward CCTP crossings (%s USDC) were decoded down to the recipient address on the destination chain; the "
          "trace did not continue from there." % num(g["ow_total"])),
        t("Трассировка идёт на три уровня. За её пределы ушло около %s долларов (раздел 6)." % num(egu[E + " | wallet beyond depth"]),
          "The trace goes three levels deep. About %s US dollars went beyond it (section 6)." % num(egu[E + " | wallet beyond depth"])),
        t("Метки Blockscout использованы как подсказка. Ключевые сервисы (Circle CCTP, Chainflip, THORChain, Velora, Sky) "
          "опознаны по документации или ончейн-реестру этих сервисов.",
          "Blockscout labels were used as hints. The key services (Circle CCTP, Chainflip, THORChain, Velora, Sky) were "
          "identified from their own documentation or on-chain registry."),
        t("Оценки в долларах сделаны по дневным курсам на 04.11.2026; курс в момент каждого перевода не учитывался.",
          "US dollar estimates use daily prices of 04.11.2026; the price at the time of each transfer was not used."),
        t("Списки Elliptic и Living List, статус в чёрном списке USDC и метаданные NFT взяты на 09.12.2026 и могут "
          "измениться.", "The Elliptic lists, the Living List, USDC blacklist status and the NFT metadata are as of "
          "09.12.2026 and may change."),
        t("Владельцы адресов в справке не установлены. Атрибуция хищения КНДР дана по сообщению ФБР (часть 1).",
          "The report does not identify address owners. The attribution of the theft to the DPRK follows the FBI "
          "statement (part 1)."),
    ]
    for b in lim:
        story.append(P("• " + b, st["bullet"]))

    # ---------------------------------------------------------------- appendices
    story.append(PageBreak())
    story.append(P(t("Приложение А. Сверка трёх транзакций с Blockscout", "Appendix A. Three transactions checked against Blockscout"), st["h1"]))
    NAME = {"CCTP mint": t("Выпуск USDC (CCTP)", "USDC mint (CCTP)"), "Velora Delta swap": t("Обмен через Velora Delta", "Swap via Velora Delta"),
            "THORChain deposit": t("Депозит в THORChain", "THORChain deposit")}
    rows = [[t("Проверка", "Check"), t("Транзакция", "Transaction"), t("Данные справки (Routescan)", "Report data (Routescan)"),
             t("Blockscout", "Blockscout")]]
    for c in ck["checks"]:
        o, b = c["ours"], c["blockscout"]
        extra = ""
        if c["check"] == "THORChain deposit":
            extra = "; memo %s" % b["memo"][0]
        rows.append([NAME[c["check"]], tx(E, c["tx"]),
                     t("блок %s, %s; от %s к %s; %s %s", "block %s, %s; from %s to %s; %s %s")
                     % (o["block"], o["time"], short(o["from"]), short(o["to"]), num(o["amount"], 6 if o["asset"] == "USDC" else 2), o["asset"]),
                     t("блок %s, %s; вызов %s%s", "block %s, %s; call %s%s") % (b["block"], b["time"], b["method"], extra)])
    story.append(table(rows, [W * 0.17, W * 0.15, W * 0.36, W * 0.32], st))
    story.append(P(t("По всем трём транзакциям блок, время, отправитель, получатель и сумма в Blockscout совпали с данными "
                     "справки. Memo депозита в THORChain в Blockscout расшифровано так же, как в справке.",
                     "For all three transactions the block, time, sender, recipient and amount in Blockscout match the "
                     "report data. Blockscout decodes the THORChain deposit memo the same way as the report."), st["p"]))

    story.append(P(t("Приложение Б. Ключевые адреса", "Appendix B. Key addresses"), st["h1"]))
    import csv
    top_btc = list(csv.DictReader(open(os.path.join(HERE, "report", "evm_btc_destinations.csv"), encoding="utf-8")))[:3]
    rows = [[t("Адрес", "Address"), t("Что это", "What it is"), t("Источник", "Source")],
            [acc(E, "0xF5e10380213880111522dd0efD3dbb45b9f62Bcc"), "Chainflip Vault (Ethereum)", link(URL["chainflip"], "docs.chainflip.io")],
            [acc(E, "0xD37BbE5744D730a1d98d8DC97c42F0Ca46aD7146"), "THORChain Router (Ethereum)", link(URL["thor_api"], "inbound_addresses")],
            [acc("Avalanche", "0x00dc6100103BC402d490aEE3F9a5560cBd91f1d4"), "THORChain Router (Avalanche)", link(URL["thor_api"], "inbound_addresses")],
            [acc(E, "0x0000000000bbf5c5fd284e657f01bd000933c96d"), "Velora Delta", link(URL["velora"], "velora.xyz")],
            [acc(E, "0x6a000f20005980200259b80c5102003040001068"), "Velora Augustus v6.2", link(URL["velora"], "velora.xyz")],
            [acc(E, "0xf6e72db5454dd049d0788e411b06cfaf16853042"), "Sky LitePSM USDC", "ChainLog MCD_LITE_PSM_USDC_A"],
            [acc(E, "0x81D40F21F12A8F0E3252Bccb954D722d4c464B64"), "Circle CCTP MessageTransmitterV2", link(URL["cctp"], "developers.circle.com")],
            [acc(E, nft["contract"]), t("NFT «Court Notice»", "\"Court Notice\" NFT"), t("раздел 10.2", "section 10.2")]]
    for b_ in top_btc:
        rows.append([acc("Bitcoin", b_["btc_address"]), t("выплата BTC через %s, около %s долл.", "BTC payout via %s, about %s USD")
                     % (b_["via"], num(b_["usd_2026_11_04"])), "Elliptic, Living List"])
    story.append(table(rows, [W * 0.30, W * 0.42, W * 0.28], st))

    story.append(P(t("Приложение В. Воспроизведение", "Appendix C. Reproduction"), st["h1"]))
    hosts = rp["by_host"]
    story.append(P(t(
        "Команды: <font name='Courier' size='8'>python3 cases/binance-2026/evm_trace.py</font>, затем "
        "<font name='Courier' size='8'>evm_analyze.py</font> и <font name='Courier' size='8'>build_report_evm.py ru|en</font>. "
        "Ответы API сохраняются в кэше. Повторный запуск без сети дал тот же результат: %s адресов, %s переводов (проверка "
        "%s UTC, файл report/evm_replay.json). Сбор тех же данных с пустого кэша: %s запросов (Routescan %s, Blockscout %s, "
        "API Chainflip %s); бесплатный уровень Routescan допускает 10 000 запросов в сутки. Файлы: report/evm_facts.json, "
        "evm_wallets.csv, evm_exits.csv, evm_thorchain.csv, evm_chainflip.csv, evm_btc_destinations.csv, evm_checks.json, "
        "sources/evm_sources.md."
        % (num(rp["nodes"]), num(rp["rows"]), rp["checked_at_utc"], num(rp["requests_from_empty_cache"]),
           num(hosts.get("api.routescan.io", 0)), num(hosts.get("eth.blockscout.com", 0)),
           num(hosts.get("explorer-service-processor.chainflip.io", 0))),
        "Commands: <font name='Courier' size='8'>python3 cases/binance-2026/evm_trace.py</font>, then "
        "<font name='Courier' size='8'>evm_analyze.py</font> and <font name='Courier' size='8'>build_report_evm.py ru|en</font>. "
        "API responses are cached. An offline re-run gave the same result: %s addresses, %s transfers (checked %s UTC, "
        "report/evm_replay.json). Collecting the same data from an empty cache takes %s requests (Routescan %s, "
        "Blockscout %s, Chainflip API %s); Routescan's free tier allows 10,000 requests a day. Files: "
        "report/evm_facts.json, evm_wallets.csv, evm_exits.csv, evm_thorchain.csv, evm_chainflip.csv, "
        "evm_btc_destinations.csv, evm_checks.json, sources/evm_sources.md."
        % (num(rp["nodes"]), num(rp["rows"]), rp["checked_at_utc"], num(rp["requests_from_empty_cache"]),
           num(hosts.get("api.routescan.io", 0)), num(hosts.get("eth.blockscout.com", 0)),
           num(hosts.get("explorer-service-processor.chainflip.io", 0)))), st["p"]))

    NumberedCanvas.footer_text = t("Справка о движении средств после хищения у Binance 29.10.2026, часть 2 (Ethereum, Avalanche)",
                                   "Funds stolen from Binance on 29.10.2026, part 2 (Ethereum, Avalanche)")
    doc = SimpleDocTemplate(out_pdf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=t("Средства, похищенные у Binance 29.10.2026: Ethereum и Avalanche",
                                                          "Funds stolen from Binance on 29.10.2026: Ethereum and Avalanche"),
                            author=AUTHOR[lang])
    doc.build(story, canvasmaker=NumberedCanvas)
    print("saved", out_pdf)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
