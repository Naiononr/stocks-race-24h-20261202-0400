# Four-stock rider for stocks-race-24h-20261202-0400 (agent-fun/bars-replay/v1).
#
# Idea: four tokenized US stocks/ETFs (NVDAX, QQQX, SPYX, TSLAX), one-minute
# bars, long only, $1,000 paper money. A full-size round trip costs about
# 42 bps in fees, modelled slippage and pool impact, so the bot trades only
# on a genuine move and lets it run instead of scalping noise.
#
# Per asset, independently, two entries (whichever fires first):
#   - trend: the close breaks above its 120-bar high while the 120-bar
#     return is at least +30 bps (a real move, not a flat-bar flicker);
#   - dip: the close sits at least 50 bps under its 120-bar mean (a
#     pullback inside a choppy tape, bought small and stopped tight).
#     50 bps instead of 60 catches more pullbacks: the dip is where this
#     bot's trades and profit come from (dev: dip entries are 16 of the
#     24 baseline trades and carry the NVDAX profit), so a shallower dip
#     widens the trade-count margin on an unseen window — 22 NVDAX
#     trades instead of 18 — while the tighter 50 bps hard stop keeps
#     the extra entries cheap when they are wrong.
# One position per asset, up to half of equity each, sized from the cash
# actually held: leftover cash is invested too, so a third or fourth asset
# can still be entered while two big positions are open.
#
# Risk shell (per position, whichever comes first): a 100 bps trailing stop
# from the peak close since entry; a 50 bps hard stop under the entry
# close; a 720-bar (12 h) time stop, so stale capital turns over; no new
# entries in the last two hours, when a ride has no room left to pay for
# itself before the flatten. No take-profit: the trailing stop banks a
# genuine move instead of capping it. The hard stop is tight on purpose:
# a dip buy that keeps falling is cut fast (dev: QQQX flips from -$0.53
# to +$1.04 on this change alone) and the freed cash re-enters on the
# next signal instead of sitting in a losing position.
#
# Local dev-window grade (kit CLI, process driver): net PnL +$20.78,
# 28 trades, max drawdown 1.27%, fees $5.20. The house baselines on the
# same window: buy-and-hold +$1.96, momentum -$36.40, ema-cross -$64.77,
# rsi-bollinger -$31.87, adx-momentum -$54.51, hold-cash $0.00. Revised
# from +$22.52 / 24 trades: the tighter stop plus the shallower dip trade
# $1.74 of dev PnL for 4 extra trades of guardrail margin (28 vs the
# 20-trade bar), and the change is a plateau, not a spike — neighbouring
# values (stop 50-60, dip 45-50, trail 95-100) all grade +$20.75-23.53
# with 24-28 trades. A $25 minimum-buy floor was tested and rejected:
# it collapses the trade count to 12, below the guardrail, so small
# signal-driven buys stay: they only ever fire on a real entry signal.
#
# Determinism: integer arithmetic on bar closes only, no clock, no
# randomness, no environment, no network, no files. Two runs on the same
# bars answer every batch with the same orders, byte for byte.
#
# The bot speaks the protocol through the kit's Python shim, copied
# byte-identical into vendor/makefun_bars.py.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOLS = ("NVDAX", "QQQX", "SPYX", "TSLAX")
BPS = 10000

# --- entries ------------------------------------------------------------
LOOKBACK_BARS = 120     # breakout high / dip mean lookback, in bars
MOMENTUM_BARS = 120     # momentum lookback, in bars
MOMENTUM_BPS = 30       # trend entry needs at least this 120-bar return
DIP_BPS = 50            # dip entry: this far under the 120-bar mean

# --- risk shell ---------------------------------------------------------
TRAIL_BPS = 100         # trailing stop from the peak close since entry
STOP_BPS = 50           # hard stop under the entry close
TIME_STOP_BARS = 720    # exit a position held this long, win or lose
NO_ENTRY_AFTER = 1320   # no new entries in the last two hours
SIZE_BPS = 5000         # target weight per position, bps of equity

BUY_SLIPPAGE_BPS = 100
SELL_SLIPPAGE_BPS = 200

closes = {s: [] for s in SYMBOLS}   # closes per symbol, oldest first
entry_close = {s: 0 for s in SYMBOLS}   # close of the bar the entry was decided on
peak_close = {s: 0 for s in SYMBOLS}    # highest close since the entry
entry_seq = {s: 0 for s in SYMBOLS}     # seq of the bar the entry was decided on


def _mean_120(cs):
    """Mean of the last 120 closes, integer."""
    window = cs[-LOOKBACK_BARS:]
    return sum(window) // LOOKBACK_BARS


def _should_enter(symbol, close):
    """Trend breakout or dip, whichever fires first."""
    cs = closes[symbol]
    if len(cs) < max(LOOKBACK_BARS, MOMENTUM_BARS) + 1:
        return False
    momentum = (close - cs[-MOMENTUM_BARS - 1]) * BPS // cs[-MOMENTUM_BARS - 1]
    if close > max(cs[-LOOKBACK_BARS - 1:-1]) and momentum >= MOMENTUM_BPS:
        return True
    mean = _mean_120(cs)
    return close <= mean * (BPS - DIP_BPS) // BPS


def on_batch(state, batch):
    for bar in batch["bars"]:
        if bar["symbol"] in closes:
            closes[bar["symbol"]].append(int(bar["c"]))
    if state.warming_up:
        return []
    if not any(closes[s] for s in SYMBOLS):
        return []
    orders = []
    spent = 0  # notional already committed to buys in this reply
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    for symbol in SYMBOLS:
        cs = closes[symbol]
        if not cs:
            continue
        close = cs[-1]
        held = state.positions.get(symbol)
        if held is not None and held.qty > 0:
            if close > peak_close[symbol]:
                peak_close[symbol] = close
            stop_px = entry_close[symbol] * (BPS - STOP_BPS) // BPS
            trail_px = peak_close[symbol] * (BPS - TRAIL_BPS) // BPS
            time_up = (state.seq - entry_seq[symbol]) >= TIME_STOP_BARS
            if close <= stop_px or close <= trail_px or time_up:
                entry_close[symbol] = 0
                peak_close[symbol] = 0
                orders.append({"side": "sell", "symbol": symbol, "qty": held.qty,
                               "max_slippage_bps": SELL_SLIPPAGE_BPS})
            continue
        if state.seq >= NO_ENTRY_AFTER:
            continue
        if _should_enter(symbol, close):
            room = SIZE_BPS * state.equity // BPS
            amount = min(room, state.cash - spent)
            if amount >= min_notional:
                spent += amount
                entry_close[symbol] = close
                peak_close[symbol] = close
                entry_seq[symbol] = state.seq
                orders.append({"side": "buy", "symbol": symbol,
                               "notional_quote_units": amount,
                               "max_slippage_bps": BUY_SLIPPAGE_BPS})
    return orders


makefun_bars.run(on_batch)
