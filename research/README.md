# Strategy-discovery research

How the `dip_buy` strategy was found, how much to trust it, and why a dozen older
strategies were retired. Everything here is reproducible:

```bash
PYTHONPATH=. python research/fetch_bars.py            # Alpaca daily bars -> research/data/ (git-ignored)
python research/6_final_exam.py                       # any numbered script; see below
```

`engine.py` is a vectorised research simulator (long/short, ATR and percent stops,
take-profit, time stops, volatility-targeted sizing, borrow cost, intrabar stop
fills, warm-up history) plus an evolutionary strategy search. It is **research
code**, deliberately separate from the app. The app engine
(`app/services/backtester.py`) gained only the pieces the validated strategy
needs: opt-in percent exits that mirror the live position monitor, and warm-up
bars.

## The brief and the first answer: "maximise last-year return"

Asked to evolve strategies that maximise **QBTS's last-year return** (script `1_`):

| | |
|---|---|
| Best in-sample return found | **+386%** (median of 24 seeds: +287%) |
| Same optimizer on **day-shuffled QBTS** (same moves, same drift, no structure) | median **+561%**, up to +1,660% |
| Train on first 9 months → test on last 3 | median test return **−8.6%**, only 32% positive, corr(train, test) = **−0.35** |
| Prior year (QBTS +259%) | most short-biased winners lose |

QBTS fell 69% in the window, so short/flat strategies look brilliant in-sample.
The optimizer finds *more* on pure noise than on the real series: the in-sample
numbers are data mining, not edge. **Nothing validated for QBTS itself.**

## What survived

| Stage | Script | Result |
|---|---|---|
| Train on QBTS+IONQ (2 regimes), test on RGTI+QUBT | `2_`, `3_` | Looked great (+38.6% median) and survived 40 bps costs and ±15% parameter jitter… |
| …then test on 12 volatile stocks from other sectors | `3_` | **Failed** (−5% to −14%, worse than random). RGTI/QUBT just move with QBTS/IONQ — not an independent holdout. |
| Train on 8 diverse stocks, test on 8 different ones | `4_`, `5_` | A short-term **dip-buying** family appears. |
| **Final exam**: 12 stocks no step had touched, 7 candidates frozen beforehand | `6_` | Dip-buy variants **+15.1% / +15.0%** mean per stock-year (98th percentile vs 3,000 random strategies); trend-pullback variants (my earlier favourite, +97% on QBTS) **failed** (−8%). |

Per the final exam the winner is the simple one: `zscore(7-day) < −1.2σ → buy`,
exit when it recovers, close after a few days.

## The strategy as shipped (`app/strategies/dip_buy.py`)

Defaults: 7-day window, buy below −1.2σ, close above −1.0σ, **max hold 7 calendar
days**, **25% stop**, **re-arm 6 bars** (buy a dip only in its first 6 bars since
price last recovered). Long-only, one position per symbol.

Findings that shaped the defaults (`7_`, `8_`, `11_`):

* **Tight stops hurt** (8–15% stops roughly halved returns); a wide 25% stop costs
  ~nothing and caps the tail. Trailing stops added nothing.
* **The max-hold exit only helps if the strategy then sits out the dip** — otherwise
  it re-buys the same falling stock the next morning. Hence `rearm_bars`, chosen
  (with `max_hold_days`) on the *training* stocks only.
* The edge is a broad plateau, not a knife-edge: window 5–10 days → 18–21%, entry
  0.8–1.4σ → 14–23% (research harness).

### Through the app engine, shipped defaults, 2 bps slippage (`10_`, `11_`)

| Set | Mean / stock-year | Median | % windows > 0 | Buy & hold mean | Beat B&H |
|---|---|---|---|---|---|
| Train (8 stocks × 2 yrs) | 34.0% | 34.8% | 81% | 27.5% | 62% |
| Holdout (8 stocks) | 16.6% | 19.3% | 75% | 26.9% | 62% |
| **Final exam (12 untouched)** | **14.1%** | 7.3% | 71% | 7.3% | 50% |
| All 56 windows | 20.5% | 16.6% | 75% | 18.7% | 57% |

Cost sensitivity (all windows, mean): 2 bps 20.5% · 10 bps 16.2% · 20 bps 11.0% ·
30 bps 6.1% · 50 bps −3.0%.

## How much to trust it — read this

* **The edge is modest.** Across all windows it beats buy-and-hold by under 2
  points on the mean and in 57% of windows. Its real property is a *steadier*
  profile: profitable in 75% of stock-years (buy-and-hold: ~50%), median +16.6% vs
  −1.0%.
* **Turnover is high** (~24 trades/yr per stock) and it stops paying at roughly
  **35 bps per fill**. Wide-spread small caps can exceed that.
* **Two years of data, one regime.** It is long-only and buys dips: expect losses
  in a sustained downtrend. It did **not** help on QBTS itself (≈ −9% last year).
* The holdout/final-exam stocks are volatile US growth names; nothing here says it
  works on large-cap indices, other markets, or other eras.
* Strategies start **paused**. Paper-trade first.

## Retired strategies (`9_review_existing_strategies.py`)

Every registered strategy was run through the app's own engines on 28 stocks × 2
years (56 windows; buy-and-hold: mean +18.7%, median −1.0%). Removed:

| Strategy | Why |
|---|---|
| `pairs_trade` | The pair symbol is never used in single-symbol mode — mislabelled. |
| `sector_rotation` | Single-symbol "rotation" is meaningless (median 0 trades); the real version is the `xs_*` family. |
| `market_making` | Synthetic order flow, not a backtest; wiped out the account in 88% of windows (median −100%). |
| `atr_breakout`, `bollinger_squeeze`, `momentum`, `low_volatility`, `multi_factor` | Mean ≤ 5% and beat buy-and-hold in ≤ 50% of windows (`bollinger_squeeze` averaged **0** trades). |
| `short_straddle` | Negative mean; Black-Scholes-modelled, no real option quotes. |
| `xs_long_short`, `xs_regime_momentum` | Lost money in **both** years on the 28-stock basket. |
| `xs_adaptive_accel`, `xs_adaptive_defensive` | Lost in both years and produced identical results (duplicate). |

Kept (not exhaustive): `macd_crossover` (+30%), `supertrend` (+29%),
`donchian_breakout`, `sma_crossover`, `rsi_mean_reversion`, `keltner_breakout`,
`covered_call`, `cash_secured_put`, `pead`, and the profitable `xs_*` strategies.
The review window favours trend-following (both years were strong for momentum
names), so keeping them is not an endorsement of future performance.

Migration `0005` pauses any existing strategy of a retired type; backtest history is
untouched.

## Limitations of the whole exercise

Survivorship (stocks that exist today), a single 2-year sample, IEX-feed volumes,
simple cost/borrow assumptions, and the fact that this README's candidate was
*chosen* by looking at results. The final exam protects against some of that, not
all of it. Treat it as a hypothesis worth paper-trading, not a proven edge.
