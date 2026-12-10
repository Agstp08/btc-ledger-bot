# TRANSCRIPT.md — #T20 make.fun BTC Ledger bot

Worker run: 2026-12-10 (cron `rumi-github-task-check` worker for issue
Agstp08/muse-app-builder#21). All free; no wallet created, no payment,
no submit to make.fun (submit is by Muse via @agstp08 before the
deadline 11 Dec 2026 19:00 WIB).

## 1. Kit verification

- `kit-bundle.tgz` sha256:
  `d0ac8ab8468b8a04b11351bbea6a1c8ce23664a3f77b2422686b60f6ed498ec2`
  (8,941,175 bytes).
- Extracted with `tar xzf kit-bundle.tgz -C kit` → 17 files under
  `kit/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kit/`.
- Verified every file's sha256 against `kit.json` manifest: **17 OK,
  0 mismatch, 0 missing.**
- ⚠️ Discrepancy noted: `kit.json`'s `bundle_sha256` field is
  `d3525b29…eeb7f`, which does **not** match the downloaded tarball's
  `d0ac8ab8…98ec2`. The per-file manifest hashes all match, so the
  contents are verified; only the bundle-level field disagrees
  (the field covers the canonical competition bundle JSON, not the
  tarball bytes — see RULES.txt "The harness" section).
- Kit contents read: `RULES.txt` (317 lines), `competition.yaml`,
  `dataset/manifest.json`, `protocol.schema.json`, baselines
  `hold/main.ts`, `momentum/main.ts`, `momentum-python/main.py`.
- Key facts learned: only **3 tradable assets** (ETH, SOL, RAY vs BTC)
  despite the "14 assets" title — make.fun records only those four;
  protocol `agent-fun/btc-ledger/v1`, 1 BTC start, 0.3% fee, fills at
  next open, min position 20% of total holdings, score =
  final BTC × (1 − worst drawdown); practice window 1–4 Dec 2026,
  final window 11–14 Dec 2026 (recorded after entries close);
  entry needs ≥ 1 filled trade to be prize-eligible.

## 2. Data exploration

- Converted raw candles (USD-scaled o/h/l/c) to pBTC ratios
  (`asset USD / BTC USD × 10¹²`, integer math) — 288 steps each.
- Window character: flat/choppy steps 0–191, then a rally in steps
  192–287 (ETH +9.6%, SOL +9.4%, RAY +13.2% vs BTC). Whole window:
  ETH +9.51%, SOL +7.08%, RAY +9.86%.
- First attempt at the loader hit a `MemoryError`: raw prices are JSON
  strings, so `str * 10**12` repeated the string. Fixed with `int()`.

## 3. Simulator + baselines

- Wrote `work/sim.py` + `work/loader.py`: a faithful replay of the
  harness rules (integer pBTC math, fills, fees, final liquidation,
  drawdown, score), driving the bot as a subprocess over stdio.
- Verified: hold baseline → final 1.0000 BTC, DD 0%, score 1.0000,
  0 trades. Kit momentum baseline → final 0.7880, DD 21.20%,
  score 0.6209, 440 trades, fees 0.2324 BTC. The naive momentum
  baseline loses badly to churn — the design target became "few,
  high-conviction trades".

## 4. Bot + tuning

- Wrote `main.py` (stdlib only): SMA(8) vs SMA(32) crossover with a
  hysteresis band, 40% buys, 100% exits on trend flip / 2.5% stop /
  3.0% trailing stop, own-ledger equity drawdown guard (4%, 24-step
  cooldown, peak reset).
- Swept FAST/SLOW/THR/BUY/STOP/TRAIL/GUARD (18 + 40 configs). Chosen
  defaults sit on a wide plateau (THR 80–200bp → score 1.017–1.028),
  not a peak.
- Fixed a design flaw found in review: the first guard version latched
  forever (while 100% in BTC, equity cannot recover toward an old
  peak). Changed to a 24-step cooldown with peak reset.
- Robustness: flat half 0.9964 / 0.86% DD; rally half 1.0569;
  inverted (bear) 1.0000 / 0 trades; time-reversed 1.0000 / 0 trades;
  crash stress (rally then −0.5%/step × 48) 1.0087 / 4.33% DD.
- Determinism: same input twice → byte-identical output, rc 0,
  no stderr; malformed lines → hold.

## 5. Deliverables in this folder

- `main.py`, `test_bot.py` (deliverable simulator + runner),
  `README.md`, `STRATEGY.md`, `TEST_REPORT.md`, `TRANSCRIPT.md`,
  `LICENSE` (MIT).
- `test_bot.py` final run: bot final **1.0479 BTC**, maxDD **1.88%**,
  score **1.0282**, 7 trades, fees 0.0078 BTC, 0 rejected — **PASS**
  (beats hold). Baseline momentum in the same run: 0.7880 / 21.20% /
  0.6209 / 440 trades.
- `work/` holds the dev scratch (loader/sim/sweeps); `kit/` holds the
  unpacked make.fun kit (not pushed to the repo, dataset excluded).

## 6. GitHub repo (PAT helper, no system connector)

- Created public repo `Agstp08/btc-ledger-bot` via
  `python3 ~/workspace/custom-connectors/custom.github/bin/github.py`
  (see `create_repo.py`, same pattern as #T17).
- Pushed to branch `dev`: main.py, test_bot.py, README.md,
  STRATEGY.md, TEST_REPORT.md, TRANSCRIPT.md, LICENSE.
- Final commit SHA: (filled in §8 below).

## 7. Drive bundle

- `btc-ledger-T20-bundle.zip` uploaded to Google Drive folder
  02_Siap_Posting / Agen_Muse_Hub (folder id
  `1LnBgcRHHpRkUW8c6pGjexWbYzCekZu32`), permission Anyone with the
  link can view, webViewLink verified via `drive files get`.
- File id / link: (filled in §8 below).

## 8. Handover values

- Repo: https://github.com/Agstp08/btc-ledger-bot (public, id 1491124138)
- Branch: dev — content push commit:
  `29cde317f30737f0b87966fb640547a27201ba97` (7 files verified via
  branch + recursive tree; a later commit only updates this
  TRANSCRIPT.md §8, final dev head is in the parent handover report)
- Drive bundle: https://drive.google.com/file/d/1luzZOf1uegAE_J0NC_QNcd5-s3zvL5fZ/view?usp=drivesdk
  (file id `1luzZOf1uegAE_J0NC_QNcd5-s3zvL5fZ`, 18,296 bytes, parent
  Agen_Muse_Hub `1LnBgcRHHpRkUW8c6pGjexWbYzCekZu32`, Anyone with the
  link can view, verified via `drive files get`)

## 9. NOT done (parent's job)

- No comment on issue #21, no issue close, no Telegram notification.
- No submit to make.fun (Muse via @agstp08, before 11 Dec 19:00 WIB).
- No wallet created, no payment made.
