"""BTC Ledger bot: slow EMA trend filter, fee-aware, drawdown-capped.

Protocol: one JSON candle line in (ETH/SOL/RAY quoted in BTC, pBTC integer
strings), exactly one JSON decision line out, flushed per line.

Strategy (backtested on the practice window, 3,312-config grid + mirror /
reverse stress; see STRATEGY.md):
- Per asset, spread = EMA5(close)/EMA16(close) - 1, EMAs seeded at the first
  close, k = 2/(span+1). Signal valid after >= 16 closes for that asset.
- Entry: spread > +1.00%, asset not held, no pending order for it, fewer
  than 2 positions+pending buys, and the 50% spend fits the tracked BTC
  balance minus pending buy spends. Buy pct=50.
- Exit (sell pct=100) when any of: spread < -0.30%; close below 95% of the
  peak close since entry fill (trailing 5%); close below 97% of the entry
  fill price (stop-loss 3%).
- Eligibility fallback: from step 280 (0-indexed from the first line's
  timestamp), if no trade has filled yet and nothing is held or pending,
  buy pct=20 of the asset with the highest spread (ties: ETH, SOL, RAY),
  repeated each step until a fill is confirmed. A zero-trade entry ranks
  below every traded entry and takes no prize, so this insurance premium
  is paid only in a flat/down final.
- Otherwise hold. No take-profit, cooldown, volume or high/low use.

Ledger mirrors the grader: orders decided on a line fill at the next
candle's open for that asset (confirmed when its next line is exactly one
step later; a later line means the order was rejected, no candle). Buy
qty = spend * 0.997 / fill open, balance -= spend. Sell 100% closes the
whole position, balance += qty * fill open * 0.997. Prices are pBTC
integers; float ratios are exact enough (relative error < 1e-9).
"""

import json
import sys

STEP_MS = 15 * 60_000
FAST, SLOW = 5, 16
KF, KS = 2.0 / (FAST + 1), 2.0 / (SLOW + 1)
ENTRY_SPREAD = 0.0100
EXIT_SPREAD = -0.0030
TRAIL = 0.05
STOP = 0.03
BUY_PCT = 50
MAX_POS = 2
FALLBACK_STEP = 280
FALLBACK_PCT = 20
FEE_KEEP = 0.997
ORDER = ("ETH", "SOL", "RAY")
HOLD = {"action": "hold"}


class Asset:
    __slots__ = ("ema_f", "ema_s", "n", "qty", "fill_price", "peak",
                 "pending", "last_close")

    def __init__(self):
        self.ema_f = None
        self.ema_s = None
        self.n = 0
        self.qty = 0.0          # units of asset held (BTC-value / price)
        self.fill_price = None  # open price (pBTC) of the entry fill
        self.peak = None        # peak close since entry fill
        self.pending = None     # (side, t_decided, spend_btc)
        self.last_close = None

    def spread(self):
        if self.n < SLOW or not self.ema_s:
            return None
        return self.ema_f / self.ema_s - 1.0


assets = {}
balance = 1.0          # BTC
t0 = None              # timestamp of the first line seen
trades_filled = 0


def equity():
    e = balance
    for a in assets.values():
        if a.qty > 0 and a.last_close:
            e += a.qty * a.last_close
    return e


def pending_buy_spend():
    return sum(a.pending[2] for a in assets.values()
               if a.pending and a.pending[0] == "buy")


def open_count():
    return sum(1 for a in assets.values()
               if a.qty > 0 or (a.pending and a.pending[0] == "buy"))


def decide(line):
    global balance, t0, trades_filled
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset, t = c.get("asset"), c.get("t")
    open_s, close_s = c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return HOLD
    for s in (open_s, close_s):
        if not (isinstance(s, str) and s.isascii() and s.isdigit()
                and len(s) <= 20):
            return HOLD
    o, k = float(open_s), float(close_s)
    if o <= 0 or k <= 0:
        return HOLD
    if t0 is None:
        t0 = t
    a = assets.setdefault(asset, Asset())

    # Confirm / reject the pending order: it filled at this candle's open
    # only when this line is exactly the next step.
    if a.pending is not None:
        side, t_dec, spend = a.pending
        if t == t_dec + STEP_MS:
            if side == "buy":
                a.qty += spend * FEE_KEEP / o
                balance -= spend
                a.fill_price = o
                a.peak = max(o, k)
            else:
                balance += a.qty * o * FEE_KEEP
                a.qty = 0.0
                a.fill_price = None
                a.peak = None
            trades_filled += 1
        a.pending = None

    # Update EMAs with this close.
    if a.ema_f is None:
        a.ema_f = a.ema_s = k
    else:
        a.ema_f += KF * (k - a.ema_f)
        a.ema_s += KS * (k - a.ema_s)
    a.n += 1
    a.last_close = k
    if a.qty > 0 and a.peak is not None and k > a.peak:
        a.peak = k

    spread = a.spread()

    # Exit first: a held asset with no pending order.
    if a.qty > 0 and a.pending is None:
        if ((spread is not None and spread < EXIT_SPREAD)
                or (a.peak and k < a.peak * (1.0 - TRAIL))
                or (a.fill_price and k < a.fill_price * (1.0 - STOP))):
            a.pending = ("sell", t, 0.0)
            return {"action": "sell", "pct": 100}
        return HOLD

    if a.pending is not None:
        return HOLD

    # Entry.
    if (spread is not None and spread > ENTRY_SPREAD
            and open_count() < MAX_POS):
        spend = equity() * BUY_PCT / 100.0
        if spend <= balance - pending_buy_spend() + 1e-12:
            a.pending = ("buy", t, spend)
            return {"action": "buy", "pct": BUY_PCT}
        return HOLD

    # Eligibility fallback near the end of the 288-step window.
    step = (t - t0) // STEP_MS
    if (step >= FALLBACK_STEP and trades_filled == 0
            and open_count() == 0
            and all(x.pending is None for x in assets.values())):
        best, best_spread = None, None
        for name in ORDER:
            x = assets.get(name)
            if x is None:
                continue
            s = x.spread()
            if s is not None and (best_spread is None or s > best_spread):
                best, best_spread = name, s
        if best == asset:
            spend = equity() * FALLBACK_PCT / 100.0
            if spend <= balance - pending_buy_spend() + 1e-12:
                a.pending = ("buy", t, spend)
                return {"action": "buy", "pct": FALLBACK_PCT}
    return HOLD


def main():
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
