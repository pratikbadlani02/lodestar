import csv
import io
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import tasks
from app.api import account, analytics, market, price_alerts
from app.core.schemas import PriceAlertCreate


class RiskCoverageTests(unittest.IsolatedAsyncioTestCase):
    async def risk(self, frames):
        from app.services import risk_analytics

        broker = AsyncMock()
        broker.get_positions.return_value = [{'symbol': name, 'market_value': '50'} for name in ('IBM', 'AAPL')]
        broker.get_account.return_value = {'equity': '100'}
        with patch.object(risk_analytics, 'get_broker', return_value=broker), patch.object(
            risk_analytics, 'get_bars_df', side_effect=lambda db, symbol, **kwargs: frames[symbol]
        ):
            return await risk_analytics.compute_portfolio_risk(None)

    async def test_missing_or_disjoint_histories_have_no_portfolio_estimate(self):
        history = pd.DataFrame({'time': pd.bdate_range('2025-01-01', periods=32, tz='America/New_York'), 'close': range(100, 132)})
        other = history.assign(time=history.time + pd.Timedelta(weeks=7))
        for partial in [other, history.iloc[:2]]:
            result = await self.risk({'IBM': history, 'AAPL': partial, 'SPY': history})
            self.assertIsNone(result['var_95_pct'])
            self.assertIsNone(result['beta_vs_spy'])
            self.assertEqual(result['correlation'], [])
            self.assertLess(result['shared_returns'], 29)

    async def test_identical_benchmark_has_unit_beta(self):
        history = pd.DataFrame({'time': pd.bdate_range('2025-01-01', periods=32, tz='America/New_York'), 'close': range(100, 132)})
        result = await self.risk(dict.fromkeys(['IBM', 'AAPL', 'SPY'], history))
        self.assertEqual(result['beta_vs_spy'], 1)
        self.assertEqual(result['shared_returns'], 31)
        self.assertEqual(result['var_95_pct'], 0)


class MonitoringTests(unittest.IsolatedAsyncioTestCase):
    async def test_simulated_cost_is_not_a_missing_market_price(self):
        from app.services import sim_broker

        broker = sim_broker.SimBroker(sim_broker.Market.IN)
        holdings = {'INFY.NS': {'qty': '2', 'avg_price': '100'}}
        with patch.object(broker, '_get_positions_raw', return_value=holdings), \
                patch.object(broker, '_get_cash', return_value=Decimal('1000')), \
                patch.object(sim_broker, 'get_last_price', return_value=None) as price:
            row, = await broker.get_positions()
            self.assertIsNone(row['current_price'])
            self.assertIsNone(row['unrealized_pl'])
            self.assertEqual(row['cost_basis'], '200')
            with self.assertRaises(sim_broker.AlpacaError):
                await broker.get_account()
            price.return_value = Decimal('100')
            row, = await broker.get_positions()
            self.assertEqual(row['unrealized_pl'], '0')

    async def test_position_availability_is_not_assumed(self):
        broker = AsyncMock()
        broker.get_positions.return_value = [dict(symbol='IBM', qty='2', qty_available='0.125', cost_basis='111'),
                                             dict(symbol='AAPL', qty='4')]
        with patch.object(account, 'get_broker', return_value=broker):
            rows = await account.get_positions('us', 'fixture')
        self.assertEqual(rows[0]['qty_available'], '0.125')
        self.assertEqual(rows[0]['cost_basis'], '111')
        self.assertEqual(rows[0]['market'], 'us')
        self.assertIsNone(rows[1]['qty_available'])
        self.assertIsNone(rows[1]['mark_time'])

    async def test_export_keeps_cumulative_fill_references(self):
        now = datetime.now(timezone.utc)
        order = SimpleNamespace(id='order', submitted_at=now, symbol='IBM', side=SimpleNamespace(value='buy'),
                                qty=2, filled_qty='0.125', avg_fill_price=123, status=SimpleNamespace(value='partial'),
                                mode=SimpleNamespace(value='paper'), reason=None, client_order_id='client',
                                broker_order_id='broker', filled_at=None)
        db = AsyncMock()
        db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [order]))
        response = await analytics.export_orders_csv(30, db, 'fixture')
        row = next(csv.DictReader(io.StringIO(response.body.decode())))
        self.assertEqual([row[key] for key in ('mode', 'filled_qty', 'client_order_id', 'broker_order_id', 'filled_at')],
                         ['paper', '0.125', 'client', 'broker', ''])

    async def test_order_counts_are_not_realized_profit(self):
        row = SimpleNamespace(strategy_id='study', date=datetime.now().date(), trades_count=1,
                              realized_pl=0, unrealized_pl=0, win_count=0, loss_count=0)
        db = AsyncMock()
        db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [row]))
        result = await analytics.strategy_pnl(30, db, 'fixture')
        self.assertIsNone(result[0]['realized_pl'])
        self.assertFalse(result[0]['reconciled'])


class SignalTests(unittest.IsolatedAsyncioTestCase):
    async def test_activation_requires_paper_review_and_pause_stays_available(self):
        from fastapi import HTTPException
        from app.api import strategies
        from app.core.schemas import StrategyUpdate

        strategy = SimpleNamespace(id='fixture', status='paused', symbols=['IBM'], strategy_type='dip_buy')
        db = AsyncMock()
        db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: strategy,
                                                  scalars=lambda: SimpleNamespace(all=lambda: []))
        with patch.object(strategies, 'audit', new_callable=AsyncMock):
            with self.assertRaises(HTTPException):
                await strategies.update(strategy.id, StrategyUpdate(status='active'), db, 'fixture')
            reviewed = StrategyUpdate(status='active', paper_reviewed=True)
            with patch.object(strategies, 'settings', is_live_trading=True):
                with self.assertRaises(HTTPException):
                    await strategies.update(strategy.id, reviewed, db, 'fixture')
            with patch.object(strategies, 'settings', is_live_trading=False):
                await strategies.update(strategy.id, reviewed, db, 'fixture')
            self.assertEqual(strategy.status, 'active')
            self.assertFalse(hasattr(strategy, 'paper_reviewed'))
            await strategies.update(strategy.id, StrategyUpdate(status='paused'), db, 'fixture')
            self.assertEqual(strategy.status, 'paused')

    async def test_only_latest_completed_session_is_eligible(self):
        now = datetime(2025, 3, 10, 15, tzinfo=timezone.utc)
        daily = pd.DataFrame({'time': pd.to_datetime(['2025-03-06T05:00Z', '2025-03-07T05:00Z', '2025-03-10T04:00Z'])})
        with patch.object(tasks, 'is_trading_day', side_effect=lambda market, day: day.weekday() < 5):
            bars = await tasks.completed_signal_bars(daily, '1d', 'us', now)
            self.assertEqual(len(bars), 2)
            self.assertTrue((await tasks.completed_signal_bars(daily.iloc[:1], '1d', 'us', now)).empty)
        minute = pd.DataFrame({'time': pd.to_datetime(['2025-03-10T14:59Z', '2025-03-10T15:00Z', '2025-03-10T15:01Z'])})
        self.assertEqual(len(await tasks.completed_signal_bars(minute, '1m', 'us', now)), 1)
        self.assertTrue((await tasks.completed_signal_bars(minute, 'other', 'us', now)).empty)


class AlertTests(unittest.IsolatedAsyncioTestCase):
    async def test_decline_from_open_survives_an_unrelated_market_outage(self):
        db = AsyncMock()
        db.__aenter__.return_value = db
        db.add = list().append
        for kind in ('price', 'volume'):
            with self.assertRaises(ValueError):
                PriceAlertCreate(symbol='IBM', condition='below', threshold=-5, alert_type=kind)
        spec = PriceAlertCreate(symbol='INFY.NS', condition='below', threshold=-5, alert_type='pct_change')
        india = await price_alerts.create_price_alert(spec, db, 'fixture')
        us = SimpleNamespace(symbol='IBM', last_evaluated_at=None)
        db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [india, us]))
        broker = AsyncMock()
        broker.get_snapshots.side_effect = TimeoutError()
        quotes = {'INFY.NS': {'latestTrade': {'p': 95}, 'dailyBar': {'o': 100}}}
        with patch.object(tasks, 'AsyncSessionLocal', return_value=db), patch.object(tasks, 'get_broker', return_value=broker), \
                patch.object(tasks.india_market, 'get_snapshots', return_value=quotes), \
                patch.object(tasks, 'emit_alert'), patch.object(tasks, 'ws_emit') as publish:
            self.assertEqual(await tasks.check_price_alerts(), {'checked': 1, 'triggered': 1})
        self.assertIsNone(us.last_evaluated_at)
        self.assertEqual(publish.call_args.args[1]['alert_type'], 'pct_change')
        self.assertEqual(Decimal(publish.call_args.args[1]['observed']), Decimal('-5'))

    async def test_only_successful_checks_advance_timestamp(self):
        db = AsyncMock()
        db.__aenter__.return_value = db
        db.add = list().append
        spec = PriceAlertCreate(symbol='IBM', condition='below', threshold=Decimal('100'), alert_type='volume')
        alert = await price_alerts.create_price_alert(spec, db, 'fixture')
        self.assertEqual(alert.alert_type, 'volume')
        db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [alert]))
        broker = AsyncMock()
        with patch.object(tasks, 'AsyncSessionLocal', return_value=db), patch.object(tasks, 'get_broker', return_value=broker), \
                patch.object(tasks, 'emit_alert') as notify, patch.object(tasks, 'ws_emit'):
            broker.get_snapshots.return_value = {'IBM': {'latestTrade': {'p': 12}}}
            self.assertEqual((await tasks.check_price_alerts())['checked'], 0)
            self.assertIsNone(alert.last_evaluated_at)
            notify.assert_not_called()
            broker.get_snapshots.return_value['IBM']['dailyBar'] = {'v': 250}
            self.assertEqual((await tasks.check_price_alerts())['checked'], 1)
            checked = alert.last_evaluated_at
            self.assertIsNotNone(checked)
            broker.get_snapshots.return_value = {}
            self.assertEqual((await tasks.check_price_alerts())['checked'], 0)
            self.assertEqual(alert.last_evaluated_at, checked)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(market.router)
        self.db = AsyncMock()
        app.dependency_overrides[market.get_db] = lambda: self.db
        self.client = TestClient(app)

    def test_coverage_distinguishes_missing_from_filtered(self):
        def bar(symbol, price):
            return SimpleNamespace(symbol=symbol, time=datetime.now(timezone.utc), open=10,
                                   high=15, low=8, close=price, volume=100)

        rows = [bar('IBM', 12), bar('ABC', 0), bar('XYZ', 9), bar('INFY.NS', 14)]
        self.db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows))
        result = self.client.get('/market/screener?min_price=10').json()
        self.assertEqual([row['symbol'] for row in result['results']], ['IBM'])
        self.assertEqual((result['universe_size'], result['missing'], result['count']), (3, 1, 1))
        with patch.object(market.india, 'NSE_UNIVERSE', ['ABC.NS', 'XYZ.NS']), patch.object(market.india, '_get_quotes', return_value={}):
            result = self.client.get('/market/screener?market=in').json()
        self.assertEqual((result['universe_size'], result['missing'], result['count']), (2, 2, 0))