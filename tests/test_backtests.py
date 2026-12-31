import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pandas as pd
from fastapi import FastAPI
from pydantic import ValidationError

from app.api import analytics, backtests
from app.api.analytics import OptimizerCreate
from app.core.models import BacktestStatus
from app.core.schemas import BacktestCreate
from app.services.backtest_metrics import compare_benchmark
from app.services.optimizer import evaluate_grid, run_optimization


class SignalIntegrityTests(unittest.TestCase):
    def test_optimizer_rejects_invalid_history_before_ranking(self):
        dates = pd.bdate_range('2023-01-02', periods=300, tz='America/New_York')
        prices = [100 + 10 * ((index % 20) / 20) for index in range(len(dates))]
        for key, value in [('low', 120), ('high', 90), ('open', 0), ('close', float('nan')), ('volume', -1)]:
            bars = pd.DataFrame(dict(time=dates, open=prices, high=prices, low=prices, close=prices, volume=1000))
            bars.loc[100, key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'IBM.*2023-05-22'):
                evaluate_grid('sma_crossover', {'short_window': [5]}, {'IBM': bars}, Decimal('10000'))

    def test_failed_ranking_is_not_a_rotation_into_cash(self):
        from app.services.portfolio_backtester import PortfolioBacktestEngine

        engine = PortfolioBacktestEngine('risk_parity', {}, Decimal('10000'))
        dates = pd.bdate_range('2025-01-02', periods=180)
        bars = pd.DataFrame(dict(time=dates, open=100, high=100, low=100, close=100, volume=1000))
        with patch.object(engine.strategy, 'target_weights', side_effect=ValueError('invalid ranks')):
            with self.assertRaisesRegex(ValueError, 'ranking failed.*2025-'):
                engine.run({'IBM': bars, 'MSFT': bars})

    def test_failed_signal_is_not_scored_as_a_hold(self):
        from app.services.backtester import create_engine
        from app.services.signal_portfolio_backtester import SignalPortfolioEngine

        dates = pd.bdate_range('2025-01-02', periods=100)
        bars = pd.DataFrame(dict(time=dates, open=100, high=100, low=100, close=100, volume=1000))
        for engine, inputs in [(create_engine('dip_buy', {}, Decimal('10000')), ('IBM', bars)),
                               (SignalPortfolioEngine('dip_buy', {}, Decimal('10000')), ({'IBM': bars},))]:
            with self.subTest(engine=type(engine).__name__), patch.object(
                    engine.strategy, 'generate_signal', side_effect=ValueError('indicator failed')) as signal:
                with self.assertRaisesRegex(ValueError, 'IBM.*2025-'):
                    engine.run(*inputs)
                signal.assert_called_once()


class EarningsSimulationTests(unittest.TestCase):
    def test_reports_below_threshold_still_count_as_coverage(self):
        from app.services.event_backtester import EventBacktestEngine

        bars = pd.DataFrame({'time': pd.bdate_range('2025-01-06', periods=40), 'open': 100, 'close': 100})
        engine = EventBacktestEngine('pead', {}, Decimal('10000'))
        report = {'quarter': '2024-12-31', 'surprise_pct': 0.001}
        for events, expected in [([], 0), ([report, report], 1), ([dict(report, surprise_pct=float('nan'))], 0)]:
            with self.subTest(events=events):
                result = engine.run('IBM', bars, events)
                self.assertEqual(result['trades'], [])
                self.assertEqual(result['equity_curve'][-1]['earnings_coverage'], {
                    'quarters': expected, 'report_lag_days': 28,
                })

    def test_old_and_overlapping_reports_are_not_replayed_later(self):
        from app.services.event_backtester import EventBacktestEngine

        bars = pd.DataFrame({'time': pd.bdate_range('2025-01-06', periods=40), 'open': 100, 'close': 100})
        engine = EventBacktestEngine('pead', {'report_lag_days': 0, 'drift_days': 5}, Decimal('10000'))
        def event(day):
            return {'quarter': day, 'surprise_pct': 0.25}

        old = engine.run('IBM', bars, [event('2022-09-30')])
        self.assertEqual(old['trades'], [])
        study = engine.run('IBM', bars, [event('2025-01-07'), event('2025-01-09'), event('2025-01-27')])
        entries = [trade['entry_time'].date().isoformat() for trade in study['trades']]
        self.assertEqual(entries, ['2025-01-08', '2025-01-28'])


class OptionSimulationTests(unittest.TestCase):
    def test_loss_reduces_available_collateral_for_later_cycles(self):
        from app.services.options_backtester import OptionsBacktestEngine

        bars = pd.DataFrame({'time': pd.bdate_range('2025-01-02', periods=95), 'close': 100.0})
        bars.loc[65, 'close'] = 60
        for kind in ('covered_call', 'cash_secured_put'):
            with self.subTest(kind=kind):
                params = {'cycle_days': 10, 'dte': 7, 'otm_pct': 0.05}
                study = OptionsBacktestEngine(kind, params, Decimal('10000')).run('IBM', bars)
                self.assertEqual(len(study['trades']), 1)
                self.assertLess(study['final_equity'], 7000)
                self.assertEqual(len(study['equity_curve']), 35)

    def test_invalid_assumptions_are_not_replaced_with_other_models(self):
        from app.services.options_backtester import OptionsBacktestEngine

        for params in ({'dte': 0}, {'dte': 14.5}, {'cycle_days': 1}, {'otm_pct': 1}, {'iv': -0.01},
                       {'iv': True}, {'risk_free': float('inf')}, {'wrong_key': 2}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                OptionsBacktestEngine('cash_secured_put', params, Decimal('10000'))

    def test_invalid_closes_do_not_create_artificial_returns(self):
        from app.services.options_backtester import OptionsBacktestEngine

        for invalid in (0, float('nan'), float('inf'), -1):
            bars = pd.DataFrame({'time': pd.bdate_range('2025-01-02', periods=100), 'close': 100.0})
            bars.loc[64, 'close'] = invalid
            with self.subTest(close=invalid), self.assertRaisesRegex(ValueError, 'close'):
                OptionsBacktestEngine('covered_call', {}, Decimal('10000')).run('IBM', bars)

    def test_unexpired_option_retains_time_value_at_the_end(self):
        from app.services.options_backtester import OptionsBacktestEngine

        bars = pd.DataFrame({'time': pd.bdate_range('2025-01-02', periods=65), 'close': 100.0})
        for kind in ('covered_call', 'cash_secured_put'):
            params = {'iv': 0.3, 'risk_free': 0, 'otm_pct': 0, 'dte': 30}
            study = OptionsBacktestEngine(kind, params, Decimal('10000')).run('IBM', bars)
            self.assertEqual(study['equity_curve'][0]['equity'], 10000)
            self.assertGreater(study['final_equity'], 10000)
            self.assertLess(study['final_equity'], 10100)
            self.assertIn('mark-to-model', study['trades'][0]['reason'])

    def test_contracts_require_cash_for_the_stock_or_strike(self):
        from app.services.options_backtester import OptionsBacktestEngine

        bars = pd.DataFrame({'time': pd.bdate_range('2025-01-02', periods=120), 'close': 100.0})
        for kind in ('covered_call', 'cash_secured_put'):
            with self.subTest(kind=kind):
                study = OptionsBacktestEngine(kind, {'otm_pct': 0.05}, Decimal('9000')).run('IBM', bars)
                self.assertEqual(study['trades'], [])
                self.assertEqual(study['final_equity'], Decimal('9000'))
                funded = OptionsBacktestEngine(kind, {'otm_pct': 0.05}, Decimal('10000')).run('IBM', bars)
                self.assertEqual(funded['trades'][0]['qty'], 100)


class DrawdownTests(unittest.TestCase):
    def test_peak_and_trough_survive_chart_sampling_and_recovery(self):
        from app.services.backtest_metrics import settle_curve, stored_curve

        curve = [{'t': str(index), 'equity': 100} for index in range(10001)]
        curve[1]['equity'] = 120
        curve[3]['equity'] = 90
        _, drawdown = settle_curve(curve, 100, 130)
        self.assertEqual(drawdown, 25)
        self.assertEqual(stored_curve(curve)[-1]['drawdown_window'], {'peak': '1', 'trough': '3'})


class OptimizerTests(unittest.TestCase):
    def test_every_grid_combination_has_ordered_signal_thresholds(self):
        spec = dict(name='Study', symbols=['IBM'], start_date='2023-01-01', end_date='2024-01-01')
        for strategy, grid in [('macd_crossover', {'fast_period': [8, 26]}),
                               ('macd_crossover', {'fast_period': [8, 15], 'slow_period': [12, 26]}),
                               ('rsi_mean_reversion', {'oversold': [20, 70]}),
                               ('rsi_mean_reversion', {'overbought': [101]})]:
            with self.subTest(grid=grid), self.assertRaises(ValidationError):
                OptimizerCreate(**spec, strategy_type=strategy, param_grid=grid)
        OptimizerCreate(**spec, strategy_type='macd_crossover', param_grid={'fast_period': [8, 12]})
        OptimizerCreate(**spec, strategy_type='rsi_mean_reversion', param_grid={'overbought': [65, 75]})

    def test_longest_lookback_sets_one_scoring_window(self):
        dates = pd.bdate_range('2023-01-02', periods=300, tz='America/New_York')
        prices = [100 + abs(index % 40 - 20) for index in range(len(dates))]
        bars = pd.DataFrame(dict(time=dates, open=prices, high=prices, low=prices, close=prices, volume=1000000))
        grid = {'short_window': [5], 'long_window': [15, 120]}
        results = evaluate_grid('sma_crossover', grid, {'SPY': bars}, Decimal('10000'))
        validation = results[0]['validation']
        self.assertEqual(validation['training_start'], dates[121].date().isoformat())
        self.assertEqual(validation['training_sessions'], 119)
        self.assertEqual(validation['warmup_sessions'], 121)
        self.assertEqual(validation['sessions'], 60)
        self.assertEqual(len({row['total_trades'] for row in results}), 1)
        with self.assertRaisesRegex(ValueError, 'training history'):
            evaluate_grid('sma_crossover', {'long_window': [230]}, {'SPY': bars}, Decimal('10000'))

    def test_rejects_unusable_or_unbounded_searches_before_dispatch(self):
        spec = dict(name='Study', strategy_type='sma_crossover', symbols=['spy'],
                    start_date='2023-01-01', end_date='2024-01-01', param_grid={'short_window': [5, 10]})
        self.assertEqual(OptimizerCreate(**spec).symbols, ['SPY'])
        for change in [dict(symbols=['SPY', 'INFY.NS']), dict(symbols=['spy', 'SPY']),
                       dict(initial_capital=0), dict(end_date='2022-01-01'), dict(strategy_type='unknown'),
                       dict(param_grid={'slippage_bps': [0, 20]}), dict(param_grid={'short_window': []}),
                       dict(param_grid={'short_window': [1.5]}), dict(param_grid={'short_window': list(range(1, 502))})]:
            with self.subTest(change=change), self.assertRaises(ValidationError):
                OptimizerCreate(**(spec | change))

    def test_later_prices_cannot_change_training_rankings(self):
        dates = pd.bdate_range('2023-01-02', periods=300, tz='America/New_York')
        prices = [100 + abs(index % 40 - 20) for index in range(300)]
        bars = pd.DataFrame(dict(time=dates, open=prices, high=prices, low=prices, close=prices, volume=1000000))
        grid = {'short_window': [5, 10], 'long_window': [15]}
        def evaluate():
            return evaluate_grid('sma_crossover', grid, {'SPY': bars}, Decimal('10000'))

        first = evaluate()
        bars.loc[240:, ['open', 'high', 'low', 'close']] = 90
        second = evaluate()
        self.assertEqual(len(first), 2)
        self.assertNotIn('validation', first[1])
        original = first[0].pop('validation')
        changed = second[0].pop('validation')
        self.assertEqual(first, second)
        self.assertEqual(original['training_end'], dates[239].date().isoformat())
        self.assertEqual(original['start'], dates[240].date().isoformat())
        self.assertEqual(original['sessions'], 60)
        self.assertNotEqual(original['total_return_pct'], changed['total_return_pct'])


class OptimizerJobTests(unittest.IsolatedAsyncioTestCase):
    async def test_job_fetches_once_and_persists_the_holdout(self):
        run = OptimizerCreate(name='Study', strategy_type='sma_crossover', symbols=['spy'],
                              start_date='2023-01-02', end_date='2024-02-23',
                              param_grid={'short_window': [5, 10], 'long_window': [15]})
        record = SimpleNamespace(**run.model_dump())
        db = AsyncMock()
        db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: record)
        prices = [100 + abs(index % 40 - 20) for index in range(300)]
        history = pd.DataFrame(dict(Open=prices, High=prices, Low=prices, Close=prices, Volume=1000000),
                               index=pd.bdate_range('2023-01-02', periods=300, tz='America/New_York'))
        with patch('app.services.market_data.get_broker', side_effect=AssertionError('no broker')), patch('yfinance.Ticker') as ticker:
            ticker.return_value.history.return_value = history
            result = await run_optimization(db, uuid4())
        self.assertEqual(result, {'status': 'completed', 'combos_tested': 2})
        ticker.assert_called_once_with('SPY')
        self.assertEqual(ticker.return_value.history.call_args.kwargs['end'], '2024-02-24')
        self.assertEqual(record.best_params, record.results[0]['params'])
        self.assertEqual(record.results[0]['validation']['sessions'], 60)


class PortfolioTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app = FastAPI()
        app.include_router(analytics.router)
        app.dependency_overrides[analytics.get_current_user] = lambda: 'viewer'
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://fixture')
        self.addAsyncCleanup(self.client.aclose)
        self.spec = dict(symbols=['IBM', 'MSFT'], weights=[50, 30], initial_capital=1000,
                         start_date='2025-01-02', end_date='2025-01-06', cost_bps=0)

    async def test_cash_and_weights_on_common_dates_only(self):
        prices = {'IBM': {'2025-01-02': 100, '2025-01-03': 50, '2025-01-06': 120},
                  'MSFT': {'2025-01-02': 50, '2025-01-06': 45},
                  'SPY': {'2025-01-02': 100, '2025-01-06': 105}}
        with patch('app.services.market_data.benchmark_closes', side_effect=lambda symbol, *_: prices[symbol]):
            response = await self.client.post('/analytics/portfolio-simulation', json=self.spec)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result['cash'], 200)
        self.assertEqual(result['final_equity'], 1070)
        self.assertEqual(result['total_return_pct'], 7)
        self.assertEqual(result['excess_pp'], 2)
        self.assertEqual(result['observations'], 3)
        self.assertEqual(len(result['points']), 2)
        self.assertEqual([row['contribution_pp'] for row in result['holdings']], [10, -3])

    async def test_flat_prices_still_pay_both_costs(self):
        spec = self.spec | dict(symbols=['INFY.NS'], weights=[100], initial_capital=1010, cost_bps=100)
        with patch('app.services.market_data.benchmark_closes', return_value={'2025-01-02': 50, '2025-01-03': 50}):
            response = await self.client.post('/analytics/portfolio-simulation', json=spec)
        result = response.json()
        self.assertEqual(result['benchmark'], '^NSEI')
        self.assertEqual(result['final_equity'], 990)
        self.assertEqual(result['total_costs'], 20)
        self.assertEqual(result['max_drawdown_pct'], 1.9802)
        self.assertIsNone(result['drawdown_window']['peak'])
        self.assertEqual(result['drawdown_window']['trough'], result['points'][-1]['date'])

    async def test_invalid_allocations_never_request_prices(self):
        with patch('app.services.market_data.benchmark_closes') as loader:
            for change in [dict(weights=[90, 11]), dict(weights=[-5, 50]), dict(weights=[100]),
                           dict(symbols=['IBM', 'INFY.NS']), dict(symbols=['IBM', 'IBM']),
                           dict(symbols=['IBM', 'SHOP.TO']), dict(cost_bps=-1)]:
                response = await self.client.post('/analytics/portfolio-simulation', json=self.spec | change)
                self.assertEqual(response.status_code, 422, change)
            loader.assert_not_called()

    async def test_missing_prices_are_not_treated_as_cash(self):
        with patch('app.services.market_data.benchmark_closes', return_value={'2025-01-02': 50}) as loader:
            response = await self.client.post('/analytics/portfolio-simulation', json=self.spec)
            self.assertEqual(response.status_code, 422)
            loader.side_effect = TimeoutError()
            response = await self.client.post('/analytics/portfolio-simulation', json=self.spec)
            self.assertEqual(response.status_code, 503)


class BenchmarkTests(unittest.TestCase):
    def test_compares_only_shared_indian_sessions_from_the_first_matched_close(self):
        curve = [
            {"t": "2025-01-01T18:30:00Z", "equity": 900},
            {"t": "2025-01-02T18:30:00Z", "equity": 1000},
            {"t": "2025-01-05T18:30:00Z", "equity": 1020},
            {"t": "2025-01-06T18:30:00Z", "equity": 1100},
        ]
        closes = {"2025-01-03": 20000, "2025-01-07": 21000, "2025-01-08": 22000}
        result = compare_benchmark(curve, closes, "Asia/Kolkata")
        self.assertEqual(result["observations"], 4)
        self.assertEqual(result["points"], [
            {"date": "2025-01-03", "strategy": 0, "benchmark": 0},
            {"date": "2025-01-07", "strategy": 10, "benchmark": 5},
        ])
        self.assertEqual(result["excess_pp"], 5)


class BenchmarkApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.run_data = SimpleNamespace(
            symbols=["IBM"], status=BacktestStatus.COMPLETED, final_equity=1030,
            equity_curve=[{"t": "2025-03-07T05:00:00Z", "equity": 1000},
                          {"t": "2025-03-10T04:00:00Z", "equity": 1030}],
        )
        app = FastAPI()
        app.include_router(backtests.router)
        app.dependency_overrides[backtests.get_backtest] = lambda: self.run_data
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://fixture")
        self.addAsyncCleanup(self.client.aclose)
        self.url = f"/backtests/{uuid4()}/benchmark"

    async def test_spy_price_return_over_the_saved_sessions(self):
        frame = pd.DataFrame({"Close": [100, 105], "Adj Close": [95, 105]},
                             index=pd.date_range("2025-03-07", periods=2, freq="B", tz="America/New_York"))
        with patch("yfinance.Ticker") as ticker:
            ticker.return_value.history.return_value = frame
            response = await self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        ticker.assert_called_once_with("SPY")
        request = ticker.return_value.history.call_args.kwargs
        self.assertEqual(request["start"], "2025-03-07")
        self.assertEqual(request["end"], "2025-03-11")
        self.assertFalse(request["auto_adjust"])
        self.assertEqual(response.json()["symbol"], "SPY")
        self.assertEqual(response.json()["excess_pp"], -2)

    async def test_nifty_has_no_result_with_only_one_valid_close(self):
        self.run_data.symbols = ["INFY.NS", "RELIANCE.BO"]
        with patch("app.api.backtests.benchmark_closes", return_value={
            "2025-03-07": 20000, "2025-03-10": float("nan"),
        }) as prices:
            response = await self.client.get(self.url)
        prices.assert_called_once_with("^NSEI", "2025-03-07", "2025-03-10")
        self.assertEqual(response.json(), {"symbol": "^NSEI", "observations": 2,
                                           "points": [], "excess_pp": None})

    async def test_ineligible_history_never_requests_prices(self):
        with patch("app.api.backtests.benchmark_closes") as prices:
            for changes in ({"symbols": ["SPY", "INFY.NS"]}, {"final_equity": 1029},
                            {"equity_curve": []}, {"status": BacktestStatus.PENDING}):
                with self.subTest(changes=changes), patch.object(self, "run_data", SimpleNamespace(
                    **(vars(self.run_data) | changes)
                )):
                    self.assertEqual((await self.client.get(self.url)).status_code, 422)
            prices.assert_not_called()

    async def test_provider_outage_is_not_a_flat_benchmark(self):
        with patch("app.api.backtests.benchmark_closes", side_effect=TimeoutError):
            response = await self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("excess_pp", response.json())


class BacktestCoverageTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_earnings_data_is_not_published_as_zero_return(self):
        from app import tasks

        dates = pd.bdate_range('2025-01-06', periods=40, tz='America/New_York')
        bars = pd.DataFrame(dict(time=dates, open=100, high=100, low=100, close=100, volume=1000))
        run = SimpleNamespace(id=uuid4(), strategy_type='pead', params={}, initial_capital=Decimal('10000'),
                              start_date=dates[0], end_date=dates[-1], symbols=['IBM'])
        db = AsyncMock()
        db.__aenter__.return_value = db
        db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: run)
        with patch.object(tasks, 'AsyncSessionLocal', return_value=db), patch.object(tasks, 'fetch_and_store_bars'), \
                patch.object(tasks, 'get_bars_df', return_value=bars), patch.object(tasks, 'ws_emit') as emit, \
                patch('app.services.fundamentals.get_earnings_surprise', return_value={'history': []}):
            self.assertEqual((await tasks.run_backtest(run.id))['status'], 'failed')
            self.assertIn('no usable earnings', run.error)
            emit.assert_not_called()

    async def test_trade_export_distinguishes_break_even_from_unknown(self):
        import csv
        import io
        from app.api.analytics import export_backtest_csv

        db = AsyncMock()
        rows = [SimpleNamespace(symbol='IBM', side=SimpleNamespace(value='buy'),
                                entry_time=pd.Timestamp('2025-01-02'), exit_time=pd.Timestamp('2025-01-03'),
                                entry_price=100, exit_price=100, qty=1, pnl=value, pnl_pct=value, reason='trim')
                for value in (Decimal('0'), None)]
        db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows))
        response = await export_backtest_csv(uuid4(), db, 'fixture')
        exported = list(csv.DictReader(io.StringIO(response.body.decode())))
        self.assertEqual([(row['pnl'], row['pnl_pct']) for row in exported], [('0', '0'), ('', '')])

    async def test_requested_dates_include_both_exchange_sessions(self):
        from app import tasks

        for symbol, zone, strategy in [('IBM', 'America/New_York', 'dip_buy'), ('INFY.NS', 'Asia/Kolkata', 'dip_buy'),
                           ('IBM', 'America/New_York', 'covered_call')]:
            dates = pd.bdate_range('2024-01-01', periods=160, tz=zone).tz_convert('UTC')
            bars = pd.DataFrame(dict(time=dates, open=100, high=100, low=100, close=100, volume=1000000))
            run = SimpleNamespace(id=uuid4(), strategy_type=strategy, params={}, initial_capital=Decimal('10000'),
                                  start_date=pd.Timestamp('2024-04-01', tz='UTC'),
                                  end_date=pd.Timestamp('2024-06-28', tz='UTC'), symbols=[symbol])
            db = AsyncMock()
            db.__aenter__.return_value = db
            db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: run)
            db.add = list().append
            def query(db, symbol, timeframe, start, end):
                return bars[bars.time.between(start, end)].reset_index(drop=True)

            with self.subTest(symbol=symbol, strategy=strategy), patch.object(tasks, 'AsyncSessionLocal', return_value=db), \
                    patch.object(tasks, 'fetch_and_store_bars'), patch.object(tasks, 'ws_emit'), \
                    patch.object(tasks, 'get_bars_df', side_effect=query):
                self.assertEqual((await tasks.run_backtest(run.id))['status'], 'completed')
                labels = [pd.Timestamp(point['t']).tz_convert(zone).date().isoformat() for point in run.equity_curve]
                self.assertEqual((labels[0], labels[-1]), ('2024-04-01', '2024-06-28'))
                self.assertEqual(run.equity_curve[-1]['simulation_version'], 2)

    async def test_missing_member_cannot_silently_change_a_portfolio(self):
        from app import tasks

        dates = pd.bdate_range('2024-01-01', periods=200, tz='America/New_York')
        bars = pd.DataFrame(dict(time=dates, open=100, high=100, low=100, close=100, volume=1000000))
        for strategy in ('risk_parity', 'dip_buy'):
            run = SimpleNamespace(id=uuid4(), strategy_type=strategy, params={}, initial_capital=Decimal('10000'),
                                  start_date=dates[100], end_date=dates[-1], symbols=['IBM', 'MSFT', 'MISSING'])
            db = AsyncMock()
            db.__aenter__.return_value = db
            db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: run)
            db.add = list().append
            with self.subTest(strategy=strategy), patch.object(tasks, 'AsyncSessionLocal', return_value=db), \
                    patch.object(tasks, 'fetch_and_store_bars'), patch.object(tasks, 'ws_emit'), \
                    patch.object(tasks, 'get_bars_df', side_effect=[bars, bars, bars.iloc[:0]]):
                result = await tasks.run_backtest(run.id)
                self.assertEqual(result['status'], 'failed')
                self.assertIn('MISSING', run.error)

    async def test_incompatible_baskets_never_enter_the_queue(self):
        app = FastAPI()
        app.include_router(backtests.router)
        db = AsyncMock()
        db.add = lambda record: self.fail('Invalid study reached persistence')
        app.dependency_overrides[backtests.get_db] = lambda: db
        app.dependency_overrides[backtests.require_admin] = lambda: 'fixture'
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://fixture') as client:
            for strategy, symbols in [('covered_call', ['IBM', 'MSFT']), ('pead', ['IBM', 'MSFT']),
                                      ('risk_parity', ['IBM']), ('dip_buy', ['IBM', ' ibm '])]:
                with self.subTest(strategy=strategy):
                    response = await client.post('/backtests', json={
                        'name': 'Study', 'symbols': symbols, 'strategy_type': strategy,
                        'start_date': '2024-01-01', 'end_date': '2025-01-01',
                    })
                    self.assertIn(response.status_code, (400, 422))


class BacktestInputTests(unittest.TestCase):
    def test_request_fits_saved_run(self):
        request = {
            "name": " Research ",
            "strategy_type": "dip_buy",
            "symbols": ["IBM"],
            "start_date": "2025-01-01T00:00:00Z",
            "end_date": "2025-04-01T00:00:00Z",
            "initial_capital": "0.01",
        }
        for invalid in ({"initial_capital": "0.001"}, {"initial_capital": "1000000000000000000"},
                        {"name": " "}, {"name": "a" * 201}):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                BacktestCreate.model_validate(request | invalid)
        self.assertEqual(BacktestCreate.model_validate(request).name, "Research")

    def test_single_currency_basket(self):
        request = {
            "name": "India research",
            "strategy_type": "dip_buy",
            "start_date": "2025-01-01T00:00:00Z",
            "end_date": "2025-04-01T00:00:00Z",
        }
        with self.assertRaisesRegex(ValidationError, "currency"):
            BacktestCreate(**request, symbols=["IBM", "infy.ns"])
        with self.assertRaises(ValidationError):
            BacktestCreate(**request, symbols=["  "])
        indian = BacktestCreate(**request, symbols=[" infy.ns ", "RELIANCE.BO"])
        self.assertEqual(indian.symbols, ["INFY.NS", "RELIANCE.BO"])
        us = BacktestCreate(**request, symbols=["brk.b", "spy"])
        self.assertEqual(us.symbols, ["BRK.B", "SPY"])