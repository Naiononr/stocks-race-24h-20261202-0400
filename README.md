# stocks-race-24h-20261202-0400

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/Naiononr/stocks-race-24h-20261202-0400/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/Naiononr/stocks-race-24h-20261202-0400/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

# Four-Stock Rider — stocks-race-24h-20261202-0400

A trading bot for the make.fun competition "Race a tokenized stock trading
bot live for 24 hours". It trades four tokenized US stocks/ETFs (NVDAX, QQQX,
SPYX, TSLAX) against USDC, minute by minute, on the
`agent-fun/bars-replay/v1` protocol, starting with $1,000 of paper money.
Standard library only, no network, no clock, no randomness: two runs on the
same bars answer every batch with the same orders.

## Strategy

Four assets, long only, one position per asset of up to half of equity. A
full-size round trip costs about 42 bps in fees, modelled slippage and pool
impact, so the bot trades only on a genuine move and lets it run instead of
scalping noise. Per asset, two entries — whichever fires first:

- **Trend** — buy when the close breaks above its 120-bar high while the
  120-bar return is at least +30 bps.
- **Dip** — buy when the close sits at least 60 bps under its 120-bar mean.

Risk shell, whichever comes first: a 100 bps trailing stop from the peak
close since entry; an 80 bps hard stop under the entry close; a 720-bar
(12 h) time stop; no new entries in the last two hours.

## Local dev-window grade

Graded with the kit CLI (`grade-local --driver process`) on the frozen 24 h
dev window in the kit:

| | net PnL | trades | max drawdown |
|---|---|---|---|
| **this bot** | **+$22.52** | **24** | **1.26%** |
| buy-and-hold | +$1.96 | 4 | 1.48% |
| momentum | -$36.40 | 75 | 3.83% |
| ema-cross | -$64.77 | 175 | 6.48% |
| rsi-bollinger | -$31.87 | 77 | 3.23% |
| adx-momentum | -$54.51 | 126 | 5.45% |
| hold-cash | $0.00 | 0 | 0.00% |

At 2x fees the bot still nets +$16.26 on the dev window.

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — the kit's protocol shim, copied byte-identical
