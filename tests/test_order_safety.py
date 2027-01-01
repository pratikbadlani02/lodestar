import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import orders
from app.core.config import Settings
from app.core.models import OrderSide, OrderStatus, OrderType
from app.core.schemas import OrderCreate
from app.services import execution, position_monitor, risk
from app.services.broker import AlpacaBroker, AlpacaError


class LoginLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_per_client_budget_is_enforced_before_authentication(self):
        from fastapi import FastAPI
        from app.api import auth
        from app.core.security import install_rate_limits

        app = FastAPI()
        install_rate_limits(app)
        self.addCleanup(auth.limiter.reset)
        app.include_router(auth.router, prefix='/api')
        db = AsyncMock()
        db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: None)
        app.dependency_overrides[auth.get_db] = lambda: db
        with patch.object(auth, 'authenticate_admin', return_value=False):
            for address, expected in [('192.0.2.1', [401] * 5 + [429]), ('192.0.2.2', [401])]:
                transport = httpx.ASGITransport(app=app, client=(address, 1234))
                async with httpx.AsyncClient(transport=transport, base_url='http://fixture') as client:
                    for code in expected:
                        response = await client.post('/api/auth/login', data={'username': 'fixture', 'password': 'fixture'})
                        self.assertEqual(response.status_code, code)
                        if code == 429:
                            self.assertTrue(0 < int(response.headers['retry-after']) <= 60)
        self.assertEqual(db.execute.await_count, 6)


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from app.services import backup, control

        self.backup = backup
        self.enterContext(patch.object(backup, "configured", return_value=True))
        self.enterContext(patch.object(backup.settings, "backup_autorestore", True))
        db = AsyncMock()
        db.__aenter__.return_value.scalar.return_value = None
        self.enterContext(patch.object(backup, "AsyncSessionLocal", return_value=db))
        self.enterContext(patch.object(backup, "is_empty", return_value=True))
        self.halt = self.enterContext(patch.object(control, "set_trading_enabled"))
        self.pause = self.enterContext(patch.object(control, "set_strategies_enabled"))
        self.restore = self.enterContext(patch.object(backup, "restore_latest", return_value={}))

    async def test_empty_rebuild_halts_before_download(self):
        steps = []
        self.halt.side_effect = lambda enabled, *args, **kwargs: steps.append(("trading", enabled))
        self.pause.side_effect = lambda enabled: steps.append(("strategies", enabled))
        self.restore.side_effect = lambda: steps.append(("restore", True)) or {}
        await self.backup.boot_restore()
        self.assertEqual(steps, [("trading", False), ("strategies", False), ("restore", True)])

    async def test_unconfirmed_recovery_halt_stops_startup(self):
        self.halt.side_effect = ConnectionError("fixture")
        with self.assertRaises(RuntimeError):
            await self.backup.boot_restore()
        self.restore.assert_not_awaited()


class LiquidationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from app.api import control

        self.control = control
        self.us = AsyncMock()
        self.sim = AsyncMock()
        self.us.get_account.return_value = {"id": "paper-account"}
        self.db = AsyncMock()
        self.db.begin_nested = Mock(return_value=AsyncMock())
        for broker in (self.us, self.sim):
            broker.cancel_all_orders.return_value = None
            broker.close_all_positions.return_value = []
            broker.get_positions.return_value = []
            broker.has_open_orders.return_value = False
        self.enterContext(patch.object(execution, "get_broker", side_effect=lambda market=None: self.sim if market == execution.Market.IN else self.us))
        self.audit = self.enterContext(patch.object(execution, "audit", new_callable=AsyncMock))
        self.halt = self.enterContext(patch.object(control, "set_trading_enabled", new_callable=AsyncMock))
        self.pause = self.enterContext(patch.object(control, "set_strategies_enabled", new_callable=AsyncMock))
        self.enterContext(patch.object(control, "settings", SimpleNamespace(is_live_trading=False)))

    async def liquidate(self):
        request = SimpleNamespace(reason="drill", expected_mode="paper")
        return await self.control.liquidate(request, self.db, "fixture")

    async def test_missing_account_prevents_flat_confirmation(self):
        self.us.get_account.return_value = {}
        result = await self.liquidate()
        self.assertEqual(result["status"], "attention_required")
        self.assertIn("reconcile_positions", result["us"]["failed_steps"])
        self.assertTrue(result["in_sim"]["verified"])
        self.db.execute.assert_awaited_once()

    async def test_residual_position_or_failed_leg_is_not_success(self):
        self.us.close_all_positions.return_value = [{"status": 200}, {"status": 403}]
        self.us.get_positions.return_value = [{"symbol": "AAPL"}]
        result = await self.liquidate()
        self.halt.assert_awaited_once_with(False, reason="LIQUIDATE: drill")
        self.pause.assert_awaited_once_with(False)
        self.assertEqual(result["status"], "attention_required")
        self.assertEqual(result["us"]["positions_remaining"], 1)
        self.assertEqual(result["us"]["failed_closures"], 1)
        self.assertFalse(self.audit.call_args.kwargs["success"])
        self.assertNotIn("closed_count", result)

    async def test_empty_positions_alone_do_not_confirm_flat(self):
        self.us.has_open_orders.return_value = True
        self.assertEqual((await self.liquidate())["status"], "attention_required")
        self.us.has_open_orders.return_value = False
        self.assertEqual((await self.liquidate())["status"], "verified_flat")
        self.assertTrue(self.audit.call_args.kwargs["success"])

    async def test_unknown_does_not_retry_or_expose_broker_text(self):
        self.us.close_all_positions.side_effect = httpx.ReadTimeout("private provider response")
        self.us.get_positions.side_effect = AlpacaError("offline")
        result = await self.liquidate()
        self.assertEqual(result["status"], "attention_required")
        self.assertIsNone(result["us"]["positions_remaining"])
        self.assertNotIn("private provider", str(result))
        self.us.close_all_positions.assert_awaited_once()
        self.sim.close_all_positions.assert_awaited_once()
        self.assertFalse(self.audit.call_args.kwargs["success"])

    async def test_paper_confirmation_cannot_liquidate_live(self):
        self.control.settings.is_live_trading = True
        with self.assertRaises(HTTPException) as raised:
            await self.liquidate()
        self.assertEqual(raised.exception.status_code, 409)
        self.us.cancel_all_orders.assert_not_awaited()
        self.us.close_all_positions.assert_not_awaited()


class MonitorHealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_client_errors_require_login_and_only_accept_bounded_metadata(self):
        from fastapi import FastAPI
        from app.api import health
        from app.core.security import get_current_user, install_rate_limits, limiter

        app = FastAPI()
        install_rate_limits(app)
        self.addCleanup(limiter.reset)
        app.include_router(health.router, prefix='/api')
        path = '/api/health/client-error'
        report = {'kind': 'api', 'area': 'backtests', 'status': 503}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://fixture') as client:
            self.assertEqual((await client.post(path, json=report)).status_code, 401)
            app.dependency_overrides[get_current_user] = lambda: 'fixture'
            for extra in [{'message': 'unexpected'}, {'area': 'unknown-path'}, {'status': 200}, {'kind': 'route'}]:
                self.assertEqual((await client.post(path, json=report | extra)).status_code, 422)
            for body in [report, {'kind': 'route', 'area': 'other', 'status': None}]:
                self.assertEqual((await client.post(path, json=body)).status_code, 204)

    async def test_only_recent_success_counts_as_healthy(self):
        from app import tasks
        from app.api import health

        with (
            patch.object(tasks, "_last_monitor_run", None), patch.object(tasks, "_last_monitor_coverage", None),
            patch.object(tasks, "AsyncSessionLocal"),
            patch.object(tasks, "monitor_positions", new_callable=AsyncMock) as monitor,
            patch.object(health, "check_db", return_value=1), patch.object(health, "check_redis", return_value=1),
            patch.object(health, "get_broker", return_value=AsyncMock()),
        ):
            self.assertEqual((await health.health_overview()).checks["position_monitor"].status, "unknown")
            monitor.return_value = {"status": "ok", "checked": 0, "positions": 2, "triggered": 0}
            await tasks.monitor_open_positions()
            result = await health.health_overview()
            self.assertEqual(result.status, "ok")
            completed = result.checks["position_monitor"].last_run_at
            self.assertNotIn("positions", result.model_dump_json())
            self.assertEqual(tasks.monitor_coverage().checked, 0)
            self.assertEqual(tasks.monitor_coverage().positions, 2)
            self.assertEqual(tasks.monitor_health(completed + timedelta(seconds=91)).status, "stale")
            monitor.return_value = {"status": "broker_error", "error": "private broker text"}
            await tasks.monitor_open_positions()
            result = await health.health_overview()
            self.assertEqual(result.status, "degraded")
            self.assertIsNone(tasks.monitor_coverage())
            self.assertEqual(result.checks["position_monitor"].status, "fail")
            self.assertNotIn("private broker text", result.model_dump_json())
            monitor.side_effect = RuntimeError("fixture")
            with self.assertRaises(RuntimeError):
                await tasks.monitor_open_positions()
            self.assertEqual((await health.health_overview()).checks["position_monitor"].status, "fail")


class TradingDestinationTests(unittest.TestCase):
    def test_only_confirmed_live_origin_can_run_live(self):
        for confirmed in (False, True):
            paper = Settings(_env_file=None, alpaca_base_url="https://paper-api.alpaca.markets/",
                             alpaca_live_confirmed=confirmed)
            self.assertFalse(paper.is_live_trading)
        live = "https://api.alpaca.markets"
        self.assertTrue(Settings(_env_file=None, alpaca_base_url=live, alpaca_live_confirmed=True).is_live_trading)
        for url, confirmed in [(live, False), (live + "/paper", True), ("https://unknown.invalid", True)]:
            with self.subTest(url=url), self.assertRaises(ValidationError):
                Settings(_env_file=None, alpaca_base_url=url, alpaca_live_confirmed=confirmed)

    def test_confirmation_cannot_be_omitted_for_live(self):
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, alpaca_base_url="https://api.alpaca.markets")


class TicketTests(unittest.IsolatedAsyncioTestCase):
    def ticket(self, **terms):
        return OrderCreate(**{"symbol": "AAPL", "qty": "1", "side": "buy", **terms})

    def test_price_legs_and_sessions(self):
        for terms in [dict(order_type="limit"), dict(order_type="stop"), dict(limit_price=10),
                      dict(order_type="stop_limit", stop_price=10), dict(extended_hours=True),
                      dict(order_type="limit", limit_price=5, time_in_force="ioc", extended_hours=True),
                      dict(symbol="  "), dict(qty="0.000000001")]:
            with self.subTest(terms=terms), self.assertRaises(ValidationError):
                self.ticket(**terms)
        self.ticket(order_type="limit", limit_price=10, extended_hours=True)
        self.ticket(order_type="stop", stop_price=10)
        self.ticket(order_type="stop_limit", stop_price=10, limit_price=11)

    def test_india_simulator_only_accepts_supported_day_terms(self):
        for terms in [dict(order_type="stop", stop_price=10), dict(order_type="stop_limit", stop_price=10, limit_price=11),
                      dict(time_in_force="gtc"), dict(order_type="limit", limit_price=10, extended_hours=True)]:
            with self.subTest(terms=terms), self.assertRaises(ValidationError):
                self.ticket(symbol="INFY.NS", **terms)
        self.ticket(symbol="INFY.BO", order_type="limit", limit_price=10)

    async def test_paper_default_never_submits_live(self):
        with patch.object(orders, "settings", SimpleNamespace(is_live_trading=True), create=True), \
             patch.object(orders, "execute_order", new_callable=AsyncMock) as execute:
            with self.assertRaises(HTTPException) as raised:
                await orders.submit(self.ticket(), AsyncMock(), "admin")
            self.assertEqual(raised.exception.status_code, 409)
            execute.assert_not_awaited()
            await orders.submit(self.ticket(expected_mode="live"), AsyncMock(), "admin")
            await orders.submit(self.ticket(symbol="INFY.NS"), AsyncMock(), "admin")
            self.assertEqual(execute.await_count, 2)

    async def test_rejection_persists_before_422(self):
        session = AsyncMock()
        result = SimpleNamespace(status=OrderStatus.RISK_REJECTED, reason="market_closed", risk_check={})
        with patch.object(orders, "execute_order", return_value=result), self.assertRaises(HTTPException) as raised:
            await orders.submit(self.ticket(), session, "admin")
        self.assertEqual(raised.exception.status_code, 422)
        session.commit.assert_awaited_once()


class ExecutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = SimpleNamespace(add=Mock(), flush=AsyncMock(), commit=AsyncMock(), refresh=AsyncMock())
        self.pending = self.enterContext(patch.object(execution, "_pending_orders", return_value=[]))
        self.broker = AsyncMock()
        self.broker.get_account.return_value = {"equity": "1000", "last_equity": "1000", "buying_power": "90"}
        self.broker.get_positions.return_value = []
        self.broker.get_clock.return_value = {"is_open": True}
        self.quote = {"ap": 25, "t": datetime.now(timezone.utc).isoformat()}
        self.broker.get_snapshots.return_value = {"AAPL": {"latestQuote": self.quote}}
        self.broker.submit_order.return_value = {"id": "fixture", "status": "pending_new"}
        for target in (risk, execution):
            self.enterContext(patch.object(target, "get_broker", return_value=self.broker))
        self.enterContext(patch.object(risk, "is_trading_enabled", return_value=True))
        self.enterContext(patch.object(risk, "_rate_limiter", risk.RateLimiter(100)))
        self.enterContext(patch.object(risk, "settings", Settings(_env_file=None, max_position_size_pct=10)))

    async def place(self, quantity="2", side=OrderSide.BUY, **terms):
        return await execution.execute_order(self.db, "AAPL", side, Decimal(quantity), **terms)

    async def test_market_buy_uses_current_ask_even_with_signal(self):
        self.assertEqual((await self.place("5", reference_price=Decimal(1))).reason, "position_size_exceeded")
        self.assertEqual((await self.place("4")).reason, "insufficient_buying_power")
        self.broker.submit_order.assert_not_awaited()
        self.assertEqual((await self.place()).status, OrderStatus.SUBMITTED)
        self.broker.submit_order.assert_awaited_once()

    async def test_partial_buy_reserves_only_unfilled_shares_and_one_slot(self):
        self.pending.return_value = [SimpleNamespace(symbol="IBM", qty=Decimal(3), filled_qty=Decimal(2),
                                                     limit_price=None, risk_check={"reference_price": "40"})]
        self.broker.get_positions.return_value = [{"symbol": "IBM", "qty": "2", "market_value": "80"}]
        with patch.object(risk.settings, "max_open_positions", 2):
            result = await self.place()
        self.assertEqual(result.status, OrderStatus.SUBMITTED)
        self.assertEqual(result.risk_check["reserved_positions"], 0)
        self.assertEqual(Decimal(result.risk_check["reserved_buying_power"]), 40)

    async def test_missing_reservation_price_blocks_buy(self):
        self.pending.return_value = [SimpleNamespace(symbol="IBM", qty=Decimal(1), filled_qty=Decimal(0),
                                                     limit_price=None, risk_check={})]
        result = await self.place()
        self.assertEqual(result.reason, "reservation_unavailable")
        self.broker.submit_order.assert_not_awaited()

    async def test_unpriced_or_stale_buy_never_submits(self):
        now = datetime.now(timezone.utc)
        for stamp in [None, "bad", (now - timedelta(minutes=2)).isoformat(), (now + timedelta(minutes=2)).isoformat()]:
            self.quote["t"] = stamp
            self.assertEqual((await self.place()).status, OrderStatus.RISK_REJECTED)
        self.broker.get_snapshots.return_value = {}
        self.assertEqual((await self.place()).status, OrderStatus.RISK_REJECTED)
        self.broker.submit_order.assert_not_awaited()

    async def test_unavailable_clock_blocks_buy(self):
        self.broker.get_clock.side_effect = AlpacaError("offline")
        self.assertEqual((await self.place()).reason, "market_clock_unavailable")
        self.broker.submit_order.assert_not_awaited()

    async def test_strategy_cannot_stack_on_broker_holding(self):
        self.broker.get_positions.return_value = [{"symbol": "AAPL", "qty": "1", "market_value": "25"}]
        result = await self.place(strategy_id="00000000-0000-0000-0000-000000000001")
        self.assertEqual(result.reason, "strategy_position_exists")
        self.broker.submit_order.assert_not_awaited()

    async def test_strategy_cannot_sell_unattributed_holding(self):
        self.broker.get_positions.return_value = [{"symbol": "AAPL", "qty": "2", "avg_entry_price": "25"}]
        self.db.scalar = AsyncMock(return_value=None)
        result = await self.place(side=OrderSide.SELL, strategy_id="00000000-0000-0000-0000-000000000001")
        self.assertEqual(result.reason, "strategy_ownership_unverified")
        self.broker.submit_order.assert_not_awaited()

    async def test_monitor_skips_mixed_holding(self):
        self.broker.get_account.return_value["id"] = "fixture"
        self.broker.get_positions.return_value = [{"symbol": "AAPL", "qty": "3", "current_price": "20", "avg_entry_price": "25"}]
        self.enterContext(patch.object(position_monitor, "get_broker", return_value=self.broker))
        submit = self.enterContext(patch.object(position_monitor, "execute_automated_order", new_callable=AsyncMock))
        position = SimpleNamespace(strategy_id="fixture", qty=Decimal(2), stop_loss_price=Decimal(21), highest_price=Decimal(25))
        session = AsyncMock()
        session.execute.side_effect = [Mock(scalar_one_or_none=lambda: position), Mock(scalar_one_or_none=lambda: None)]
        result = await position_monitor.monitor_positions(session)
        self.assertEqual(result["checked"], 0)
        submit.assert_not_awaited()

    async def test_unlinked_positions_do_not_count_as_monitored(self):
        self.broker.get_account.return_value["id"] = "fixture"
        self.broker.get_positions.return_value = [{"symbol": "AAPL", "qty": "2", "current_price": "20"},
                                                  {"symbol": "MSFT", "qty": "1", "current_price": "0"}]
        self.enterContext(patch.object(position_monitor, "get_broker", return_value=self.broker))
        session = AsyncMock()
        session.execute.return_value = Mock(scalar_one_or_none=lambda: None)
        result = await position_monitor.monitor_positions(session)
        self.assertEqual((result["checked"], result["positions"]), (0, 2))
        self.broker.submit_order.assert_not_awaited()

    async def test_position_exposure_and_available_shares(self):
        self.assertEqual((await self.place(side=OrderSide.SELL)).status, OrderStatus.RISK_REJECTED)
        self.broker.get_positions.return_value = [{"symbol": "AAPL", "qty": "3", "qty_available": "1", "market_value": "75"}]
        self.assertEqual((await self.place()).reason, "position_size_exceeded")
        self.assertEqual((await self.place(side=OrderSide.SELL)).status, OrderStatus.RISK_REJECTED)
        self.broker.submit_order.assert_not_awaited()
        self.assertEqual((await self.place("1", OrderSide.SELL)).status, OrderStatus.SUBMITTED)

    async def test_limit_and_trigger_remain_distinct(self):
        result = await self.place(order_type=OrderType.STOP_LIMIT, limit_price=Decimal(24), stop_price=Decimal(23))
        self.assertEqual(result.limit_price, Decimal(24))
        self.assertEqual(result.risk_check["stop_price"], "23")
        self.broker.get_snapshots.assert_not_awaited()

    async def test_broker_outcomes_are_not_all_submitted(self):
        for status in (OrderStatus.REJECTED, OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED):
            self.broker.submit_order.return_value = {
                "id": "fixture", "status": status.value,
                "filled_qty": "2" if status == OrderStatus.FILLED else "1" if status == OrderStatus.PARTIALLY_FILLED else "0",
                "filled_avg_price": "24.50" if status != OrderStatus.REJECTED else None,
            }
            result = await self.place()
            self.assertEqual(result.status, status)
            if status == OrderStatus.PARTIALLY_FILLED:
                self.assertEqual(result.filled_qty, Decimal(1))
                self.assertEqual(result.avg_fill_price, Decimal("24.50"))

    async def test_broker_denial_is_not_a_timeout(self):
        broker = AlpacaBroker()
        for code, message, expected in [
            (403, "insufficient buying power", OrderStatus.REJECTED),
            (422, "invalid limit price", OrderStatus.REJECTED),
            (422, "client_order_id must be unique", OrderStatus.ERROR),
            (503, "unavailable", OrderStatus.ERROR),
        ]:
            with self.subTest(code=code, message=message):
                response = httpx.Response(code, json={"message": message})
                client = AsyncMock()
                client.post.return_value = response
                with patch.object(broker, "_get_client", return_value=client), patch.object(execution, "get_broker", return_value=broker):
                    result = await self.place()
                self.assertEqual(result.status, expected)
                self.assertNotIn(message, result.reason)
                client.post.assert_awaited_once()

    async def test_ambiguous_submission_preserves_client_reference_without_retry(self):
        self.broker.submit_order.side_effect = httpx.ReadTimeout("offline")
        result = await self.place()
        self.assertEqual(result.status, OrderStatus.ERROR)
        self.assertEqual(result.reason, "broker_outcome_unknown")
        self.broker.submit_order.assert_awaited_once()
        self.assertEqual(self.broker.submit_order.call_args.kwargs["client_order_id"], result.client_order_id)

    async def test_reconcile_by_client_id_then_ignore_stale_partial_fill(self):
        self.broker.submit_order.side_effect = httpx.ReadTimeout("offline")
        order = await self.place()
        responses = [None, {"client_order_id": "other"}, {"client_order_id": order.client_order_id},
                     {"client_order_id": order.client_order_id, "filled_qty": "0", "status": "new"}]

        def reply(request):
            self.assertEqual(request.method, "GET")
            if not order.broker_order_id:
                self.assertEqual(request.url.path, "/v2/orders:by_client_order_id")
                self.assertEqual(request.url.params["client_order_id"], order.client_order_id)
            else:
                self.assertEqual(request.url.path, "/v2/orders/fixture")
            data = responses.pop(0)
            if data is None:
                return httpx.Response(404)
            record = {"id": "fixture", "symbol": "AAPL", "status": "partially_filled", "filled_qty": "1", **data}
            return httpx.Response(200, json=record)

        broker = AlpacaBroker()
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            with patch.object(broker, "_get_client", return_value=client), patch.object(execution, "get_broker", return_value=broker):
                for _ in range(2):
                    await execution.sync_order_status(self.db, order)
                    self.assertEqual(order.reason, "broker_outcome_unknown")
                    self.assertIsNone(order.broker_order_id)
                for _ in range(2):
                    await execution.sync_order_status(self.db, order)
                    self.assertEqual(order.status, OrderStatus.PARTIALLY_FILLED)
                    self.assertEqual(order.filled_qty, Decimal(1))
                    self.assertEqual(order.broker_order_id, "fixture")
                    self.assertIsNone(order.reason)
        self.assertFalse(responses)
        self.broker.submit_order.assert_awaited_once()

    async def test_exit_alert_does_not_claim_unconfirmed_closure(self):
        self.broker.get_account.return_value["id"] = "fixture"
        self.broker.get_positions.return_value = [{"symbol": "AAPL", "qty": "2", "current_price": "20", "avg_entry_price": "25"}]
        self.enterContext(patch.object(position_monitor, "get_broker", return_value=self.broker))
        alert = self.enterContext(patch.object(position_monitor, "emit_alert", new_callable=AsyncMock))
        event = self.enterContext(patch.object(position_monitor, "ws_emit", new_callable=AsyncMock))
        submit = self.enterContext(patch.object(position_monitor, "execute_automated_order", new_callable=AsyncMock))
        position = SimpleNamespace(strategy_id="00000000-0000-0000-0000-000000000001", qty=Decimal(2),
                       avg_entry_price=Decimal(25), stop_loss_price=Decimal(21), highest_price=Decimal(25))
        for status in (OrderStatus.RISK_REJECTED, OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED):
            with self.subTest(status=status):
                session = AsyncMock()
                session.execute.side_effect = [Mock(scalar_one_or_none=lambda: position), Mock(scalar_one_or_none=lambda: None)]
                submit.return_value = SimpleNamespace(status=status, reason=None, filled_qty=Decimal(2) if status == OrderStatus.FILLED else Decimal(0), id="fixture")
                await position_monitor.monitor_positions(session)
                self.assertEqual(event.call_args.args[0] == "position_closed", status == OrderStatus.FILLED)
                self.assertEqual(alert.call_args.kwargs["metadata"]["status"], status.value)