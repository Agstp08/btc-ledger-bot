#!/usr/bin/env python3
"""Backtest for the BTC Ledger bot (agent-fun/btc-ledger/v1).

Runs main.py as a subprocess over stdio exactly like the make.fun harness
(one JSON candle line per asset per 15-minute step, prices in pBTC) and
replays the kit's practice dataset with the harness's own rules:
  - 1 BTC start, 0.3% fee per fill, fills at the next candle open
  - positions valued at latest close; final liquidation at latest close
  - score = final BTC x (1 - worst drawdown)

Usage:
  python3 test_bot.py [--kit-dir DIR] [--bot CMD...]
Default kit dir is the make.fun kit unpacked next to this repo's parent
(~/workspace/T20-btc-ledger/kit/...); the dataset is NOT shipped in the
repo, it comes from the competition kit. Also runs the kit's momentum
baseline for comparison when --baseline PATH is given.

Stdlib only. Exits 0 when the bot beats the hold baseline (score > 1.0).
"""
import argparse
import gzip
import json
import os
import subprocess
import sys

ASSETS = ["ETH", "SOL", "RAY"]
START_PBTC = 10**12
FEE_NUM, FEE_DEN = 9970, 10000


def load_ratios(candles_dir):
    def load_raw(asset):
        rows = []
        with gzip.open(os.path.join(candles_dir, asset + ".ndjson.gz"), "rt") as f:
            for line in f:
                rows.append(json.loads(line))
        return rows

    btc = {r["t"]: r for r in load_raw("BTC")}
    out = {}
    for a in ASSETS:
        rows = []
        for r in load_raw(a):
            b = btc[r["t"]]
            rows.append((r["t"],
                         int(r["o"]) * 10**12 // int(b["o"]),
                         int(r["c"]) * 10**12 // int(b["c"])))
        out[a] = rows
    return out


def value(qty, price):
    return qty * price // 10**12


class Sim:
    def __init__(self, data):
        self.data = data
        self.balance = START_PBTC
        self.pos = {a: 0 for a in ASSETS}
        self.latest_close = {a: None for a in ASSETS}
        self.pending = []
        self.trades = 0
        self.fees = 0
        self.rejected = 0
        self.equity = [START_PBTC]

    def total(self):
        e = self.balance
        for a in ASSETS:
            if self.pos[a]:
                e += value(self.pos[a], self.latest_close[a])
        return e

    def decide(self, asset, decision):
        act = decision.get("action")
        if act not in ("buy", "sell"):
            return
        pct = decision.get("pct")
        if type(pct) is not int or not (20 <= pct <= 100):
            self.rejected += 1
            return
        E = self.total()
        if act == "buy":
            spend = E * pct // 100
            pending_spend = sum(p[2] for p in self.pending if p[1] == "buy")
            if spend > self.balance - pending_spend:
                self.rejected += 1
                return
            self.pending.append((asset, "buy", spend))
        else:
            if self.pos[asset] == 0:
                self.rejected += 1
                return
            amt = (E * pct // 100) * 10**12 // self.latest_close[asset]
            if amt <= 0:
                self.rejected += 1
                return
            self.pending.append((asset, "sell", min(amt, self.pos[asset])))

    def fill_pending(self, step):
        for asset, side, amount in self.pending:
            o = self.data[asset][step][1]
            if side == "buy":
                net = amount * FEE_NUM // FEE_DEN
                qty = net * 10**12 // o
                if qty <= 0:
                    self.rejected += 1
                    continue
                self.balance -= amount
                self.pos[asset] += qty
                self.fees += amount - net
                self.trades += 1
            else:
                proceeds = value(amount, o) * FEE_NUM // FEE_DEN
                self.pos[asset] -= amount
                self.balance += proceeds
                self.fees += value(amount, o) - proceeds
                self.trades += 1
        self.pending = []

    def run(self, bot_cmd, env=None):
        proc = subprocess.Popen(bot_cmd, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True,
                                bufsize=1, env=env)
        n = len(self.data["ETH"])
        try:
            for step in range(n):
                self.fill_pending(step)
                for asset in ASSETS:
                    t, o, c = self.data[asset][step]
                    self.latest_close[asset] = c
                    line = json.dumps(
                        {"asset": asset, "t": t, "open": str(o),
                         "high": str(max(o, c)), "low": str(min(o, c)),
                         "close": str(c), "volume": "0"},
                        separators=(",", ":"))
                    proc.stdin.write(line + "\n")
                    proc.stdin.flush()
                    ans = proc.stdout.readline()
                    if not ans:
                        raise RuntimeError("bot exited early at step %d" % step)
                    try:
                        dec = json.loads(ans)
                    except ValueError:
                        dec = {"action": "hold"}
                    if not isinstance(dec, dict):
                        dec = {"action": "hold"}
                    self.decide(asset, dec)
                self.equity.append(self.total())
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            proc.wait(timeout=10)
        F = self.balance
        for a in ASSETS:
            if self.pos[a]:
                F += value(self.pos[a], self.latest_close[a]) * FEE_NUM // FEE_DEN
        curve = self.equity + [F]
        peak = curve[0]
        worst = 0.0
        for e in curve:
            peak = max(peak, e)
            worst = max(worst, (peak - e) / peak)
        return {"final_btc": F / 1e12, "max_drawdown_pct": worst * 100,
                "score_btc": F * (1 - worst) / 1e12,
                "trades": self.trades, "fees_btc": self.fees / 1e12,
                "rejected": self.rejected}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit-dir", default=os.path.expanduser(
        "~/workspace/T20-btc-ledger/kit/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kit"))
    ap.add_argument("--bot", nargs="+", default=[sys.executable, "main.py"])
    ap.add_argument("--baseline", default=None,
                    help="path to a baseline bot to compare (e.g. kit momentum main.py)")
    args = ap.parse_args()
    data = load_ratios(os.path.join(args.kit_dir, "dataset", "candles"))
    print("dataset: %d steps, assets %s" % (len(data["ETH"]), ", ".join(ASSETS)))
    res = Sim(data).run(args.bot)
    print("bot      : final=%.4f BTC  maxDD=%.2f%%  score=%.4f  trades=%d  fees=%.4f BTC  rejected=%d"
          % (res["final_btc"], res["max_drawdown_pct"], res["score_btc"],
             res["trades"], res["fees_btc"], res["rejected"]))
    if args.baseline:
        b = Sim(data).run([sys.executable, args.baseline])
        print("baseline : final=%.4f BTC  maxDD=%.2f%%  score=%.4f  trades=%d  fees=%.4f BTC  rejected=%d"
              % (b["final_btc"], b["max_drawdown_pct"], b["score_btc"],
                 b["trades"], b["fees_btc"], b["rejected"]))
    print("hold     : final=1.0000 BTC  maxDD=0.00%%  score=1.0000  trades=0")
    ok = res["score_btc"] > 1.0 and res["final_btc"] > 1.0
    print("PASS" if ok else "FAIL", "- bot beats hold baseline" if ok
          else "- bot does NOT beat hold baseline")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
