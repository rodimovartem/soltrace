# Circle CCTP: что взято из документации

Страницы открыты 30.11.2026 (WebFetch):

- https://developers.circle.com/cctp/solana-programs — таблица программ mainnet: `MessageTransmitterV2` | Domain 5 | `CCTPV2Sm4AdWt5296sk4P66VBZ7bEhcARwFaaS9YPbeC`; `TokenMessengerMinterV2` | Domain 5 | `CCTPV2vPZJS2u2BBsUoscuikbYjnpFmbFsvVuJdgUMQe`. Параметры `depositForBurn` по порядку: `amount` u64, `destinationDomain` u32, `mintRecipient` Pubkey, `destinationCaller` Pubkey, `maxFee` u64, `minFinalityThreshold` u32. На той же странице ссылки на IDL двух программ перепутаны местами; таблица адресов верная.
- https://developers.circle.com/cctp/supported-domains — номера сетей: 0 Ethereum, 1 Avalanche, 2 OP Mainnet, 3 Arbitrum, 5 Solana, 6 Base, 7 Polygon PoS и др.

Проверка раскладки параметров: для всех 610 сжиганий USDC сумма `amount` в инструкции совпала с суммой сжигания в данных Helius (cctp.py, out_d3/cctp.json). Логи транзакций содержат `Instruction: DepositForBurn`.
