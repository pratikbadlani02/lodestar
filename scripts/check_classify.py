"""Offline checks for app/services/classify.py (no DB, network or API keys needed).

    python scripts/check_classify.py

Verifies every rule points at a real subsector and that representative provider profiles — in both
Yahoo's and Finnhub's vocabulary — land where a person would put them.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.classify import check_rules, classify  # noqa: E402

CASES = [
    # (profile, expected subsector or None, expected confidence)
    ({"sector": "Technology", "industry": "Semiconductors"}, "semiconductors", "high"),
    ({"sector": "Technology", "industry": "Semiconductor Equipment & Materials"}, "semiconductor-equipment", "high"),
    ({"sector": "Technology", "industry": "Software - Application"}, "application-software", "high"),
    ({"sector": "Financial Services", "industry": "Banks - Regional"}, "regional-banks", "high"),
    ({"sector": "Financial Services", "industry": "Banks - Diversified"}, "banks", "high"),
    ({"sector": "Financial Services", "industry": "Insurance - Life"}, "life-health-insurance", "high"),
    ({"sector": "Healthcare", "industry": "Biotechnology"}, "biotechnology", "high"),
    ({"sector": "Healthcare", "industry": "Medical Care Facilities"}, "hospitals-care-facilities", "high"),
    ({"sector": "Consumer Cyclical", "industry": "Restaurants"}, "restaurants", "high"),
    ({"sector": "Consumer Cyclical", "industry": "Internet Retail"}, "broadline-retail", "high"),   # tech-adjacent
    ({"sector": "Consumer Defensive", "industry": "Tobacco"}, "tobacco", "high"),
    ({"sector": "Energy", "industry": "Oil & Gas Midstream"}, "midstream-refining", "high"),
    ({"sector": "Industrials", "industry": "Railroads"}, "rail-trucking", "high"),
    ({"sector": "Industrials", "industry": "Building Products & Equipment"}, "building-products-hvac", "high"),
    ({"sector": "Basic Materials", "industry": "Gold"}, "gold-silver-miners", "high"),
    ({"sector": "Utilities", "industry": "Utilities - Regulated Water"}, "water-utilities", "high"),
    ({"sector": "Real Estate", "industry": "REIT - Healthcare Facilities"}, "healthcare-reits", "high"),
    ({"sector": "Real Estate", "industry": "REIT - Mortgage"}, "mortgage-reits", "high"),
    # Finnhub-style (no sector, coarse industry) — what Render sees when Yahoo is blocked
    ({"industry": "Semiconductors"}, "semiconductors", "high"),
    ({"industry": "Banking"}, "banks", "high"),
    ({"industry": "Pharmaceuticals"}, "pharmaceuticals", "high"),
    ({"industry": "Tobacco"}, "tobacco", "high"),
    # Business-description refinement
    ({"sector": "Technology", "industry": "Computer Hardware",
      "longBusinessSummary": "We build quantum computers. Quantum systems, quantum software, quantum cloud. "
                             "Our quantum processors... quantum networking... quantum error correction."},
     "quantum-computing", "high"),
    ({"sector": "Technology", "industry": "Software - Infrastructure",
      "longBusinessSummary": "Payments platform: payment processing, payment gateways, payment cards and payment acceptance."},
     "payment-processing", "high"),
    # Sector known, industry too vague -> ask the user
    ({"sector": "Industrials", "industry": "Widgets"}, None, "low"),
    ({"sector": "Technology"}, None, "low"),
    # Nothing at all -> never guess
    ({}, None, "none"),
]


def main() -> int:
    bad = check_rules()
    failures = [f"rule points at unknown subsector: {b}" for b in bad]
    for profile, want, conf in CASES:
        got = classify(profile)
        if got["subsector"] != want or got["confidence"] != conf:
            failures.append(f"{profile} -> {got['subsector']}/{got['confidence']} (wanted {want}/{conf})")
    if failures:
        print("FAILED")
        print("\n".join(f" - {f}" for f in failures))
        return 1
    print(f"classify OK: {len(CASES)} cases, all rule slugs valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
