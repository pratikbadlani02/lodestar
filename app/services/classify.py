"""Work out which subsector a stock belongs to from its provider profile.

Inputs are whatever the profile gives us: Yahoo's ``sector`` / ``industry`` (precise, e.g.
"Semiconductors", "Banks - Regional") or, on Render where Yahoo is blocked, Finnhub's coarser
``industry`` ("Semiconductors", "Banking", "Media", ...). Rules are tried in order, so specific
patterns come before general ones. A rule hit on the industry is a *high* confidence placement;
only knowing the sector is *low* (we can name the sector but the user must pick the subsector).

Slugs here must exist in ``subsector_taxonomy`` — ``check_rules()`` verifies that and is run by the
test script, so a typo cannot silently send stocks nowhere.
"""
from __future__ import annotations

import re
from typing import Any

from app.services.subsector_taxonomy import TAXONOMY, all_subsectors

# Yahoo `sector` -> our sector slug.
SECTOR_SLUGS = {
    "technology": "technology",
    "communication services": "communication-services",
    "financial services": "financials",
    "financial": "financials",
    "healthcare": "healthcare",
    "health care": "healthcare",
    "consumer cyclical": "consumer-discretionary",
    "consumer discretionary": "consumer-discretionary",
    "consumer defensive": "consumer-staples",
    "consumer staples": "consumer-staples",
    "energy": "energy",
    "industrials": "industrials",
    "basic materials": "materials",
    "materials": "materials",
    "utilities": "utilities",
    "real estate": "real-estate",
}

# (regex on lower-cased industry, subsector slug). First match wins.
RULES: list[tuple[str, str]] = [
    # ── Technology ──
    (r"semiconductor equipment|semiconductor materials", "semiconductor-equipment"),
    (r"semiconductor", "semiconductors"),
    (r"software\s*-\s*application|^software$|application software|educational software", "application-software"),
    (r"software\s*-\s*infrastructure|system software|cyber|security software", "systems-software"),
    (r"information technology services|it services|data processing|consulting", "it-consulting-services"),
    (r"communication equipment|communications equipment|networking", "communications-equipment"),
    (r"computer hardware|consumer electronics|storage|peripherals|technology hardware", "hardware-storage-peripherals"),
    (r"electronic components|scientific & technical instruments|electronics & computer distribution|electronic equipment|instruments", "electronic-equipment-components"),
    (r"internet content|interactive media|social media", "interactive-media"),
    (r"internet retail|e-commerce|broadline", "broadline-retail"),
    (r"solar", "clean-energy"),
    # ── Communication services ──
    (r"electronic gaming|video game|gaming & multimedia", "video-games"),
    (r"telecom services|telecommunication|wireless", "telecom-services"),
    (r"broadcasting|publishing|radio|newspaper", "publishing-radio"),
    (r"advertising", "cable-media-advertising"),
    (r"entertainment|media|movies", "entertainment-gaming"),
    # ── Financials ──
    (r"banks\s*-\s*regional|regional bank|savings|thrifts", "regional-banks"),
    (r"banks\s*-\s*diversified|banking|^banks$", "banks"),
    (r"insurance brokers", "insurance-brokers"),
    (r"insurance\s*-\s*reinsurance|reinsurance", "reinsurance-specialty"),
    (r"insurance\s*-\s*life|life insurance", "life-health-insurance"),
    (r"insurance\s*-\s*property|property & casualty|property and casualty", "property-casualty-insurance"),
    (r"insurance", "insurance"),
    (r"asset management|alternative", "asset-managers-alternatives"),
    (r"capital markets|investment banking|brokerage", "capital-markets"),
    (r"financial data|stock exchanges|exchange", "exchanges-financial-data"),
    (r"mortgage finance|title", "mortgage-title"),
    (r"credit services|consumer finance", "consumer-finance"),
    (r"shell companies|financial conglomerates|diversified financial|financial services", "capital-markets"),
    # ── Health care ──
    (r"drug manufacturers|pharmaceutical", "pharmaceuticals"),
    (r"biotechnology|biotech", "biotechnology"),
    (r"health information|digital health", "digital-health"),
    (r"healthcare plans|managed care|health care plans", "managed-care-services"),
    (r"medical care facilities|hospitals|health care facilities|health care providers", "hospitals-care-facilities"),
    (r"medical distribution|pharmaceutical retailers|drug retail|health care distributors", "healthcare-distribution"),
    (r"diagnostics|laborator", "diagnostics-labs"),
    (r"life sciences tools|research", "life-science-tools-cros"),
    (r"medical devices|medical instruments|medical equipment|health care equipment", "medical-devices-tools"),
    (r"health care|healthcare", "medical-devices-tools"),
    # ── Consumer discretionary ──
    (r"auto manufacturers|automobiles|auto parts|auto components|recreational vehicles", "autos"),
    (r"auto & truck dealerships|auto dealerships", "auto-retail-parts"),
    (r"restaurants", "restaurants"),
    (r"lodging|hotels", "hotels-lodging"),
    (r"resorts & casinos|casinos|gambling", "casinos-gaming"),
    (r"travel services|online travel", "online-travel"),
    (r"leisure|toys|home furnishings|furnishings, fixtures|furniture|household durables|appliances", "furniture-leisure-products"),
    (r"residential construction|homebuilders|home builders", "homebuilders-building-products"),
    (r"footwear|apparel manufacturing|luxury goods|textile|apparel & accessories|textiles, apparel", "apparel-luxury"),
    (r"education|training", "education-services"),
    (r"department stores", "broadline-retail"),
    (r"specialty retail|home improvement|apparel retail|retail", "specialty-retail"),
    (r"packaging", "containers-packaging"),
    # ── Consumer staples ──
    (r"beverages\s*-\s*brewers|wineries|distilleries|alcohol|spirits|beer", "alcohol-spirits"),
    (r"beverages|soft drinks", "non-alcoholic-beverages"),
    (r"tobacco", "tobacco"),
    (r"household & personal|personal products|household products|beauty|cosmetics", "personal-care-beauty"),
    (r"grocery|convenience", "grocery-convenience"),
    (r"discount stores|hypermarkets|warehouse", "discount-warehouse-retail"),
    (r"packaged foods|food products|confectioners|^food$", "packaged-foods"),
    (r"food distribution|farm products|agricultural products", "agriculture-fertilizers"),
    # ── Energy ──
    (r"thermal coal|coal", "coal"),
    (r"uranium", "uranium-nuclear-fuel"),
    (r"oil & gas drilling|offshore", "offshore-drilling"),
    (r"oil & gas equipment|oilfield|energy equipment", "oilfield-services"),
    (r"midstream|refining|marketing|pipelines", "midstream-refining"),
    (r"oil & gas integrated|oil & gas e&p|oil & gas exploration|oil, gas|^oil|^energy$", "integrated-exploration"),
    # ── Industrials ──
    (r"building products", "building-products-hvac"),
    (r"aerospace|defense", "aerospace-defense"),
    (r"airlines|airports", "airlines"),
    (r"railroads|trucking|road & rail|road and rail", "rail-trucking"),
    (r"marine shipping|marine", "marine-shipping"),
    (r"integrated freight|logistics|air freight|transportation", "transportation-logistics"),
    (r"industrial distribution|trading companies|distributors", "industrial-distribution"),
    (r"engineering & construction|construction & engineering|infrastructure operations|^construction$", "engineering-construction"),
    (r"waste management|pollution|environmental", "waste-environmental"),
    (r"staffing|employment services|specialty business services|consulting services|professional services|human resource", "professional-hr-services"),
    (r"security & protection|rental & leasing|commercial services|facility|uniform", "commercial-facility-services"),
    (r"specialty industrial machinery|farm & heavy construction|electrical equipment|tools & accessories|metal fabrication|machinery|conglomerates", "machinery-electrical"),
    # ── Materials ──
    (r"^steel$|steel", "steel"),
    (r"gold|silver", "gold-silver-miners"),
    (r"aluminum|copper|other industrial metals|metals & mining|metals and mining|coking coal|precious", "metals-mining"),
    (r"agricultural inputs|fertilizer", "agriculture-fertilizers"),
    (r"building materials|cement|aggregates", "aggregates-cement"),
    (r"paper|lumber|wood|forest", "paper-forest-products"),
    (r"specialty chemicals", "specialty-chemicals"),
    (r"chemicals", "chemicals"),
    # ── Utilities ──
    (r"regulated electric|electric utilities", "regulated-electric"),
    (r"regulated gas|gas utilities", "gas-utilities"),
    (r"regulated water|water utilities", "water-utilities"),
    (r"independent power|power producers", "merchant-nuclear-power"),
    (r"renewable", "yieldcos-renewable-power"),
    (r"utilities\s*-\s*diversified|multi-utilities|diversified utilities", "multi-gas-water"),
    (r"^utilities$|utilities", "regulated-electric"),
    # ── Real estate ──
    (r"reit\s*-\s*mortgage|mortgage reit", "mortgage-reits"),
    (r"reit\s*-\s*healthcare|healthcare reit", "healthcare-reits"),
    (r"reit\s*-\s*residential|apartment", "apartment-residential-reits"),
    (r"reit\s*-\s*retail", "retail-reits"),
    (r"reit\s*-\s*industrial", "industrial-reits"),
    (r"reit\s*-\s*office|reit\s*-\s*hotel|hotel & motel", "office-hospitality-reits"),
    (r"reit\s*-\s*specialty|reit\s*-\s*diversified|tower|data center|^reit$|reit", "data-center-specialty-reits"),
    (r"real estate services|real estate\s*-\s*development|real estate - diversified|real estate", "real-estate-services"),
]
_COMPILED = [(re.compile(p), slug) for p, slug in RULES]


# Industry labels are too coarse for the thematic subsectors (quantum, crypto, space, ...), so a
# stock's business description can refine a generic industry match.
# (regex, subsector slug, minimum number of mentions, only refine these base subsectors or None)
_GENERIC = {"systems-software", "application-software", "it-consulting-services", "professional-hr-services",
            "consumer-finance", "capital-markets", "communications-equipment", "aerospace-defense",
            "machinery-electrical", "commercial-facility-services", "telecom-services"}
THEME_RULES: list[tuple[str, str, int, set[str] | None]] = [
    (r"payment", "payment-processing", 4, _GENERIC | {"specialty-retail", "semiconductors"}),
    (r"bitcoin|crypto|digital asset|blockchain", "crypto-digital-assets", 3, None),
    (r"quantum", "quantum-computing", 6, None),
    (r"satellite|space launch|spacecraft|orbit", "space-technology", 4, {"aerospace-defense", "communications-equipment", "professional-hr-services", "telecom-services"}),
    (r"drone|unmanned", "drones-defense-tech", 3, {"aerospace-defense", "communications-equipment", "machinery-electrical"}),
    (r"gene editing|crispr|genomic|sequencing", "genomics-gene-editing", 3, {"biotechnology", "diagnostics-labs", "medical-devices-tools", "life-science-tools-cros"}),
    (r"nuclear|uranium|small modular", "nuclear-nextgen-power", 5, {"engineering-construction", "machinery-electrical", "specialty-chemicals"}),
    (r"cruise", "cruise-leisure-travel", 3, {"online-travel", "hotels-lodging", "furniture-leisure-products", "casinos-gaming"}),
    (r"cybersecurity|security platform|endpoint|threat detection", "cybersecurity", 3, {"systems-software", "application-software", "it-consulting-services", "communications-equipment"}),
]
_THEMES = [(re.compile(p), slug, n, only) for p, slug, n, only in THEME_RULES]


def _index() -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """slug -> (sector slug, name); sector slug -> sector name."""
    subs = {sub["slug"]: (sec["slug"], sub["name"]) for sec, sub in all_subsectors()}
    secs = {sec["slug"]: sec["name"] for sec in TAXONOMY}
    return subs, secs


def check_rules() -> list[str]:
    """Slugs used by rules that do not exist in the taxonomy (should be empty)."""
    subs, _ = _index()
    return sorted({slug for _p, slug in RULES if slug not in subs} | {slug for _p, slug, _n, _o in THEME_RULES if slug not in subs})


def _adjacent() -> set[str]:
    """Subsectors that live in Technology but whose official sector is elsewhere (or thematic)."""
    return {sub["slug"] for _sec, sub in all_subsectors() if sub.get("adjacent") or str(sub.get("group") or "").startswith("Emerging")}


def classify(profile: dict[str, Any] | None, fallback_sector: str | None = None) -> dict[str, Any]:
    """Suggest where a stock belongs.

    Returns ``{"sector": slug|None, "sector_name", "subsector": slug|None, "subsector_name",
    "confidence": "high"|"low"|"none", "reason": str}``.
    """
    subs, secs = _index()
    p = profile or {}
    industry = str(p.get("industry") or "").strip()
    sector_raw = str(p.get("sector") or fallback_sector or "").strip().lower()
    sector_slug = SECTOR_SLUGS.get(sector_raw)

    result = None
    if industry:
        text = industry.lower()
        loose = _adjacent()
        for rx, slug in _COMPILED:
            if rx.search(text):
                sec_slug, name = subs[slug]
                # Trust the provider's sector over a loose rule if they disagree — except for
                # subsectors that deliberately sit outside their official sector (tech-adjacent, themes).
                if sector_slug and sector_slug != sec_slug and slug not in loose:
                    continue
                result = {"sector": sec_slug, "sector_name": secs[sec_slug], "subsector": slug,
                          "subsector_name": name, "confidence": "high", "reason": f"industry “{industry}”"}
                break

    # Business-description refinement for the thematic subsectors.
    blurb = f"{p.get('longBusinessSummary') or ''} {p.get('shortName') or ''}".lower()
    if blurb.strip():
        for rx, slug, need, only in _THEMES:
            if (only is None or (result and result["subsector"] in only)) and len(rx.findall(blurb)) >= need:
                sec_slug, name = subs[slug]
                return {"sector": sec_slug, "sector_name": secs[sec_slug], "subsector": slug,
                        "subsector_name": name, "confidence": "high",
                        "reason": f"business description mentions {rx.pattern.split('|')[0]}"}
    if result:
        return result
    if sector_slug:
        return {"sector": sector_slug, "sector_name": secs[sector_slug], "subsector": None,
                "subsector_name": None, "confidence": "low",
                "reason": f"sector “{sector_raw.title()}” — industry not specific enough"}
    return {"sector": None, "sector_name": None, "subsector": None, "subsector_name": None,
            "confidence": "none", "reason": "no sector or industry data available"}
