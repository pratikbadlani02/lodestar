# Trading-competition study: a US-equity strategy found by backtest

**Question.** If you had to enter a trading competition (long-only US stocks, daily bars, unknown
horizon, ranked on return) and could only prepare by backtesting, what would you trade — and how
much should you trust the backtest?

**Answer in one paragraph.** Concentrated, medium-term momentum: hold the top 3 US stocks by
6-month return, in four staggered weekly sleeves, and go to cash only when the market is below a
*falling* 200-day average. It is shipped as the `xs_trend_momentum` strategy. On universes frozen at
the start of each era (so no later winners leak in) it beat both SPY and an equal-weight basket in
all four eras tested: by a wide margin in three, modestly in 2023-26 (21.8% vs 19.5% for SPY). It
also draws down 41-49% in every era. The headline numbers you get from a sloppier test (60-100% a year) are mostly
hindsight; read the "what inflated the first results" section before trusting any single number.

## How it was done (and the traps on the way)

Assumptions: long-only, daily bars, trades at the next open, 10 bps cost per side (slippage +
commission), no leverage, liquid large-cap US stocks.

1. **Universe.** A hand-picked list of US stocks produced huge momentum results, because it was full
   of names that later won (TSLA, NVDA, SMCI, PLTR...). Replaced by the current S&P 500 (502 names)
   with a **point-in-time liquidity filter**: on each date only the 150 stocks with the highest
   trailing dollar volume are eligible.
2. **Simulator** (`sim.py`): vectorised, decisions at the close, fills at the next open.
   Cross-checked against the app's own `PortfolioBacktestEngine`: same strategy, same universe,
   same decision days agree within **0.1-0.4%** final equity (`7_app_engine_check.py` runs the
   strategy through the app engine).
3. **Search** (`1_search_families.py`): 3,236 configurations over momentum, short-term dip-buying,
   Donchian breakout and trend-pullback families.
4. **Selection without peeking** (`2_walk_forward.py`): for each year 2021-26, pick the best config
   using only earlier data, trade it that year. Momentum is the only family that clearly beat
   equal-weight: the chosen configs compounded +3,500% (2021-26) vs +140% for the equal-weight basket
   and +114% for SPY — but see below, most of that is universe hindsight. Dip-buy (+26% to +85%) and
   Donchian breakout (+73% to +88%) trailed the market; trend-pullback (+254% to +468%) beat it but
   not momentum.
5. **Plateau, not peak.** Lookbacks of 126-252 days all returned ~35-40% a year (equal-weight 18.6%),
   fewer names did better (3: 43%, 5: 38%, 10: 29%, 20: 21%), rebalance frequency barely mattered.
   Trend filters, a blow-off filter, an ensemble of lookbacks and inverse-vol weighting **did not
   help** on either the search or the validation period.

## What inflated the first results

| Check (`3_stress_tests.py`, `4_universe_bias_and_sleeves.py`) | Result |
|---|---|
| Random 5-stock portfolios from the same universe (60 draws) | mean 15%/yr; momentum beat all 60 |
| Delete the 40 best stocks of 2019-26 (hindsight removal) | momentum still 30%/yr vs 14.7% equal-weight |
| Cost per side 10 -> 50 bps | 67.0% -> 61.6%/yr (it trades ~monthly) |
| **Universe rule**: names enter when liquid / re-snapshot every Jan 1 / frozen Jan 2019 | **62-70% / 42-43% / 36-42% a year** (equal-weight 18%) |

So the universe rule alone moves the headline by ~25 points a year. Today's S&P 500 contains
companies that were *added after* surging, so letting names join the pool as they become liquid
borrows from the future. The frozen-universe figures are the ones to believe.

**Start-date luck.** A single monthly book is hostage to the day its cycle starts: shifting the
start by up to 20 days changed one 4-year result from 1.56x to 3.38x. Splitting capital into four
sleeves that re-rank on different weeks narrows that sharply (the spread of final results across
start days fell from 2.0x to 1.2x) at no cost in expected return.

## Out of time (`5_out_of_time_2005_2018.py`)

Everything above was designed on 2019-26 data. The same frozen rules on **2005-2018** (2008 crash,
2009 momentum crash, a different regime): 4-sleeve L126 N5 returned 14-20% a year depending on the
universe rule, vs 10.7% equal-weight, 7.5% SPY and 6.6% random picks. Nearly every lookback/N pair
was at or above equal-weight. The edge is real but much smaller than in the AI-era sample, and
momentum had its classic bad year: 2009 returned -7% to +9% depending on the universe rule while
equal-weight made +45% to +56%; max drawdown
-63% to -68% unfiltered.

## The risk switch (`6_regime_filters.py`)

Six crash filters, L126 N4, annual-snapshot universe:

| filter | 2005-18 | 2019-26 | 2008 | 2009 | 2020 | 2022 |
|---|---|---|---|---|---|---|
| none | 15.8%/yr, dd -66% | 47.6%, dd -45% | -36% | -5% | +176% | -6% |
| SPY < 200d MA | 18.1%, -40% | 28.3%, -40% | -7% | +37% | +97% | -12% |
| **SPY < a *falling* 200d MA** | **21.1%, -39%** | **40.3%, -45%** | -12% | +37% | +118% | -1% |
| death cross | 18.8%, -40% | 31.6%, -45% | -18% | +44% | +82% | -4% |
| SPY 12% / 20% below 1y high | 18.1% / 18.2% | 36.7% / 42.0% | -18% / -29% | | | |

The plain price-below-average switch gives up about half of the 2019-26 return (whipsaws in a bull
market). Requiring the average to be *falling* keeps most of the upside and most of the crash
protection. Six filters were tried, so treat that choice as mildly selected.

## The shipped strategy and its app-engine results

`xs_trend_momentum` (defaults): lookback 126, skip 5 days, top 3 per sleeve, 4 weekly sleeves,
benchmark SPY with the falling-200d switch. Include SPY in the symbol list (it is read, never held),
use `rebalance_days` 5. Run through the app's `PortfolioBacktestEngine`, 10 bps per fill, universe =
the 150 most liquid names on the first day of each era:

| Era | strategy | max DD | equal-weight | SPY |
|---|---|---|---|---|
| 2005-18 | 23.0%/yr | -41% | 11.2% | 7.4% |
| 2019-26 | 35.8% | -44% | 17.9% | 16.5% |
| 2023-26 | 21.8% | -49% | 17.9% | 19.5% |
| 2025-26 | 51.5% | -46% | 17.6% | 13.5% |

`top_n` 3 beat 4 and 5 in every era; lookbacks 63 and 189 gave results of similar size (15.7-37.5%/yr).
Without the switch: 19.8 / 46.6 / 26.3 / 76.0%/yr but a -68% drawdown in 2005-18; with the plain
price-below-200d switch: 19.8 / 26.5 / 14.3 / 12.0%/yr.

## A human-style swing strategy, tested and rejected (`8_swing_leader_validation.py`)

The idea ("swing_leader"): trade like a discretionary swing trader. Only when the market is healthy, pick
leaders (price above the 50d and 200d averages, 200d rising, within 25% of the 52-week high, top 20% by 12-month
return), buy a 3%+ pullback into the 20d EMA (buy-stop above the prior day's high) or a tight-range breakout on
1.5x volume, put a stop 2 ATR below, risk 1% of equity per trade (max 20% per name, 8 names), sell half at +2R,
trail the rest 3 ATR, time-stop after 15 days without 1R, exit if the market filter turns off. It needed an
event-driven simulator (`swing_sim.py`: per-position stops, partial exits, risk sizing; accounting and fill
sanity checks in `9_check_swing_sim.py`), not just a target-weight matrix.

Protocol: about 21 variants were tried on the **development era only** (2019-26, universe frozen at 2019-01-02);
four configs were frozen and run once on the **exam era** (2005-18, frozen at 2005-01-03). Full output:
`swing_leader_results.txt`. 10 bps per side unless noted.

| config (frozen) | dev 2019-26 CAGR | exam 2005-18 CAGR | max DD (dev / exam) |
|---|---|---|---|
| SPY buy-and-hold | 16.3% | 7.5% | -34% / -55% |
| `xs_trend_momentum` (simulator) | 34.6% | 25.6% | -44% / -43% |
| S1 spec: pullback + breakout, 50/200 regime, half at 2R, trail 3 ATR, 15-day time stop | 3.0% | 2.9% | -40% / -35% |
| S2 pullback only, slope regime, same exits | 5.0% | 3.7% | -41% / -27% |
| S3 pullback only, trail only (no partial, no time stop) | 8.6% | 4.8% | -26% / -38% |
| S4 pullback only, hold to the hard 2 ATR stop (no trailing) | 12.7% | 8.6% | -45% / -44% |

What it says:

* **It does not beat SPY in either era**, and `xs_trend_momentum` beats it by 20+ points a year in both.
  The share of rolling 12-month windows that beat SPY was 24-35% (dev) and 28-53% (exam) against 71-73% for
  `xs_trend_momentum`.
* **The entry has no measurable edge.** Replace the setups with random entries (same exits, sizing, regime
  filter, matched trade count, 15 draws): the real run sits inside the random range in every config and era
  (e.g. S2 dev 5.0% vs 3.4% leaders-random / 4.2% any-stock-random; S4 exam 8.6% vs 7.1% / 8.5%). Forward
  returns tell the same story: 10 days after a "leader" signal the average stock gained 0.64%, an
  unfiltered eligible stock 0.73%, a pullback signal 0.94%, a breakout 0.38%.
* **The human-style exits hurt.** Moving from "hold until the stop" (S4) to partial profit-taking, trailing
  and time stops (S1-S3) cut the return and multiplied trades (about 50-110 -> 500-1,260). The money in these
  trades is in the few big winners that the exits sell early.
* **Costs make it worse but are not the cause.** With zero cost S1/S2/S3 return 5.3/6.8/10.3% in the dev
  era; at 25 bps per side S1/S2 are about zero (S3 drops to 4.9%) and at 50 bps all three are at or below zero. S4 trades rarely and survives costs.
* **The market filter did not help.** Exiting everything when SPY drops under its 50d/200d was no better than
  the slow slope filter, and in dev-era trials no filter at all did about as well.
* Simulator checks (`9_check_swing_sim.py`): final equity equals 1 + sum of per-leg P&L, every fill lies
  inside its bar's range, worst stop-out about -2.6R (gap), no entry above the 20% cap.

Not tested: earnings-date avoidance (no historical earnings calendar here), a tuned volume-dry-up filter,
intraday execution, or other universes. The variants above were explored on the dev era, so even the S4
numbers are optimistic. Verdict: not worth porting into the app engine; the existing `xs_trend_momentum`
and `dip_buy` are better supported. (`xs_trend_momentum` itself lost 31% in 2011 in the exam simulator run,
a reminder that its drawdowns are real.)

## What not to trust

* **Survivorship.** Every universe here is built from *today's* S&P 500, so stocks that collapsed and
  left the index are missing. This flatters momentum (it buys recent winners, some of which later
  blow up). The hindsight-removal and frozen-universe tests reduce, but cannot remove, this.
* **One regime.** 2019-26 includes an unusually strong, narrow rally (semiconductors, AI). In the
  2023-26 frozen-universe test the edge over SPY was only about 2 points a year.
* **Drawdowns of 41-49%** in every era, ~-68% for the unfiltered version in 2008-09. Rank-based
  contests may reward that variance; capital you cannot afford to lose should not.
* **Single-event spikes.** A name that gaps +177% on news (MRNA, Aug 2026) tops a 6-month ranking and
  gets a full slot. A cap or an event filter was not tested.
* Daily bars only; no intraday behaviour, no halts, no borrow/margin, US stocks only, results in
  adjusted prices. Nothing here is investment advice.

## Reproduce

```bash
python research/competition/0_fetch_data.py                                   # public data via yfinance (a few minutes)
PYTHONPATH=. python research/competition/1_search_families.py sp150          # ~3 min, writes research/data/competition/
PYTHONPATH=. python research/competition/2_walk_forward.py sp150
PYTHONPATH=. python research/competition/3_stress_tests.py
PYTHONPATH=. python research/competition/4_universe_bias_and_sleeves.py
PYTHONPATH=. python research/competition/5_out_of_time_2005_2018.py
PYTHONPATH=. python research/competition/6_regime_filters.py
PYTHONPATH=. python research/competition/7_app_engine_check.py              # runs xs_trend_momentum in the app engine
PYTHONPATH=. python research/competition/8_swing_leader_validation.py       # swing_leader idea (rejected), dev + exam
PYTHONPATH=. python research/competition/9_check_swing_sim.py               # accounting/fill checks for swing_sim.py
python scripts/check_xs_trend_momentum.py                                    # unit checks for the strategy (no data needed)
```
Data lands in `research/data/` (git-ignored). Prices are fetched live, so re-runs after today differ.
