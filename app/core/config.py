"""
Central configuration with enterprise safety defaults.
Paper trading is REQUIRED to be explicitly disabled for live trading.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PAPER_ORIGIN = "https://paper-api.alpaca.markets"
LIVE_ORIGIN = "https://api.alpaca.markets"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Environment ────────────────────────────────────────────
    app_env: Literal["development", "production"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"
    # Comma-separated list, e.g. "https://quant.onrender.com,https://example.com".
    # In dev, leave blank to fall back to the localhost defaults in main.py.
    cors_origins: str = ""

    # ── Security ───────────────────────────────────────────────
    secret_key: str = Field(default="change-me-use-openssl-rand-hex-32")
    access_token_expire_minutes: int = 60 * 24  # 24h
    admin_username: str = "admin"
    admin_password: str = "admin"

    # ── Database ───────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://quantuser:changeme@localhost/quantdb"
    database_url_sync: str = "postgresql+psycopg2://quantuser:changeme@localhost/quantdb"

    # ── Redis (control state + WebSocket pub/sub) ──────────────
    redis_url: str = "redis://localhost:6379/0"
    # Cap the shared connection pool so concurrent work (e.g. the sentiment
    # scanner fan-out) can't exceed a managed Redis provider's client limit
    # ("max number of clients reached"). Tune via REDIS_MAX_CONNECTIONS.
    redis_max_connections: int = 12

    # ── Alpaca Brokerage ───────────────────────────────────────
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    # ENTERPRISE SAFETY: paper URL is the default. Changing to live requires
    # BOTH (a) editing this URL and (b) setting ALPACA_LIVE_CONFIRMED=true
    alpaca_base_url: str = PAPER_ORIGIN
    alpaca_data_url: str = "https://data.alpaca.markets"
    alpaca_live_confirmed: bool = False  # Must be explicitly set to enable live trading

    # Shared secret for POST /api/webhooks/alpaca (sent as X-Webhook-Secret).
    # Empty = endpoint disabled, so nobody can inject fake order events.
    webhook_secret: str = ""

    # Finnhub (optional): fallback for analyst / insider / earnings data when
    # Yahoo blocks the deploy's egress IP (it does on Render). Free key at finnhub.io.
    finnhub_api_key: str = ""

    # Financial Modeling Prep (optional): analyst price targets when Yahoo is
    # blocked (Finnhub's price-target endpoint is premium). Free key at financialmodelingprep.com.
    fmp_api_key: str = ""

    # Google Gemini (optional): writes the AI company snapshot on a subsector page, using Gemini's
    # built-in Google Search grounding. Key from aistudio.google.com ("AIza…") or a Vertex AI Express
    # Mode key ("AQ.…", needs the Vertex AI API enabled on its project). Never logged or returned.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"       # tried first
    gemini_fallback_model: str = "gemma-4-31b-it"     # used when the first is rate-limited, overloaded or unavailable
    gemini_api_base: str = ""        # override the endpoint prefix (…/models); empty = try AI Studio, then Vertex
    ai_summary_daily_limit: int = 10  # generations per non-admin user per day
    # Background fill: write up subsectors that have no snapshot yet (then top up ones that miss names), a few
    # an hour, so visitors never wait. Backs off when Google reports a rate/daily limit. Off with AI_SUMMARY_PREWARM=false.
    ai_summary_prewarm: bool = True
    ai_summary_prewarm_minutes: int = Field(default=15, ge=1, le=1440)   # one subsector per tick
    ai_summary_prewarm_daily: int = Field(default=60, ge=1, le=500)      # most subsectors started per day

    # Durable copy of the app's own state (users, watchlists, strategies, subsector edits, AI snapshots…), kept
    # outside the database so a deleted/expired DB can be rebuilt. Written to a branch of a GitHub repo (never
    # main) with a fine-grained token that has Contents: read & write on it. Holds no password hashes or API keys.
    # BACKUP_PASSPHRASE is optional: set it to encrypt the file (advised when the repo is public) — and keep it
    # somewhere other than Render too, because without it the copy cannot be opened.
    backup_github_token: str = ""
    backup_github_repo: str = ""                 # "owner/name"
    backup_passphrase: str = ""
    backup_branch: str = "state-backup"
    backup_path: str = "lodestar-state.enc"
    backup_autorestore: bool = True              # restore on boot when the database has no people-created data
    backup_interval_hours: int = Field(default=24, ge=1, le=720)   # at most this often (and only if data changed)

    # SEC EDGAR (no key needed) supplies company financials where Yahoo is blocked. The SEC asks
    # automated clients to identify themselves; set this to "YourApp you@example.com" if requests
    # start getting 403s. Never put a secret here — it is sent as a header.
    sec_user_agent: str = "Lodestar-research/1.0"

    # ── Risk Management (HARD GUARDRAILS) ──────────────────────
    # These apply to BOTH paper and live trading.
    max_drawdown_pct: float = Field(default=5.0, ge=0.1, le=50.0)
    max_daily_loss_pct: float = Field(default=2.0, ge=0.1, le=20.0)
    max_position_size_pct: float = Field(default=10.0, ge=0.1, le=100.0)
    max_open_positions: int = Field(default=10, ge=1, le=100)
    max_orders_per_minute: int = Field(default=10, ge=1, le=200)

    # ── Trading control flags ──────────────────────────────────
    trading_enabled: bool = True  # Global kill switch (runtime override via API)
    strategies_enabled: bool = True  # Pause strategy execution globally

    # ── Email notifications (optional — leave blank to disable) ───
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    alert_email_to: str = ""   # recipient address for critical alerts

    # ── Backtesting ────────────────────────────────────────────
    backtest_default_capital: float = 100_000.0
    backtest_commission_per_trade: float = 0.0  # dollars per fill (Alpaca is commission-free)
    backtest_commission_pct: float = 0.0        # percent of notional per fill (e.g. 0.05 = 5 bps)
    backtest_slippage_bps: float = 2.0  # basis points

    @field_validator("alpaca_base_url")
    @classmethod
    def validate_trading_origin(cls, value: str) -> str:
        origin = value.strip().rstrip("/")
        if origin not in (PAPER_ORIGIN, LIVE_ORIGIN):
            raise ValueError("Use the Alpaca paper or live trading origin")
        return origin

    @field_validator("alpaca_live_confirmed")
    @classmethod
    def require_live_confirmation(cls, confirmed: bool, info: ValidationInfo) -> bool:
        if info.data.get("alpaca_base_url") == LIVE_ORIGIN and not confirmed:
            raise ValueError("Live trading requires explicit ALPACA_LIVE_CONFIRMED or switch to paper")
        return confirmed

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if v in ("change-me-use-openssl-rand-hex-32", "change-me-run-openssl-rand-hex-32"):
            import warnings
            warnings.warn(
                "SECURITY: Using default SECRET_KEY. "
                "Generate one with: openssl rand -hex 32",
                UserWarning,
            )
        return v

    @field_validator("database_url")
    @classmethod
    def coerce_async_database_url(cls, v: str) -> str:
        # Render / Heroku-style "postgres://..." URLs need the async driver suffix
        # for SQLAlchemy's asyncpg dialect to pick them up.
        if v.startswith("postgres://"):
            v = "postgresql+asyncpg://" + v[len("postgres://"):]
        elif v.startswith("postgresql://") and "+asyncpg" not in v:
            v = "postgresql+asyncpg://" + v[len("postgresql://"):]
        return v

    @field_validator("database_url_sync")
    @classmethod
    def coerce_sync_database_url(cls, v: str) -> str:
        if v.startswith("postgres://"):
            v = "postgresql+psycopg2://" + v[len("postgres://"):]
        elif v.startswith("postgresql://") and "+psycopg2" not in v:
            v = "postgresql+psycopg2://" + v[len("postgresql://"):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        if not self.cors_origins.strip():
            return [
                "http://localhost", "http://localhost:3000",
                "http://localhost:5173", "http://localhost:8080",
                "http://127.0.0.1:8080",
            ]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_live_trading(self) -> bool:
        """True only if URL is live AND explicit confirmation flag set."""
        return (
            self.alpaca_base_url == LIVE_ORIGIN
            and self.alpaca_live_confirmed is True
        )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
