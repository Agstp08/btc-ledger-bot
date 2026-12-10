# BTC Ledger Bot — make.fun #T20

Paper-trading bot for the make.fun bounty
**"BTC Ledger — Trade 14 Assets, Keep the Most"**
(`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`).

Entry: this repository + commit SHA. Submit is done by the entrant
(Muse via @agstp08) before the deadline **11 Dec 2026 19:00 WIB**;
nothing in this repo trades for real, creates a wallet, or pays anything.

## What it is

A Python 3.13, standard-library-only bot speaking the
`agent-fun/btc-ledger/v1` protocol: it reads one JSON candle line per
asset per 15-minute step on stdin (ETH, SOL, RAY quoted in BTC, prices as
integer strings in pBTC) and answers exactly one JSON decision per line —
`{"action":"hold"}`, `{"action":"buy","pct":N}` or
`{"action":"sell","pct":N}` (N whole, 20–100) — then exits when stdin
closes. Fully deterministic: no randomness, clock, network, or files.

> Note on the "14 assets": the bounty brief says 14, but make.fun only
> records 4 of them (BTC, ETH, SOL, RAY — see `RULES.txt` in the kit).
> The bot therefore trades ETH, SOL and RAY against BTC. It handles any
> asset the harness sends, in the order it sends them.

## Strategy

Slow trend-following on each asset's BTC ratio, with a drawdown guard
(full detail in [STRATEGY.md](STRATEGY.md)):

- **Entry:** buy 40% of total holdings when the 8-candle SMA is above the
  32-candle SMA by more than 1.5% (hysteresis band), and only then.
- **Exit:** sell 100% when the fast SMA falls 1.5% below the slow SMA,
  when price drops 2.5% below entry, or gives back 3.0% from its best
  close since entry.
- **Drawdown guard:** the bot tracks its own equity (BTC balance +
  positions at latest closes, exactly like the harness). If equity falls
  4% below its peak it sells everything and pauses new buys for 24 steps
  (6h), then re-arms with the peak reset.
- **Why few trades:** each round trip costs 0.6% in fees, and the score
  is `final BTC × (1 − worst drawdown)`, so shallow drawdown matters as
  much as the final balance. The bot makes 7 trades in the whole 72h
  practice window; the kit momentum baseline makes 440.

## Run it

```bash
python3 main.py            # speaks the protocol on stdin/stdout
python3 test_bot.py        # backtest on the kit practice dataset
python3 test_bot.py --baseline path/to/baselines/momentum-python/main.py
```

`test_bot.py` needs the kit dataset (not shipped in this repo):
`--kit-dir` points at the unpacked make.fun kit (default is the dev
path used while building this entry).

## Backtest (practice window, 1–4 Dec 2026, 288 × 15-min candles)

| Bot | Final BTC | Max drawdown | Score | Trades | Fees |
|-----|-----------|--------------|-------|--------|------|
| **This bot** | **1.0479** | **1.88%** | **1.0282** | 7 | 0.0078 BTC |
| Momentum baseline (kit) | 0.7880 | 21.20% | 0.6209 | 440 | 0.2324 BTC |
| Hold baseline (kit) | 1.0000 | 0.00% | 1.0000 | 0 | 0 BTC |

Full numbers, robustness checks (flat half, rally half, inverted bear
market, time-reversed data, crash stress) and the parameter sweep are in
[TEST_REPORT.md](TEST_REPORT.md). Steps to reproduce are in
[TRANSCRIPT.md](TRANSCRIPT.md).

## Files

- `main.py` — the bot (entrypoint, `python3 -P -s main.py` per the kit)
- `test_bot.py` — faithful local simulator + backtest runner
- `README.md`, `STRATEGY.md`, `TEST_REPORT.md`, `TRANSCRIPT.md`
- `LICENSE` — MIT

## License

MIT — see [LICENSE](LICENSE).
