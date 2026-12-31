"""
Alpaca broker adapter.

Thin async wrapper around alpaca-py. Handles both paper and live trading.
Never called directly from routes — always through execution service.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AlpacaError(Exception):
    pass


class OrderRefused(AlpacaError):
    """The broker explicitly declined the order before execution."""


class AlpacaBroker:
    """
    Async HTTP client for Alpaca REST API.
    Using raw httpx rather than alpaca-py to avoid sync/async mismatches.
    """

    def __init__(self) -> None:
        self.base = settings.alpaca_base_url.rstrip("/")
        self.data_base = settings.alpaca_data_url.rstrip("/")
        self.headers = {
            "APCA-API-KEY-ID": settings.alpaca_api_key,
            "APCA-API-SECRET-KEY": settings.alpaca_secret_key,
            "Content-Type": "application/json",
        }
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                headers=self.headers, timeout=30.0, http2=False
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # ── Account ─────────────────────────────────────────────────
    async def get_account(self) -> dict[str, Any]:
        c = await self._get_client()
        r = await c.get(f"{self.base}/v2/account")
        if r.status_code != 200:
            raise AlpacaError(f"get_account failed: {r.status_code} {r.text}")
        return r.json()

    async def get_positions(self) -> list[dict[str, Any]]:
        c = await self._get_client()
        r = await c.get(f"{self.base}/v2/positions")
        if r.status_code != 200:
            raise AlpacaError(f"get_positions failed: {r.status_code} {r.text}")
        return r.json()

    async def get_clock(self) -> dict[str, Any]:
        c = await self._get_client()
        r = await c.get(f"{self.base}/v2/clock")
        if r.status_code != 200:
            raise AlpacaError(f"get_clock failed: {r.status_code} {r.text}")
        return r.json()

    # ── Orders ──────────────────────────────────────────────────
    async def submit_order(
        self,
        symbol: str,
        qty: Decimal,
        side: str,
        order_type: str = "market",
        time_in_force: str = "day",
        limit_price: Decimal | None = None,
        stop_price: Decimal | None = None,
        client_order_id: str | None = None,
        extended_hours: bool = False,
    ) -> dict[str, Any]:
        c = await self._get_client()
        # Alpaca uses "stop_limit" as order type
        alpaca_type = "stop_limit" if order_type == "stop_limit" else order_type
        payload: dict[str, Any] = {
            "symbol": symbol,
            "qty": str(qty),
            "side": side,
            "type": alpaca_type,
            "time_in_force": time_in_force,
        }
        if limit_price is not None:
            payload["limit_price"] = str(limit_price)
        if stop_price is not None:
            payload["stop_price"] = str(stop_price)
        if client_order_id:
            payload["client_order_id"] = client_order_id
        if extended_hours:
            payload["extended_hours"] = True

        r = await c.post(f"{self.base}/v2/orders", json=payload)
        if r.status_code in (400, 401, 403, 422):
            message = str(r.json().get("message") or "").lower()
            if message and not any(term in message for term in ("client_order_id", "client order id", "duplicate", "already exists")):
                raise OrderRefused(f"Order refused: {r.status_code}")
        if r.status_code not in (200, 201):
            raise AlpacaError(f"submit_order failed: {r.status_code}")
        return r.json()

    async def lookup_order(self, broker_order_id: str | None, client_order_id: str) -> dict[str, Any] | None:
        client = await self._get_client()
        if broker_order_id:
            response = await client.get(f"{self.base}/v2/orders/{broker_order_id}")
        else:
            response = await client.get(f"{self.base}/v2/orders:by_client_order_id", params={"client_order_id": client_order_id})
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise AlpacaError(f"Order lookup failed: {response.status_code}")
        return response.json()

    async def cancel_order(self, order_id: str) -> None:
        c = await self._get_client()
        r = await c.delete(f"{self.base}/v2/orders/{order_id}")
        if r.status_code not in (204, 200):
            raise AlpacaError(f"cancel_order failed: {r.status_code} {r.text}")

    async def has_open_orders(self) -> bool:
        client = await self._get_client()
        response = await client.get(f"{self.base}/v2/orders", params={"status": "open", "limit": 1})
        if response.status_code != 200:
            raise AlpacaError("Could not verify open orders")
        items = response.json()
        if not isinstance(items, list):
            raise AlpacaError("Invalid open orders response")
        return bool(items)

    async def cancel_all_orders(self) -> None:
        c = await self._get_client()
        r = await c.delete(f"{self.base}/v2/orders")
        if r.status_code not in (207, 200, 204):
            raise AlpacaError(f"cancel_all failed: {r.status_code} {r.text}")
        if r.status_code == 207 and any(not 200 <= int(item["status"]) < 300 for item in r.json()):
            raise AlpacaError("Some cancellation requests failed")

    async def close_all_positions(self, cancel_orders: bool = True) -> list[dict]:
        c = await self._get_client()
        r = await c.delete(
            f"{self.base}/v2/positions",
            params={"cancel_orders": "true" if cancel_orders else "false"},
        )
        if r.status_code not in (207, 200):
            raise AlpacaError(f"close_all_positions failed: {r.status_code} {r.text}")
        return r.json()

    # ── Market data ─────────────────────────────────────────────
    async def get_snapshots(self, symbols: list[str]) -> dict[str, Any]:
        """Fetch latest quote/trade snapshots for multiple symbols."""
        c = await self._get_client()
        r = await c.get(
            f"{self.data_base}/v2/stocks/snapshots",
            params={"symbols": ",".join(s.upper() for s in symbols), "feed": "iex"},
        )
        if r.status_code != 200:
            raise AlpacaError(f"get_snapshots failed: {r.status_code} {r.text}")
        return r.json()

    async def get_news(
        self,
        symbols: list[str] | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Fetch latest news articles from Alpaca."""
        c = await self._get_client()
        params: dict[str, Any] = {"limit": limit, "sort": "desc"}
        if symbols:
            params["symbols"] = ",".join(s.upper() for s in symbols)
        r = await c.get(f"{self.data_base}/v1beta1/news", params=params)
        if r.status_code != 200:
            raise AlpacaError(f"get_news failed: {r.status_code} {r.text}")
        return r.json().get("news", [])

    async def get_trades(
        self,
        symbol: str,
        limit: int = 200,
        start: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Latest trade prints for the time-and-sales feed (free IEX tier).

        Defaults to a 7-day lookback so weekends still return the most recent
        Friday session.
        """
        c = await self._get_client()
        if start is None:
            start = datetime.now(timezone.utc) - timedelta(days=7)
        params: dict[str, Any] = {
            "limit": limit,
            "feed": "iex",
            "start": start.isoformat(),
        }
        r = await c.get(f"{self.data_base}/v2/stocks/{symbol}/trades", params=params)
        if r.status_code != 200:
            raise AlpacaError(f"get_trades failed: {r.status_code} {r.text}")
        return r.json().get("trades") or []

    async def get_quotes(
        self,
        symbol: str,
        limit: int = 200,
        start: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Intraday bid/ask history. Default lookback is 7 days."""
        c = await self._get_client()
        if start is None:
            start = datetime.now(timezone.utc) - timedelta(days=7)
        params: dict[str, Any] = {
            "limit": limit,
            "feed": "iex",
            "start": start.isoformat(),
        }
        r = await c.get(f"{self.data_base}/v2/stocks/{symbol}/quotes", params=params)
        if r.status_code != 200:
            raise AlpacaError(f"get_quotes failed: {r.status_code} {r.text}")
        return r.json().get("quotes") or []

    async def get_movers(self, top: int = 25) -> dict[str, Any]:
        """Top gainers and losers via Alpaca screener."""
        c = await self._get_client()
        r = await c.get(
            f"{self.data_base}/v1beta1/screener/stocks/movers",
            params={"top": top},
        )
        if r.status_code != 200:
            raise AlpacaError(f"get_movers failed: {r.status_code} {r.text}")
        return r.json()

    async def get_most_actives(self, top: int = 25, by: str = "volume") -> dict[str, Any]:
        """Most-active symbols by volume or trade count."""
        c = await self._get_client()
        r = await c.get(
            f"{self.data_base}/v1beta1/screener/stocks/most-actives",
            params={"top": top, "by": by},
        )
        if r.status_code != 200:
            raise AlpacaError(f"get_most_actives failed: {r.status_code} {r.text}")
        return r.json()

    async def get_crypto_snapshots(self, symbols: list[str]) -> dict[str, Any]:
        """Crypto snapshots. Symbols use slash form, e.g. BTC/USD."""
        c = await self._get_client()
        r = await c.get(
            f"{self.data_base}/v1beta3/crypto/us/snapshots",
            params={"symbols": ",".join(symbols)},
        )
        if r.status_code != 200:
            raise AlpacaError(f"get_crypto_snapshots failed: {r.status_code} {r.text}")
        return r.json().get("snapshots", {})

    async def get_crypto_bars(
        self,
        symbol: str,
        timeframe: str = "1Day",
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Crypto OHLCV bars."""
        c = await self._get_client()
        params: dict[str, Any] = {
            "symbols": symbol,
            "timeframe": timeframe,
            "limit": limit,
        }
        if start:
            params["start"] = start.isoformat()
        if end:
            params["end"] = end.isoformat()
        r = await c.get(f"{self.data_base}/v1beta3/crypto/us/bars", params=params)
        if r.status_code != 200:
            raise AlpacaError(f"get_crypto_bars failed: {r.status_code} {r.text}")
        data = r.json()
        return data.get("bars", {}).get(symbol) or []

    async def get_bars(
        self,
        symbol: str,
        timeframe: str = "1Day",
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        c = await self._get_client()
        params: dict[str, Any] = {
            "timeframe": timeframe,
            "limit": limit,
            "adjustment": "raw",
            "feed": "iex",  # iex is free tier
        }
        if start:
            params["start"] = start.isoformat()
        if end:
            params["end"] = end.isoformat()

        all_bars: list[dict] = []
        while True:
            r = await c.get(f"{self.data_base}/v2/stocks/{symbol}/bars", params=params)
            if r.status_code != 200:
                raise AlpacaError(f"get_bars failed: {r.status_code} {r.text}")
            data = r.json()
            all_bars.extend(data.get("bars") or [])
            next_token = data.get("next_page_token")
            if not next_token:
                break
            params["page_token"] = next_token
        return all_bars

    async def get_multi_bars(
        self,
        symbols: list[str],
        timeframe: str = "1Day",
        start: datetime | None = None,
        end: datetime | None = None,
        adjustment: str = "split",
    ) -> dict[str, list[dict[str, Any]]]:
        """Bars for many symbols in one (paginated) call -> {symbol: [bars]}.

        Used for batch comparisons (subsector performance) where one request per
        symbol would be slow. Callers should keep batches to ~100 symbols.
        """
        c = await self._get_client()
        params: dict[str, Any] = {
            "symbols": ",".join(s.upper() for s in symbols),
            "timeframe": timeframe,
            "limit": 10000,
            "adjustment": adjustment,
            "feed": "iex",
        }
        if start:
            params["start"] = start.isoformat()
        if end:
            params["end"] = end.isoformat()

        out: dict[str, list[dict[str, Any]]] = {}
        while True:
            r = await c.get(f"{self.data_base}/v2/stocks/bars", params=params)
            if r.status_code != 200:
                raise AlpacaError(f"get_multi_bars failed: {r.status_code} {r.text}")
            data = r.json()
            for sym, bars in (data.get("bars") or {}).items():
                out.setdefault(sym, []).extend(bars or [])
            token = data.get("next_page_token")
            if not token:
                break
            params["page_token"] = token
        return out


# Singleton
_broker: AlpacaBroker | None = None


def get_broker(market: Any = None):
    """
    Resolve the broker for a market.

    Defaults to the Alpaca broker (US). Indian / simulated markets resolve to a
    Redis-backed paper broker. The import of the sim broker is lazy to avoid a
    circular import (sim_broker → market_data → broker).
    """
    from app.core.markets import Market, get_market

    if market is not None and get_market(market) != Market.US:
        from app.services.sim_broker import get_sim_broker
        return get_sim_broker(market)

    global _broker
    if _broker is None:
        _broker = AlpacaBroker()
    return _broker
