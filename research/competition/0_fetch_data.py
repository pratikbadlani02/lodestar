"""Download the daily bars the competition study uses (public data via yfinance) into research/data/competition/.

Run from the repo root:  python research/competition/0_fetch_data.py

 * the current S&P 500 constituent list (Wikipedia, fetched with curl so system certificates apply)
 * bars_sp.pkl   2017-06 -> now   (used by scripts 1-4, 6-7)
 * bars_long.pkl 2002-01 -> now   (used by 5 and the app-engine check)
Prices are split/dividend adjusted. NOTE: this is TODAY's index membership, i.e. survivors - see README.
"""
import io, os, pickle, subprocess, warnings
import pandas as pd, yfinance as yf
warnings.filterwarnings("ignore")
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "competition")
os.makedirs(D, exist_ok=True)
html = subprocess.run(["curl", "-s", "-m", "40", "-A", "Mozilla/5.0 (research script)",
                       "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"], capture_output=True, text=True).stdout
lst = pd.read_html(io.StringIO(html))[0]
syms = sorted(set(s.replace(".", "-") for s in lst.Symbol) | {"SPY", "QQQ", "SHY"})
for name, start in (("bars_sp", "2017-06-01"), ("bars_long", "2002-01-01")):
    out = {}
    for i in range(0, len(syms), 100):
        chunk = syms[i:i + 100]
        raw = yf.download(chunk, start=start, progress=False, auto_adjust=True, group_by="ticker", threads=True)
        for t in chunk:
            try:
                d = raw[t].dropna(subset=["Close"]).rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
                if len(d) > 300:
                    out[t] = d
            except Exception:
                pass
    pickle.dump(out, open(os.path.join(D, name + ".pkl"), "wb"))
    print(name, len(out), "symbols")
