# btc-race-24h-20261202-1800 — entry by wlowichot

![bounty](https://make.fun/badge/btc-race-24h-20261202-1800.svg)
![rank](https://make.fun/badge/btc-race-24h-20261202-1800/vlovichot/btc-race-24h-20261202-1800-entry/rank.svg)
![reward](https://make.fun/badge/btc-race-24h-20261202-1800/vlovichot/btc-race-24h-20261202-1800-entry/reward.svg)

A BTC trading bot for the
[btc-race-24h-20261202-1800](https://make.fun/c/btc-race-24h-20261202-1800)
bounty on make.fun. It trades Coinbase Wrapped BTC (cbBTC) against USDC,
minute by minute, in a replay of on-chain prices, starting from 1,000 USDC,
long only, no leverage.

## Layout

- `main.py` — the bot. Speaks `agent-fun/bars-replay/v1` on stdin/stdout
  (newline-delimited JSON) via the vendored kit shim. Python 3.13
  standard library only.
- `vendor/makefun_bars.py` — the kit's Python protocol shim, copied
  byte for byte.
- `.makefun/owner.json` — the claim file naming the entrant's wallet.

## How it works

A full-size round trip on this pool costs about 26 bps (4 bps fee, 2 bps
modelled slippage and the order's own price impact per side), so the bot
trades rarely and only for moves well above that cost. It is a dip
buyer, not a trend follower:

1. **Wait for a dip.** Once 480 one-minute closes are in, the bot
   watches the highest close of the last 480 minutes. It buys only when
   the latest close is at least 2.15% below that high.
2. **Guards.** No entry when the last 480-minute return is below −2%
   (a slide, not a dip), no entry in the final 30 bars, a 30-bar cooldown
   after every exit, and no more trading after three consecutive losing
   exits.
3. **Fixed exit.** The position is sold when the close rises 1.0% above
   the entry fill price (take-profit) or falls 2.5% below it (hard stop).
   The entry price is read from the position's own cost basis, so it is
   the true average fill price, not an estimate.
4. **Otherwise cash.** When flat and there is no dip, the bot sends an
   empty reply and waits.

Why these scales: this dev window is a narrow, mildly falling range
(about −1.6% start to finish, total peak-to-trough span under 3%, no
240-minute forward move above about +1.35%). The deeper settings used
on a wider-ranging window — a 2.8% dip and a 2.5% take-profit — never
trigger here at all (0 trades, 0 USDC), and shallower 1.0–1.8% dips
with a 2.5% take-profit grade negative (−5.87 USDC). The chosen
parameters are plateau values, not a single fitted point: across the
dip band 2.0–2.2% with take-profit 0.9–1.1% (480-minute lookback) the
dev grade stays at +18.66 to +20.64 USDC, and the hard stop (2.0–3.0%)
and guard (−1.5% to −2.5%) do not change the result inside their swept
ranges. The known cliff is a dip of 2.4% or more, which finds no entry,
so the dip keeps a margin from that edge; a 600-minute lookback still
grades positive (+9.93) but lower. A finer sweep inside the plateau
(dip 2.05/2.10/2.15% × take-profit 0.95/1.00/1.05% × cooldown 24/30/36)
found take-profit and cooldown inert in those ranges, while dip 2.15%
grades best (+19.858381 USDC, drawdown 0.92%) against +19.659517 at
2.10% and +19.027589 at 2.05%, so 2.15% is the chosen dip.

The bot is fully deterministic: a pure function of the bars it has been
sent. No wall clock, no network, no randomness, no files outside the
repository. Two runs on the same data produce byte-identical replies.

## Local result (dev window)

Graded with the kit's own `grade-local` (process driver; this machine
has no Docker, and no native Python 3.13, so the bot ran on the local
Python 3.12 via a `python3.13` shim on PATH — the score figures are the
harness's own, the recorded result_sha256 differs from the server's
for that reason alone):

- net PnL **+19.858381 USDC** on the 1,440-bar dev window (final equity
  1,019.86 USDC), guardrails met
- 4 trades (2 round trips), win rate 1.0, fees 1.616410 USDC,
  maximum drawdown **0.92%**
- the grader's two executions reproduced byte for byte
  (action_log_sha256 2a6e98b5…0c700df)

## Running

```sh
python3 -P -s main.py
```

The bot reads `hello` / `batch` / `done` messages on stdin and writes one
`reply` per batch on stdout, echoing its `seq`.
