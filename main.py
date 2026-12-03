"""BTC 24h race bot for btc-race-24h-20261202-1800: patient dip buying.

Original design. A full-size round trip in the replay costs roughly
26 bps in total (4 bps fee, 2 bps slippage and the order's own pool
price impact, charged on each side), so this bot deliberately trades
rarely and only when the expected move is far larger than that cost.
It stays in cash until the price has fallen well below its 8-hour
high, then buys the dip and exits at a fixed take-profit or a fixed
hard stop.

Why the thresholds are this small: the dev window bundled with the
kit is a narrow, mildly falling range -- about -1.6% from first to
last close, a total peak-to-trough span under 3%, and no 240-minute
forward move above roughly +1.35%. A 2.8% dip threshold never fires
on such a window (0 trades) and a 2.5% take-profit is unreachable,
so both are scaled down to the moves a window like this actually
offers. The values below sit on a broad plateau measured with the
kit's grade-local: dip 2.0-2.2% combined with take-profit 0.9-1.1%
(480-minute lookback) grades +18.66 to +20.64 USDC with 4 filled
orders and maximum drawdown under 1%, while the hard stop (2.0-3.0%)
and the slide guard (-1.5% to -2.5%) do not change the outcome inside
their swept ranges. The known cliff is a dip of 2.4% or more, which
finds no entry at all, so the dip keeps a clear margin from that
edge. A finer sweep inside the plateau (dip 2.05/2.10/2.15% crossed
with take-profit 0.95/1.00/1.05% and cooldown 24/30/36) showed the
take-profit and cooldown do not change the grade at all in those
ranges, while dip 2.15% grades best at +19.858381 USDC with maximum
drawdown 0.92% (2.10% gives +19.659517, 2.05% gives +19.027589), so
2.15% is the chosen dip. Guards space re-entries out, halt the bot after
consecutive losing trades, and keep it out of a slide (no entry when
the recent lookback return is below -2%).

Deterministic: a pure function of the bars seen; no clock, no network,
no randomness. All arithmetic on integer bar prices; floats only for
ratios.

Protocol: agent-fun/bars-replay/v1, via the vendored kit shim (stdlib only).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- strategy parameters (plateau values, see the docstring) ---
LOOKBACK = 480        # minutes: the high the dip is measured against
DIP = 0.0215          # buy when the close is 2.15% below the 480-min high
TAKE_PROFIT = 0.010   # sell 1.0% above the entry fill price
HARD_STOP = 0.025     # sell 2.5% below the entry fill price
MIN_BARS = 240        # seq floor for entries; the full 480-close lookback
                      # is enforced separately by the n <= LOOKBACK check
LAST_ENTRY_SEQ = 1409  # do not open a new position in the final 30 bars
COOLDOWN = 30         # bars to wait after an exit before re-entering
GUARD_RET = -0.02     # no entry when the last 480-min return is below -2%
MAX_LOSS_STREAK = 3   # stop trading after this many consecutive losing exits
MAX_SLIP_BPS = 50     # cap on fill move vs latest close


class DipBot:
    def __init__(self):
        self.closes = []
        self.entry_px = None   # entry fill price, integer at price_scale 5
        self.cooldown_until = -1
        self.loss_streak = 0
        self.last_exit_win = None

    def _entry_price(self, state):
        """Average fill price of the held position, from its cost basis."""
        holding = state.positions.get(SYMBOL)
        if holding is None or holding.qty == 0:
            return None
        # value(qty, p) = qty * p * 10^6 / 10^13 ; cost = value at fill price
        # -> p = cost * 10^7 / qty  (integer, truncated)
        return holding.cost * 10**7 // holding.qty

    def on_batch(self, state, batch):
        bar = None
        for b in batch["bars"]:
            if b["symbol"] == SYMBOL:
                bar = b
                break
        if bar is None or state.warming_up:
            return []
        close = int(bar["c"])
        self.closes.append(close)

        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0

        if qty > 0:
            entry = self.entry_px
            if entry is None:
                entry = self._entry_price(state)
                self.entry_px = entry
            if entry is not None:
                if close > entry * (1.0 + TAKE_PROFIT):
                    self.last_exit_win = True
                    self.loss_streak = 0
                    self.entry_px = None
                    self.cooldown_until = state.seq + COOLDOWN
                    return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                             "max_slippage_bps": MAX_SLIP_BPS}]
                if close < entry * (1.0 - HARD_STOP):
                    self.last_exit_win = False
                    self.loss_streak += 1
                    self.entry_px = None
                    self.cooldown_until = state.seq + COOLDOWN
                    return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                             "max_slippage_bps": MAX_SLIP_BPS}]
            return []

        # flat: look for a dip entry
        if state.seq < MIN_BARS or state.seq > LAST_ENTRY_SEQ:
            return []
        if state.seq <= self.cooldown_until:
            return []
        if self.loss_streak >= MAX_LOSS_STREAK:
            return []
        n = len(self.closes)
        if n <= LOOKBACK:
            return []
        high = max(self.closes[-LOOKBACK:])
        if close >= high * (1.0 - DIP):
            return []
        if close / self.closes[-LOOKBACK - 1] - 1.0 < GUARD_RET:
            return []
        cash = state.cash
        if cash < 1_000_000:  # below the 1 USDC minimum notional
            return []
        return [{"side": "buy", "symbol": SYMBOL, "notional_quote_units": cash,
                 "max_slippage_bps": MAX_SLIP_BPS}]


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


BOT = DipBot()
makefun_bars.run(on_batch)
