# TEST_REPORT.md — BTC Ledger bot (#T20)

Backtest runner: `test_bot.py` (stdlib only). It drives `main.py` as a
subprocess over stdio exactly like the make.fun harness and replays the
kit practice dataset with the harness's own rules (integer pBTC math,
0.3% fee, fills at next open, final liquidation at latest close,
score = final BTC × (1 − worst drawdown)).

Dataset: kit practice window, candles closing 2026-12-01T00:15Z through
2026-12-04T00:00Z, 288 × 15-min steps, assets ETH / SOL / RAY quoted in
BTC. Window character: flat/choppy for the first ~192 steps, then a
strong rally in the last 96 steps (ETH +9.6%, SOL +9.4%, RAY +13.2%
vs BTC in that stretch; +9.5% / +7.1% / +9.9% over the whole window).

Reproduce: `python3 test_bot.py --baseline <kit>/baselines/momentum-python/main.py`
(exit 0 = bot beats hold). Kit dataset is not shipped in the repo;
`--kit-dir` points at the unpacked make.fun kit.

## Headline results (defaults: FAST=8, SLOW=32, THR=150bp, BUY=40%, STOP=250bp, TRAIL=300bp, GUARD=400bp, COOLDOWN=24)

| Bot | Final BTC | Max drawdown | Score (BTC) | Trades | Fees (BTC) | Rejected |
|-----|-----------|--------------|-------------|--------|------------|----------|
| **This bot** | **1.0479** | **1.88%** | **1.0282** | **7** | 0.0078 | 0 |
| Momentum baseline (kit) | 0.7880 | 21.20% | 0.6209 | 440 | 0.2324 | 0 |
| Hold baseline (kit) | 1.0000 | 0.00% | 1.0000 | 0 | 0 | 0 |

The bot beats hold (score 1.0282 > 1.0000, final 1.0479 > 1.0) with a
shallow 1.88% drawdown, and beats the momentum baseline by +0.4073
score while paying 30× less in fees.

## Robustness checks (same binary, modified data)

| Scenario | Final BTC | Max DD | Score | Trades | Reading |
|----------|-----------|--------|-------|--------|---------|
| Full practice window | 1.0479 | 1.88% | 1.0282 | 7 | rides the late rally |
| First half only (flat/choppy) | 0.9964 | 0.86% | 0.9879 | 1 | stays ~flat, does not churn |
| Second half only (rally) | 1.0569 | 1.89% | 1.0369 | 5 | captures the rally |
| Inverted prices (simulated bear) | 1.0000 | 0.00% | 1.0000 | 0 | stays in BTC, no loss |
| Time-reversed data | 1.0000 | 0.00% | 1.0000 | 0 | no false entries |
| Crash stress: rally then −0.5%/step × 48 (≈ −21%) | 1.0087 | 4.33% | 0.9650 | 10 | exits work; keeps final > 1.0 |

## Parameter sweep (practice window, score in BTC)

Hysteresis band (FAST=8, SLOW=32, BUY=40%): 80bp → 1.0246,
100bp → 1.0230, **150bp → 1.0282**, 200bp → 1.0166, 300bp → 0.9992.
The plateau 80–200bp is wide; 150bp chosen in the middle.

Buy size (THR=150bp): 40% → 1.0282, 60% → 1.0148. (At THR=40bp:
20% → 0.9676, 40% → 0.9642, 60% → 0.9648, 100% → 0.9616.)

Fast/slow (THR=150bp, BUY=40%): (6,24) → 1.0276, (8,24) → 1.0228,
(8,32) → 1.0282, (8,48) → 1.0263, (12,48) → 1.0085.

Guard: 100bp → 0.9771, 200bp → 0.9642 (both cut the rally's pullbacks
short); 400bp and off → identical on this window (guard never fires
below 4% equity drawdown). 400bp kept as final-window protection.

Stop/trail: 150/200bp → 0.9549, 250/300bp → 0.9642 (at THR=40bp),
400/500bp and off → same as 250/300bp on this window. Kept as safety
nets for a fast final-window crash.

## Protocol / determinism checks

- Same input fed twice → byte-identical stdout; exit code 0; zero
  bytes on stderr.
- Malformed lines (not JSON, empty line, non-numeric price) → answered
  `{"action":"hold"}`, bot stays in lockstep.
- Every decision line is valid JSON, one line per input line, `pct`
  always a whole number 20–100; no output after stdin closes.
- Runtime for the full 288-step window: well under 1s (limit is 300s
  wall for the whole run; memory trivially under 512 MB).

## Caveats

- One practice window only (288 steps, 3 assets). Parameters were
  chosen on a plateau, not a peak, and verified on synthetic regimes
  (flat / rally / bear / crash), but the final window (11–14 Dec 2026)
  is unseen data recorded after entries close — past-window numbers do
  not guarantee final-window placement.
- The simulator's high/low are max/min of open/close; the real harness
  widens them, but the bot never uses high/low (fills and marks use
  open/close only), so this cannot change the result.
