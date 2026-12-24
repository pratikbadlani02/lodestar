"""Download the daily bars the research scripts use (Alpaca, via the app's broker client).

    PYTHONPATH=. python research/fetch_bars.py          # needs ALPACA_API_KEY / ALPACA_SECRET_KEY

Writes research/data/{bars,bars_extra,bars_final}.pkl (git-ignored).
"""
import asyncio, os, pickle
from datetime import datetime, timezone

import pandas as pd

from app.services.broker import get_broker

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
GROUPS = {
    "bars": ["QBTS", "IONQ", "RGTI", "QUBT", "SPY"],
    "bars_extra": ["TSLA", "PLTR", "AMD", "NVDA", "SMCI", "COIN", "MARA", "SOFI", "HOOD", "AFRM", "RIVN", "MU"],
    "bars_final": ["SHOP", "SNOW", "DKNG", "UPST", "PLUG", "ROKU", "CVNA", "ENPH", "RIOT", "CLSK", "NET", "DDOG"],
}


async def one(sym, start, end):
    raw = await get_broker().get_bars(symbol=sym, timeframe="1Day", start=start, end=end)
    return pd.DataFrame([{
        "time": pd.Timestamp(b["t"]).tz_convert("UTC").tz_localize(None),
        "open": float(b["o"]), "high": float(b["h"]), "low": float(b["l"]),
        "close": float(b["c"]), "volume": float(b["v"]),
    } for b in raw])


async def main():
    os.makedirs(DATA, exist_ok=True)
    start, end = datetime(2023, 6, 1, tzinfo=timezone.utc), datetime.now(timezone.utc)
    for name, syms in GROUPS.items():
        out = {s: await one(s, start, end) for s in syms}
        pickle.dump(out, open(os.path.join(DATA, f"{name}.pkl"), "wb"))
        print(name, {s: len(d) for s, d in out.items()})


asyncio.run(main())
