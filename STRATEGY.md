# Strategy — BTC Ledger

Trade ETH, SOL and RAY against BTC over 288 fifteen-minute candles.
Score is final BTC × (1 − worst drawdown), with a 0.3% fee per trade and a
20% minimum trade size, so the round-trip fee hurdle is ~0.60% — larger
than a typical 15-minute ratio move (practice volatility 0.31–0.46% per
candle). Churning is fatal: the kit's per-candle momentum baseline makes
440 practice trades and scores 0.621. This bot therefore trades rarely,
only on a confirmed strong trend, and otherwise sits in BTC.

## Signal

Per asset: `spread = EMA5(close) / EMA16(close) − 1`, EMAs seeded at the
first close with k = 2/(span+1), valid after 16 closes. Volume is always
zero and high/low are never used as fill prices.

## Entry

Buy 50% of total holdings when spread > +1.00%, the asset is not held,
no order for it is pending, fewer than two positions/pending buys are
open, and the spend fits the tracked BTC balance minus pending buy
spends (so no buy is sent that the replay would reject for funds).
50% is the largest size that still funds a second position; 55% was
tested and starves position two.

## Exit

Sell 100% when any of: spread < −0.30%; close falls 5% below the peak
close since entry (trailing stop); close falls 3% below the entry fill
price (stop-loss). The trailing/stop overlays never triggered in
practice or stress tests — they are tail insurance, because the score
punishes drawdown multiplicatively. No take-profit: tested take-profits
only added fee churn.

## Eligibility fallback

An entry with zero filled trades ranks below every traded entry and
takes no prize. From step 280 of 288, if nothing has filled and nothing
is held or pending, buy 20% of the asset with the highest EMA spread
(ties: ETH, SOL, RAY), repeated each step until a fill confirms. The
premium (mirror-stress score 0.9951 vs 1.0000 for pure hold) is paid
only in a flat/down final where the trend signal never fired.

## Evidence (practice window + stress, own simulator mirroring grader rules)

Chosen from a 3,312-config grid ranked by geometric-mean score across
three cold-start 96-step blocks, plus mirror (ratio moves inverted) and
reverse-time stress — not by best single-block score. Recommended
config: blocks [1.0000, 1.0000, 1.0391], full practice score 1.0391
(final 1.0633, max drawdown 2.28%, 2 trades: buy 50% RAY step 231, buy
50% SOL step 233, hold to the end), mirror 0.9951, reverse 1.0015.
Neighbouring parameters (slow span 12–24, threshold 0.9–1.2%) stay on a
plateau; threshold 0.8% already false-enters in flat blocks, which is
why the entry bar sits at 1.00%.

## Honest risk

Practice is one 3-day regime (alts +7–10% vs BTC, almost all in the last
72 steps). This bot wins in a strong alt-vs-BTC uptrend and roughly ties
hold (minus the fallback premium) in flat/down regimes. If alts rise
slowly without the EMA spread ever exceeding 1%, it enters late or not
at all and aggressive buy-hold wins. That is the accepted price of
fee/drawdown control with one trend episode as evidence.
