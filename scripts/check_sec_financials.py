"""Offline checks for the quarter derivation in app/services/sec_financials.py (no network needed).

    python scripts/check_sec_financials.py

EDGAR reports cumulative figures from the start of the fiscal year, so quarters come from differencing
and Q4 = full year - nine months. This builds a synthetic filing history and checks the arithmetic,
the TTM sum, year-over-year growth, and that a restated figure (filed later) wins.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.company_brief import _same_name, _tidy  # noqa: E402
from app.services.sec_financials import _assemble, _flows  # noqa: E402


def fact(start, end, val, filed="2026-01-01"):
    return {"start": start, "end": end, "val": val, "filed": filed}


def main() -> int:
    errs: list[str] = []
    # FY2025 (Jan-Dec): quarterly revenue 100, 110, 120, 130 -> cumulative 100, 210, 330, 460
    cum25 = [fact("2025-01-01", "2025-03-31", 100), fact("2025-01-01", "2025-06-30", 210),
             fact("2025-01-01", "2025-09-30", 330), fact("2025-01-01", "2025-12-31", 460)]
    # FY2026: 150, 160, 170, 180 -> cumulative 150, 310, 480, 660
    cum26 = [fact("2026-01-01", "2026-03-31", 150), fact("2026-01-01", "2026-06-30", 310),
             fact("2026-01-01", "2026-09-30", 480), fact("2026-01-01", "2026-12-31", 660)]
    q, a = _flows(cum25 + cum26)
    want_q = {"2025-03-31": 100, "2025-06-30": 110, "2025-09-30": 120, "2025-12-31": 130,
              "2026-03-31": 150, "2026-06-30": 160, "2026-09-30": 170, "2026-12-31": 180}
    if q != want_q:
        errs.append(f"quarters {q} != {want_q}")
    if a != {"2025-12-31": 460, "2026-12-31": 660}:
        errs.append(f"annual {a}")

    # a later filing restates Q3 2026 YTD upward -> the restated figure must win
    q2, _ = _flows(cum26 + [fact("2026-01-01", "2026-09-30", 490, filed="2026-11-01")])
    if q2["2026-09-30"] != 180:      # 490 - 310
        errs.append(f"restatement ignored: {q2['2026-09-30']}")

    gaap = {
        "Revenues": {"units": {"USD": cum25 + cum26}},
        "NetIncomeLoss": {"units": {"USD": [{**f, "val": f["val"] / 10} for f in cum25 + cum26]}},
        "Assets": {"units": {"USD": [{"end": "2026-12-31", "val": 900, "filed": "2027-02-01"}]}},
    }
    out = _assemble(gaap)
    rows = out["quarterly"]
    if [r["revenue"] for r in rows[:4]] != [180, 170, 160, 150]:
        errs.append(f"quarterly order/values {[r['revenue'] for r in rows[:4]]}")
    if out["ttm"]["revenue"] != 660:
        errs.append(f"ttm revenue {out['ttm']['revenue']}")
    yoy = rows[0]["revenue_yoy"]
    if yoy is None or abs(yoy - (180 / 130 - 1) * 100) > 0.01:
        errs.append(f"yoy {yoy}")
    if rows[0]["assets"] != 900:
        errs.append("balance sheet value not attached to the quarter")
    # Wikipedia matching must not turn "Coca-Cola" into the bottler, and must strip pronunciation guides
    for title, name, want in [("Nvidia", "NVIDIA", True), ("Palantir", "Palantir Technologies", True),
                              ("Apple Inc.", "Apple", True), ("The Coca-Cola Company", "Coca-Cola", True),
                              ("Coca-Cola HBC", "Coca-Cola", False), ("Block, Inc.", "Block", True)]:
        if _same_name(title, name) != want:
            errs.append(f"_same_name({title!r}, {name!r}) should be {want}")
    if _tidy("Visa Inc. () is a corporation (, VEE-zə).") != "Visa Inc. is a corporation.":
        errs.append("pronunciation not stripped")
    if errs:
        print("FAILED\n" + "\n".join(f" - {e}" for e in errs))
        return 1
    print("sec_financials OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
