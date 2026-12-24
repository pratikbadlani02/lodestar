"""
Strategy-discovery research harness (scratch; not part of the app).

Enhancements over the app's engine, per the brief "don't limit yourself to what
the engine supports":
  * long / short / long-short positions
  * ATR stop, trailing stop, take-profit, time stop (intrabar fills using OHLC,
    gap-through-stop fills at the open)
  * volatility-targeted position sizing (capped at 1x — NO leverage)
  * short borrow cost
  * indicators computed on warm-up history BEFORE the evaluation window
  * signals use data through the close of bar t-1 and fill at the open of bar t
"""
from __future__ import annotations
import math, random, copy
import numpy as np
import pandas as pd

SLIP = 0.0002          # 2 bps per fill (matches the app's backtest_slippage_bps)
BORROW = 0.05          # 5% annualised borrow cost while short (assumption)
ANN = 252

# ───────────────────────── data container with cached indicators ─────────────
class Data:
    def __init__(self, df: pd.DataFrame):
        self.df = df.reset_index(drop=True)
        self.t = self.df["time"].values
        self.o = self.df["open"].values.astype(float)
        self.h = self.df["high"].values.astype(float)
        self.l = self.df["low"].values.astype(float)
        self.c = self.df["close"].values.astype(float)
        self.v = self.df["volume"].values.astype(float)
        self.n = len(self.df)
        self._cache: dict = {}
        c = pd.Series(self.c)
        pc = c.shift(1)
        tr = pd.concat([pd.Series(self.h) - pd.Series(self.l), (pd.Series(self.h) - pc).abs(), (pd.Series(self.l) - pc).abs()], axis=1).max(axis=1)
        self.atr14 = tr.ewm(alpha=1 / 14, adjust=False).mean().values
        self.ret = c.pct_change().fillna(0).values
        self.rv20 = (pd.Series(self.ret).rolling(20).std() * math.sqrt(ANN)).bfill().values

    def memo(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def idx_from(self, ts) -> int:
        return int(np.searchsorted(self.t, np.datetime64(ts)))

# ───────────────────────── indicator helpers (pandas) ────────────────────────
def ema(x, n): return pd.Series(x).ewm(span=n, adjust=False).mean().values
def sma(x, n): return pd.Series(x).rolling(n).mean().values
def rsi(c, n):
    d = pd.Series(c).diff(); up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).fillna(50).values

def _hold(events):
    """forward-fill nonzero events: state persists until an opposite event; 0 events keep state."""
    out = np.zeros(len(events)); cur = 0.0
    for i, e in enumerate(events):
        if e != 0: cur = e
        out[i] = cur
    return out

def _state(enter_long, enter_short, exit_long, exit_short):
    out = np.zeros(len(enter_long)); cur = 0
    for i in range(len(out)):
        if cur == 1 and exit_long[i]: cur = 0
        elif cur == -1 and exit_short[i]: cur = 0
        if cur == 0:
            if enter_long[i]: cur = 1
            elif enter_short[i]: cur = -1
        out[i] = cur
    return out

# ───────────────────────── rule families → raw desired direction per bar ─────
# each returns array in {-1,0,1}: desired direction using data through the close of bar t
FAMILIES = {
    "ema_cross":   dict(fast=(2, 25), slow=(8, 90)),
    "breakout":    dict(n=(5, 70)),
    "momentum":    dict(n=(3, 70), thr=(0.0, 0.20)),
    "zrev":        dict(n=(5, 50), k=(0.5, 3.0), ex=(0.0, 1.0)),
    "rsi_rev":     dict(n=(2, 21), lo=(8, 40), hi=(60, 92)),
    "rsi_mom":     dict(n=(2, 21), lo=(25, 48), hi=(52, 80)),
    "macd":        dict(f=(3, 16), s=(10, 45), g=(3, 14)),
    "supertrend":  dict(n=(5, 25), m=(1.0, 5.0)),
    "bb_break":    dict(n=(8, 50), k=(1.0, 3.0)),
    "adx":         dict(n=(7, 25), thr=(12, 38)),
    "vol_burst":   dict(m=(1.4, 4.0), n=(8, 40), hold=(2, 20)),
    "pullback":    dict(fast=(3, 25), slow=(15, 90), rn=(2, 10), rt=(20, 48)),
    "channel":     dict(n=(8, 50), mult=(0.8, 3.5)),
}

def rule(d: Data, fam: str, p: dict) -> np.ndarray:
    key = (fam, tuple(sorted(p.items())))
    return d.memo(key, lambda: _rule(d, fam, p))

def _rule(d: Data, fam: str, p: dict) -> np.ndarray:
    c, h, l, n = d.c, d.h, d.l, d.n
    if fam == "ema_cross":
        f, s = ema(c, int(p["fast"])), ema(c, int(max(p["slow"], p["fast"] + 2)))
        return np.where(f > s, 1.0, -1.0)
    if fam == "breakout":
        N = int(p["n"]); hh = pd.Series(h).rolling(N).max().shift(1).values; ll = pd.Series(l).rolling(N).min().shift(1).values
        ev = np.where(c > hh, 1.0, np.where(c < ll, -1.0, 0.0)); return _hold(np.nan_to_num(ev))
    if fam == "momentum":
        N = int(p["n"]); roc = pd.Series(c).pct_change(N).values; t = p["thr"]
        return np.where(roc > t, 1.0, np.where(roc < -t, -1.0, 0.0))
    if fam == "zrev":
        N = int(p["n"]); m = sma(c, N); sd = pd.Series(c).rolling(N).std().values; z = (c - m) / np.where(sd > 0, sd, np.nan); z = np.nan_to_num(z)
        k, ex = p["k"], p["ex"]
        return _state(z < -k, z > k, z > -ex, z < ex)
    if fam == "rsi_rev":
        r = rsi(c, int(p["n"])); return _state(r < p["lo"], r > p["hi"], r > 50, r < 50)
    if fam == "rsi_mom":
        r = rsi(c, int(p["n"])); return _state(r > p["hi"], r < p["lo"], r < 50, r > 50)
    if fam == "macd":
        f, s = int(p["f"]), int(max(p["s"], p["f"] + 2)); line = ema(c, f) - ema(c, s); sig = ema(line, int(p["g"]))
        return np.where(line - sig > 0, 1.0, -1.0)
    if fam == "supertrend":
        N, m = int(p["n"]), p["m"]; atr = pd.Series(d.atr14).values
        a = pd.Series(np.maximum.reduce([h - l, np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))])).ewm(alpha=1 / N, adjust=False).mean().values
        hl2 = (h + l) / 2; up = hl2 + m * a; dn = hl2 - m * a
        fu, fd, trend = up.copy(), dn.copy(), np.ones(n)
        for i in range(1, n):
            fu[i] = up[i] if (up[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
            fd[i] = dn[i] if (dn[i] > fd[i - 1] or c[i - 1] < fd[i - 1]) else fd[i - 1]
            trend[i] = 1 if c[i] > fu[i - 1] else (-1 if c[i] < fd[i - 1] else trend[i - 1])
        return trend
    if fam == "bb_break":
        N, k = int(p["n"]), p["k"]; m = sma(c, N); sd = pd.Series(c).rolling(N).std().values; u, lo = m + k * sd, m - k * sd
        return _state(c > u, c < lo, c < m, c > m)
    if fam == "adx":
        N = int(p["n"]); up = np.diff(h, prepend=h[0]); dn = -np.diff(l, prepend=l[0])
        pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
        a = pd.Series(np.maximum.reduce([h - l, np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))])).ewm(alpha=1 / N, adjust=False).mean().values
        pdi = 100 * pd.Series(pdm).ewm(alpha=1 / N, adjust=False).mean().values / a; mdi = 100 * pd.Series(mdm).ewm(alpha=1 / N, adjust=False).mean().values / a
        dx = 100 * np.abs(pdi - mdi) / np.maximum(pdi + mdi, 1e-9); adx = pd.Series(dx).ewm(alpha=1 / N, adjust=False).mean().values
        return np.where((adx > p["thr"]) & (pdi > mdi), 1.0, np.where((adx > p["thr"]) & (mdi > pdi), -1.0, 0.0))
    if fam == "vol_burst":
        N = int(p["n"]); vr = d.v / np.maximum(sma(d.v, N), 1); big = vr > p["m"]; dirn = np.where(c > d.o, 1.0, -1.0)
        ev = np.where(big, dirn, 0.0); out = np.zeros(n); left = 0; cur = 0.0; H = int(p["hold"])
        for i in range(n):
            if ev[i] != 0: cur, left = ev[i], H
            if left > 0: out[i] = cur; left -= 1
        return out
    if fam == "pullback":
        f, s = ema(c, int(p["fast"])), ema(c, int(max(p["slow"], p["fast"] + 2))); r = rsi(c, int(p["rn"])); up, dn = f > s, f < s
        return _state(up & (r < p["rt"]), dn & (r > 100 - p["rt"]), ~up | (r > 60), ~dn | (r < 40))
    if fam == "channel":
        N, m = int(p["n"]), p["mult"]; mid = ema(c, N); a = d.atr14
        return _state(c > mid + m * a, c < mid - m * a, c < mid, c > mid)
    raise KeyError(fam)

# ───────────────────────── genome ────────────────────────────────────────────
def rnd_param(rng, spec):
    lo, hi = spec
    if isinstance(lo, int) and isinstance(hi, int): return rng.randint(lo, hi)
    return round(rng.uniform(lo, hi), 3)

def random_rule(rng):
    fam = rng.choice(list(FAMILIES)); return dict(fam=fam, p={k: rnd_param(rng, v) for k, v in FAMILIES[fam].items()})

def random_genome(rng):
    g = dict(
        r1=random_rule(rng),
        r2=random_rule(rng) if rng.random() < 0.3 else None,        # optional agreement filter
        mode=rng.choice(["long", "short", "both", "both"]),
        stop=rng.choice([0, 0, 1.5, 2, 3, 4, 6]),                    # ATR multiple
        trail=rng.random() < 0.5,
        tp=rng.choice([0, 0, 2, 3, 5, 8]),                           # ATR multiple
        maxhold=rng.choice([0, 0, 5, 10, 20, 40]),
        cooldown=rng.choice([0, 0, 1, 3]),
        sizing=rng.choice(["full", "full", "vol"]),
        vt=round(rng.uniform(0.3, 1.2), 2),
    )
    return g

def mutate(g, rng, rate=0.35):
    g = copy.deepcopy(g)
    def tweak_rule(r):
        if rng.random() < 0.12: return random_rule(rng)
        for k, spec in FAMILIES[r["fam"]].items():
            if rng.random() < 0.5:
                lo, hi = spec
                if isinstance(lo, int) and isinstance(hi, int):
                    r["p"][k] = int(min(hi, max(lo, r["p"][k] + rng.choice([-3, -2, -1, 1, 2, 3]))))
                else:
                    r["p"][k] = round(min(hi, max(lo, r["p"][k] + rng.gauss(0, (hi - lo) * 0.12))), 3)
        return r
    if rng.random() < rate: g["r1"] = tweak_rule(g["r1"])
    if rng.random() < rate * 0.6:
        g["r2"] = None if (g["r2"] is not None and rng.random() < 0.3) else (tweak_rule(g["r2"]) if g["r2"] else random_rule(rng))
    if rng.random() < rate * 0.4: g["mode"] = rng.choice(["long", "short", "both"])
    if rng.random() < rate * 0.6: g["stop"] = rng.choice([0, 1.5, 2, 3, 4, 6])
    if rng.random() < rate * 0.3: g["trail"] = not g["trail"]
    if rng.random() < rate * 0.4: g["tp"] = rng.choice([0, 2, 3, 5, 8])
    if rng.random() < rate * 0.4: g["maxhold"] = rng.choice([0, 5, 10, 20, 40])
    if rng.random() < rate * 0.3: g["cooldown"] = rng.choice([0, 1, 3])
    if rng.random() < rate * 0.3: g["sizing"] = rng.choice(["full", "vol"])
    if rng.random() < rate * 0.3: g["vt"] = round(min(1.2, max(0.3, g["vt"] + rng.gauss(0, 0.15))), 2)
    return g

def crossover(a, b, rng):
    c = copy.deepcopy(a)
    for k in ("mode", "stop", "trail", "tp", "maxhold", "cooldown", "sizing", "vt"):
        if rng.random() < 0.5: c[k] = b[k]
    if rng.random() < 0.5: c["r1"] = copy.deepcopy(b["r1"])
    if rng.random() < 0.3: c["r2"] = copy.deepcopy(b["r2"])
    return c

def describe(g) -> str:
    def r(x):
        if x is None: return ""
        ps = ",".join(f"{k}={v}" for k, v in x["p"].items()); return f"{x['fam']}({ps})"
    s = r(g["r1"]) + (f" AND {r(g['r2'])}" if g["r2"] else "")
    ov = [g["mode"]]
    if g["stop"]: ov.append(f"{'trail' if g['trail'] else 'stop'} {g['stop']}xATR")
    if g["tp"]: ov.append(f"TP {g['tp']}xATR")
    if g["maxhold"]: ov.append(f"max {g['maxhold']}d")
    if g["cooldown"]: ov.append(f"cool {g['cooldown']}")
    ov.append("full size" if g["sizing"] == "full" else f"vol-target {int(g['vt']*100)}%")
    return s + " | " + ", ".join(ov)

# ───────────────────────── signal + simulation ───────────────────────────────
def raw_signal(d: Data, g) -> np.ndarray:
    a = rule(d, g["r1"]["fam"], g["r1"]["p"])
    if g["r2"] is not None:
        b = rule(d, g["r2"]["fam"], g["r2"]["p"]); a = np.where(a == b, a, 0.0)
    if g["mode"] == "long": a = np.where(a > 0, a, 0.0)
    elif g["mode"] == "short": a = np.where(a < 0, a, 0.0)
    return np.nan_to_num(a)

def simulate(d: Data, g, i0: int, i1: int, want_curve=False) -> dict:
    """Evaluate bars i0..i1 inclusive. Decisions at close t-1 → fills at open t."""
    raw = raw_signal(d, g)
    o, h, l, c, atr = d.o, d.h, d.l, d.c, d.atr14
    eq = 1.0; pos = 0; size = 0.0; entry = 0.0; stop = 0.0; tp = 0.0; peak = 0.0
    held = 0; blocked = 0; cool = 0
    curve = [] if want_curve else None
    trades = 0; wins = 0; trade_eq0 = 1.0; bars_in = 0
    eqs = np.empty(i1 - i0 + 1); prev_eq = 1.0
    sm = g["stop"]; tpm = g["tp"]; trail = g["trail"]; mh = g["maxhold"]; cd = g["cooldown"]
    # live-compatible exits (percent stops / calendar-day hold), mirroring Strategy.stop_loss_pct etc.
    sp = g.get("stop_pct") or 0; tpp = g.get("tp_pct") or 0; trp = g.get("trail_pct") or 0; mhd = g.get("maxhold_days") or 0
    stop_on = bool(sm or sp or trp); entry_t = None
    for t in range(i0, i1 + 1):
        pc = c[t - 1]
        want = int(raw[t - 1])
        if blocked and want != blocked: blocked = 0
        if blocked: want = 0
        if cool > 0: want = 0; cool -= 1
        # ---- open: gap through stop / time stop / signal change
        exit_open = False; reason = None
        if pos != 0:
            held += 1
            if stop_on and ((pos == 1 and o[t] <= stop) or (pos == -1 and o[t] >= stop)):
                exit_open = True; reason = "stop"
            elif (tpm or tpp) and ((pos == 1 and o[t] >= tp) or (pos == -1 and o[t] <= tp)):
                exit_open = True; reason = "tp"
            elif mh and held >= mh:
                exit_open = True; reason = "time"
            elif mhd and entry_t is not None and (d.t[t] - entry_t).astype("timedelta64[D]").astype(int) >= mhd:
                exit_open = True; reason = "time"
            elif want != pos:
                exit_open = True; reason = "signal"
        if exit_open:
            fx = o[t] * (1 - SLIP) if pos == 1 else o[t] * (1 + SLIP)
            eq *= 1 + size * pos * (fx / pc - 1)
            if eq > 0 and size * pos * (fx / entry - 1) > 0: wins += 1
            trades += 1
            if reason in ("stop", "time"): blocked = pos; cool = cd
            pos = 0; size = 0.0
        # ---- borrow cost for shorts carried from the previous close (applied per bar)
        if pos == -1: eq *= 1 - size * BORROW / ANN
        # ---- open a new position
        if pos == 0 and want != 0:
            if g["sizing"] == "vol":
                rv = d.rv20[t - 1]; size = min(1.0, max(0.05, g["vt"] / rv)) if rv > 0 else 1.0
            else: size = 1.0
            pos = want
            entry = o[t] * (1 + SLIP) if pos == 1 else o[t] * (1 - SLIP)
            a = atr[t - 1]
            stop = (entry - sm * a if pos == 1 else entry + sm * a) if sm else 0.0
            tp = (entry + tpm * a if pos == 1 else entry - tpm * a) if tpm else 0.0
            if sp: stop = entry * (1 - sp) if pos == 1 else entry * (1 + sp)
            elif trp and not sm: stop = entry * (1 - trp) if pos == 1 else entry * (1 + trp)
            if tpp: tp = entry * (1 + tpp) if pos == 1 else entry * (1 - tpp)
            peak = entry; held = 0; entry_t = d.t[t]
            ref = entry
        else:
            ref = pc
        # ---- intrabar stop / tp for the position held during this bar
        if pos != 0:
            hit = None
            if stop_on and ((pos == 1 and l[t] <= stop) or (pos == -1 and h[t] >= stop)): hit = ("stop", stop)
            elif (tpm or tpp) and ((pos == 1 and h[t] >= tp) or (pos == -1 and l[t] <= tp)): hit = ("tp", tp)
            if hit:
                fx = hit[1] * (1 - SLIP) if pos == 1 else hit[1] * (1 + SLIP)
                eq *= 1 + size * pos * (fx / ref - 1)
                if size * pos * (fx / entry - 1) > 0: wins += 1
                trades += 1
                if hit[0] == "stop": blocked = pos; cool = cd
                pos = 0; size = 0.0
            else:
                eq *= 1 + size * pos * (c[t] / ref - 1)
                if trail and sm:
                    if pos == 1: peak = max(peak, c[t]); stop = max(stop, peak - sm * atr[t])
                    else: peak = min(peak, c[t]); stop = min(stop, peak + sm * atr[t])
                if trp:   # percent trailing off the highest price seen (what position_monitor does live)
                    if pos == 1: peak = max(peak, h[t]); stop = max(stop, peak * (1 - trp))
                    else: peak = min(peak, l[t]); stop = min(stop, peak * (1 + trp))
        eqs[t - i0] = eq
        if want_curve: curve.append(eq)
        if eq <= 0: eq = 0.0; eqs[t - i0:] = 0.0; break
    # close any open position at the end (mark-to-market already applied)
    if pos != 0:
        trades += 1
        if size * pos * (c[i1] / entry - 1) > 0: wins += 1
    path = np.concatenate([[1.0], eqs])
    peakp = np.maximum.accumulate(path); dd = float(((path - peakp) / peakp).min() * -100)
    r = np.diff(path) / np.where(path[:-1] > 0, path[:-1], 1)
    sharpe = float(r.mean() / r.std() * math.sqrt(ANN)) if r.std() > 0 else 0.0
    out = dict(ret=(eqs[-1] - 1) * 100, dd=dd, sharpe=sharpe, trades=trades, win=(wins / trades * 100 if trades else 0.0))
    if want_curve: out["curve"] = path
    return out

# ───────────────────────── fitness + evolution ───────────────────────────────
def fitness(res, min_trades=4, dd_pen=0.25):
    if res["trades"] < min_trades: return res["ret"] - 200
    return res["ret"] - dd_pen * max(0.0, res["dd"] - 35)

def evolve(d: Data, i0, i1, pop=300, gens=35, seed=1, elite=6, log=None, min_trades=4):
    rng = random.Random(seed)
    P = [random_genome(rng) for _ in range(pop)]
    best_hist = []; nevals = 0
    def score(g):
        nonlocal nevals; nevals += 1
        try: r = simulate(d, g, i0, i1)
        except Exception: return -1e9, dict(ret=-100, dd=100, sharpe=0, trades=0, win=0)
        return fitness(r, min_trades), r
    scored = [(*score(g), g) for g in P]
    for gen in range(gens):
        scored.sort(key=lambda x: -x[0])
        best_hist.append((gen, scored[0][1]["ret"], scored[0][0]))
        if log: log(gen, scored[0])
        nxt = [copy.deepcopy(s[2]) for s in scored[:elite]]
        def pick():
            cand = rng.sample(scored, 5); return max(cand, key=lambda x: x[0])[2]
        while len(nxt) < pop:
            r = rng.random()
            if r < 0.55: ch = mutate(pick(), rng)
            elif r < 0.85: ch = mutate(crossover(pick(), pick(), rng), rng, rate=0.2)
            else: ch = random_genome(rng)
            nxt.append(ch)
        scored = scored[:elite] + [(*score(g), g) for g in nxt[elite:]]
    scored.sort(key=lambda x: -x[0])
    return scored, best_hist, nevals
