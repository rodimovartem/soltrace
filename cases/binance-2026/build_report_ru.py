# -*- coding: utf-8 -*-
"""Russian PDF report for the case. Every number is read from facts.json, cctp.json, replay.json
and solscan_checks.json; texts of norms are in sources/norms_ru.md and sources/fatf.md.

python3 cases/binance-2026/build_report_ru.py <out dir with facts.json, cctp.json, replay.json> <solscan_checks.json> <out.pdf> [graph.svg]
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

AUTHOR = "Артём Родимов"          # line «Подготовил …» on page 1; empty string removes it
PROJECT = "solana-trace"
NB = " "
SEED = "AffzFDKZbyMiU11zmVBoAqD25ugpr7xoWWyRyGigBEaU"
EZE = "Eze86Ngj2Ue4xKBbTHgXbhm22xnVF4aTxKrhUuVNDrrD"
HVX = "HVxuFQK7u3357o4XNiyqsuZ1bkxGFNFycWRm3Hk6VS7"
W1 = "9xwuN97BtSFuSKGBe1AaB2vsmSXLXo7w25wQDnd3tWdg"
W2 = "9X2zbpo84oQtUYTS43y9eca4US5ktUnPjJt2woBEi21s"
R1 = "7SDuVQ2SkaHBURbxzyXAr8coNcLV2ZuSLkteoRYfQ2fK"
R2 = "77dMUjUGPAvjmh8V7aWrqJhbmFygXRspxsr9eTmZy5Mg"
VICTIM = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
# Elliptic, article updated 26.11.2026: "about 137,000 SOL ($12.8 million)", "about 725,000 SOL ($67 million)"
ELLIPTIC_PRICES = [(Decimal("12.8e6"), Decimal(137000)), (Decimal("67e6"), Decimal(725000))]
ELLIPTIC_PC_USD = Decimal("6.7e6")   # "about $6.7 million was also deposited into Privacy Cash" (Nov 3-4)

URL = {
    "fbi": "https://www.fbi.gov/investigate/cyber/alerts/2026/north-korea-responsible-for-6-billion-binance-attack",
    "elliptic": "https://www.elliptic.co/insights/how-north-korea-is-laundering-the-6-4-billion-stolen-from-binance/",
    "elliptic_bl": "https://www.elliptic.co/binance-hack-2026-blocklist/",
    "lookon1": "https://x.com/lookonchain/status/2116841508599144917",
    "onchainlens": "https://x.com/OnchainLens/status/2117667980758995211",
    "cryptobriefing": "https://cryptobriefing.com/binance-hack-sol-transfer-unknown-wallet/",
    "chainalysis": "https://x.com/chainalysis/status/2116110357601095710",
    "fatf_rf": "https://www.fatf-gafi.org/en/publications/Methodsandtrends/Virtual-assets-red-flag-indicators.html",
    "fatf_rec": "https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html",
    "cctp": "https://developers.circle.com/cctp/solana-programs",
    "cctp_domains": "https://developers.circle.com/cctp/supported-domains",
    "helius_tr": "https://www.helius.dev/docs/rpc/gettransfersbyaddress",
}


def D(x):
    return Decimal(str(x))


def num(x, nd=0):
    q = D(x).quantize(Decimal(1) if nd == 0 else Decimal("1." + "0" * nd), rounding=ROUND_HALF_UP)
    sign = "-" if q < 0 else ""
    ip, _, fp = ("%s" % abs(q)).partition(".")
    groups = []
    while len(ip) > 3:
        groups.insert(0, ip[-3:])
        ip = ip[:-3]
    groups.insert(0, ip)
    return sign + NB.join(groups) + ("," + fp if fp else "")


def pct(a, b, nd=1):
    return num(D(a) * 100 / D(b), nd) + NB + "%"


def short(a):
    return a[:6] + "…" + a[-4:]


def tx(sig):
    return link("https://solscan.io/tx/" + sig, sig[:10] + "…")


def acc(a, text=None):
    return link("https://solscan.io/account/" + a, text or short(a))


def day(s):
    """'2026-11-03 15:00:45' -> '03.11 15:00:45'"""
    return s[8:10] + "." + s[5:7] + " " + s[11:]


def main(out_dir, checks_path, out_pdf, svg_out=None):
    f = json.load(open(os.path.join(out_dir, "facts.json"), encoding="utf-8"))
    cc = json.load(open(os.path.join(out_dir, "cctp.json"), encoding="utf-8"))
    rp = json.load(open(os.path.join(out_dir, "replay.json"), encoding="utf-8"))
    checks = json.load(open(checks_path, encoding="utf-8"))
    assert rp["offline_replay_identical"], "replay.json: offline replay differs from trace.json"
    assert not cc["unmatched"] and cc["decoded"] == cc["burns"], "cctp.json: undecoded burns"
    register_fonts()
    st = styles()
    story = []
    W = A4[0] - 36 * mm

    nodes = f["nodes"]
    n_w = nodes["core_wallets"]
    levels = max(int(k) for k in nodes["by_depth"])
    assert levels == 3, "text below says «три уровня»"
    g = f["exits_by_group"]
    gsum = lambda gid, m: D(g.get(gid, {}).get(m, [0, "0"])[1])
    gcnt = lambda gid: sum(x[0] for x in g.get(gid, {}).values())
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
    eth = cc["by_chain"]["Ethereum"]
    avax = cc["by_chain"]["Avalanche"]
    assert set(cc["by_chain"]) == {"Ethereum", "Avalanche"}
    assert f["theft"]["count"] == 5, "text says «пятью переводами»"
    assert set(f["group_labels"]["bridge"]) == {"Relay", "LayerSwap", "ChainFlip Swap Endpoint Native Vault"}
    assert f["group_labels"]["exchange"] == ["Changelly"]
    big_back = [r for r in f["from_eze"] if D(r[1]) >= 1]
    to_eze = f["to_eze"]
    pc_usd = [D(pc["sol"]) * usd / sol for usd, sol in ELLIPTIC_PRICES]
    w_day3 = f["w_cut_to_0907"]
    relay_sol = D(lab["Relay"][2])
    se = f["seed_empty"]
    nov3_part = D(w_day3["sol"]) - D(f["w_nov4_to_0907"]["sol"])

    # ------------------------------------------------------------------ page 1
    story.append(P("Средства, похищенные у Binance 29 октября 2026 г.: движение SOL и USDC в сети Solana", st["title"]))
    sub = ("Аналитическая справка по открытым данным блокчейна. Период: с 29.10.2026 20:00 по 30.11.2026 00:00 UTC, "
           "метки адресов на 30.11.2026.")
    if AUTHOR:
        sub += " Подготовил " + AUTHOR + "."
    sub += " Инструмент и данные: репозиторий %s, транзакции получены через Helius." % PROJECT
    story.append(P(sub, st["subtitle"]))
    story.append(P("Краткое содержание", st["h1"]))
    bullets = [
        "29 октября 2026 г. у биржи Binance похищены криптоактивы на 6,43 млрд долларов США в 11 блокчейнах "
        "(оценка Elliptic). 31 октября ФБР сообщило, что ответственность за хищение несёт КНДР, назвало эту "
        "деятельность TraderTraitor и опубликовало адреса, на которых находятся или находились похищенные средства. "
        "В сети Solana в перечне один адрес: " + acc(SEED, SEED) + ".",
        "На этот адрес 29 октября с %s до %s UTC пятью переводами поступило %s SOL с адреса, который Helius "
        "помечает как «%s», а Solscan как «Binance 2». Lookonchain оценил эту сумму в 95,9 млн долларов."
        % (f["theft"]["first"][11:16], f["theft"]["last"][11:16], num(f["theft"]["total_sol"], 1),
           f["theft"]["victim_label"]),
        "Переводами от 100 SOL или от 10 000 USDC (USDT) средства поступили в %s кошельков трассировки трёх уровней "
        "от исходного адреса. У %s из них первый перевод за всю историю совершён после начала хищения. Доля "
        "кошельков, получивших не менее 99 %% входящих SOL напрямую от кошельков трассировки: %s из %s. В блок-листе "
        "Elliptic есть %s из %s. В число кошельков трассировки не входят %s кошельков-сервисов и %s кошельков, "
        "связанных с трассировкой только переводами до поступления средств (раздел 2)."
        % (num(n_w), num(f["fresh_expanded"]["count"]), num(f["source_share"]["ge_99pct"]), num(n_w),
           num(ell["wallets_in_list"]), num(ell["wallets"]), len(hubs), len(nodes["no_entry"])),
        "Основная часть SOL продана за USDC: %s SOL на %s USDC в %s транзакциях обмена со 2 по 4 ноября, в среднем "
        "%s USDC за SOL. Сторонами обменов были пулы децентрализованных бирж (больше всего SOL, %s, ушло в пул "
        "Raydium WSOL-USDC), адрес с меткой Wintermute Liquidity Bot (категория Helius Trading Firm) и кошельки-сервисы "
        "без меток."
        % (num(s2u["sol"]), num(s2u["usdc"]), num(s2u["tx"]), num(s2u["avg_price"], 2), num(raydium[2])),
        "Через мост Circle CCTP в сети Solana сожжено %s USDC в %s транзакциях %s и %s ноября с указанием сети "
        "назначения Ethereum (%s USDC) и Avalanche (%s USDC). Выпуск USDC в этих сетях в справку не входит. %s из %s "
        "адресов-получателей есть в блок-листе Elliptic. По Elliptic, USDC может заморозить его эмитент Circle."
        % (num(cc["usdc_burned"]), num(cc["burns"]), int(cc["first"][8:10]), int(cc["last"][8:10]),
           num(eth[1]), num(avax[1]), num(cc["recipients_in_elliptic"]), num(cc["recipients"])),
        "%s SOL от %s кошельков внесены 3 и 4 ноября в пул Privacy Cash. По описанию Elliptic, из пулов Privacy Cash "
        "средства можно вывести на новый адрес без видимой связи с вкладом. На адрес хранилища Jupiter Lend переведено "
        "%s SOL, на адреса Relay, LayerSwap и ChainFlip (категория Helius Cross-chain Bridge) %s SOL, на адрес с "
        "меткой Changelly (категория Helius Centralized Exchange) %s SOL."
        % (num(pc["sol"]), pc["wallets"], num(gsum("lending", "SOL")), num(gsum("bridge", "SOL")),
           num(gsum("exchange", "SOL"))),
        "С данными блокчейна сверены 12 утверждений ФБР, Elliptic, Lookonchain, Onchain Lens, Whale Alert и "
        "Chainalysis (раздел 5). Полностью совпали 9. Частично совпали утверждение Lookonchain об обмене SOL на BTC "
        "(по данным Solana через Relay ушло %s SOL, основная часть продана за USDC) и описание Elliptic выводов 3 и "
        "4 ноября. Не совпала оценка Elliptic по Privacy Cash: по данным справки, в пул на Solana внесено больше, чем "
        "Elliptic насчитал по пулам Ethereum и Solana вместе." % num(relay_sol),
        "Правила справки, построенные по признакам из отчёта FATF 2020 г. и разборов Elliptic и Chainalysis, "
        "выявили серии крупных переводов на новые кошельки в течение суток, финансирование одним кошельком многих "
        "кошельков трассировки, обмены одного актива на другой, переводы в Privacy Cash (средство смешивания по "
        "Elliptic) и поступления от кошельков, связанных с хищением (раздел 7).",
        "Сведений о владельцах кошельков блокчейн не содержит. Сведения о клиентах могут быть у сервисов, которые "
        "приняли средства, если у сервиса есть оператор, ведущий учёт клиентов. Есть ли они у Changelly, Wintermute, "
        "Relay, LayerSwap и ChainFlip, по данным блокчейна установить нельзя. Перечень исходного адреса и кошельков "
        "трассировки (файл wallets.csv) может служить исходными данными для проверки адресов-идентификаторов при "
        "цифровом анализе по ст. 35 Федерального закона № 282-ФЗ (раздел 8.4).",
    ]
    for b in bullets:
        story.append(P("• " + b, st["bullet"]))

    # ------------------------------------------------------------------ 1. sources
    story.append(P("1. Предмет справки и источники", st["h1"]))
    story.append(P("Предмет справки составляют переводы SOL, USDC и USDT в сети Solana начиная с адреса из перечня "
                   "ФБР за период с 29.10.2026 20:00 UTC по 30.11.2026 00:00 UTC, а также сжигание USDC для "
                   "перевода в другие сети через мост Circle CCTP. Перемещения средств в других сетях (Ethereum, "
                   "Bitcoin, Tron и др.) в справку не входят.", st["p"]))
    rows = [["Источник", "Что взято", "Дата"],
            ["ФБР, " + link(URL["fbi"], "оповещение"), "Атрибуция хищения, перечень адресов (608 в сети Ethereum, "
             "19 в сети Bitcoin, 1 в сети Solana)", "31.10.2026"],
            ["Elliptic, " + link(URL["elliptic"], "разбор отмывания"), "Сумма хищения, хронология и объёмы по Solana, "
             "приёмы отмывания", "обновлён 26.11.2026"],
            ["Elliptic, " + link(URL["elliptic_bl"], "блок-лист"), "%s адресов, из них %s в формате Solana"
             % (num(52048), num(ell["solana_addresses_in_list"])), "файл изменён 30.11.2026"],
            ["Lookonchain, " + link(URL["lookon1"], "пост"), "970 522 SOL; 486 970 SOL за час; обмен через Relay",
             "01.11.2026"],
            ["Whale Alert через " + link(URL["cryptobriefing"], "Crypto Briefing"), "Перевод 485 270 SOL",
             "01.11.2026"],
            ["Onchain Lens, " + link(URL["onchainlens"], "пост"), "8 567 SOL в Privacy Cash, адрес HVxuFQ…",
             "03.11.2026"],
            ["Chainalysis, " + link(URL["chainalysis"], "пост"), "Возврат средств на ранее задействованные адреса",
             "30.10.2026"],
            ["Helius: " + link(URL["helius_tr"], "getTransfersByAddress") + ", Wallet Identity, getTransaction",
             "Переводы, метки адресов, владельцы счетов, инструкции транзакций", "запросы 30.11.2026"],
            ["Circle, документация CCTP: " + link(URL["cctp"], "программы Solana") + ", "
             + link(URL["cctp_domains"], "номера сетей"), "Адрес программы TokenMessengerMinterV2, параметры "
             "DepositForBurn, номера сетей", "30.11.2026"],
            ["Solscan", "Сверка трёх транзакций и меток", "30.11.2026"],
            ["FATF, " + link(URL["fatf_rf"], "признаки отмывания (2020)") + ", "
             + link(URL["fatf_rec"], "Рекомендации (июнь 2026)"), "Правила признаков, международный стандарт",
             "сентябрь 2020; июнь 2026"],
            ["КонсультантПлюс", "Тексты 282-ФЗ, 283-ФЗ, 115-ФЗ (ред. от 04.08.2026), УК РФ (ред. от 04.08.2026), "
             "УПК РФ (ред. от 26.07.2026), постановления Пленума ВС РФ № 32 (ред. от 24.11.2026)",
             "выгрузка 30.11.2026"]]
    story.append(table(rows, [W * 0.36, W * 0.44, W * 0.20], st))

    # ------------------------------------------------------------------ 2. method
    story.append(P("2. Метод трассировки", st["h1"]))
    meth = [
        "Трассировка идёт уровнями от адреса из перечня ФБР. Для каждого адреса методом getTransfersByAddress "
        "(Helius) загружаются переводы SOL, USDC и USDT за период: для исходного адреса до 20 000 записей по каждому "
        "активу, для остальных адресов до 3 000. Получатель перевода от 100 SOL или от 10 000 USDC (USDT) попадает "
        "на следующий уровень. Глубина трассировки составляет три уровня от исходного адреса.",
        "На следующие уровни трассировка идёт только от обычных кошельков (счета системной программы Solana и "
        "закрытые счета) и адресов с меткой злоумышленника. Биржи, мосты, пулы, хранилища и иные счета программ считаются конечными точками. "
        "Кошелёк, получивший переводы от 1 SOL или от 100 USDC (USDT) более чем от 50 разных отправителей (по "
        "загруженной истории), считается кошельком-сервисом. Его "
        "получатели в трассировку не добавляются, его собственные переводы и обмены в итоги не входят. Поступления "
        "в такой кошелёк учтены как выход средств из трассировки. По этому признаку видно только, что кошелёк "
        "принимает средства от многих отправителей.",
        "Кошелёк входит в трассировку с первого поступления от 1 SOL или от 100 USDC (USDT) от кошелька, который к "
        "этому времени сам уже получил средства из трассировки. Для исходного адреса точкой входа служит его первый "
        "перевод в периоде. Переводы и обмены кошелька до точки входа в итоги не входят. Из итогов исключены %s "
        "кошельков, связанных с трассировкой только более ранними переводами." % num(len(nodes["no_entry"])),
        "Сумма перевода учитывается целиком: похищенная и иная часть внутри кошелька не разделяются. Для каждого "
        "кошелька посчитана доля входящих SOL, полученных напрямую от кошельков трассировки; SOL, вернувшийся из пула "
        "после обмена, считается поступлением из другого источника. Первым переводом кошелька считается самая ранняя "
        "запись о нём в getTransfersByAddress. Новым считается кошелёк, первый перевод которого совершён не ранее "
        "чем за сутки до получения средств. Отдельно посчитаны кошельки, первый перевод которых совершён после "
        "начала хищения; время начала хищения, 20:05 UTC 29 октября, взято из разбора Elliptic.",
        "Обменом считается транзакция, по итогам которой у кошелька уменьшился остаток одного из отслеживаемых "
        "активов и вырос остаток другого. Промежуточные шаги маршрута внутри одной транзакции взаимно погашаются. "
        "Сжигание USDC разобрано по инструкциям транзакций: вызов DepositForBurn программы Circle "
        "TokenMessengerMinterV2 содержит сумму, номер сети назначения и адрес получателя. Сумма в инструкции "
        "совпала с суммой сжигания во всех %s транзакциях." % num(cc["decoded"]),
        "Метки адресов взяты из базы Helius Wallet Identity, общей с обозревателем Orb, на 30.11.2026. Три перевода "
        "сверены с Solscan (приложение А), там же приведены метки Solscan для участвующих в них адресов. Все расчёты повторяются из сохранённых ответов "
        "API без сети (приложение В).",
    ]
    for m in meth:
        story.append(P(m, st["p"]))

    # ------------------------------------------------------------------ 3. chronology
    story.append(P("3. Хронология переводов", st["h1"]))
    ev = [
        (f["theft"]["first"], day(f["theft"]["first"]) + "–" + f["theft"]["last"][11:],
         "Пять переводов с горячего кошелька Binance на %s, всего %s SOL"
         % (short(SEED), num(f["theft"]["total_sol"], 1)), tx(f["theft"]["rows"][0][2])),
        ("2026-10-31 23:59:59", "31.10", "ФБР публикует перечень адресов, в нём " + short(SEED), ""),
        (to_eze[0][0], day(to_eze[0][0]) + ", " + to_eze[1][0][11:],
         "%s и %s SOL на новый адрес %s" % (num(to_eze[0][1]), num(to_eze[1][1]), short(EZE)), tx(to_eze[1][2])),
        (f["relay_signer"]["in"][0][0], day(f["relay_signer"]["in"][0][0]),
         "%s SOL с %s (уровень 1) на новый адрес %s" % (num(f["relay_signer"]["in"][0][1]), short(R1), short(R2)),
         tx(f["relay_signer"]["in"][0][3])),
        (relay_out[0][0], day(relay_out[0][0]),
         "%s SOL с %s в Relay; по Lookonchain, обмен на BTC" % (num(relay_out[0][1], 2), short(R2)), tx(relay_out[0][4])),
        (s2u["first"], day(s2u["first"]), "Первая продажа SOL за USDC в кошельках трассировки", ""),
        (pc["first"], day(pc["first"]), "Первый депозит в пул Privacy Cash", ""),
        (w_day3["first"], day(w_day3["first"]) + "–" + day(w_day3["last"]),
         "%s SOL с %s на %s адресов, из них %s новые" % (num(w_day3["sol"]), short(SEED), w_day3["recipients"],
                                                       w_day3["new_within_24h"]), ""),
        (big_back[0][0], day(big_back[0][0]) + "–" + day(big_back[-1][0]),
         "Возврат с %s на %s: %s" % (short(EZE), short(SEED),
                                    "; ".join("%s SOL (%s)" % (num(r[1], 2), day(r[0])) for r in big_back)),
         tx(big_back[0][2])),
        (cc["first"], day(cc["first"]) + "–" + day(cc["last"]),
         "%s сжиганий USDC через Circle CCTP, всего %s USDC (подпись крупнейшего)" % (num(cc["burns"]),
                                                                                    num(cc["usdc_burned"])),
         tx(cc["largest"]["sig"])),
        (pc["last"], day(pc["last"]), "Последний депозит в Privacy Cash", ""),
        (se["inflows_after"][0][0], day(se["inflows_after"][0][0]) + "–" + f["seed_last_big_out"][0][11:],
         "Поступление %s SOL на %s и его вывод (%s SOL в %s); остаток по переводам на 05.11 %s SOL"
         % (num(se["inflows_after"][0][1], 1), short(SEED), num(f["seed_last_big_out"][1], 2),
            f["seed_last_big_out"][0][11:], num(f["seed_balance_before"]["2026-11-05 00:00:00"], 2)),
         tx(f["seed_last_big_out"][2])),
        (se["at"], day(se["at"]), "Остаток %s по переводам падает до %s SOL" % (short(SEED), num(se["balance"], 2)), ""),
        (s2u["last"], day(s2u["last"]), "Последняя продажа SOL за USDC в кошельках трассировки", ""),
    ]
    rows = [["Время, UTC", "Событие", "Подпись"]] + [[a, b, c] for _, a, b, c in sorted(ev, key=lambda x: x[0])]
    story.append(table(rows, [W * 0.25, W * 0.57, W * 0.18], st))

    # ------------------------------------------------------------------ 4. scheme
    cols, edges = scheme(f, cc)
    story.append(KeepTogether([P("4. Схема движения средств", st["h1"]),
                               graph.to_drawing(cols, edges, W, font="Body", font_bold="Body-Bold", box_w=175, col_gap=108,
                                  title_size=14, sub_size=12.5),
                               P("Числа в блоках и на стрелках показывают суммы переводов за период; красная стрелка показывает "
                   "возврат SOL на адрес из перечня ФБР. Стрелки к сервисам показывают выход средств из всех кошельков "
                   "трассировки без разбивки по уровням. Толщина стрелки к Circle "
                   "CCTP пересчитана из USDC в SOL по среднему курсу продажи. Суммы переводов между каждой парой адресов "
                   "приведены в файле edges.csv.", st["small"])]))
    if svg_out:
        open(svg_out, "w", encoding="utf-8").write(
            graph.to_svg(*scheme(f, cc, en=True), title="Binance hack 2026, Solana leg: where the funds went",
                         box_w=215, col_gap=90))

    # ------------------------------------------------------------------ 5. reconciliation
    story.append(P("5. Сверка с опубликованными разборами", st["h1"]))
    lh = f["lookonchain_hour"]
    rows = [["Утверждение источника", "Данные блокчейна", "Результат"],
            ["ФБР: адрес " + short(SEED) + " держит или держал похищенные средства",
             "%s SOL с горячего кошелька Binance во время хищения" % num(f["theft"]["total_sol"], 1), "Совпадает"],
            ["Lookonchain, 01.11 10:35 UTC: хакер обменивает похищенные 970 522 SOL на BTC; за последний час "
             "перемещено 486 970 SOL",
             "Поступило %s SOL; за 09:35:19–10:35:19 ушло %s SOL (%s перевода). За весь период через Relay ушло "
             "%s SOL, продано за USDC %s SOL"
             % (num(f["theft"]["total_sol"], 1), num(lh["sol"], 2), lh["transfers"], num(relay_sol), num(s2u["sol"])),
             "Частично. Суммы совпадают. По данным Solana в Relay отправлено %s SOL; обмен на BTC виден на "
             "скриншоте Lookonchain для одной транзакции на 299,95 SOL" % num(relay_sol)],
            ["Lookonchain: обмен SOL на BTC через Relay (на скриншоте транзакция 5q8uUz…ssNhpQ, 299,95 SOL, "
             "01.11 10:12:58 UTC)",
             "%s через %s в Relay; подпись %s, %s SOL, %s" % (short(R1), short(R2), tx(relay_out[0][4]),
                                                        num(relay_out[0][1], 2), day(relay_out[0][0])),
             "Совпадает (сеть Bitcoin в предмет справки не входит)"],
            ["Whale Alert (через Crypto Briefing, 01.11): 485 270 SOL переведены на неизвестный адрес",
             "%s SOL на %s, %s" % (num(to_eze[1][1]), short(EZE), day(to_eze[1][0])), "Совпадает"],
            ["Elliptic: 2 ноября началась продажа SOL за USDC партиями",
             "Первая продажа %s; за 2 ноября продано %s SOL, за 3 ноября %s SOL, за 4 ноября %s SOL"
             % (day(s2u["first"]), num(s2u["by_day_sol"]["2026-11-02"]), num(s2u["by_day_sol"]["2026-11-03"]),
                num(s2u["by_day_sol"]["2026-11-04"])), "Совпадает"],
            ["Elliptic: 3 ноября с исходного кошелька ушло около 137 000 SOL; в начале дня 4 ноября на него вернули "
             "вторую половину SOL, после чего к 09:07 UTC он отправил около 725 000 SOL на 77 новых кошельков",
             "За сутки 3 ноября (UTC) ушло %s SOL на %s адресов. Сумма выводов 3 ноября достигает 137 000 SOL в %s; с "
             "этого момента до 09:07 4 ноября ушло %s SOL на %s адресов, %s из них новые по критерию раздела 2, в том "
             "числе %s SOL до полуночи 3 ноября. Возврат шёл тремя переводами: %s"
             % (num(f["w_nov3_day"]["sol"]), f["w_nov3_day"]["recipients"], f["nov3_reaches_137k_at"][11:],
                num(w_day3["sol"]), w_day3["recipients"], w_day3["new_within_24h"], num(nov3_part),
                "; ".join("%s SOL, %s" % (num(r[1], 2), day(r[0])) for r in big_back)),
             "Частично: число получателей и сумма около 725 000 SOL совпадают, если границу провести в момент, "
             "когда выводы 3 ноября достигают 137 000 SOL (граница выбрана в справке). За календарные сутки 3 ноября "
             "ушло больше; возврат начался вечером 3 ноября"],
            ["Elliptic: значительную часть этих средств продали за USDC через DEX и маркет-мейкеров и перевели мостами "
             "в Ethereum и другие сети",
             "Продано %s SOL; стороны обменов: пулы DEX, Wintermute Liquidity Bot (категория Helius Trading Firm), "
             "кошельки-сервисы. Через CCTP "
             "сожжено %s USDC: в Ethereum %s, в Avalanche %s" % (num(s2u["sol"]), num(cc["usdc_burned"]),
                                                               num(eth[1]), num(avax[1])),
             "Совпадает. Имён маркет-мейкеров Elliptic не приводит. У адреса Wintermute Liquidity Bot в Helius "
             "категория Trading Firm"],
            ["Elliptic: ко второй половине дня 4 ноября кошелёк кражи был пуст",
             "Остаток по переводам падает до %s SOL 4 ноября в %s. В %s поступило %s SOL, в %s ушло %s SOL; остаток на "
             "05.11 %s SOL"
             % (num(se["balance"], 2), se["at"][11:], se["inflows_after"][0][0][11:], num(se["inflows_after"][0][1], 1),
                f["seed_last_big_out"][0][11:], num(f["seed_last_big_out"][1], 2),
                num(f["seed_balance_before"]["2026-11-05 00:00:00"], 2)),
             "Совпадает"],
            ["Onchain Lens, 03.11 17:19 UTC: адрес, связанный с хакером, внёс 8 567 SOL в Privacy Cash (на скриншоте "
             "HVxuFQ…Hk6VS7)",
             "%s получил %s SOL от %s и %s и внёс в пул Privacy Cash %s SOL"
             % (short(HVX), num(hvx_in, 2), short(W1), short(W2), num(hvx_pc, 2)), "Совпадает"],
            ["Elliptic: 3 и 4 ноября в Privacy Cash (пулы Ethereum и Solana) внесено около 6,7 млн долларов",
             "Только в пул Solana: %s SOL от %s кошельков, все они есть в блок-листе Elliptic; %s–%s. По курсу, "
             "который следует из цифр Elliptic (%s–%s доллара за SOL), это %s–%s млн долларов"
             % (num(pc["sol"]), pc["wallets"], day(pc["first"]), day(pc["last"]),
                num(min(u / s for u, s in ELLIPTIC_PRICES), 2), num(max(u / s for u, s in ELLIPTIC_PRICES), 2),
                num(min(pc_usd) / 1000000, 2), num(max(pc_usd) / 1000000, 2)),
             "Не совпадает: сумма по одному пулу больше оценки Elliptic по двум; как Elliptic считал сумму, в статье "
             "не указано"],
            ["Elliptic: после того как 5 ноября Privacy Cash снова открыл депозиты в пул Solana, новых депозитов с "
             "адресов, связанных с кражей, не было",
             "Последний депозит кошельков трассировки %s" % day(pc["last"]), "Совпадает в пределах трассировки"],
            ["Chainalysis, 30.10: средства многократно перемещаются между адресами и часто возвращаются на адреса, "
             "задействованные ранее",
             "%s таких переводов от %s кошельков, крупнейший возврат с %s" % (num(fl["round_trip"]["count"]),
                                                                            fl["round_trip"]["wallets"], short(EZE)),
             "Совпадает"],
            ["Блок-лист Elliptic (файл от 30.11.2026)",
             "Есть %s из %s кошельков трассировки и %s из %s адресов-получателей USDC. Из %s кошельков-сервисов нет "
             "ни одного. Блок-лист не указывает сеть, сверка шла по адресу"
             % (num(ell["wallets_in_list"]), num(ell["wallets"]), cc["recipients_in_elliptic"], cc["recipients"],
                ell["hubs"]),
             "Совпадает для %s кошельков трассировки" % pct(ell["wallets_in_list"], ell["wallets"])]]
    assert ell["hubs_in_list"] == 0
    assert pc["wallets"] == sum(1 for _ in pc["by_wallet"])
    story.append(table(rows, [W * 0.34, W * 0.42, W * 0.24], st))

    # ------------------------------------------------------------------ 6. exits
    story.append(P("6. Получатели средств за пределами трассировки", st["h1"]))
    story.append(P("Таблица показывает исходящие переводы из кошельков трассировки на адреса за их пределами: "
                   "сервисы, кошельки-сервисы и кошельки, на которых трассировка остановилась. При обмене в таблицу попадает актив, ушедший в пул; актив, пришедший из "
                   "пула, в ней не учитывается. Сжигание USDC через CCTP показано отдельной строкой.", st["p"]))
    names = [("dex", "Пулы DEX и агрегаторы (Raydium, Jupiter, Meteora и др.)"),
             ("market_maker", "Адрес с меткой Wintermute Liquidity Bot (категория Helius Trading Firm)"),
             ("hub", "Кошельки-сервисы: без меток, более 50 отправителей"),
             ("lending", "Хранилище Jupiter Lend"),
             ("mixer", "Privacy Cash"),
             ("bridge", "Relay, LayerSwap, ChainFlip (категория Helius Cross-chain Bridge)"),
             ("cctp", "Мост Circle CCTP (сжигание USDC)"),
             ("exchange", "Адрес с меткой Changelly (категория Helius Centralized Exchange)"),
             ("token_account", "Токен-счета без указания владельца"),
             ("other_program", "Счета неопознанной программы mixpxD…"),
             ("other_service", "Прочие адреса с метками (Bitget Wallet, Bitget Fees 1, stabble Vault Authority)"),
             ("below_threshold", "Кошельки без меток, переводы ниже порога"),
             ("beyond_depth", "Кошельки без меток за третьим уровнем, переводы от порога")]
    assert sorted(f["group_labels"]["other_service"]) == ["Bitget Fees 1", "Bitget Wallet", "stabble Vault Authority"]
    assert f["group_labels"]["other_program"] == ["account of program mixpxD…"]
    rows = [["Получатели", "SOL", "USDC", "USDT", "Переводов"]]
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
    story.append(P("Меток в Helius нет ни у одного из %s кошельков-сервисов. Из кошельков трассировки они получили %s SOL и %s USDC. "
                   "В %s из %s переводов SOL в такие кошельки отправитель в той же транзакции получил другой актив, "
                   "то есть кошелёк-сервис был стороной обмена. Больше всего, %s SOL, получил %s; его первый перевод "
                   "совершён %s, до хищения. Доля SOL от кошельков трассировки в его поступлениях составляет "
                   "%s%s. В блок-листе Elliptic этих кошельков нет. По меткам Helius и блок-листу Elliptic владелец "
                   "кошельков-сервисов не установлен."
                   % (len(hubs), num(gsum("hub", "SOL")), num(gsum("hub", "USDC")), num(hub_sw["in_swaps"]),
                      num(hub_sw["transfers"]), num(big_hub_sol), acc(big_hub["address"]),
                      big_hub["first_activity"][8:10] + "." + big_hub["first_activity"][5:7] + "."
                      + big_hub["first_activity"][:4],
                      pct(D(big_hub["source_share"]), 1, 0),
                      "" if big_hub["complete"] else " по загруженной части истории (достигнут лимит в 3 000 записей "
                      "по активу)"), st["p"]))

    # ------------------------------------------------------------------ 7. flags
    story.append(P("7. Признаки отмывания по FATF, Elliptic и Chainalysis", st["h1"]))
    story.append(P("Правила справки построены по признакам из отчёта FATF о признаках отмывания через виртуальные "
                   "активы (2020; номера страниц в английском тексте и в неофициальном русском переводе МУМЦФМ "
                   "совпадают) и по приёмам, описанным Elliptic и Chainalysis. Условие FATF «без логичного обоснования с "
                   "точки зрения бизнеса» по данным блокчейна не проверяется, размер «большого количества» в отчёте FATF "
                   "не задан. Пороги правил установлены в справке: крупным считается перевод от 100 SOL или 10 000 USDC "
                   "(USDT), серией считаются не менее трёх таких переводов за 24 часа, дроблением считается "
                   "финансирование не менее пяти кошельков. Для обменов и переводов в сервисы порог суммы не установлен. По FATF, «наличие одного признака не обязательно указывает на "
                   "преступную деятельность» (п. 10, с. 5).", st["p"]))
    fl_rows = [["Признак", "Источник правила", "Случаев (кошельков)", "Крупнейший пример"]]
    rules = [("theft_exposure", "Поступление средств от кошельков трассировки (в том числе в %s кошельков-сервисов)"
              % (fl["theft_exposure"]["count"] - n_w),
              "FATF, с. 10: средства, внесённые на адрес ВА или снятые с него, при прямых или косвенных связях адреса "
              "с известными подозрительными источниками, включая сообщения о кражах"),
             ("burst_to_new", "Не менее трёх крупных переводов за сутки на новые кошельки",
              "FATF, с. 5–6: несколько операций на большую сумму в короткие сроки (например, в пределах 24 часов) "
              "либо на вновь открытый или ранее спящий счёт. В правиле справки оба условия соединены"),
             ("multiple_accounts", "Один кошелёк финансирует не менее пяти кошельков трассировки",
              "Правило справки по признаку FATF, с. 8: транзакции в нескольких ВА или с несколькими счетами без логичного обоснования с точки "
              "зрения бизнеса; Elliptic: дробление средств по тысячам новых адресов"),
             ("conversion", "Обмен одного актива на другой (без порога суммы)",
              "FATF, с. 8: конвертация большого количества одного вида ВА в другие виды ВА без логичного обоснования "
              "с точки зрения бизнеса; Elliptic: обмен между активами на DEX"),
             ("mixer", "Перевод в Privacy Cash",
              "FATF, с. 10: операции с использованием сервисов миксинга, свидетельствующие о намерении скрыть поток "
              "незаконных средств между известными адресами кошельков и маркетплейсами даркнета. Категории даркнета "
              "среди категорий Helius у адресов трассировки нет. Privacy Cash называют средством смешивания Elliptic и Onchain Lens"),
             ("vault_hop", "Перевод в кредитное хранилище",
              "Elliptic: проход через кредитные хранилища и сервисы ликвидного стейкинга, при котором прямой перевод "
              "не связывает адрес отправки с адресом получения"),
             ("bridge", "Перевод на адрес кроссчейн-сервиса",
              "Elliptic: перемещение между блокчейнами через мосты и кроссчейн-сервисы обмена"),
             ("cctp", "Сжигание USDC через мост Circle CCTP",
              "Elliptic: перемещение между блокчейнами через мосты и кроссчейн-сервисы обмена"),
             ("round_trip", "Возврат средств на ранее задействованный адрес",
              "Chainalysis, 30.10.2026: средства многократно перемещаются между адресами и часто возвращаются на "
              "адреса, задействованные ранее")]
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

    # ------------------------------------------------------------------ 8. legal
    story.append(P("8. Правовая оценка", st["h1"]))
    story.append(P("8.1. Установленные обстоятельства и их подтверждение", st["h2"]))
    story.append(P("Блокчейн Solana фиксирует по каждому переводу адрес отправителя и получателя, актив, сумму, время "
                   "блока и подпись транзакции. По подписи перевод проверяется через обозреватель блокчейна; в справке для "
                   "сверки использован Solscan. На "
                   "этих данных в справке установлены: поступление %s SOL на адрес из перечня ФБР с адреса, "
                   "помеченного как горячий кошелёк Binance; последовательность переводов между кошельками трассировки; "
                   "продажа SOL за USDC; сжигание USDC через Circle CCTP с указанием сети назначения и получателя; "
                   "переводы в пул Privacy Cash, в хранилище Jupiter Lend, на адреса Relay, LayerSwap, ChainFlip и "
                   "Changelly. Три перевода сверены с Solscan (приложение А)." % num(f["theft"]["total_sol"], 1), st["p"]))
    story.append(P("8.2. Пределы данных блокчейна", st["h2"]))
    story.append(P("Блокчейн не содержит сведений о лицах, распоряжающихся адресами. Вывод о причастности КНДР сделан "
                   "ФБР и в справке не проверяется. Метки адресов взяты из базы Helius (Orb). На страницах трёх транзакций, "
                   "открытых на Solscan, метки есть у двух адресов: 5tzFki… («Binance 2») и AffzFD… («Binance Hot "
                   "Wallet Exploiter 1»); у Eze86N…, 9xwuN9… и HVxuFQ… меток Solscan там нет. Цель операций и принадлежность разных адресов одному "
                   "лицу из данных блокчейна не следуют. Движение средств после депозита в Privacy Cash, после выхода "
                   "через кроссчейн-сервисы и после сжигания USDC для перевода в Ethereum и Avalanche в справке не "
                   "прослеживается.",
                   st["p"]))
    story.append(P("8.3. Рекомендации FATF", st["h2"]))
    story.append(P("Для применения Рекомендаций FATF страны должны рассматривать виртуальные активы как имущество, "
                   "доходы, средства, средства или иные активы либо иную соответствующую стоимость (property, proceeds, "
                   "funds, funds or other assets, corresponding value) и применять к виртуальным активам и провайдерам "
                   "услуг в сфере виртуальных активов соответствующие меры, предусмотренные Рекомендациями "
                   "(пояснительная записка к Рекомендации 15, п. 1, с. 78). В целях управления рисками, возникающими в "
                   "связи с виртуальными активами, и их снижения страны должны обеспечить, чтобы провайдеры таких услуг "
                   "были урегулированы в целях ПОД/ФТ, лицензированы или зарегистрированы и подчинены эффективным "
                   "системам мониторинга и обеспечения соблюдения соответствующих мер, предусмотренных Рекомендациями "
                   "(Рекомендация 15, с. 17). В части превентивных мер на провайдеров распространяются требования "
                   "Рекомендаций 10–21 с оговорками, перечисленными в п. 7 пояснительной записки (с. 79).", st["p"]))
    story.append(P("Если финансовое учреждение подозревает или имеет разумные основания подозревать, что средства "
                   "являются доходами от преступной деятельности или связаны с финансированием терроризма, оно должно быть "
                   "обязано по закону незамедлительно сообщать о своих подозрениях в подразделение финансовой разведки "
                   "(Рекомендация 20, с. 19). В отчёте FATF 2020 г. среди признаков названо «депонирование средств с "
                   "адресов ВА, на которых, как было установлено ранее, находились украденные средства, или с адресов, "
                   "привязанных к держателям украденных средств» (с. 6, неофициальный перевод МУМЦФМ).", st["p"]))
    story.append(P("8.4. Российское законодательство", st["h2"]))
    story.append(P("<b>Цифровые валюты.</b> Федеральный закон от 04.08.2026 № 282-ФЗ «О цифровых валютах и цифровых "
                   "правах» вступил в силу с 1 сентября 2026 г., за исключением положений, для которых ст. 56 "
                   "установлены иные сроки (ч. 1 ст. 56). Цифровые валюты определены в нём как «имущество, которое "
                   "представлено совокупностью электронных данных (цифрового кода или обозначения), содержащихся в "
                   "информационной системе, которое предлагается и (или) может быть принято в качестве средства "
                   "платежа, не являющегося денежной единицей Российской Федерации, денежной единицей иностранного "
                   "государства и (или) международной денежной или расчетной единицей, и (или) в качестве инвестиций и в "
                   "отношении которого отсутствует лицо, обязанное перед каждым обладателем такого имущества, за "
                   "исключением оператора и (или) узлов информационной системы, обязанных только обеспечивать "
                   "соответствие порядка выпуска и осуществления в отношении такого имущества действий по внесению "
                   "(изменению) записей в такую информационную систему ее правилам» (п. 1 ч. 1 ст. 2). Отнесение SOL, "
                   "USDC и USDT к цифровым валютам или к иностранным цифровым инструментам (п. 20 ч. 1 ст. 2) в справке "
                   "не проводится. Для целей Федерального закона от 07.08.2001 № 115-ФЗ «О противодействии легализации "
                   "(отмыванию) доходов, полученных преступным путем, и финансированию терроризма» к иностранным "
                   "цифровым инструментам применяются положения, установленные в отношении цифровых валют (ч. 8 ст. 3 "
                   "Закона № 115-ФЗ). Эта часть введена Федеральным законом от 04.08.2026 № 283-ФЗ и действует с "
                   "1 сентября 2026 г. (ч. 1 ст. 23 Закона № 283-ФЗ).", st["p"]))
    story.append(P("<b>Цифровой анализ.</b> Цифровым анализом признается «совокупность мер по проверке цифровых валют, "
                   "указанных в части 2 настоящей статьи цифровых прав и адресов-идентификаторов, используемых в сделках "
                   "и операциях с цифровыми валютами и цифровыми правами, включая присвоение характеристик цифровым "
                   "валютам, цифровым правам и адресам-идентификаторам, оценку и присвоение уровня риска сделке или "
                   "операции с цифровыми валютами или цифровыми правами, на предмет связи цифровых валют и цифровых прав "
                   "с деятельностью, в отношении которой законодательством Российской Федерации установлена уголовная "
                   "или административная ответственность, и иными препятствующими совершению сделок и операций "
                   "обстоятельствами» (ч. 1 ст. 35 Закона № 282-ФЗ). Лица, организующие обращение цифровых валют, "
                   "клиринговая организация и оператор при совершении сделок или операций с цифровыми валютами или "
                   "цифровыми правами обязаны обеспечить проведение цифрового анализа цифровых валют и цифровых прав, "
                   "которые являются предметом этих сделок или операций, и используемых в них адресов-идентификаторов. "
                   "Анализ проводится до момента совершения сделки или операции, а при отсутствии фактической "
                   "возможности в срок, установленный правилами цифрового анализа, но не позднее трех рабочих дней с "
                   "момента совершения сделки или операции (ч. 3 ст. 35). Организатор торговли, брокер, доверительный "
                   "управляющий, организация, осуществляющая обмен цифровых валют, и клиринговая организация проводят "
                   "цифровой анализ только в случае, если исполнение обязательств по совершаемым сделкам и операциям с "
                   "цифровыми валютами и цифровыми правами происходит без использования адресов-идентификаторов, "
                   "администрируемых цифровыми депозитариями (ч. 9 ст. 35). Те же лица вправе не устанавливать правила "
                   "цифрового анализа, если правила организованных торгов, все заключаемые ими договоры об оказании "
                   "соответствующих услуг и правила клиринга предусматривают возможность совершения сделок или операций "
                   "только с цифровыми валютами или цифровыми правами, "
                   "учитываемыми на адресах-идентификаторах, администрируемых цифровыми депозитариями (ч. 10 ст. 35). "
                   "Цифровой анализ проводится только в отношении тех цифровых прав, которые учитываются на "
                   "адресах-идентификаторах (ч. 2 ст. 35). Лица, указанные в ч. 3, вправе привлекать к проведению "
                   "цифрового анализа поставщика услуг цифрового анализа, включенного в реестр, ведение которого "
                   "осуществляет уполномоченный орган, определенный Правительством Российской Федерации, в порядке, "
                   "установленном Правительством Российской Федерации (ч. 11 ст. 35). Ответственность за проведение "
                   "цифрового анализа не в соответствии с требованиями Закона и нормативных актов Банка России, в том "
                   "числе с привлечением поставщика, несут сами эти лица (ч. 12 ст. 35).", st["p"]))
    story.append(P("В ч. 3 ст. 1 Закона № 282-ФЗ установлено, что организацию обращения цифровых валют осуществляют "
                   "только лица, указанные в ст. 14–18 Закона, и клиринговые организации в соответствии с требованиями, "
                   "предусмотренными Законом, другими федеральными законами, иными нормативными правовыми актами, "
                   "нормативными актами Банка России. Для лиц, указанных в ст. 14–18, в этой части введён термин «лица, "
                   "организующие обращение цифровых валют». Часть 3 ст. 1 вступает в силу с 1 июля 2027 г. (ч. 2 ст. 56). Статья 35 в ч. 2 и 3 ст. 56, где установлены "
                   "иные сроки, не названа и действует с 1 сентября 2026 г. Как до 1 июля 2027 г. применяется "
                   "обязанность, возложенная ч. 3 ст. 35 на лиц, организующих обращение цифровых валют, в справке не "
                   "исследуется. Из мер, перечисленных в ч. 1 ст. 35, трассировка выполняет проверку "
                   "адресов-идентификаторов и присвоение им характеристик: связь с адресом из перечня ФБР, уровень "
                   "трассировки, доля поступлений от кошельков трассировки, наличие в блок-листе Elliptic.", st["p"]))
    story.append(P("<b>Противодействие легализации.</b> В целях Закона № 115-ФЗ (ред. от 04.08.2026) к организациям, "
                   "осуществляющим операции с денежными средствами или иным имуществом, отнесены организации, "
                   "осуществляющие обмен цифровых валют (ст. 5). Этот абзац введён Федеральным законом от 04.08.2026 "
                   "№ 283-ФЗ, вступившим в силу с 1 сентября 2026 г. (ч. 1 ст. 23 Закона № 283-ФЗ); иные сроки, "
                   "установленные ч. 2–5 ст. 23, относятся к изменениям других федеральных законов. К организациям, "
                   "которые на день вступления в силу Закона № 283-ФЗ включены Банком России в реестр операторов обмена "
                   "цифровых финансовых активов в соответствии с требованиями Федерального закона от 31.07.2020 № 259-ФЗ "
                   "и принятых в соответствии с ним нормативных актов Банка России, до 1 марта 2027 г. применяются положения Закона № 115-ФЗ в редакции, "
                   "действовавшей до этого дня, касающиеся операторов обмена цифровых финансовых активов; то же "
                   "установлено для Федерального закона № 161-ФЗ «О национальной платежной системе» и принятых в "
                   "соответствии с этими законами актов (ч. 14 ст. 23 Закона № 283-ФЗ). Пункт 3 ст. 7 Закона № 115-ФЗ: «В случае, если у работников "
                   "организации, осуществляющей операции с денежными средствами или иным имуществом, на основании "
                   "реализации указанных в пункте 2 настоящей статьи правил внутреннего контроля возникают подозрения, "
                   "что какая-либо разовая операция либо совокупность операций и (или) действий клиента, связанных с "
                   "проведением каких-либо операций, его представителя в рамках обслуживания клиента, осуществляются в "
                   "целях легализации (отмывания) доходов, полученных преступным путем, или финансирования терроризма, "
                   "эта организация не позднее трех рабочих дней, следующих за днем выявления таких операций и (или) "
                   "действий, обязана направлять в уполномоченный орган сведения о таких операциях и (или) действиях "
                   "независимо от того, относятся или не относятся такие операции к операциям, предусмотренным статьей "
                   "6, пунктом 6 статьи 7.4 и пунктом 1 статьи 7.5 настоящего Федерального закона. В указанные сведения "
                   "включается имеющаяся информация о бенефициарном владельце».", st["p"]))
    story.append(P("<b>Уголовно-правовая оценка.</b> Статьи 174 и 174.1 УК РФ (ред. от 04.08.2026) устанавливают ответственность за "
                   "совершение финансовых операций и других сделок с денежными средствами или иным имуществом, заведомо "
                   "приобретенными другими лицами преступным путем (ч. 1 ст. 174) или приобретенными лицом в результате "
                   "совершения им преступления (ч. 1 ст. 174.1), в целях придания правомерного вида владению, "
                   "пользованию и распоряжению указанными денежными средствами или иным имуществом. В постановлении "
                   "Пленума Верховного Суда РФ от 07.07.2015 № 32 «О судебной практике по делам о легализации "
                   "(отмывании) денежных средств или иного имущества, приобретенных преступным путем, и о приобретении "
                   "или сбыте имущества, заведомо добытого преступным путем» (ред. от 24.11.2026) цифровая валюта "
                   "отнесена к иному имуществу (п. 1). Под финансовыми операциями для целей ст. 174 и 174.1 УК РФ могут "
                   "пониматься и операции с цифровыми валютами, цифровыми правами (п. 6). Под целью придания "
                   "правомерного вида следует понимать сокрытие преступного происхождения, местонахождения, размещения, "
                   "движения имущества или прав на него. Такая цель может проявляться, в частности, «в конвертации "
                   "(преобразовании) цифровой валюты, полученной в результате совершения преступления, в денежные "
                   "средства и (или) денежных средств, полученных от преступной деятельности, в цифровую валюту, а равно "
                   "в конвертации (преобразовании) одной цифровой валюты в другую» (п. 10). О наличии этой цели может "
                   "свидетельствовать "
                   "использование цифровых технологий, затрудняющих отслеживание операций с цифровыми валютами, "
                   "цифровыми финансовыми активами, а также маскирующих отправителей (получателей) по ним (там же).",
                   st["p"]))
    story.append(P("В том же пункте указано, что совершение таких финансовых операций или сделок само по себе не может "
                   "предрешать выводы суда о виновности лица в легализации. В качестве примера там же приведено "
                   "перемещение одной и той же цифровой валюты между принадлежащими виновному лицу "
                   "адресами-идентификаторами: оно не свидетельствует о совершении финансовой операции (сделки), "
                   "направленной на легализацию, если отсутствуют иные обстоятельства, указывающие на наличие "
                   "специальной цели легализации. В каждом конкретном случае необходимо с учетом "
                   "всех обстоятельств дела установить, что лицо заведомо совершило финансовую операцию или сделку с "
                   "целью придания правомерного вида владению, пользованию и распоряжению имуществом (п. 10).", st["p"]))
    story.append(P("Соотношение данных справки с п. 10. Если будет установлено, что кошельки трассировки принадлежат "
                   "одному лицу, перемещение SOL между ними само по себе о цели легализации не свидетельствует при "
                   "отсутствии иных обстоятельств, указывающих на эту цель. Депозиты в пул Privacy Cash, из которого, по "
                   "описанию Elliptic, средства можно вывести на новый адрес без видимой связи с вкладом, могут "
                   "рассматриваться как использование цифровой технологии, затрудняющей отслеживание операций с "
                   "цифровыми валютами. Продажа SOL за USDC может рассматриваться как конвертация одной цифровой валюты "
                   "в другую, если SOL и USDC будут отнесены к цифровым валютам и будет установлено, что SOL приобретен "
                   "преступным путем. Принадлежность адресов и умысел "
                   "устанавливаются доказательствами за пределами блокчейна. Применимость УК РФ к хищению у иностранной "
                   "биржи в справке не рассматривается.", st["p"]))
    story.append(P("<b>Процессуальная форма.</b> Доказательствами по уголовному делу являются любые сведения, на основе "
                   "которых суд, прокурор, следователь, дознаватель в порядке, определенном УПК РФ (ред. от 26.07.2026), "
                   "устанавливает "
                   "наличие или отсутствие обстоятельств, подлежащих доказыванию при производстве по уголовному делу, а "
                   "также иных обстоятельств, имеющих значение для уголовного дела (ч. 1 ст. 74 УПК РФ). В качестве "
                   "доказательств допускаются, в частности, заключение и показания специалиста и иные документы (п. 3.1 "
                   "и 6 ч. 2 ст. 74). Иные документы допускаются в качестве доказательств, если изложенные в них "
                   "сведения имеют значение для установления обстоятельств, указанных в ст. 73 УПК РФ (ч. 1 ст. 84). "
                   "Заключение специалиста — представленное в письменном виде суждение по вопросам, поставленным перед "
                   "специалистом сторонами (ч. 3 ст. 80).", st["p"]))
    story.append(P("Если сведения о клиентах иностранного сервиса нужно получить производством процессуальных действий на "
                   "территории иностранного государства, применяется ч. 1 ст. 453 УПК РФ: при необходимости производства "
                   "на территории иностранного государства допроса, осмотра, выемки, обыска, судебной экспертизы или "
                   "иных процессуальных действий, предусмотренных УПК РФ, суд, прокурор, следователь, руководитель "
                   "следственного органа, дознаватель вносит запрос об их производстве компетентным органом или "
                   "должностным лицом иностранного государства в соответствии с международным договором Российской "
                   "Федерации, международным соглашением или на основе принципа взаимности.", st["p"]))

    # ------------------------------------------------------------------ 9. limits
    story.append(P("9. Ограничения справки", st["h1"]))
    sol_b = D(wb["below_threshold"]["SOL"][1])
    sol_d, usdc_d = D(wb["beyond_depth"]["SOL"][1]), D(wb["beyond_depth"].get("USDC", [0, "0"])[1])
    lim = ["Трассировка ограничена тремя уровнями и порогом 100 SOL или 10 000 USDC (USDT). Переводами ниже порога из "
           "кошельков трассировки ушло %s SOL. Кошельки третьего уровня перевели дальше %s SOL и %s USDC переводами от "
           "порога; переводы этих получателей не загружались (раздел 6)." % (num(sol_b), num(sol_d), num(usdc_d)),
           "У %s кошельков трассировки достигнут лимит в 3 000 записей по активу, их переводы учтены не полностью: %s."
           % (len(nodes["incomplete_core"]), ", ".join(acc(a) for a in nodes["incomplete_core"])),
           "Токены, кроме SOL, USDC и USDT, не отслеживаются. Elliptic описывает на Solana близкий вариант схемы с "
           "самодельными токенами, в справке он не исследован.",
           "Метод getTransfersByAddress не возвращает неуспешные транзакции и движения SOL, видимые только по изменению "
           "балансов (документация Helius, раздел Limitations). Остаток исходного кошелька посчитан по переводам без "
           "учёта комиссий сети.",
           "Метки сервисов и признак «счёт программы» даны на дату запроса 30.11.2026. Владелец счёта на дату перевода "
           "мог быть другим.",
           "Операции кошельков-сервисов в итоги не входят. Если какой-то из них принадлежит злоумышленнику, часть "
           "движения средств в справке не отражена.",
           "Долларовые оценки взяты из источников (Elliptic, Lookonchain) или рассчитаны по цифрам Elliptic; "
           "средний курс продажи SOL за USDC посчитан по данным трассировки."]
    for x in lim:
        story.append(P("• " + x, st["bullet"]))

    # ------------------------------------------------------------------ appendices
    story.append(PageBreak())
    story.append(P("Приложение А. Сверка трёх транзакций с Solscan", st["h1"]))
    rows = [["Подпись", "Блок, время (Solscan)", "Отправитель, получатель", "Сумма"]]
    for c in checks["checks"]:
        s = c["solscan"]
        rows.append([tx(c["signature"]), "%s, %s" % (s["block"], s["time_utc"]),
                     "%s на %s" % (short(s["from"]), short(s["to"])),
                     "%s %s" % (s["amount"].replace(",", NB).replace(".", ","), s["asset"])])
    story.append(table(rows, [W * 0.22, W * 0.30, W * 0.30, W * 0.18], st))
    labs = {}
    for c in checks["checks"]:
        for side in ("from", "to"):
            labs.setdefault(c["solscan"][side], c["solscan"][side + "_label"])
    story.append(P("По всем трём транзакциям блок, время, отправитель, получатель и сумма на Solscan совпали с данными "
                   "Helius. Метки Solscan на этих страницах: %s. Полные значения приведены в файле solscan_checks.json."
                   % "; ".join("%s «%s»" % (short(a), l) if l else "%s без метки" % short(a) for a, l in labs.items()),
                   st["small"]))
    story.append(P("Приложение Б. Ключевые адреса", st["h1"]))
    rows = [["Адрес", "Роль в справке", "Метка Helius"],
            [acc(VICTIM, VICTIM), "Источник: горячий кошелёк Binance", "Binance Hot Wallet 2"],
            [acc(SEED, SEED), "Адрес из перечня ФБР", "Binance Exploiter (AffzFD)"],
            [acc(EZE, EZE), "Получил и вернул около половины SOL", "Binance Exploiter (Eze86N)"],
            [acc(R1, R1), "Уровень 1, путь к Relay", "Binance Exploiter (7SDuVQ)"],
            [acc(R2, R2), "Уровень 2, отправитель в Relay (Lookonchain)", ""],
            [acc(W1, W1), "Уровень 1, путь к Privacy Cash", "Binance Exploiter (9xwuN9)"],
            [acc(W2, W2), "Уровень 1, путь к Privacy Cash", ""],
            [acc(HVX, HVX), "Уровень 2, депозиты в Privacy Cash (Onchain Lens)", "Binance Exploiter (HVxuFQ)"],
            [acc(big_hub["address"], big_hub["address"]), "Кошелёк-сервис, сторона обменов", ""],
            [acc(cc["program"], cc["program"]), "Программа Circle CCTP TokenMessengerMinterV2", ""]]
    story.append(table(rows, [W * 0.52, W * 0.30, W * 0.18], st))
    story.append(P("Приложение В. Воспроизведение", st["h1"]))
    meta = f["meta"]
    story.append(P("Команда трассировки: <font name='Courier' size='8'>python3 -m soltrace trace %s --depth %s --from "
                   "2026-10-29T20:00 --to 2026-11-30T00:00 --cache cases/binance-2026/cache --out "
                   "cases/binance-2026/out_d3</font>. Ответы API сохранены в кэше. Повторный запуск без сети дал тот "
                   "же результат: %s адресов, %s переводов, те же уровни (проверка %s UTC, файл replay.json). Сбор "
                   "тех же данных с пустого кэша: запросов %s, около %s кредитов по прейскуранту Helius. Для разбора "
                   "сжиганий USDC загружено ещё %s транзакций методом getTransaction. Расчёты: "
                   "<font name='Courier' size='8'>analyze.py</font> строит facts.json, <font name='Courier' size='8'>"
                   "cctp.py</font> строит cctp.json, по ним собирается этот PDF. Файлы: trace.json, transfers.csv, nodes.csv, edges.csv, "
                   "wallets.csv, facts.json, cctp.json, replay.json, solscan_checks.json, sources/norms_ru.md, "
                   "sources/fatf.md, sources/fbi_addresses_2026-10-31.txt."
                   % (SEED, meta["args"]["depth"], num(rp["nodes"]), num(rp["transfers"]), rp["checked_at_utc"],
                      num(rp["requests_from_empty_cache"]), num(rp["credits_from_empty_cache"]),
                      num(cc["burns"])), st["p"]))

    NumberedCanvas.footer_text = "Справка о движении средств после хищения у Binance 29.10.2026 (сеть Solana)"
    doc = SimpleDocTemplate(out_pdf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title="Средства, похищенные у Binance 29.10.2026: сеть Solana",
                            author=AUTHOR or PROJECT)
    doc.build(story, canvasmaker=NumberedCanvas)
    print("saved", out_pdf)


def scheme(f, cc, en=False):
    """Columns and edges of the flow diagram (Russian or English captions)."""
    g = f["exits_by_group"]
    sol = lambda gid: Decimal(str(g.get(gid, {}).get("SOL", [0, "0"])[1]))
    usd = lambda gid: sum(Decimal(str(g.get(gid, {}).get(m, [0, "0"])[1])) for m in ("USDC", "USDT"))
    n_w = f["nodes"]["core_wallets"]
    lv = max(int(k) for k in f["nodes"]["by_depth"])
    price = Decimal(f["sol_to_usdc"]["avg_price"])
    t = (lambda ru, e: e) if en else (lambda ru, e: ru)
    n = (lambda x: "{:,.0f}".format(Decimal(str(x)))) if en else (lambda x: num(x))
    wb = f["wallet_beyond_split"]
    beyond = sum(Decimal(str(wb[k].get("SOL", [0, "0"])[1])) for k in wb)
    to_eze = sum(Decimal(r[1]) for r in f["to_eze"])
    from_eze = sum(Decimal(r[1]) for r in f["from_eze"])
    cols = [
        [{"id": "victim", "title": "Binance Hot Wallet 2", "subtitle": "5tzFki…uAi9", "kind": "source"}],
        [{"id": "seed", "title": t("Адрес из перечня ФБР", "FBI-listed address"), "subtitle": "AffzFD…BEaU",
          "kind": "flagged"}],
        [{"id": "eze", "title": "Eze86N…DrrD", "subtitle": t("вернул %s SOL", "sent back %s SOL") % n(from_eze),
          "kind": "flagged"},
         {"id": "net", "title": t("Кошельки уровней 1–%s" % lv, "Wallets, levels 1-%s" % lv),
          "subtitle": t("%s кошельков" % n(n_w), "%s wallets" % n(n_w)), "kind": "wallet"}],
        [{"id": "dex", "title": t("Пулы DEX", "DEX pools"), "subtitle": "%s SOL" % n(sol("dex")), "kind": "service"},
         {"id": "mm", "title": "Wintermute", "subtitle": "%s SOL" % n(sol("market_maker")), "kind": "service"},
         {"id": "hub", "title": t("Кошельки-сервисы", "Service wallets"), "subtitle": "%s SOL" % n(sol("hub")),
          "kind": "service"},
         {"id": "cctp", "title": "Circle CCTP", "subtitle": "%s USDC" % n(cc["usdc_burned"]), "kind": "service"},
         {"id": "lend", "title": "Jupiter Lend", "subtitle": "%s SOL" % n(sol("lending")), "kind": "service"},
         {"id": "pc", "title": "Privacy Cash", "subtitle": "%s SOL" % n(sol("mixer")), "kind": "mixer"},
         {"id": "br", "title": t("Кроссчейн-сервисы", "Cross-chain services"), "subtitle": "%s SOL" % n(sol("bridge")),
          "kind": "service"},
         {"id": "cex", "title": "Changelly", "subtitle": "%s SOL" % n(sol("exchange")), "kind": "service"},
         {"id": "beyond", "title": t("Прочие кошельки", "Other wallets"), "subtitle": "%s SOL" % n(beyond),
          "kind": "wallet"}],
    ]
    out_net = Decimal(f["seed_sol_total_out"]) - to_eze
    edges = [
        {"src": "victim", "dst": "seed", "label": "%s SOL" % n(f["theft"]["total_sol"]), "weight": float(f["theft"]["total_sol"])},
        {"src": "seed", "dst": "eze", "label": "%s SOL" % n(to_eze), "weight": float(to_eze)},
        {"src": "eze", "dst": "seed", "label": "", "weight": float(from_eze), "color": "#c0504d"},
        {"src": "seed", "dst": "net", "label": "%s SOL" % n(out_net), "weight": float(out_net)},
    ]
    for gid, nid in [("dex", "dex"), ("market_maker", "mm"), ("hub", "hub"), ("lending", "lend"), ("mixer", "pc"),
                     ("bridge", "br"), ("exchange", "cex")]:
        edges.append({"src": "net", "dst": nid, "label": "", "weight": float(sol(gid)) or 1.0})
    edges.append({"src": "net", "dst": "cctp", "label": "", "weight": float(Decimal(cc["usdc_burned"]) / price)})
    edges.append({"src": "net", "dst": "beyond", "label": "", "weight": float(beyond)})
    return cols, edges


if __name__ == "__main__":
    main(*sys.argv[1:5])
