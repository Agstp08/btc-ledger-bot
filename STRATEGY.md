# STRATEGY.md — BTC Ledger bot (#T20)

## The game (from `RULES.txt` / `competition.yaml` in the kit)

- Start: 1 BTC of paper money. Trade ETH, SOL, RAY against BTC on
  15-minute candles (288 steps = 72h). The final window is recorded
  **after** entries close (11–14 Dec 2026), so the bot is graded on
  unseen data — it must be robust, not fitted to the practice window.
- A decision is `buy`/`sell` of N% of **total holdings** (whole number,
  20–100) or `hold`. It fills at the asset's **next** candle open with a
  **0.3% fee**. An order on the last step never fills.
- At the end every position is sold at its latest close with the same
  fee; that is the final BTC, F.
- **Score = F × (1 − D)**, where D is the worst drawdown of the equity
  curve (peak-to-trough, measured at each step's closes). Ranking is by
  score, then by higher F. An entry with **no filled trade** ranks below
  every entry that traded and takes no prize — so the bot must trade at
  least once, but every trade costs 0.6% round-trip.

## Idea

The score rewards **keeping** BTC as much as **gaining** it. A bot that
churns (the kit momentum baseline: buy 20% on every up candle, sell all
on every down candle) loses 21% to fees and whipsaw on the practice
window. The winning shape is therefore:

1. **Stay in BTC most of the time.** Only enter when the trend is clear.
2. **Enter with conviction, exit on reversal.** One clean ride per
   trend leg, not a trade per candle.
3. **Cap the downside.** A hard equity-drawdown guard, because a deep
   drawdown multiplies the whole score down.

## Rules (per asset, independent)

State kept per asset: close history (pBTC integers), whether a position
is held, pending order, entry close, best close since entry. The bot
also keeps its own ledger — BTC balance and positions, updated when its
orders fill at the next open — so it always knows its equity E exactly
as the harness computes it.

- **Warm-up:** no trades until 32 closes are seen (the slow SMA needs
  a full window). 32 candles = 8h of a 72h window.
- **Entry (not holding):** buy **40%** of total holdings when
  `SMA(8) > SMA(32) × 1.015`. The 1.5% hysteresis band is the whole
  point: in the flat first 48h of the practice window the two SMAs cross
  constantly, and the band filters nearly all of that noise out.
- **Exit (holding):** sell **100%** when any of these fires:
  - trend flip: `SMA(8) < SMA(32) × 0.985`;
  - stop: close < entry × 0.975;
  - trailing stop: close < best-since-entry × 0.970.
- **Drawdown guard:** if equity E falls 4% below its peak, sell every
  position and pause new buys for 24 steps (6h); the peak then resets
  to current equity so the guard re-arms instead of latching forever
  (while 100% in BTC, equity cannot climb back toward an old peak).
- **Position sizing:** 40% of total holdings per entry. With three
  assets the bot can hold up to ~100% deployed, but in practice entries
  are staggered and the balance check (spend ≤ free BTC − pending buys)
  keeps every order fillable; a capped spend is re-expressed as a
  smaller whole pct (never below 20%).

## Why these numbers

Swept on the practice window (see TEST_REPORT.md). The plateau is wide,
which is the point — the final window is different data:

- Hysteresis 0.8%–2.0% all score 1.017–1.028; 1.5% chosen in the middle.
- Buy 40% beats 60% (1.0282 vs 1.0148) and 20% (0.9676 at 0.4% band);
  100% concentrates too much in one leg (score 0.9616 at 0.4% band).
- Fast/slow (6,24), (8,32), (8,48) all score 1.023–1.028; (8,32)
  chosen as the middle.
- The guard never fires on the practice window (max equity drawdown
  1.88% < 4%); it exists for the final window. In a synthetic crash
  test (rally, then −0.5%/step for 48 steps ≈ −21%) the bot keeps
  final 1.0087 BTC with 4.33% drawdown.

## What it deliberately does not do

- No volume (the harness always sends `"volume":"0"`).
- No high/low (they are widened ratio bounds, information only; fills
  and marks use open/close only).
- No fitting to the practice window beyond choosing round numbers on a
  plateau; no per-asset parameters (all three assets share one rule).
- No randomness, clock, network, or file I/O — the grader runs the bot
  twice and the two executions must agree.
- No float in decisions: all comparisons are integer pBTC math, so
  there is no float drift between runs.

## Limits

- The bot only sees the past; a gap-down at the open of the next
  candle is filled before it can react (fills happen before the step's
  lines). The stop/trailing stop mitigate, not eliminate, this.
- Warm-up costs the first 8h of any strong opening trend.
- If the final window trends down the whole 72h, the bot stays in BTC,
  scores ≈ 1.0, and takes no prize — that is the correct conservative
  outcome for a score that multiplies by (1 − drawdown).
