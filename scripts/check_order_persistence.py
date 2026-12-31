"""Exercise manual orders on disposable socket-only PostgreSQL. Run with python -I scripts/check_order_persistence.py."""
import asyncio
from datetime import UTC, datetime
from decimal import Decimal
import gzip
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


async def check_orders():
    from app import tasks
    from app.api import orders
    from app.core.db import AsyncSessionLocal, engine
    from app.core.models import AuditLog, Order, OrderSide, OrderStatus
    from app.services import execution, risk

    api = FastAPI()
    api.include_router(orders.router, prefix="/api")
    assert "broker_account_id" not in api.openapi()["components"]["schemas"]["OrderRead"]["properties"]
    api.dependency_overrides[orders.require_admin] = lambda: "fixture"
    broker = AsyncMock()
    broker.get_account.return_value = dict(equity="1000", last_equity="1000", buying_power="500")
    broker.get_positions.return_value = []
    broker.get_clock.return_value = dict(is_open=True)
    broker.submit_order.return_value = dict(id="fixture-01", status="partially_filled", filled_qty="1", filled_avg_price="24.99")
    payload = dict(symbol="AAPL", side="buy", qty="2", order_type="stop_limit", limit_price="25",
                   stop_price="24.50", expected_mode="paper", request_id=str(uuid4()))
    transport = httpx.ASGITransport(app=api)
    with patch.object(risk, "get_broker", return_value=broker), patch.object(execution, "get_broker", return_value=broker), \
         patch.object(risk, "is_trading_enabled", return_value=True):
        async with httpx.AsyncClient(transport=transport, base_url="http://fixture") as client:
            reject = await client.post("/api/orders", json=dict(payload, request_id=str(uuid4()), qty="20"))
            assert reject.status_code == 422 and reject.json()["detail"]["reason"] == "position_size_exceeded"
            broker.submit_order.assert_not_awaited()
            responses = await asyncio.gather(*(client.post("/api/orders", json=payload) for _ in range(2)))
            assert sorted(response.status_code for response in responses) == [201, 409]
            broker.submit_order.assert_awaited_once()
            broker.submit_order.side_effect = httpx.ReadTimeout("fixture")
            uncertain = await client.post("/api/orders", json=dict(payload, request_id=str(uuid4()), symbol="MSFT"))
            assert uncertain.json()["reason"] == "broker_outcome_unknown"
            assert broker.submit_order.await_count == 2
            for symbol in ("AAPL", "MSFT"):
                blocked = await client.post("/api/orders", json=dict(payload, symbol=symbol, request_id=str(uuid4())))
                assert blocked.status_code == 422 and blocked.json()["detail"]["reason"] == "order_in_progress", blocked.text
            broker.submit_order.assert_awaited()
            assert broker.submit_order.await_count == 2
            broker.submit_order.side_effect = lambda **terms: {"id": str(uuid4()), "status": "new"}
            concurrent = await asyncio.gather(*(
                client.post("/api/orders", json=dict(payload, symbol="META", request_id=str(uuid4()))) for _ in range(2)
            ))
            assert sorted(response.status_code for response in concurrent) == [201, 422]
            assert broker.submit_order.await_count == 3
            active = next(response.json() for response in concurrent if response.status_code == 201)
            broker.lookup_order.return_value = dict(id=active["broker_order_id"], client_order_id=active["client_order_id"],
                                                    symbol="META", status="filled", filled_qty="2", filled_avg_price="25")
            async with AsyncSessionLocal() as background:
                stale = await background.scalar(select(Order).where(Order.client_order_id == active["client_order_id"]))
                synced = await client.post(f"/api/orders/{active['id']}/sync")
                assert synced.status_code == 200 and synced.json()["status"] == "filled", synced.text
                broker.lookup_order.return_value = dict(broker.lookup_order.return_value, status="partially_filled", filled_qty="1")
                await execution.sync_order_status(background, stale)
                await background.commit()
                assert stale.status == OrderStatus.FILLED and stale.filled_qty == 2, "stale poll overwrote committed fill"
            subsequent = await client.post("/api/orders", json=dict(payload, symbol="META", request_id=str(uuid4())))
            assert subsequent.status_code == 201, subsequent.text
            assert broker.submit_order.await_count == 4
            broker.get_snapshots.return_value = {"NVDA": {"latestQuote": {"ap": 25, "t": datetime.now(UTC).isoformat()}}}
            broker.submit_order.side_effect = asyncio.CancelledError()
            signal = dict(symbol="NVDA", side=OrderSide.BUY, qty=Decimal(1), reference_price=Decimal(25),
                          strategy_id=None, actor="strategy:fixture")
            try:
                await execution.execute_automated_order(**signal)
            except asyncio.CancelledError:
                pass
            else:
                raise AssertionError("Expected an interrupted dispatch")
            blocked = await execution.execute_automated_order(**signal)
            assert blocked.reason == "order_in_progress" and broker.submit_order.await_count == 5
            async with AsyncSessionLocal() as session:
                pending = await session.scalar(select(Order).where(Order.reason == "awaiting_broker"))
                assert pending and pending.symbol == "NVDA"
                broker.lookup_order.return_value = dict(id="recovered", client_order_id=pending.client_order_id,
                                                        symbol="NVDA", status="new")
                await execution.sync_order_status(session, pending)
                await session.commit()
                assert pending.status == OrderStatus.ACCEPTED and broker.submit_order.await_count == 5
            broker.lookup_order.reset_mock()

            def lookup(broker_id, client_id):
                if broker.lookup_order.call_count == 1:
                    raise httpx.ReadTimeout("single unavailable order")
                return None

            broker.lookup_order.side_effect = lookup
            with patch.object(tasks, "ws_emit", new_callable=AsyncMock):
                await tasks.sync_open_orders()
            assert broker.lookup_order.await_count == 3, "one lookup prevented reconciliation of other orders"

            async def slow_ack(**terms):
                async with AsyncSessionLocal() as session:
                    pending = await session.scalar(select(Order).where(Order.client_order_id == terms["client_order_id"]))
                    assert pending.reason == "awaiting_broker"
                    broker.lookup_order.side_effect = None
                    broker.lookup_order.return_value = dict(id="early-fill", client_order_id=terms["client_order_id"],
                                                            symbol="AMD", status="filled", filled_qty="2", filled_avg_price="25")
                    await execution.sync_order_status(session, pending)
                    await session.commit()
                return dict(id="early-fill", status="new")

            broker.submit_order.side_effect = slow_ack
            late = await client.post("/api/orders", json=dict(payload, symbol="AMD", request_id=str(uuid4())))
            assert late.json()["status"] == "filled", "late acknowledgment overwrote a broker-confirmed fill"
    async with AsyncSessionLocal() as session:
        rows = (await session.scalars(select(Order))).all()
        audit = (await session.scalars(select(AuditLog))).all()
        assert len(rows) == 11
        assert {order.status for order in rows} == {OrderStatus.RISK_REJECTED, OrderStatus.PARTIALLY_FILLED,
                               OrderStatus.ERROR, OrderStatus.FILLED, OrderStatus.ACCEPTED}
        assert all(order.limit_price == 25 and order.risk_check["stop_price"] == "24.50" for order in rows if order.symbol != "NVDA")
        assert {row.resource for row in audit} == {f"order:{order.id}" for order in rows}
        assert any(row.action == "order_rejected" and not row.success for row in audit)
    with (patch.object(risk, "get_broker", return_value=broker),
          patch.object(execution, "get_broker", return_value=broker),
          patch.object(risk, "is_trading_enabled", return_value=True),
          patch.object(risk, "_rate_limiter", risk.RateLimiter(100)),
          patch.object(orders, "settings", is_live_trading=True),
          patch.object(execution, "settings", is_live_trading=True)):
        broker.get_account.return_value = dict(equity="1000", last_equity="1000", buying_power="100")
        broker.submit_order.reset_mock()
        broker.submit_order.side_effect = lambda **terms: {"id": str(uuid4()), "status": "new"}

        async def buy(symbol):
            return await client.post("/api/orders", json=dict(payload, symbol=symbol, request_id=str(uuid4()),
                                                             limit_price="30", expected_mode="live"))

        async with httpx.AsyncClient(transport=transport, base_url="http://fixture") as client:
            competing = await asyncio.gather(buy("IBM"), buy("INTC"))
            assert sorted(response.status_code for response in competing) == [201, 422], [response.text for response in competing]
            broker.submit_order.assert_awaited_once()
            active = next(response.json() for response in competing if response.status_code == 201)
            denied = next(response.json()["detail"] for response in competing if response.status_code == 422)
            assert denied["reason"] == "insufficient_buying_power", denied
            assert Decimal(denied["risk_check"]["reserved_buying_power"]) == 60
            broker.lookup_order.return_value = dict(id=active["broker_order_id"], client_order_id=active["client_order_id"],
                                                    symbol=active["symbol"], status="canceled", filled_qty="0")
            canceled = await client.post(f"/api/orders/{active['id']}/sync")
            assert canceled.json()["status"] == "canceled", canceled.text
            assert (await buy("SHOP")).status_code == 201
            broker.get_account.return_value["buying_power"] = "500"
            with patch.object(risk.settings, "max_open_positions", 2):
                competing = await asyncio.gather(buy("DIS"), buy("ORCL"))
                assert sorted(response.status_code for response in competing) == [201, 422], "overbooked final slot"
                denied = next(response.json()["detail"] for response in competing if response.status_code == 422)
                assert denied["reason"] == "max_positions_reached", denied
                assert denied["risk_check"]["reserved_positions"] == 2
                assert broker.submit_order.await_count == 3
    await check_boot_guard()
    await engine.dispose()


async def check_boot_guard():
        from app.services import backup, control

        with (patch.object(backup, "configured", return_value=True),
                    patch.object(backup.settings, "backup_autorestore", True),
                    patch.object(backup, "restore_latest", return_value={}) as restore,
                    patch.object(control, "set_trading_enabled") as halt,
                    patch.object(control, "set_strategies_enabled") as pause):
                await backup.boot_restore()
                restore.assert_not_awaited()
                halt.assert_not_awaited()
                pause.assert_not_awaited()


async def check_strategy_restore(session):
    from app.core.models import Strategy, StrategyStatus
    from app.services.backup import restore_state

    session.add(Strategy(name="existing", strategy_type="fixture", status=StrategyStatus.ACTIVE))
    await session.commit()
    rows = [{"id": str(uuid4()), "name": state.value, "strategy_type": "fixture", "status": state.value}
            for state in StrategyStatus]
    rows.append(dict(rows[0], id=str(uuid4()), name="existing", status="disabled"))
    snapshot = {"tables": {"strategies": rows}}
    for expected in (3, 0):
        written = await restore_state(session, snapshot)
        assert written["strategies"] == expected, written
        statuses = dict((await session.execute(select(Strategy.name, Strategy.status))).all())
        assert statuses == {"active": StrategyStatus.PAUSED, "paused": StrategyStatus.PAUSED,
                            "disabled": StrategyStatus.DISABLED, "existing": StrategyStatus.ACTIVE}, statuses


async def check_owned_position(session, broker):
    from app.core.models import OrderSide, OrderStatus, OrderType, Position, Strategy, StrategyStatus
    from app.services import execution, position_monitor

    strategy = Strategy(name="entry", strategy_type="fixture", status=StrategyStatus.ACTIVE,
                        stop_loss_pct=Decimal(5), take_profit_pct=Decimal(10))
    session.add(strategy)
    await session.commit()
    broker.get_account.return_value.update(id="paper-account", buying_power="1000")
    broker.submit_order.return_value = dict(id="entry-id", status="new")
    symbol = "COST"
    holding = select(Position).where(Position.symbol == symbol).execution_options(populate_existing=True)
    entry = await execution.execute_order(session, symbol, OrderSide.BUY, Decimal("2.5"),
                                          order_type=OrderType.LIMIT, limit_price=Decimal(26), strategy_id=strategy.id)
    await session.commit()
    assert entry.status == OrderStatus.ACCEPTED and await session.scalar(holding) is None
    response = dict(id="entry-id", client_order_id=entry.client_order_id, symbol=symbol)
    broker.lookup_order.return_value = dict(response, status="partially_filled", filled_qty="1", filled_avg_price="24")
    await execution.sync_order_status(session, entry)
    await session.commit()
    assert await session.scalar(holding) is None, "working entry was treated as fully managed"
    broker.lookup_order.return_value = dict(response, status="filled", filled_qty="2.5", filled_avg_price="25")
    await execution.sync_order_status(session, entry)
    await session.commit()
    await execution.sync_order_status(session, entry)
    position = await session.scalar(holding)
    assert position and position.entry_order_id == entry.id, "confirmed strategy fill was not attributed"
    assert position.qty == Decimal("2.5") and position.avg_entry_price == 25
    assert position.stop_loss_price == Decimal("23.75") and position.take_profit_price == Decimal("27.50")
    broker.get_positions.return_value = [dict(symbol=symbol, qty="2.5", avg_entry_price="25", current_price="22")]
    broker.submit_order.reset_mock()

    async def exit_position():
        sale = await execution.execute_order(session, symbol, OrderSide.SELL, Decimal("2.5"), strategy_id=strategy.id)
        await session.commit()
        return sale

    broker.get_account.return_value["id"] = "other-account"
    assert (await exit_position()).reason == "strategy_ownership_unverified"
    with (patch.object(position_monitor, "get_broker", return_value=broker),
          patch.object(position_monitor, "execute_automated_order") as place):
        coverage = await position_monitor.monitor_positions(session)
        assert coverage["checked"] == 0, "wrong account counted as monitored"
        place.assert_not_awaited()
    broker.get_account.return_value["id"] = "paper-account"
    broker.get_positions.return_value[0]["avg_entry_price"] = "26"
    assert (await exit_position()).reason == "strategy_ownership_unverified"
    broker.submit_order.assert_not_awaited()
    broker.get_positions.return_value[0]["avg_entry_price"] = "25"
    broker.submit_order.return_value = dict(id="exit-id", status="filled", filled_qty="2.5", filled_avg_price="22")
    sessions = async_sessionmaker(session.bind, expire_on_commit=False, autoflush=False)
    with (patch.object(position_monitor, "get_broker", return_value=broker),
          patch.object(execution, "AsyncSessionLocal", sessions),
          patch.object(position_monitor, "emit_alert"), patch.object(position_monitor, "ws_emit") as event):
        coverage = await position_monitor.monitor_positions(session)
        assert coverage == {"status": "ok", "checked": 1, "positions": 1, "triggered": 1}, coverage
        assert event.await_args.args[0] == "position_closed"
        assert broker.submit_order.await_args.kwargs["qty"] == Decimal("2.5")
        assert await session.scalar(holding) is None
    assert (await exit_position()).reason == "strategy_ownership_unverified", "stale broker holding sold twice"
    broker.submit_order.assert_awaited_once()

    async def open_position():
        broker.get_positions.return_value = []
        broker.submit_order.return_value = dict(id=str(uuid4()), status="filled", filled_qty="2.5", filled_avg_price="25")
        opened = await execution.execute_order(session, symbol, OrderSide.BUY, Decimal("2.5"),
                                                order_type=OrderType.LIMIT, limit_price=Decimal(26), strategy_id=strategy.id)
        await session.commit()
        assert (await session.scalar(holding)).entry_order_id == opened.id
        broker.get_positions.return_value = [dict(symbol=symbol, qty="2.5", avg_entry_price="25", current_price="25")]

    await open_position()
    broker.submit_order.return_value = dict(id="partial-exit", status="partially_filled", filled_qty="1", filled_avg_price="25")
    partial = await exit_position()
    for state in ("partially_filled", "canceled"):
        broker.lookup_order.return_value = dict(broker.submit_order.return_value, client_order_id=partial.client_order_id,
                                                symbol=symbol, status=state)
        await execution.sync_order_status(session, partial)
        await session.commit()
        assert (await session.scalar(holding)).qty == Decimal("1.5"), "double-counted partial sale"
    broker.get_positions.return_value[0]["qty"] = "1.5"
    broker.submit_order.return_value = dict(id="manual-exit", status="filled", filled_qty="1", filled_avg_price="25")
    manual = await execution.execute_order(session, symbol, OrderSide.SELL, Decimal(1))
    await session.commit()
    assert manual.status == OrderStatus.FILLED and await session.scalar(holding) is None

    await open_position()
    broker.cancel_all_orders.return_value = []
    broker.close_all_positions.return_value = []
    broker.get_positions.return_value = []
    broker.has_open_orders.return_value = False
    result = await execution.emergency_liquidate_all(session, "fixture", "drill")
    await session.commit()
    assert result["status"] == "verified_flat"
    assert await session.scalar(holding) is None, "verified liquidation left a saleable strategy position"


async def verify_restored_orders(directory: str):
    from app.core.db import engine
    from app.core.models import Order, OrderSide, OrderStatus, OrderType
    from app.services import execution, risk

    restored = create_async_engine(f"postgresql+asyncpg://fixture@/restored?host={directory}")
    try:
        async with engine.connect() as source, restored.connect() as target:
            for query in ("SELECT * FROM orders ORDER BY id", "SELECT * FROM audit_log ORDER BY id",
                          "SELECT version_num FROM alembic_version"):
                expected = (await source.execute(text(query))).all()
                actual = (await target.execute(text(query))).all()
                assert expected and actual == expected, f"restore mismatch: {query}"
        broker = AsyncMock()
        broker.get_account.return_value = dict(equity="1000", last_equity="1000", buying_power="180")
        broker.get_positions.return_value = []
        broker.get_clock.return_value = dict(is_open=True)
        with (patch.object(risk, "get_broker", return_value=broker),
              patch.object(execution, "get_broker", return_value=broker),
              patch.object(risk, "is_trading_enabled", return_value=True),
              patch.object(risk, "_rate_limiter", risk.RateLimiter(100))):
            async with AsyncSession(restored, expire_on_commit=False) as session:
                for symbol, reason in (("MSFT", "order_in_progress"), ("NFLX", "insufficient_buying_power")):
                    blocked = await execution.execute_order(session, symbol, OrderSide.BUY, Decimal(2),
                                                            order_type=OrderType.LIMIT, limit_price=Decimal(25))
                    assert blocked.reason == reason, blocked.reason
                    await session.commit()
                assert Decimal(blocked.risk_check["reserved_buying_power"]) == 150
                uncertain = await session.scalar(select(Order).where(Order.reason == "broker_outcome_unknown"))
                assert uncertain.symbol == "MSFT"
                broker.lookup_order.return_value = dict(id="resolved", client_order_id=uncertain.client_order_id,
                                                        symbol="MSFT", status="canceled", filled_qty="0")
                await execution.sync_order_status(session, uncertain)
                await session.commit()
                assert uncertain.status == OrderStatus.CANCELED
                broker.lookup_order.assert_awaited_once_with(None, uncertain.client_order_id)
                broker.submit_order.assert_not_awaited()
                await check_strategy_restore(session)
                await check_owned_position(session, broker)
    finally:
        await restored.dispose()
        await engine.dispose()


def check_backup(root: Path, directory: str):
    backup_dir = Path(directory) / "backups"
    script = ["bash", str(root / "scripts" / "backup_db.sh")]
    env = {"PATH": os.environ["PATH"], "BACKUP_DIR": str(backup_dir),
           "DATABASE_URL_SYNC": f"postgresql://fixture@/missing?host={directory}"}
    failed = subprocess.run(script, env=env, capture_output=True)
    assert failed.returncode != 0 and b"missing" in failed.stderr, failed.stderr
    assert not list(backup_dir.glob("lodestar-*.sql.gz")), "failed dump published an incomplete backup"
    env["DATABASE_URL_SYNC"] = f"postgresql+psycopg2://fixture@/postgres?host={directory}"
    subprocess.run(script, env=env, check=True, stdout=subprocess.DEVNULL)
    archive, = backup_dir.glob("lodestar-*.sql.gz")
    assert not archive.stat().st_mode & 0o077, "backup file is readable outside its owner"
    assert not list(backup_dir.glob(".lodestar-dump.*"))
    connection = ["-h", directory, "-U", "fixture"]
    subprocess.run(["createdb", *connection, "restored"], env=env, check=True)
    subprocess.run(["psql", "-X", *connection, "-d", "restored", "--single-transaction", "-v", "ON_ERROR_STOP=1", "-f", "-"],
                   input=gzip.decompress(archive.read_bytes()), env=env, check=True, stdout=subprocess.DEVNULL)
    asyncio.run(verify_restored_orders(directory))


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.append(str(root))
    with TemporaryDirectory(prefix="lodestar-orders-", dir="/tmp") as directory:
        os.chdir(directory)
        data = str(Path(directory) / "pgdata")
        subprocess.run(["initdb", "-D", data, "-U", "fixture", "--auth-host=reject", "--auth-local=trust",
                        "--no-locale", "-E", "UTF8"], check=True, stdout=subprocess.DEVNULL)
        control = ["pg_ctl", "-D", data, "-w"]
        subprocess.run([*control, "-l", "postgres.log", "-o", f"-c listen_addresses='' -k {directory}", "start"], check=True)
        try:
            url = f"postgresql+asyncpg://fixture@/postgres?host={directory}"
            with patch.dict(os.environ, {"DATABASE_URL": url}, clear=True), patch("dotenv.load_dotenv", return_value=False):
                config = Config(str(root / "alembic.ini"))
                config.set_main_option("script_location", str(root / "alembic"))
                command.upgrade(config, "head")
                asyncio.run(check_orders())
                command.downgrade(config, "0012")
                command.upgrade(config, "head")
            check_backup(root, directory)
        finally:
            subprocess.run([*control, "-m", "fast", "stop"], check=True)
            os.chdir(root)
    print("Order persistence, concurrent reservations, audit and full backup recovery checks passed")


if __name__ == "__main__":
    main()