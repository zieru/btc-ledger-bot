# BTC Ledger bot (harness btc-ledger/v1), Python 3.13, standard library only.
#
# The protocol (agent-fun/btc-ledger/v1), one JSON object per line each way, nothing else on
# either stream:
#   - In: one closed 15-minute candle per line, quoted in BTC:
#       {"asset":"ETH","t":<close, ms since the epoch>,"open":"...","high":"...","low":"...",
#        "close":"...","volume":"0"}
#     Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit; volume is
#     always "0". Each step sends one line per asset in the order ETH, SOL, RAY (an asset
#     with no recorded candle gets no line).
#   - Out: exactly one decision per input line, for that line's asset, flushed at once:
#       {"action":"hold"}  |  {"action":"buy","pct":N}  |  {"action":"sell","pct":N}
#     with N a whole number from 20 to 100, a percent of total holdings. Any other answer
#     counts as a hold.
#   - An order decided on a line fills at the open of that asset's next candle, paying a
#     0.3% fee; an order on the last step, or whose asset has no next candle, never fills.
#     At the end every position is sold at its latest close with the same fee. The score is
#     the final BTC times one minus the worst drawdown of the equity curve.
#
# The strategy (see STRATEGY.md): slow trend following with a hard drawdown guard.
#   - Entry: per asset, when its fast EMA (16 candles) is above its slow EMA (64 candles)
#     and the bot holds none of it, buy 30% of total holdings. One position per asset.
#   - Exit: sell everything of an asset once its close falls 5% below the highest close
#     since the position filled (a trailing stop). There is no other exit: while the trend
#     holds, the position rides, so winning trades are not cut by a lagging cross.
#   - Drawdown guard: the bot keeps a replica of its own ledger (below) and tracks the
#     equity peak; once equity falls 4% under the peak it sells every position and stops
#     trading for the rest of the run, capping the score's drawdown factor near 0.96.
#   - After a sell, an asset cools down for 8 of its candles before it can be re-bought,
#     which keeps a choppy tape from churning the account through the 0.3% fee.
#
# What it keeps of the ledger, and why: the drawdown guard needs the equity curve, and the
# sell size needs each position's quantity, so the bot mirrors the engine's arithmetic on
# its own decisions: a buy's spend is floor(equity * pct / 100) of the holdings when the
# decision is made; the fill is confirmed when the asset's next candle closes exactly one
# step later (t + 15 minutes), at that candle's open, exactly as the kit's baselines read
# it; a gap means the order was rejected and nothing changed. Equity is the BTC balance
# plus every position at its latest close, no fee, the engine's own definition. The mirror
# can drift a little from the engine when several fills land in one step (it confirms each
# asset's fill on that asset's line, the engine fills all of them before the step's first
# line); the guard's 4% line is read off the mirror only as a trigger, never as money, and
# a percent or two of drift does not change what it protects.
#
# Prices are compared and compounded as Python floats for the EMAs and the trailing stop
# (a ratio's sixteenth digit decides nothing here), and as exact integers for the ledger
# mirror's balances. The program is deterministic: no clock, no randomness, no state but
# what the lines brought.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10**12
FEE_NUM = 9970  # a fill keeps 9970/10000 of the gross: the 0.3% fee
BPS = 10_000

# The strategy's tuning, in one place: the EMA pair that defines a trend, the size of one
# buy as a percent of total holdings, the trailing stop's distance below the highest
# close since the fill, the drawdown guard's line under the equity peak, and the candles
# an asset waits after a sell before it can be bought again.
STRATEGY = {
    "ema_fast": 16,
    "ema_slow": 64,
    "buy_pct": 30,
    "trail": 0.05,
    "dd_stop": 0.04,
    "cooldown": 8,
}
EMA_FAST = STRATEGY["ema_fast"]
EMA_SLOW = STRATEGY["ema_slow"]
BUY_PCT = STRATEGY["buy_pct"]
TRAIL = STRATEGY["trail"]
DD_STOP = STRATEGY["dd_stop"]
COOLDOWN = STRATEGY["cooldown"]

HOLD = {"action": "hold"}


class Asset:
    """One asset's view: its EMAs, whether a position is held, and the pending order."""

    def __init__(self):
        self.n = 0  # candles seen
        self.ef = None  # fast EMA of the close
        self.es = None  # slow EMA of the close
        self.held = False
        self.pending = None  # (side, t of the line the order was decided on)
        self.hi = None  # highest close since the fill
        self.cool = 0


class Bot:
    def __init__(self):
        self.assets = {}
        # The ledger mirror: BTC balance and quantities as exact integers, the latest
        # close per asset, and the orders waiting to fill as (asset, side, amount, t)
        # with a buy's amount its spend and a sell's its quantity.
        self.btc = PBTC
        self.qty = {}
        self.latest = {}
        self.waiting = []
        self.peak = float(PBTC)
        self.halted = False

    # -- the mirror ---------------------------------------------------------

    def equity(self, cur_asset=None, cur_close=None):
        """Total holdings in pBTC (a float): BTC plus positions at their latest closes."""
        e = float(self.btc)
        for a, q in self.qty.items():
            if q > 0:
                p = cur_close if a == cur_asset else self.latest.get(a)
                if p:
                    e += q * p / PBTC
        return e

    def confirm_fills(self, asset, t, open_):
        """Apply this asset's waiting orders that this candle fills, and drop the rest.

        An order fills only at the open of the asset's very next candle; on a later
        candle it was rejected (no candle at the next step) and is dropped.
        """
        still = []
        for pa, side, amount, pt in self.waiting:
            if pa != asset:
                still.append((pa, side, amount, pt))
                continue
            if t != pt + STEP_MS:
                continue  # rejected: no fill, no balance change
            if side == "buy":
                q = (amount * FEE_NUM // BPS) * PBTC // open_
                if q:
                    self.btc -= amount
                    self.qty[asset] = self.qty.get(asset, 0) + q
            else:
                self.btc += (amount * open_ // PBTC) * FEE_NUM // BPS
                self.qty[asset] = self.qty.get(asset, 0) - amount
        self.waiting = still

    # -- the decision ---------------------------------------------------------

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (
            isinstance(open_, str)
            and open_.isascii()
            and open_.isdigit()
            and isinstance(close, str)
            and close.isascii()
            and close.isdigit()
        ):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        s = self.assets.setdefault(asset, Asset())

        # A pending order of this asset fills at this candle's open when this is the
        # very next step; update the held view and the mirror before deciding.
        if s.pending is not None:
            side, pt = s.pending
            if t == pt + STEP_MS:
                if side == "buy":
                    s.held = True
                    s.hi = k
                else:
                    s.held = False
                    s.hi = None
                    s.cool = COOLDOWN
            s.pending = None
        self.confirm_fills(asset, t, o)
        self.latest[asset] = k
        if s.cool > 0:
            s.cool -= 1

        s.n += 1
        kf = 2.0 / (EMA_FAST + 1)
        ks = 2.0 / (EMA_SLOW + 1)
        s.ef = k if s.ef is None else s.ef + kf * (k - s.ef)
        s.es = k if s.es is None else s.es + ks * (k - s.es)
        if s.held and (s.hi is None or k > s.hi):
            s.hi = k

        # The drawdown guard reads the mirrored equity at this line.
        eq = self.equity(asset, k)
        if eq > self.peak:
            self.peak = eq
        if self.peak > 0 and 1.0 - eq / self.peak >= DD_STOP:
            self.halted = True

        def order(action, pct):
            want = int(self.equity(asset, k) * pct // 100)
            if action == "buy":
                self.waiting.append((asset, "buy", want, t))
            else:
                q = want * PBTC // k
                have = self.qty.get(asset, 0)
                self.waiting.append((asset, "sell", min(q, have) if have else q, t))
            s.pending = (action, t)
            return {"action": action, "pct": pct}

        if s.pending is not None:
            return HOLD
        if s.held:
            if self.halted:
                return order("sell", 100)
            if s.hi is not None and k <= s.hi * (1.0 - TRAIL):
                return order("sell", 100)
            return HOLD
        if self.halted or s.cool > 0 or s.n < EMA_SLOW:
            return HOLD
        if s.ef is not None and s.es is not None and s.ef > s.es:
            return order("buy", BUY_PCT)
        return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, flushed at once,
    until end of input, then exit."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
