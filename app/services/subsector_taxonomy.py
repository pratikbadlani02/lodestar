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


# ── Additions since migration 0007 ───────────────────────────────────────────
# Seed migration 0007 created the subsectors above with their ``symbols``. Migration
# 0008 adds the extra names (``_MORE``, merged into each subsector's "more") and the
# emerging-technology themes (``_NEW_SUBSECTORS``, "since": "0008"). Tickers were
# checked against a live quote source when added; dead ones were dropped.
_MORE: dict[str, list[tuple[str, str]]] = {
    "application-software": [
        ("TYL", "Tyler Technologies"), ("PTC", "PTC"), ("FICO", "Fair Isaac"), ("MANH", "Manhattan Associates"), ("PAYC", "Paycom Software"), ("DOCU", "DocuSign"), ("ZM", "Zoom Communications"), ("APP", "Applovin"), ("BSY", "Bentley Systems"), ("DT", "Dynatrace"), ("GWRE", "Guidewire Software"), ("PEGA", "Pegasystems"), ("TWLO", "Twilio"), ("SHOP", "Shopify"), ("VEEV", "Veeva Systems"), ("NICE", "NICE"),
    ],
    "systems-software": [
        ("S", "SentinelOne"), ("CHKP", "Check Point Software Technologi"), ("TENB", "Tenable Holdings"), ("QLYS", "Qualys"), ("VRNS", "Varonis Systems"), ("RBRK", "Rubrik"), ("NTNX", "Nutanix"),
    ],
    "it-consulting-services": [
        ("GIB", "CGI"), ("WIT", "Wipro"), ("LDOS", "Leidos Holdings"), ("BAH", "Booz Allen Hamilton"), ("SAIC", "Science Applications Internatio"), ("CACI", "CACI International"), ("KD", "Kyndryl Holdings"), ("G", "Genpact"), ("EXLS", "ExlService Holdings"), ("CNXC", "Concentrix"),
    ],
    "communications-equipment": [
        ("UI", "Ubiquiti"), ("VIAV", "Viavi Solutions"), ("CALX", "Calix"), ("EXTR", "Extreme Networks"), ("AAOI", "Applied Optoelectronics"), ("ADTN", "ADTRAN Holdings"), ("BDC", "Belden"), ("DGII", "Digi International"), ("NTGR", "NETGEAR"),
    ],
    "hardware-storage-peripherals": [
        ("LOGI", "Logitech International"), ("XRX", "Xerox"), ("CRSR", "Corsair Gaming"), ("SSYS", "Stratasys"), ("DDD", "3D Systems"), ("SONO", "Sonos"), ("GPRO", "GoPro"),
    ],
    "electronic-equipment-components": [
        ("CGNX", "Cognex"), ("COHR", "Coherent"), ("ITRI", "Itron"), ("NOVT", "Novanta"), ("OSIS", "OSI Systems"), ("FN", "Fabrinet"), ("SANM", "Sanmina"), ("PLXS", "Plexus"), ("ROG", "Rogers"), ("LFUS", "Littelfuse"), ("VNT", "Vontier"), ("BHE", "Benchmark Electronics"),
    ],
    "semiconductors": [
        ("ARM", "Arm"), ("ALAB", "Astera Labs"), ("CRDO", "Credo Technology"), ("MPWR", "Monolithic Power Systems"), ("SWKS", "Skyworks Solutions"), ("QRVO", "Qorvo"), ("LSCC", "Lattice Semiconductor Corporati"), ("RMBS", "Rambus"), ("SLAB", "Silicon Laboratories"), ("SITM", "SiTime"), ("MTSI", "MACOM Technology Solutions Hold"), ("GFS", "GlobalFoundries"), ("UMC", "United Microelectronics Corpora"), ("ASX", "ASE Technology"), ("POWI", "Power Integrations"),
    ],
    "semiconductor-equipment": [
        ("ACLS", "Axcelis Technologies"), ("FORM", "FormFactor"), ("UCTT", "Ultra Clean Holdings"), ("ICHR", "Ichor"), ("AEIS", "Advanced Energy Industries"), ("PLAB", "Photronics"), ("CAMT", "Camtek"), ("NVMI", "Nova"), ("VECO", "Veeco Instruments"), ("KLIC", "Kulicke and Soffa Industries, I"), ("ACMR", "ACM Research"), ("AMKR", "Amkor Technology"),
    ],
    "interactive-media": [
        ("ZG", "Zillow Group"), ("YELP", "Yelp"), ("GRND", "Grindr"), ("TRIP", "TripAdvisor"), ("BMBL", "Bumble"), ("ANGI", "Angi"), ("BIDU", "Baidu"), ("DJT", "Trump Media & Technology"),
    ],
    "broadline-retail": [
        ("W", "Wayfair"), ("CHWY", "Chewy"), ("VIPS", "Vipshop"), ("GLBE", "Global-E Online"), ("JMIA", "Jumia Technologies"), ("DASH", "DoorDash"), ("RVLV", "Revolve Group"), ("CART", "Maplebear"),
    ],
    "payment-processing": [
        ("FOUR", "Shift4 Payments"), ("PAYO", "Payoneer Global"), ("FLYW", "Flywire"), ("WU", "Western Union"), ("NU", "Nu"), ("SOFI", "SoFi Technologies"), ("UPST", "Upstart Holdings"), ("PAGS", "PagSeguro Digital"), ("STNE", "StoneCo"), ("WEX", "WEX"), ("BILL", "BILL Holdings"), ("MQ", "Marqeta"), ("DLO", "DLocal"),
    ],
    "entertainment-gaming": [
        ("WMG", "Warner Music"), ("SIRI", "SiriusXM"), ("FWONK", "Liberty Media"), ("MSGS", "Madison Square Garden Sports"), ("RBLX", "Roblox"), ("U", "Unity Software"), ("SONY", "Sony"),
    ],
    "telecom-services": [
        ("AMX", "America Movil, S.A.B. de C.V."), ("CHT", "Chunghwa Telecom Co."), ("BCE", "BCE"), ("TU", "Telus"), ("VOD", "Vodafone"),
    ],
    "cable-media-advertising": [
        ("NYT", "New York Times"), ("MGNI", "Magnite"), ("PUBM", "PubMatic"), ("CRTO", "Criteo"), ("ZD", "Ziff Davis"),
    ],
    "banks": [
        ("FITB", "Fifth Third Bancorp"), ("RF", "Regions Financial"), ("KEY", "KeyCorp"), ("HBAN", "Huntington Bancshares Incorpora"), ("CFG", "Citizens Financial Group"), ("MTB", "M&T Bank"), ("STT", "State Street"), ("NTRS", "Northern Trust"),
    ],
    "capital-markets": [
        ("ICE", "Intercontinental Exchange"), ("CME", "CME"), ("NDAQ", "Nasdaq"), ("CBOE", "Cboe Global Markets"), ("MSCI", "MSCI"), ("TROW", "T. Rowe Price Group"), ("IVZ", "Invesco"), ("BEN", "Franklin Templeton"), ("RJF", "Raymond James Financial"), ("LPLA", "LPL Financial"), ("APO", "Apollo Global Management"), ("ARES", "Ares Management"), ("IBKR", "Interactive Brokers Group"), ("HOOD", "Robinhood Markets"),
    ],
    "insurance": [
        ("HIG", "The Hartford Insurance Group, I"), ("PRU", "Prudential Financial"), ("CINF", "Cincinnati Financial Corporatio"), ("WRB", "W.R. Berkley"), ("ACGL", "Arch Capital"), ("AON", "Aon"), ("AJG", "Arthur J. Gallagher &"), ("BRO", "Brown & Brown"),
    ],
    "pharmaceuticals": [
        ("NVS", "Novartis"), ("SNY", "Sanofi"), ("GSK", "GSK"), ("ZTS", "Zoetis"), ("VTRS", "Viatris"), ("TEVA", "Teva Pharmaceutical Industries"), ("JAZZ", "Jazz Pharmaceuticals"),
    ],
    "biotechnology": [
        ("ALNY", "Alnylam Pharmaceuticals"), ("INCY", "Incyte"), ("BMRN", "BioMarin Pharmaceutical"), ("NBIX", "Neurocrine Biosciences"), ("SRPT", "Sarepta Therapeutics"), ("EXEL", "Exelixis"), ("UTHR", "United Therapeutics"), ("BNTX", "BioNTech SE"), ("CRSP", "CRISPR Therapeutics"),
    ],
    "medical-devices-tools": [
        ("EW", "Edwards Lifesciences Corporatio"), ("BDX", "Becton, Dickinson and"), ("ZBH", "Zimmer Biomet Holdings"), ("BAX", "Baxter International"), ("RMD", "ResMed"), ("ALGN", "Align Technology"), ("IDXX", "IDEXX Laboratories"), ("PODD", "Insulet"), ("A", "Agilent Technologies"), ("MTD", "Mettler-Toledo International, I"), ("WAT", "Waters"), ("ILMN", "Illumina"), ("IQV", "IQVIA Holdings"),
    ],
    "managed-care-services": [
        ("CNC", "Centene"), ("MOH", "Molina Healthcare"), ("LH", "Labcorp"), ("DGX", "Quest Diagnostics"), ("THC", "Tenet Healthcare"), ("UHS", "Universal Health Services"), ("MCK", "McKesson"), ("COR", "Cencora"), ("CAH", "Cardinal Health"), ("DVA", "DaVita"),
    ],
    "autos": [
        ("STLA", "Stellantis"), ("HMC", "Honda Motor Company"), ("RACE", "Ferrari"), ("LCID", "Lucid Group"), ("NIO", "NIO"), ("XPEV", "XPeng"), ("LI", "Li Auto"), ("APTV", "Aptiv"),
    ],
    "specialty-retail": [
        ("AZO", "AutoZone"), ("ULTA", "Ulta Beauty"), ("DKS", "Dick's Sporting Goods"), ("WSM", "Williams-Sonoma"), ("TSCO", "Tractor Supply"), ("KMX", "CarMax"), ("BURL", "Burlington Stores"), ("GPC", "Genuine Parts"),
    ],
    "hotels-restaurants-leisure": [
        ("YUM", "Yum! Brands"), ("DPZ", "Domino's Pizza"), ("DRI", "Darden Restaurants"), ("RCL", "Royal Caribbean Cruises"), ("CCL", "Carnival"), ("NCLH", "Norwegian Cruise Line"), ("LVS", "Las Vegas Sands"), ("WYNN", "Wynn Resorts"), ("MGM", "MGM Resorts International"), ("EXPE", "Expedia Group"),
    ],
    "apparel-luxury": [
        ("CROX", "Crocs"), ("ONON", "On"), ("PVH", "PVH"), ("GIL", "Gildan Activewear"),
    ],
    "food-beverage": [
        ("HSY", "The Hershey"), ("STZ", "Constellation Brands"), ("KDP", "Keurig Dr Pepper"), ("SJM", "The J.M. Smucker"), ("CPB", "The Campbell's"), ("CAG", "ConAgra Brands"), ("TSN", "Tyson Foods"), ("HRL", "Hormel Foods"), ("MKC", "McCormick & Company, Incorporat"), ("CELH", "Celsius Holdings"), ("ADM", "Archer-Daniels-Midland"),
    ],
    "household-personal": [
        ("CHD", "Church & Dwight Company"), ("CLX", "Clorox"), ("KVUE", "Kenvue"), ("BTI", "British American Tobacco Indus"), ("UL", "Unilever"),
    ],
    "staples-retail": [
        ("BJ", "BJ's Wholesale Club Holdings, I"), ("SFM", "Sprouts Farmers Market"), ("CASY", "Caseys General Stores"), ("SYY", "Sysco"), ("USFD", "US Foods"),
    ],
    "integrated-exploration": [
        ("FANG", "Diamondback Energy"), ("EQT", "EQT"), ("APA", "APA"), ("EXE", "Expand Energy"), ("TPL", "Texas Pacific Land"), ("CNQ", "Canadian Natural Resources Limi"), ("SHEL", "Shell"), ("BP", "BP p.l.c."), ("TTE", "TotalEnergies SE"),
    ],
    "oilfield-services": [
        ("FTI", "TechnipFMC"), ("NOV", "NOV"), ("WFRD", "Weatherford International"), ("TS", "Tenaris"), ("RIG", "Transocean"), ("HP", "Helmerich & Payne"),
    ],
    "midstream-refining": [
        ("ET", "Energy Transfer LP"), ("EPD", "Enterprise Products Partners L."), ("MPLX", "MPLX LP"), ("LNG", "Cheniere Energy"), ("TRGP", "Targa Resources"), ("DTM", "DT Midstream"), ("PAA", "Plains All American Pipeline, L"), ("DINO", "HF Sinclair"),
    ],
    "aerospace-defense": [
        ("HII", "Huntington Ingalls Industries"), ("TXT", "Textron"), ("HWM", "Howmet Aerospace"), ("AXON", "Axon Enterprise"), ("BWXT", "BWX Technologies"), ("KTOS", "Kratos Defense & Security Solut"), ("CW", "Curtiss-Wright"), ("HEI", "Heico"),
    ],
    "machinery-electrical": [
        ("AME", "AMETEK"), ("ROK", "Rockwell Automation"), ("DOV", "Dover"), ("IR", "Ingersoll Rand"), ("OTIS", "Otis Worldwide"), ("CARR", "Carrier Global"), ("JCI", "Johnson Controls International"), ("TT", "Trane Technologies"), ("PCAR", "PACCAR"), ("CMI", "Cummins"), ("URI", "United Rentals"), ("PWR", "Quanta Services"), ("GEV", "GE Vernova"), ("HUBB", "Hubbell"),
    ],
    "transportation-logistics": [
        ("NSC", "Norfolk Southern"), ("JBHT", "J.B. Hunt Transport Services, I"), ("CHRW", "C.H. Robinson Worldwide"), ("EXPD", "Expeditors International of Was"), ("XPO", "XPO"), ("UAL", "United Airlines Holdings"), ("LUV", "Southwest Airlines"), ("AAL", "American Airlines Group"), ("CNI", "Canadian National Railway Compa"), ("CP", "Canadian Pacific Kansas City Li"),
    ],
    "chemicals": [
        ("PPG", "PPG Industries"), ("LYB", "LyondellBasell Industries"), ("ALB", "Albemarle"), ("MOS", "Mosaic"), ("CF", "CF Industries Holdings"), ("IFF", "International Flavors & Fragran"), ("RPM", "RPM International"), ("NTR", "Nutrien"), ("CTVA", "Corteva"),
    ],
    "metals-mining": [
        ("AA", "Alcoa"), ("CLF", "Cleveland-Cliffs"), ("MP", "MP Materials"), ("RS", "Reliance"), ("RIO", "Rio Tinto Plc"), ("BHP", "BHP"), ("VALE", "VALE"), ("AEM", "Agnico Eagle Mines"), ("WPM", "Wheaton Precious Metals"), ("FNV", "Franco-Nevada"), ("KGC", "Kinross Gold"),
    ],
    "construction-packaging": [
        ("CRH", "CRH"), ("EXP", "Eagle Materials"), ("AMCR", "Amcor"), ("AVY", "Avery Dennison"), ("SW", "Smurfit WestRock"), ("GPK", "Graphic Packaging"), ("CCK", "Crown Holdings"),
    ],
    "regulated-electric": [
        ("ES", "Eversource Energy (D/B/A)"), ("PPL", "PPL"), ("WEC", "WEC Energy Group"), ("CMS", "CMS Energy"), ("DTE", "DTE Energy"), ("ETR", "Entergy"), ("FE", "FirstEnergy"), ("AEE", "Ameren"), ("CNP", "CenterPoint Energy"), ("EIX", "Edison International"), ("PEG", "Public Service Enterprise"),
    ],
    "multi-gas-water": [
        ("ATO", "Atmos Energy"), ("NI", "NiSource"), ("WTRG", "Essential Utilities"), ("UGI", "UGI"), ("NFG", "National Fuel Gas"),
    ],
    "independent-power": [
        ("TLN", "Talen Energy"), ("AES", "The AES"), ("CWEN", "Clearway Energy"), ("BEP", "Brookfield Renewable Partners I"), ("ORA", "Ormat Technologies"),
    ],
    "data-center-specialty-reits": [
        ("IRM", "Iron Mountain"), ("LAMR", "Lamar Advertising"), ("VICI", "VICI Properties"), ("GLPI", "Gaming and Leisure Properties"), ("EXR", "Extra Space Storage"), ("CUBE", "CubeSmart"),
    ],
    "industrial-retail-reits": [
        ("FR", "First Industrial Realty Trust"), ("EGP", "EastGroup Properties"), ("STAG", "Stag Industrial"), ("REXR", "Rexford Industrial Realty"), ("KIM", "Kimco Realty"), ("FRT", "Federal Realty Investment Trust"), ("NNN", "NNN REIT"), ("ADC", "Agree Realty"),
    ],
    "residential-healthcare-reits": [
        ("MAA", "Mid-America Apartment Communiti"), ("UDR", "UDR"), ("ESS", "Essex Property Trust"), ("CPT", "Camden Property Trust"), ("SUI", "Sun Communities"), ("ELS", "Equity Lifestyle Properties, In"), ("AMH", "American Homes 4 Rent"), ("DOC", "Healthpeak Properties"), ("ARE", "Alexandria Real Estate Equities"),
    ],
}

_NEW_SUBSECTORS: list[dict] = [
    {"slug": "quantum-computing", "name": "Quantum Computing", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("IONQ", "IonQ"), ("RGTI", "Rigetti Computing"), ("QBTS", "D-Wave Quantum"), ("QUBT", "Quantum Computing"), ("ARQQ", "Arqit Quantum"), ("LAES", "SEALSQ"), ("IBM", "IBM"),
    ]},
    {"slug": "ai-infrastructure", "name": "AI Infrastructure & Data Centers", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("NVDA", "NVIDIA"), ("AVGO", "Broadcom"), ("AMD", "AMD"), ("SMCI", "Super Micro Computer"), ("VRT", "Vertiv Holdings, LLC"), ("CRWV", "CoreWeave"), ("NBIS", "Nebius"), ("ANET", "Arista Networks"), ("CLS", "Celestica"), ("APLD", "Applied Digital"), ("CORZ", "Core Scientific"), ("IREN", "IREN LIMITED"), ("DELL", "Dell Technologies"), ("MRVL", "Marvell"),
    ]},
    {"slug": "ai-software", "name": "AI Software & Applications", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("PLTR", "Palantir"), ("AI", "C3.ai"), ("SOUN", "SoundHound AI"), ("BBAI", "BigBear.ai"), ("PATH", "UiPath"), ("TEM", "Tempus AI"), ("APP", "Applovin"), ("DUOL", "Duolingo"), ("SNOW", "Snowflake"),
    ]},
    {"slug": "cybersecurity", "name": "Cybersecurity", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("CRWD", "CrowdStrike"), ("PANW", "Palo Alto Networks"), ("FTNT", "Fortinet"), ("ZS", "Zscaler"), ("NET", "Cloudflare"), ("OKTA", "Okta"), ("S", "SentinelOne"), ("QLYS", "Qualys"), ("TENB", "Tenable Holdings"), ("RPD", "Rapid7"), ("CHKP", "Check Point Software Technologi"), ("GEN", "Gen Digital"),
    ]},
    {"slug": "cloud-data-infrastructure", "name": "Cloud & Data Infrastructure", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("DDOG", "Datadog"), ("MDB", "MongoDB"), ("ESTC", "Elastic"), ("DOCN", "DigitalOcean Holdings"), ("FSLY", "Fastly"), ("GTLB", "GitLab"), ("NTNX", "Nutanix"), ("SNOW", "Snowflake"),
    ]},
    {"slug": "robotics-automation", "name": "Robotics & Automation", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("ISRG", "Intuitive Surgical"), ("ROK", "Rockwell Automation"), ("TER", "Teradyne"), ("SYM", "Symbotic"), ("PATH", "UiPath"), ("CGNX", "Cognex"), ("SERV", "Serve Robotics"), ("EMR", "Emerson"), ("PRCT", "PROCEPT BioRobotics"),
    ]},
    {"slug": "space-technology", "name": "Space & Satellites", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("RKLB", "Rocket Lab"), ("ASTS", "AST SpaceMobile"), ("LUNR", "Intuitive Machines"), ("PL", "Planet Labs PBC"), ("RDW", "Redwire"), ("SPCE", "Virgin Galactic Holdings"), ("IRDM", "Iridium Communications"), ("VSAT", "ViaSat"), ("GSAT", "Globalstar"),
    ]},
    {"slug": "autonomy-evtol", "name": "Autonomous Driving & eVTOL", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("MBLY", "Mobileye Global"), ("OUST", "Ouster"), ("AEVA", "Aeva Technologies"), ("JOBY", "Joby Aviation"), ("ACHR", "Archer Aviation"), ("TSLA", "Tesla"), ("UBER", "Uber Technologies"),
    ]},
    {"slug": "nuclear-nextgen-power", "name": "Nuclear & Next-Gen Power", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("OKLO", "Oklo"), ("SMR", "NuScale Power"), ("NNE", "Nano Nuclear Energy"), ("LEU", "Centrus Energy"), ("CCJ", "Cameco"), ("BWXT", "BWX Technologies"), ("GEV", "GE Vernova"), ("VST", "Vistra"), ("CEG", "Constellation Energy"),
    ]},
    {"slug": "crypto-digital-assets", "name": "Crypto & Digital Assets", "group": "Emerging technologies", "since": "0008", "symbols": [
        ("COIN", "Coinbase Global"), ("MSTR", "Strategy"), ("HOOD", "Robinhood Markets"), ("MARA", "MARA Holdings"), ("RIOT", "Riot Platforms"), ("CLSK", "CleanSpark"), ("IREN", "IREN LIMITED"), ("GLXY", "Galaxy Digital"),
    ]},
]


for _sec in TAXONOMY:
    for _sub in _sec["subsectors"]:
        _sub["more"] = _MORE.get(_sub["slug"], [])
        _sub.setdefault("since", "0007")
TAXONOMY[0]["subsectors"].extend({**s, "more": []} for s in _NEW_SUBSECTORS)


def all_subsectors() -> list[tuple[dict, dict]]:
    """Flat list of (sector, subsector) pairs in display order."""
    return [(sec, sub) for sec in TAXONOMY for sub in sec["subsectors"]]


def seed_symbols(sub: dict, stage: str) -> list[tuple[str, str]]:
    """Default (ticker, name) pairs of a subsector: ``"0007"`` = what migration 0007
    seeded, ``"latest"`` = everything currently defined."""
    return list(sub["symbols"]) if stage == "0007" else list(sub["symbols"]) + list(sub["more"])


def default_symbols(subsector_slug: str) -> list[str]:
    for _sec, sub in all_subsectors():
        if sub["slug"] == subsector_slug:
            return [t for t, _ in seed_symbols(sub, "latest")]
    return []


# Ticker → company name for every default constituent (user-added tickers fall
# back to the quote provider's name).
SYMBOL_NAMES: dict[str, str] = {
    t: n for _sec, sub in all_subsectors() for t, n in seed_symbols(sub, "latest")
}

# Default constituents that file their financials in a non-USD currency (checked
# against Yahoo's financialCurrency). Quote currency is USD for these ADRs, but
# providers can mix currencies (a TWD market cap, or USD market cap / TWD revenue),
# so currency-dependent figures are not trusted for them (see subsectors._reduce_profile).
NON_USD_REPORTERS: dict[str, str] = {
    "TSM": "TWD", "ASML": "EUR", "NOK": "EUR", "SPOT": "EUR", "ERIC": "SEK",
    "NVO": "DKK", "TM": "JPY", "BABA": "CNY", "PDD": "CNY", "JD": "CNY",
    "AMX": "MXN",
    "ASX": "TWD",
    "BCE": "CAD",
    "BIDU": "CNY",
    "BNTX": "EUR",
    "BTI": "GBP",
    "CCJ": "CAD",
    "CHT": "TWD",
    "CNI": "CAD",
    "CNQ": "CAD",
    "CP": "CAD",
    "GIB": "CAD",
    "GSK": "GBP",
    "HMC": "JPY",
    "LI": "CNY",
    "NIO": "CNY",
    "ONON": "CHF",
    "PAGS": "BRL",
    "RACE": "EUR",
    "SNY": "EUR",
    "SONY": "JPY",
    "STLA": "EUR",
    "STNE": "BRL",
    "TU": "CAD",
    "UL": "EUR",
    "UMC": "TWD",
    "VALE": "BRL",
    "VIPS": "CNY",
    "VOD": "EUR",
    "WIT": "INR",
    "XPEV": "CNY",
}
