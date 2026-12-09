# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/zieru/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/zieru/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A paper-trading bot for make.fun's BTC Ledger bounty (harness `btc-ledger/v1`). It starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, paying a 0.3% fee per fill. The score is the final BTC times one minus the worst drawdown, so the bot is a slow trend follower with a hard drawdown guard: it buys an asset when its fast EMA (16 candles) rises above its slow EMA (64), holds while the trend holds, exits on a 5% trailing stop below the highest close since the fill, and flattens everything — then stops — if equity ever falls 4% below its peak. See [STRATEGY.md](STRATEGY.md) for the full reasoning.

The program is a single file, `main.py` (Python 3.13, standard library only). It reads one candle JSON per line on stdin and answers one decision JSON per line on stdout:

```json
{"asset":"ETH","t":1796084100000,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
{"action":"buy","pct":30}
```

## Run it

```sh
python3 main.py < candles.ndjson
```

where `candles.ndjson` holds one BTC-quoted 15-minute candle per line in the harness's format (prices as decimal integer strings in pBTC per whole unit), each step's lines in ETH, SOL, RAY order.

---

<sub>Entered on [make.fun](https://make.fun/?ref=40ckkg7x&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
