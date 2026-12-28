"""Sector → subsector taxonomy and the default constituents of each subsector.

Pure data (no imports from the rest of the app) so the Alembic seed migration and
the "restore defaults" endpoint can both read it.

Technology follows the GICS Information Technology breakdown (industry group →
industry) the user specified, plus three *tech-adjacent* subsectors that GICS files
elsewhere (Communication Services, Consumer Discretionary, Financials). Those are
flagged ``adjacent=True`` and carry the official GICS sector they really belong to.

Other sectors get a small number of broad subsectors. Every subsector lists
(ticker, company name) pairs; the first few are the bellwethers.
Tickers are US listings (Alpaca / Finnhub only cover those on the free tiers).
"""
from __future__ import annotations

# Each sector: slug, name, subsectors[]. Each subsector: slug, name, group (industry
# group, optional), adjacent (outside the sector's official GICS home), gics_sector
# (only for adjacent ones), symbols[(ticker, name)].
TAXONOMY: list[dict] = [
    {
        "slug": "technology",
        "name": "Technology",
        "subsectors": [
            # ── Software & Services ──────────────────────────────
            {"slug": "application-software", "name": "Application Software",
             "group": "Software & Services", "symbols": [
                ("CRM", "Salesforce"), ("ADBE", "Adobe"), ("CRWD", "CrowdStrike"),
                ("INTU", "Intuit"), ("WDAY", "Workday"), ("ADSK", "Autodesk"),
                ("SNPS", "Synopsys"), ("CDNS", "Cadence Design"), ("DDOG", "Datadog"),
                ("TEAM", "Atlassian"), ("HUBS", "HubSpot"), ("SNOW", "Snowflake"),
            ]},
            {"slug": "systems-software", "name": "Systems Software",
             "group": "Software & Services", "symbols": [
                ("MSFT", "Microsoft"), ("ORCL", "Oracle"), ("NOW", "ServiceNow"),
                ("PANW", "Palo Alto Networks"), ("FTNT", "Fortinet"), ("PLTR", "Palantir"),
                ("ZS", "Zscaler"), ("NET", "Cloudflare"), ("OKTA", "Okta"),
                ("GEN", "Gen Digital"),
            ]},
            {"slug": "it-consulting-services", "name": "IT Consulting & Other Services",
             "group": "Software & Services", "symbols": [
                ("ACN", "Accenture"), ("IBM", "IBM"), ("CTSH", "Cognizant"),
                ("EPAM", "EPAM Systems"), ("IT", "Gartner"), ("AKAM", "Akamai"),
                ("GDDY", "GoDaddy"), ("VRSN", "VeriSign"), ("INFY", "Infosys"),
                ("DXC", "DXC Technology"),
            ]},
            # ── Technology Hardware & Equipment ──────────────────
            {"slug": "communications-equipment", "name": "Communications Equipment",
             "group": "Technology Hardware & Equipment", "symbols": [
                ("CSCO", "Cisco"), ("ANET", "Arista Networks"), ("MSI", "Motorola Solutions"),
                ("CIEN", "Ciena"), ("FFIV", "F5"), ("ERIC", "Ericsson"),
                ("NOK", "Nokia"), ("LITE", "Lumentum"),
            ]},
            {"slug": "hardware-storage-peripherals",
             "name": "Technology Hardware, Storage & Peripherals",
             "group": "Technology Hardware & Equipment", "symbols": [
                ("AAPL", "Apple"), ("DELL", "Dell Technologies"), ("HPQ", "HP Inc."),
                ("HPE", "Hewlett Packard Enterprise"), ("NTAP", "NetApp"),
                ("WDC", "Western Digital"), ("STX", "Seagate"), ("SMCI", "Super Micro Computer"),
                ("PSTG", "Pure Storage"),
            ]},
            {"slug": "electronic-equipment-components",
             "name": "Electronic Equipment, Instruments & Components",
             "group": "Technology Hardware & Equipment", "symbols": [
                ("KEYS", "Keysight"), ("APH", "Amphenol"), ("TEL", "TE Connectivity"),
                ("GLW", "Corning"), ("ZBRA", "Zebra Technologies"), ("TDY", "Teledyne"),
                ("JBL", "Jabil"), ("FLEX", "Flex"), ("CDW", "CDW"), ("TRMB", "Trimble"),
            ]},
            # ── Semiconductors & Semiconductor Equipment ─────────
            {"slug": "semiconductors", "name": "Semiconductors",
             "group": "Semiconductors & Semiconductor Equipment", "symbols": [
                ("NVDA", "NVIDIA"), ("AVGO", "Broadcom"), ("MU", "Micron"),
                ("AMD", "AMD"), ("INTC", "Intel"), ("QCOM", "Qualcomm"),
                ("TXN", "Texas Instruments"), ("ADI", "Analog Devices"), ("MRVL", "Marvell"),
                ("NXPI", "NXP Semiconductors"), ("ON", "onsemi"), ("MCHP", "Microchip"),
                ("TSM", "TSMC"),
            ]},
            {"slug": "semiconductor-equipment", "name": "Semiconductor Materials & Equipment",
             "group": "Semiconductors & Semiconductor Equipment", "symbols": [
                ("AMAT", "Applied Materials"), ("LRCX", "Lam Research"), ("KLAC", "KLA"),
                ("ASML", "ASML"), ("TER", "Teradyne"), ("ENTG", "Entegris"),
                ("MKSI", "MKS Instruments"), ("ONTO", "Onto Innovation"),
            ]},
            # ── Tech-adjacent (outside official GICS Information Technology) ──
            {"slug": "interactive-media", "name": "Interactive Media & Services",
             "group": "Tech-adjacent", "adjacent": True, "gics_sector": "Communication Services",
             "symbols": [
                ("GOOGL", "Alphabet"), ("META", "Meta Platforms"), ("PINS", "Pinterest"),
                ("SNAP", "Snap"), ("RDDT", "Reddit"), ("MTCH", "Match Group"),
            ]},
            {"slug": "broadline-retail", "name": "Broadline Retail",
             "group": "Tech-adjacent", "adjacent": True, "gics_sector": "Consumer Discretionary",
             "symbols": [
                ("AMZN", "Amazon"), ("MELI", "MercadoLibre"), ("SE", "Sea Limited"),
                ("BABA", "Alibaba"), ("PDD", "PDD Holdings"), ("JD", "JD.com"),
                ("EBAY", "eBay"), ("ETSY", "Etsy"), ("CPNG", "Coupang"),
            ]},
            {"slug": "payment-processing", "name": "Transaction & Payment Processing",
             "group": "Tech-adjacent", "adjacent": True, "gics_sector": "Financials",
             "symbols": [
                ("V", "Visa"), ("MA", "Mastercard"), ("PYPL", "PayPal"), ("XYZ", "Block"),
                ("GPN", "Global Payments"), ("FIS", "Fidelity National Information Services"),
                ("CPAY", "Corpay"), ("TOST", "Toast"), ("AFRM", "Affirm"),
            ]},
        ],
    },
    {
        "slug": "communication-services",
        "name": "Communication Services",
        "subsectors": [
            {"slug": "entertainment-gaming", "name": "Entertainment & Gaming", "symbols": [
                ("NFLX", "Netflix"), ("DIS", "Disney"), ("WBD", "Warner Bros. Discovery"),
                ("EA", "Electronic Arts"), ("TTWO", "Take-Two"), ("SPOT", "Spotify"),
                ("LYV", "Live Nation"), ("ROKU", "Roku"),
            ]},
            {"slug": "telecom-services", "name": "Telecom Services", "symbols": [
                ("T", "AT&T"), ("VZ", "Verizon"), ("TMUS", "T-Mobile US"),
                ("LUMN", "Lumen"), ("TDS", "Telephone & Data Systems"),
            ]},
            {"slug": "cable-media-advertising", "name": "Cable, Media & Advertising", "symbols": [
                ("CMCSA", "Comcast"), ("CHTR", "Charter"), ("FOXA", "Fox Corp"),
                ("NWSA", "News Corp"), ("OMC", "Omnicom"), ("TTD", "The Trade Desk"),
            ]},
        ],
    },
    {
        "slug": "financials",
        "name": "Financials",
        "subsectors": [
            {"slug": "banks", "name": "Banks", "symbols": [
                ("JPM", "JPMorgan Chase"), ("BAC", "Bank of America"), ("WFC", "Wells Fargo"),
                ("C", "Citigroup"), ("USB", "U.S. Bancorp"), ("PNC", "PNC"),
                ("TFC", "Truist"), ("COF", "Capital One"),
            ]},
            {"slug": "capital-markets", "name": "Capital Markets & Asset Managers", "symbols": [
                ("GS", "Goldman Sachs"), ("MS", "Morgan Stanley"), ("BLK", "BlackRock"),
                ("SCHW", "Charles Schwab"), ("BX", "Blackstone"), ("KKR", "KKR"),
                ("SPGI", "S&P Global"), ("MCO", "Moody's"),
            ]},
            {"slug": "insurance", "name": "Insurance", "symbols": [
                ("PGR", "Progressive"), ("CB", "Chubb"), ("MET", "MetLife"),
                ("AIG", "AIG"), ("TRV", "Travelers"), ("ALL", "Allstate"), ("AFL", "Aflac"),
            ]},
        ],
    },
    {
        "slug": "healthcare",
        "name": "Health Care",
        "subsectors": [
            {"slug": "pharmaceuticals", "name": "Pharmaceuticals", "symbols": [
                ("LLY", "Eli Lilly"), ("JNJ", "Johnson & Johnson"), ("MRK", "Merck"),
                ("PFE", "Pfizer"), ("ABBV", "AbbVie"), ("BMY", "Bristol Myers Squibb"),
                ("NVO", "Novo Nordisk"), ("AZN", "AstraZeneca"),
            ]},
            {"slug": "biotechnology", "name": "Biotechnology", "symbols": [
                ("AMGN", "Amgen"), ("GILD", "Gilead"), ("VRTX", "Vertex"),
                ("REGN", "Regeneron"), ("BIIB", "Biogen"), ("MRNA", "Moderna"),
            ]},
            {"slug": "medical-devices-tools", "name": "Medical Devices & Life-Science Tools", "symbols": [
                ("ISRG", "Intuitive Surgical"), ("ABT", "Abbott"), ("MDT", "Medtronic"),
                ("SYK", "Stryker"), ("BSX", "Boston Scientific"), ("TMO", "Thermo Fisher"),
                ("DHR", "Danaher"), ("DXCM", "Dexcom"),
            ]},
            {"slug": "managed-care-services", "name": "Managed Care & Health Services", "symbols": [
                ("UNH", "UnitedHealth"), ("ELV", "Elevance Health"), ("CI", "Cigna"),
                ("CVS", "CVS Health"), ("HCA", "HCA Healthcare"), ("HUM", "Humana"),
            ]},
        ],
    },
    {
        "slug": "consumer-discretionary",
        "name": "Consumer Discretionary",
        "subsectors": [
            {"slug": "autos", "name": "Autos", "symbols": [
                ("TSLA", "Tesla"), ("F", "Ford"), ("GM", "General Motors"),
                ("RIVN", "Rivian"), ("TM", "Toyota"),
            ]},
            {"slug": "specialty-retail", "name": "Specialty & Home Retail", "symbols": [
                ("HD", "Home Depot"), ("LOW", "Lowe's"), ("TJX", "TJX"),
                ("ORLY", "O'Reilly Automotive"), ("ROST", "Ross Stores"), ("BBY", "Best Buy"),
            ]},
            {"slug": "hotels-restaurants-leisure", "name": "Hotels, Restaurants & Leisure", "symbols": [
                ("MCD", "McDonald's"), ("SBUX", "Starbucks"), ("CMG", "Chipotle"),
                ("BKNG", "Booking Holdings"), ("MAR", "Marriott"), ("HLT", "Hilton"),
                ("ABNB", "Airbnb"),
            ]},
            {"slug": "apparel-luxury", "name": "Apparel & Luxury Goods", "symbols": [
                ("NKE", "Nike"), ("LULU", "Lululemon"), ("DECK", "Deckers"),
                ("TPR", "Tapestry"), ("RL", "Ralph Lauren"),
            ]},
        ],
    },
    {
        "slug": "consumer-staples",
        "name": "Consumer Staples",
        "subsectors": [
            {"slug": "food-beverage", "name": "Food & Beverage", "symbols": [
                ("KO", "Coca-Cola"), ("PEP", "PepsiCo"), ("MDLZ", "Mondelez"),
                ("GIS", "General Mills"), ("KHC", "Kraft Heinz"), ("MNST", "Monster Beverage"),
            ]},
            {"slug": "household-personal", "name": "Household, Personal & Tobacco", "symbols": [
                ("PG", "Procter & Gamble"), ("CL", "Colgate-Palmolive"), ("KMB", "Kimberly-Clark"),
                ("PM", "Philip Morris"), ("MO", "Altria"), ("EL", "Estée Lauder"),
            ]},
            {"slug": "staples-retail", "name": "Food & Staples Retail", "symbols": [
                ("WMT", "Walmart"), ("COST", "Costco"), ("TGT", "Target"),
                ("KR", "Kroger"), ("DG", "Dollar General"), ("DLTR", "Dollar Tree"),
            ]},
        ],
    },
    {
        "slug": "energy",
        "name": "Energy",
        "subsectors": [
            {"slug": "integrated-exploration", "name": "Integrated Oil & Exploration", "symbols": [
                ("XOM", "Exxon Mobil"), ("CVX", "Chevron"), ("COP", "ConocoPhillips"),
                ("EOG", "EOG Resources"), ("OXY", "Occidental"), ("DVN", "Devon Energy"),
            ]},
            {"slug": "oilfield-services", "name": "Oilfield Services", "symbols": [
                ("SLB", "Schlumberger"), ("HAL", "Halliburton"), ("BKR", "Baker Hughes"),
            ]},
            {"slug": "midstream-refining", "name": "Midstream & Refining", "symbols": [
                ("WMB", "Williams"), ("KMI", "Kinder Morgan"), ("OKE", "ONEOK"),
                ("MPC", "Marathon Petroleum"), ("PSX", "Phillips 66"), ("VLO", "Valero"),
            ]},
        ],
    },
    {
        "slug": "industrials",
        "name": "Industrials",
        "subsectors": [
            {"slug": "aerospace-defense", "name": "Aerospace & Defense", "symbols": [
                ("GE", "GE Aerospace"), ("RTX", "RTX"), ("BA", "Boeing"),
                ("LMT", "Lockheed Martin"), ("NOC", "Northrop Grumman"), ("GD", "General Dynamics"),
                ("LHX", "L3Harris"), ("TDG", "TransDigm"),
            ]},
            {"slug": "machinery-electrical", "name": "Machinery & Electrical Equipment", "symbols": [
                ("CAT", "Caterpillar"), ("DE", "Deere"), ("ETN", "Eaton"),
                ("EMR", "Emerson"), ("ITW", "Illinois Tool Works"), ("PH", "Parker-Hannifin"),
                ("HON", "Honeywell"),
            ]},
            {"slug": "transportation-logistics", "name": "Transportation & Logistics", "symbols": [
                ("UPS", "UPS"), ("FDX", "FedEx"), ("UNP", "Union Pacific"),
                ("CSX", "CSX"), ("DAL", "Delta Air Lines"), ("ODFL", "Old Dominion Freight Line"),
            ]},
        ],
    },
    {
        "slug": "materials",
        "name": "Materials",
        "subsectors": [
            {"slug": "chemicals", "name": "Chemicals", "symbols": [
                ("LIN", "Linde"), ("SHW", "Sherwin-Williams"), ("APD", "Air Products"),
                ("DD", "DuPont"), ("DOW", "Dow"), ("ECL", "Ecolab"),
            ]},
            {"slug": "metals-mining", "name": "Metals & Mining", "symbols": [
                ("FCX", "Freeport-McMoRan"), ("NEM", "Newmont"), ("NUE", "Nucor"),
                ("STLD", "Steel Dynamics"), ("SCCO", "Southern Copper"),
            ]},
            {"slug": "construction-packaging", "name": "Construction Materials & Packaging", "symbols": [
                ("VMC", "Vulcan Materials"), ("MLM", "Martin Marietta"), ("BALL", "Ball Corp"),
                ("PKG", "Packaging Corp. of America"), ("IP", "International Paper"),
            ]},
        ],
    },
    {
        "slug": "utilities",
        "name": "Utilities",
        "subsectors": [
            {"slug": "regulated-electric", "name": "Regulated Electric", "symbols": [
                ("NEE", "NextEra Energy"), ("SO", "Southern Company"), ("DUK", "Duke Energy"),
                ("AEP", "American Electric Power"), ("EXC", "Exelon"), ("XEL", "Xcel Energy"),
            ]},
            {"slug": "multi-gas-water", "name": "Multi, Gas & Water Utilities", "symbols": [
                ("SRE", "Sempra"), ("D", "Dominion Energy"), ("ED", "Consolidated Edison"),
                ("PCG", "PG&E"), ("AWK", "American Water Works"),
            ]},
            {"slug": "independent-power", "name": "Independent Power & Renewables", "symbols": [
                ("VST", "Vistra"), ("CEG", "Constellation Energy"), ("NRG", "NRG Energy"),
            ]},
        ],
    },
    {
        "slug": "real-estate",
        "name": "Real Estate",
        "subsectors": [
            {"slug": "data-center-specialty-reits", "name": "Data Center & Specialty REITs", "symbols": [
                ("EQIX", "Equinix"), ("DLR", "Digital Realty"), ("AMT", "American Tower"),
                ("CCI", "Crown Castle"), ("SBAC", "SBA Communications"),
            ]},
            {"slug": "industrial-retail-reits", "name": "Industrial & Retail REITs", "symbols": [
                ("PLD", "Prologis"), ("O", "Realty Income"), ("SPG", "Simon Property"),
                ("REG", "Regency Centers"), ("PSA", "Public Storage"),
            ]},
            {"slug": "residential-healthcare-reits", "name": "Residential & Healthcare REITs", "symbols": [
                ("WELL", "Welltower"), ("VTR", "Ventas"), ("AVB", "AvalonBay"),
                ("EQR", "Equity Residential"), ("INVH", "Invitation Homes"),
            ]},
        ],
    },
]


def all_subsectors() -> list[tuple[dict, dict]]:
    """Flat list of (sector, subsector) pairs in display order."""
    return [(sec, sub) for sec in TAXONOMY for sub in sec["subsectors"]]


def default_symbols(subsector_slug: str) -> list[str]:
    for _sec, sub in all_subsectors():
        if sub["slug"] == subsector_slug:
            return [t for t, _ in sub["symbols"]]
    return []


# Ticker → company name for every default constituent (user-added tickers fall
# back to the quote provider's name).
SYMBOL_NAMES: dict[str, str] = {
    t: n for _sec, sub in all_subsectors() for t, n in sub["symbols"]
}


# Default constituents that file their financials in a non-USD currency (checked
# against Yahoo's financialCurrency). Quote currency is USD for these ADRs, but
# providers can mix currencies (a TWD market cap, or USD market cap / TWD revenue),
# so currency-dependent figures are not trusted for them (see subsectors._reduce_profile).
NON_USD_REPORTERS: dict[str, str] = {
    "TSM": "TWD", "ASML": "EUR", "NOK": "EUR", "SPOT": "EUR", "ERIC": "SEK",
    "NVO": "DKK", "TM": "JPY", "BABA": "CNY", "PDD": "CNY", "JD": "CNY",
}
