# Strategy

The score is `final BTC x (1 - worst drawdown)`, read off an equity curve marked at each
step's closes. That formula decides everything below: a gain is worth only what the
deepest dip on the way to it leaves behind, so the bot trades like a trend follower that
would rather miss a move than sit through a drawdown.

## What it does

- **One question per asset.** Each of ETH, SOL and RAY is followed on its own closes with
  two exponential moving averages, a fast one over 16 candles (4 hours) and a slow one
  over 64 (16 hours). The asset is a candidate only once 64 of its candles have been seen.
- **Entry.** When the bot holds none of an asset and its fast EMA is above its slow EMA,
  it buys 30% of total holdings. One position per asset, never added to: at most ~90% of
  the account is ever exposed, and each position was opened by the same single signal.
- **Exit.** A position is sold in full when the asset's close falls 5% below the highest
  close since the position filled (a trailing stop). There is deliberately no exit on the
  EMA cross back down: on the practice window that exit gave back several points of every
  trend to the cross's lag, while the trailing stop both rides the trend and names, in
  advance, the most one position can give back from its best mark — about 1.5% of equity
  at 30% size, before the fee.
- **The drawdown guard.** The bot mirrors its own ledger (spends, fills at the next
  candle's open, quantities, balances) and tracks the equity peak. If equity falls 4%
  under the peak, it sells every position at the next lines and places no more orders:
  from there the equity curve is flat by construction, so the run's drawdown factor is
  capped near 0.96 whatever the market does next. On the practice window the guard never
  fires; it exists for the window nobody has seen.
- **Cooldown.** After a sell, an asset waits 8 of its candles before it can be bought
  again. A round trip costs 0.6% of the amount traded in fees alone, so re-entering a
  tape that just stopped the bot out is how a choppy window bleeds an account; the
  cooldown makes each re-entry a fresh decision, not a reflex.

## Why not the obvious alternatives

- **Chasing every candle** (the kit's momentum baseline: buy any up candle, sell any down
  one) filled 440 trades on the practice window and paid so much fee, and gave back so
  much at every wiggle, that it finished at 0.62 of the score of doing nothing.
- **Buying and holding all three assets** scored well on the practice window because that
  window rose ~7–10% with shallow dips — and would have scored terribly in a falling one,
  with no exit at all. This bot gives up part of a rising window's first hours to the
  slow EMA's warm-up in exchange for an exit that exists in every regime.
- **A cross-down exit** was tested against the trailing stop on the practice window at
  several EMA pairs; the stop won each time, mostly by making fewer, later decisions.

## Practice-window result

Graded locally with the kit's own `grade-local` on the frozen practice window
(2026-12-01 to 2026-12-04, 288 steps): final BTC 1.078262322723, worst drawdown 2.242%,
score 1.054087089969 BTC, from 3 filled trades (one buy per asset, each held to the end).
The final window is different data; nothing here promises it behaves the same way.
