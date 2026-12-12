# BTC Ledger Strategy

A Python trading strategy built for the make.fun competition "BTC Ledger: Trade 3 Assets, Keep the Most BTC" (free entry, $50 prize pool, closed 11 December 2026).

## Approach

- EMA 5/16 spread signal on BTC: enter when the spread exceeds 1%, sized at 50% with at most 2 concurrent positions.
- Exits on spread reversal below -0.3%, a 5% trailing stop, or a 3% stop loss.
- Fallback rule (step 280, 20% size) so the strategy still participates if no strong signal appears.

The parameters came from a local backtest sweep of 3,312 configurations against the competition's practice dataset.

## Local results (practice data)

- Full practice run: final equity multiple 1.0391, max drawdown 2.28%, 2 trades, 0 rejected orders.
- Mirror/reverse sanity checks: 0.9951 / 1.0015 — the edge is thin and regime-dependent, reported as measured.

## Honest status

Submitted on make.fun and graded `finished` with no errors. Final competition placement was still pending when this repository was published; no prize is claimed here.

## Files

- `main.py` — the strategy entrypoint.
- `STRATEGY.md` — strategy notes.
- `LICENSE` — MIT.
