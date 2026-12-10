#!/usr/bin/env python3
# BTC Ledger bot — agent-fun/btc-ledger/v1 (make.fun #T20)
# Python 3.13, standard library only, fully deterministic (no randomness,
# no clock, no network). One JSON decision per harness line on stdin.
#
# Strategy: slow trend-following on each asset's BTC ratio with a drawdown
# guard. Per asset it keeps the close history, compares a fast SMA against a
# slow SMA with a hysteresis band, and only trades when the trend is clear:
#   * buy  BUY_PCT% of total holdings when fast SMA > slow SMA * (1 + THR)
#     and the asset is not held, volatility is not extreme, and the
#     drawdown guard is not active;
#   * sell 100% when the trend flips (fast < slow * (1 - THR)), when the
#     price falls STOP below the entry close, or when it gives back TRAIL
#     from the best close since entry;
#   * drawdown guard: the bot tracks its own equity (BTC balance + positions
#     at latest closes, exactly like the harness ledger). If equity falls 4%
#     below its peak it sells every position and pauses new buys for 24 steps
#     (6h); the peak then resets to current equity so the guard re-arms
#     instead of latching forever (while 100% in BTC equity cannot climb
#     back toward an old peak).
# Trades are deliberately few: each round trip costs 0.6% in fees, and the
# score is final BTC x (1 - worst drawdown), so shallow drawdown matters as
# much as the final balance.
#
# Protocol notes (RULES.txt):
#   - In:  {"asset","t","open","high","low","close","volume"} per line,
#     prices are integer strings in pBTC; volume always "0".
#   - Out: exactly one of {"action":"hold"} / {"action":"buy","pct":N} /
#     {"action":"sell","pct":N}, N a whole number 20..100.
#   - An order fills at the asset's NEXT candle open with a 0.3% fee; an
#     order on the last step never fills. A buy is rejected when its spend
#     exceeds the BTC balance minus pending buys.
#   - The bot must answer every line and exit when stdin closes.
#
# Parameters are module constants so they can be tuned (see TEST_REPORT.md);
# the graded run uses the defaults below.

import json
import os
import sys

STEP_MS = 15 * 60_000
FEE_NUM, FEE_DEN = 9970, 10000

# --- strategy parameters (defaults = chosen after backtest sweep) ---
FAST = int(os.environ.get("BOT_FAST", "8"))        # fast SMA length (candles)
SLOW = int(os.environ.get("BOT_SLOW", "32"))       # slow SMA length (candles)
THR_BP = int(os.environ.get("BOT_THR_BP", "150"))  # hysteresis band, basis points
BUY_PCT = int(os.environ.get("BOT_BUY_PCT", "40")) # % of total holdings per buy
STOP_BP = int(os.environ.get("BOT_STOP_BP", "250"))  # stop vs entry close, bp
TRAIL_BP = int(os.environ.get("BOT_TRAIL_BP", "300"))  # trailing give-back, bp
GUARD_BP = int(os.environ.get("BOT_GUARD_BP", "400"))  # equity drawdown guard, bp
GUARD_COOLDOWN = int(os.environ.get("BOT_GUARD_COOLDOWN", "24"))  # steps to pause buys after guard fires
VOL_BP = int(os.environ.get("BOT_VOL_BP", "0"))    # max mean |1-step ret| bp for new buys (0 = off)

HOLD = {"action": "hold"}


class AssetView:
    __slots__ = ("closes", "held", "pending", "entry", "best", "last_close")

    def __init__(self):
        self.closes = []      # close prices (pBTC ints), oldest first
        self.held = False     # position open (after pending fills resolved)
        self.pending = None   # ("buy"/"sell", t_decided, spend_or_qty)
        self.entry = 0        # close at entry (for stop)
        self.best = 0         # best close since entry (for trailing stop)
        self.last_close = 0


class Bot:
    def __init__(self):
        self.views = {}
        # Own ledger, mirroring the harness exactly (integer pBTC math).
        self.balance = 10**12
        self.pos = {}         # asset -> qty in 1e-12 units
        self.peak_equity = 10**12
        self.guard_until = -1  # step index until which new buys are paused
        self.step = -1

    def equity(self):
        e = self.balance
        for a, q in self.pos.items():
            if q:
                e += q * self.views[a].last_close // 10**12
        return e

    def resolve_pending(self, asset, t, open_):
        """A pending order decided on this asset's previous line filled at
        this candle's open iff this is the very next step."""
        v = self.views[asset]
        p = v.pending
        v.pending = None
        if p is None or t != p[1] + STEP_MS:
            return  # rejected (no candle next step) or never filled
        side, _td, amount = p
        if side == "buy":
            spend = amount
            net = spend * FEE_NUM // FEE_DEN
            qty = net * 10**12 // open_
            if qty > 0:
                self.balance -= spend
                self.pos[asset] = self.pos.get(asset, 0) + qty
                v.held = True
                v.entry = v.last_close
                v.best = v.last_close
        else:
            qty = amount
            proceeds = qty * open_ // 10**12 * FEE_NUM // FEE_DEN
            self.pos[asset] = self.pos.get(asset, 0) - qty
            self.balance += proceeds
            if self.pos[asset] <= 0:
                self.pos[asset] = 0
                v.held = False

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        open_, close = c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        v = self.views.setdefault(asset, AssetView())
        v.last_close = k
        self.resolve_pending(asset, t, o)
        v.closes.append(k)
        if asset == "ETH":
            self.step += 1

        # --- drawdown guard on own equity ---
        # If equity falls GUARD_BP below its peak, sell every position and
        # pause new buys for GUARD_COOLDOWN steps; the peak then resets to
        # current equity so the guard can re-arm instead of latching forever
        # (while 100% in BTC equity cannot recover toward an old peak).
        e = self.equity()
        if e > self.peak_equity:
            self.peak_equity = e
        guard_active = self.step <= self.guard_until
        if e * 10000 < self.peak_equity * (10000 - GUARD_BP):
            self.guard_until = self.step + GUARD_COOLDOWN
            self.peak_equity = e
            guard_active = True
            if v.held:
                v.pending = ("sell", t, self.pos.get(asset, 0))
                return {"action": "sell", "pct": 100}

        if len(v.closes) < SLOW:
            return HOLD  # warm-up: not enough history for the slow SMA

        fast = sum(v.closes[-FAST:]) // FAST
        slow = sum(v.closes[-SLOW:]) // SLOW
        # fast > slow*(1+thr)  <=>  fast*10000 > slow*(10000+THR_BP)
        bull = fast * 10000 > slow * (10000 + THR_BP)
        bear = fast * 10000 < slow * (10000 - THR_BP)

        if v.held:
            if v.best < k:
                v.best = k
            stop_hit = k * 10000 < v.entry * (10000 - STOP_BP)
            trail_hit = k * 10000 < v.best * (10000 - TRAIL_BP)
            if bear or stop_hit or trail_hit:
                v.pending = ("sell", t, self.pos.get(asset, 0))
                return {"action": "sell", "pct": 100}
            return HOLD

        if guard_active:
            return HOLD
        if not bull:
            return HOLD
        if VOL_BP:
            n = min(12, len(v.closes) - 1)
            vol = sum(abs(v.closes[i] - v.closes[i - 1]) * 10000 // v.closes[i - 1]
                      for i in range(len(v.closes) - n, len(v.closes))) // n
            if vol > VOL_BP:
                return HOLD
        # Buy sizing: spend is capped by free BTC balance minus pending buys.
        pending_spend = 0
        for a2, v2 in self.views.items():
            if v2.pending is not None and v2.pending[0] == "buy":
                pending_spend += v2.pending[2]
        spend = e * BUY_PCT // 100
        if spend > self.balance - pending_spend:
            spend = self.balance - pending_spend
        if spend <= 0:
            return HOLD
        # Recompute pct from the capped spend (still 20..100, else hold).
        pct = spend * 100 // e
        if pct < 20:
            return HOLD
        v.pending = ("buy", t, spend)
        return {"action": "buy", "pct": pct}


def main():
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


if __name__ == "__main__":
    main()
