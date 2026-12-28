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


# ── Additions since migration 0010 ───────────────────────────────────────────
# 0010 adds further names to existing subsectors (``_ADDS_0010``) and new subsectors
# (``_NEW_0010``, which may sit in any sector). Same rule as before: a migration inserts
# only what is missing for its own version, so an admin's edits are never undone.
_ADDS_0010: dict[str, list[tuple[str, str]]] = {
    "application-software": [
        ("SPSC", "SPS Commerce"), ("APPF", "AppFolio"), ("QTWO", "Q2 Holdings"), ("ALRM", "Alarm.com Holdings"), ("BRZE", "Braze"), ("PCOR", "Procore Technologies"), ("IOT", "Samsara"), ("WK", "Workiva"), ("ASAN", "Asana"), ("DBX", "Dropbox"), ("BOX", "Box"), ("CWAN", "Clearwater Analytics Holdings"), ("MNDY", "monday.com"),
    ],
    "systems-software": [
        ("CVLT", "Commvault Systems"), ("SAIL", "SailPoint"), ("FROG", "JFrog"),
    ],
    "it-consulting-services": [
        ("DOX", "Amdocs"), ("GLOB", "Globant"), ("PSN", "Parsons"), ("ICFI", "ICF International"), ("BR", "Broadridge Financial Solutions"), ("JKHY", "Jack Henry & Associates"), ("TASK", "TaskUs"), ("VRRM", "Verra Mobility"),
    ],
    "communications-equipment": [
        ("HLIT", "Harmonic"), ("LTRX", "Lantronix"), ("CLFD", "Clearfield"), ("KVHI", "KVH Industries"), ("RBBN", "Ribbon Communications"),
    ],
    "hardware-storage-peripherals": [
        ("VYX", "NCR Voyix"), ("NATL", "NCR Atleos"), ("KODK", "Eastman Kodak"),
    ],
    "electronic-equipment-components": [
        ("KN", "Knowles"), ("TTMI", "TTM Technologies"), ("CTS", "CTS"), ("IPGP", "IPG Photonics"), ("VICR", "Vicor"), ("ARW", "Arrow Electronics"), ("AVT", "Avnet"), ("SNX", "TD SYNNEX"), ("ESE", "ESCO Technologies"), ("MIR", "Mirion Technologies"),
    ],
    "semiconductors": [
        ("NVTS", "Navitas Semiconductor Corporati"), ("CEVA", "CEVA"), ("AOSL", "Alpha and Omega Semiconductor L"), ("DIOD", "Diodes"), ("SYNA", "Synaptics"), ("VSH", "Vishay Intertechnology"), ("STM", "STMicroelectronics"), ("MXL", "MaxLinear"), ("WOLF", "Wolfspeed"),
    ],
    "semiconductor-equipment": [
        ("PDFS", "PDF Solutions"), ("INTT", "inTest"), ("AEHR", "Aehr Test Systems"), ("ASYS", "Amtech Systems"), ("TRT", "Trio-Tech International"),
    ],
    "interactive-media": [
        ("WB", "Weibo"), ("TME", "Tencent Music Entertainment Gro"), ("BZ", "KANZHUN LIMITED - American Depo"), ("TTGT", "TechTarget"), ("CARG", "CarGurus"), ("CARS", "Cars.com"),
    ],
    "broadline-retail": [
        ("M", "Macy's"), ("KSS", "Kohl's"), ("DDS", "Dillard's"), ("REAL", "The RealReal"), ("TDUP", "ThredUp"),
    ],
    "payment-processing": [
        ("ACIW", "ACI Worldwide"), ("EEFT", "Euronet Worldwide"), ("RELY", "Remitly Global"), ("NCNO", "nCino"), ("FISV", "Fiserv"),
    ],
    "entertainment-gaming": [
        ("TKO", "TKO"), ("MANU", "Manchester"), ("CNK", "Cinemark"), ("IMAX", "Imax"), ("AMC", "AMC Entertainment Holdings"), ("FUBO", "fuboTV"), ("NTES", "NetEase"), ("MSGE", "Madison Square Garden Entertain"),
    ],
    "telecom-services": [
        ("CCOI", "Cogent Communications Holdings"), ("IDT", "IDT"), ("KT", "KT"), ("SKM", "SK Telecom Co."), ("VEON", "VEON"), ("TLK", "PT Telekomunikasi Indonesia, Tb"), ("SHEN", "Shenandoah Telecommunications C"),
    ],
    "cable-media-advertising": [
        ("PSKY", "Paramount Skydance"), ("NXST", "Nexstar Media Group"), ("SBGI", "Sinclair"), ("GTN", "Gray Media"), ("IHRT", "iHeartMedia"), ("STGW", "Stagwell"), ("QNST", "QuinStreet"),
    ],
    "banks": [
        ("ZION", "Zions Bancorporation N.A."), ("WAL", "Western Alliance Bancorporation"), ("EWBC", "East West Bancorp"), ("FHN", "First Horizon"), ("WBS", "Webster Financial"), ("ONB", "Old National Bancorp"), ("PNFP", "Pinnacle Financial Partners, In"), ("CFR", "Cullen/Frost Bankers"), ("FCNCA", "First Citizens BancShares"), ("BOKF", "BOK Financial"), ("TD", "Toronto Dominion Bank (The)"), ("RY", "Royal Bank Of Canada"), ("BNS", "Bank Nova Scotia Halifax Pfd 3"), ("BMO", "Bank Of Montreal"), ("CM", "Canadian Imperial Bank of Comme"), ("HSBC", "HSBC Holdings, plc."), ("UBS", "UBS"), ("MUFG", "Mitsubishi UFJ Financial Group"), ("SAN", "Banco Santander"), ("ING", "ING Group"),
    ],
    "capital-markets": [
        ("FDS", "FactSet Research Systems"), ("VRSK", "Verisk Analytics"), ("MKTX", "MarketAxess Holdings"), ("TW", "Tradeweb Markets"), ("SF", "Stifel Financial"), ("EVR", "Evercore"), ("PJT", "PJT Partners"), ("HLI", "Houlihan Lokey"), ("LAZ", "Lazard"), ("MORN", "Morningstar"), ("AMP", "Ameriprise Financial"), ("BAM", "Brookfield Asset Management"), ("CG", "The Carlyle"), ("OWL", "Blue Owl Capital"), ("TPG", "TPG"),
    ],
    "insurance": [
        ("MKL", "Markel"), ("L", "Loews"), ("EG", "Everest Group"), ("RNR", "RenaissanceRe"), ("AIZ", "Assurant"), ("GL", "Globe Life"), ("UNM", "Unum"), ("PFG", "Principal Financial"), ("CNO", "CNO Financial Group"), ("KNSL", "Kinsale Capital Group"), ("RLI", "RLI"), ("AFG", "American Financial Group"), ("ORI", "Old Republic International"), ("ERIE", "Erie Indemnity"), ("WTW", "Willis Towers Watson Public Lim"),
    ],
    "pharmaceuticals": [
        ("RDY", "Dr. Reddy's Laboratories"), ("TAK", "Takeda Pharmaceutical"), ("HLN", "Haleon"), ("OGN", "Organon &"), ("BHC", "Bausch Health Companies"), ("AMRX", "Amneal Pharmaceuticals"), ("ALKS", "Alkermes"), ("PRGO", "Perrigo"), ("ELAN", "Elanco Animal Health Incorporat"), ("LNTH", "Lantheus Holdings"),
    ],
    "biotechnology": [
        ("ARGX", "argenx SE"), ("LEGN", "Legend Biotech"), ("MDGL", "Madrigal Pharmaceuticals"), ("INSM", "Insmed"), ("IONS", "Ionis Pharmaceuticals"), ("RARE", "Ultragenyx Pharmaceutical"), ("PCVX", "Vaxcyte"), ("KRYS", "Krystal Biotech"), ("CYTK", "Cytokinetics"), ("RVMD", "Revolution Medicines"), ("VKTX", "Viking Therapeutics"), ("SMMT", "Summit Therapeutics"), ("ACAD", "ACADIA Pharmaceuticals"), ("HALO", "Halozyme Therapeutics"), ("TGTX", "TG Therapeutics"), ("AXSM", "Axsome Therapeutics"), ("BBIO", "BridgeBio Pharma"), ("IMVT", "Immunovant"), ("ROIV", "Roivant Sciences"),
    ],
    "medical-devices-tools": [
        ("TFX", "Teleflex"), ("STE", "STERIS"), ("COO", "The Cooper Companies"), ("PEN", "Penumbra"), ("GMED", "Globus Medical"), ("INSP", "Inspire Medical Systems"), ("TNDM", "Tandem Diabetes Care"), ("ICUI", "ICU Medical"), ("TECH", "Bio-Techne"), ("RVTY", "Revvity"), ("CRL", "Charles River Laboratories Inte"), ("MEDP", "Medpace Holdings"), ("BRKR", "Bruker"), ("WST", "West Pharmaceutical Services, I"), ("BIO", "Bio-Rad Laboratories"),
    ],
    "managed-care-services": [
        ("EHC", "Encompass Health"), ("ACHC", "Acadia Healthcare Company"), ("OSCR", "Oscar Health"), ("ALHC", "Alignment Healthcare"), ("CLOV", "Clover Health Investments"), ("PRVA", "Privia Health Group"), ("CHE", "Chemed"), ("HQY", "HealthEquity"),
    ],
    "autos": [
        ("HOG", "Harley-Davidson"), ("THO", "Thor Industries"), ("PII", "Polaris"), ("LEA", "Lear"), ("BWA", "BorgWarner"), ("ALV", "Autoliv"), ("GNTX", "Gentex"), ("ADNT", "Adient"), ("GT", "The Goodyear Tire & Rubber Comp"), ("VFS", "VinFast Auto"),
    ],
    "specialty-retail": [
        ("AAP", "Advance Auto Parts"), ("FIVE", "Five Below"), ("OLLI", "Ollie's Bargain Outlet"), ("ASO", "Academy Sports and Outdoors, In"), ("LAD", "Lithia Motors"), ("PAG", "Penske Automotive Group"), ("AN", "AutoNation"), ("CVNA", "Carvana"), ("RH", "RH"), ("BBWI", "Bath & Body Works"), ("GAP", "Gap"), ("ANF", "Abercrombie & Fitch"), ("AEO", "American Eagle Outfitters"), ("URBN", "Urban Outfitters"), ("SIG", "Signet Jewelers"), ("MUSA", "Murphy USA"),
    ],
    "hotels-restaurants-leisure": [
        ("WING", "Wingstop"), ("TXRH", "Texas Roadhouse"), ("CAVA", "CAVA Group"), ("SHAK", "Shake Shack"), ("BROS", "Dutch Bros"), ("H", "Hyatt Hotels"), ("WH", "Wyndham Hotels & Resorts"), ("HGV", "Hilton Grand Vacations"), ("VAC", "Marriott Vacations Worldwide"), ("PLNT", "Planet Fitness"), ("LTH", "Life Time"), ("FUN", "Six Flags Entertainment Corpora"), ("CZR", "Caesars Entertainment"), ("RRR", "Red Rock Resorts"), ("BYD", "Boyd Gaming"), ("PENN", "PENN Entertainment"), ("MTN", "Vail Resorts"),
    ],
    "apparel-luxury": [
        ("UAA", "Under Armour"), ("VFC", "V.F."), ("COLM", "Columbia Sportswear"), ("LEVI", "Levi Strauss &"), ("KTB", "Kontoor Brands"), ("CPRI", "Capri"), ("SHOO", "Steven Madden"), ("WWW", "Wolverine World Wide"), ("CRI", "Carter's"), ("GOOS", "Canada Goose"), ("BIRK", "Birkenstock"),
    ],
    "food-beverage": [
        ("POST", "Post Holdings"), ("FLO", "Flowers Foods"), ("BRBR", "BellRing Brands"), ("SMPL", "The Simply Good Foods"), ("UTZ", "Utz Brands"), ("LW", "Lamb Weston Holdings"), ("INGR", "Ingredion"), ("FRPT", "Freshpet"), ("SAM", "Boston Beer Company"), ("COKE", "Coca-Cola Consolidated"), ("FIZZ", "National Beverage"), ("FMX", "Fomento Economico Mexicano"),
    ],
    "household-personal": [
        ("ENR", "Energizer Holdings"), ("SPB", "Spectrum Brands Holdings"), ("EPC", "Edgewell Personal Care"), ("HELE", "Helen of Troy"), ("NWL", "Newell Brands"), ("COTY", "Coty"), ("ELF", "e.l.f. Beauty"), ("IPAR", "Interparfums"), ("CENT", "Central Garden & Pet"),
    ],
    "staples-retail": [
        ("PSMT", "PriceSmart"), ("GO", "Grocery Outlet"), ("IMKTA", "Ingles Markets"), ("ACI", "Albertsons Companies"), ("CHEF", "The Chefs' Warehouse"), ("UNFI", "United Natural Foods"), ("ANDE", "The Andersons"), ("PFGC", "Performance Food"),
    ],
    "integrated-exploration": [
        ("CRGY", "Crescent Energy"), ("MGY", "Magnolia Oil & Gas"), ("MTDR", "Matador Resources"), ("SM", "SM Energy"), ("NOG", "Northern Oil and Gas"), ("CHRD", "Chord Energy"), ("PR", "Permian Resources"), ("OVV", "Ovintiv"), ("RRC", "Range Resources"), ("AR", "Antero Resources"), ("CNX", "CNX Resources"), ("CRC", "California Resources Corporatio"),
    ],
    "oilfield-services": [
        ("LBRT", "Liberty Energy"), ("PTEN", "Patterson-UTI Energy"), ("NE", "Noble"), ("VAL", "Valaris"), ("OII", "Oceaneering International"), ("AROC", "Archrock"), ("TDW", "Tidewater"), ("WHD", "Cactus"), ("XPRO", "Expro"), ("RES", "RPC"), ("NBR", "Nabors Industries"),
    ],
    "midstream-refining": [
        ("HESM", "Hess Midstream LP"), ("AM", "Antero Midstream"), ("WES", "Western Midstream Partners, LP"), ("KNTK", "Kinetik"), ("CQP", "Cheniere Energy Partners, LP"), ("TRP", "TC Energy"), ("ENB", "Enbridge"), ("PBA", "Pembina Pipeline"), ("SUN", "Sunoco LP"), ("PARR", "Par Pacific Holdings"), ("CVI", "CVR Energy"), ("DK", "Delek US Holdings"), ("PBF", "PBF Energy"),
    ],
    "aerospace-defense": [
        ("MRCY", "Mercury Systems"), ("AVAV", "AeroVironment"), ("AIR", "AAR"), ("ATRO", "Astronics"), ("VSEC", "VSE"), ("DCO", "Ducommun"), ("ESLT", "Elbit Systems"), ("CAE", "CAE"), ("FTAI", "FTAI Aviation"), ("AER", "AerCap"),
    ],
    "machinery-electrical": [
        ("SNA", "Snap-On"), ("SWK", "Stanley Black & Decker"), ("LECO", "Lincoln Electric Holdings"), ("GGG", "Graco"), ("NDSN", "Nordson"), ("TKR", "Timken"), ("RBC", "RBC Bearings"), ("FLS", "Flowserve"), ("CR", "Crane"), ("WTS", "Watts Water Technologies"), ("MLI", "Mueller Industries"), ("AIT", "Applied Industrial Technologies"), ("AGCO", "AGCO"), ("OSK", "Oshkosh"), ("ALSN", "Allison Transmission Holdings"), ("GNRC", "Generac Holdlings"), ("AYI", "Acuity"), ("AOS", "A.O. Smith"), ("XYL", "Xylem"), ("PNR", "Pentair plc."), ("IEX", "IDEX"), ("TEX", "Terex"),
    ],
    "transportation-logistics": [
        ("KNX", "Knight-Swift Transportation Hol"), ("SAIA", "Saia"), ("LSTR", "Landstar System"), ("WERN", "Werner Enterprises"), ("ARCB", "ArcBest"), ("HUBG", "Hub Group"), ("RXO", "RXO"), ("GXO", "GXO Logistics"), ("UHAL", "U-Haul"), ("R", "Ryder System"), ("CAR", "Avis Budget Group"), ("HTZ", "Hertz Global Holdings"), ("MATX", "Matson"), ("KEX", "Kirby"), ("ZIM", "ZIM Integrated Shipping Service"), ("UBER", "Uber Technologies"), ("LYFT", "Lyft"), ("JBLU", "JetBlue Airways"), ("ALK", "Alaska Air Group"), ("SKYW", "SkyWest"),
    ],
    "chemicals": [
        ("EMN", "Eastman Chemical"), ("CE", "Celanese"), ("HUN", "Huntsman"), ("OLN", "Olin"), ("WLK", "Westlake"), ("AXTA", "Axalta Coating Systems"), ("ASH", "Ashland"), ("CC", "Chemours"), ("AVNT", "Avient"), ("FUL", "H. B. Fuller"), ("SXT", "Sensient Technologies Corporati"), ("NEU", "NewMarket"), ("TROX", "Tronox"), ("MEOH", "Methanex"), ("ESI", "Element Solutions"), ("HWKN", "Hawkins"), ("IOSP", "Innospec"),
    ],
    "metals-mining": [
        ("CMC", "Commercial Metals"), ("CENX", "Century Aluminum"), ("ATI", "ATI"), ("CRS", "Carpenter Technology Corporatio"), ("SID", "Companhia Siderurgica Nacional"), ("MT", "Arcelor Mittal NY Registry Shar"), ("PKX", "POSCO"), ("GGB", "Gerdau"), ("HL", "Hecla Mining"), ("CDE", "Coeur Mining"), ("PAAS", "Pan American Silver"), ("AG", "First Majestic Silver"), ("GFI", "Gold Fields"), ("HMY", "Harmony Gold Mining"), ("AU", "AngloGold Ashanti"), ("BTG", "B2Gold"), ("EGO", "Eldorado Gold"), ("OR", "OR Royalties"), ("USAR", "USA Rare Earth"), ("UUUU", "Energy Fuels"), ("LAC", "Lithium Americas"), ("SQM", "Sociedad Quimica y Minera"),
    ],
    "construction-packaging": [
        ("JHX", "James Hardie Industries plc."), ("KNF", "Knife Riv"), ("LPX", "Louisiana-Pacific"), ("WY", "Weyerhaeuser"), ("RYN", "Rayonier"), ("SLGN", "Silgan"), ("SON", "Sonoco Products"), ("ATR", "AptarGroup"), ("OC", "Owens Corning"), ("BLDR", "Builders FirstSource"), ("MAS", "Masco"), ("UFPI", "UFP Industries"),
    ],
    "regulated-electric": [
        ("AVA", "Avista"), ("BKH", "Black Hills"), ("IDA", "IDACORP"), ("MGEE", "MGE Energy"), ("NWE", "NorthWestern Energy Group"), ("OGE", "OGE Energy"), ("PNW", "Pinnacle West Capital Corporati"), ("POR", "Portland General Electric"), ("EVRG", "Evergy"), ("LNT", "Alliant Energy"),
    ],
    "multi-gas-water": [
        ("NJR", "NewJersey Resources"), ("SR", "Spire"), ("SWX", "Southwest Gas Holdings"), ("OGS", "ONE Gas"), ("CPK", "Chesapeake Utilities Corporatio"), ("MDU", "MDU Resources Group"), ("AWR", "American States Water"), ("CWT", "Watermark Utilities"), ("MSEX", "Middlesex Water"), ("BIPC", "Brookfield Infrastructure Corpo"),
    ],
    "independent-power": [
        ("BEPC", "Brookfield Renewable Corporatio"), ("ENLT", "Enlight Renewable Energy"), ("HASI", "HA Sustainable Infrastructure C"), ("NRGV", "Energy Vault Holdings"),
    ],
    "data-center-specialty-reits": [
        ("EPR", "EPR Properties"), ("LAND", "Gladstone Land"), ("SAFE", "Safehold"),
    ],
    "industrial-retail-reits": [
        ("MAC", "Macerich"), ("SKT", "Tanger"), ("SITC", "SITE Centers"), ("AKR", "Acadia Realty Trust"), ("UE", "Urban Edge Properties"), ("IVT", "InvenTrust Properties"), ("LXP", "LXP Industrial Trust"), ("COLD", "Americold Realty Trust"), ("WPC", "W. P. Carey"), ("TRNO", "Terreno Realty"),
    ],
    "residential-healthcare-reits": [
        ("IRT", "Independence Realty Trust"), ("NXRT", "NexPoint Residential Trust"), ("ELME", "Elme Communities"), ("UMH", "UMH Properties"), ("OHI", "Omega Healthcare Investors"), ("SBRA", "Sabra Health Care REIT"), ("NHI", "National Health Investors"), ("LTC", "LTC Properties"), ("CTRE", "CareTrust REIT"), ("HR", "Healthcare Realty Trust Incorpo"),
    ],
    "quantum-computing": [
        ("HON", "Honeywell"), ("COHR", "Coherent"), ("FORM", "FormFactor"),
    ],
    "ai-infrastructure": [
        ("WULF", "TeraWulf"), ("CIFR", "Cipher Digital"), ("BTDR", "Bitdeer Technologies"), ("HUT", "Hut 8"), ("HPE", "Hewlett Packard Enterprise"), ("NTAP", "NetApp"), ("PSTG", "Pure Storage"), ("COHR", "Coherent"), ("LITE", "Lumentum"), ("CIEN", "Ciena"), ("FN", "Fabrinet"), ("CRDO", "Credo Technology"), ("ALAB", "Astera Labs"), ("MU", "Micron"), ("EQIX", "Equinix"), ("DLR", "Digital Realty"), ("VICR", "Vicor"), ("POWL", "Powell Industries"), ("ETN", "Eaton"), ("GEV", "GE Vernova"), ("CEG", "Constellation Energy"), ("VST", "Vistra"), ("TLN", "Talen Energy"),
    ],
    "ai-software": [
        ("INOD", "Innodata"), ("ZETA", "Zeta Global"), ("SDGR", "Schrodinger"), ("RXRX", "Recursion Pharmaceuticals"), ("VERI", "Veritone"), ("AISP", "Airship AI Holdings"), ("DOCS", "Doximity"), ("UPST", "Upstart Holdings"), ("AEYE", "AudioEye"), ("ADBE", "Adobe"), ("CRM", "Salesforce"), ("NOW", "ServiceNow"), ("MSFT", "Microsoft"), ("META", "Meta Platforms"), ("GOOGL", "Alphabet"),
    ],
    "cybersecurity": [
        ("VRNS", "Varonis Systems"), ("SAIL", "SailPoint"), ("RBRK", "Rubrik"), ("AKAM", "Akamai"), ("OSPN", "OneSpan"), ("RDWR", "Radware"), ("ATEN", "A10 Networks"), ("NTSK", "Netskope"), ("FFIV", "F5"),
    ],
    "cloud-data-infrastructure": [
        ("ORCL", "Oracle"), ("NET", "Cloudflare"), ("AKAM", "Akamai"), ("TWLO", "Twilio"), ("DT", "Dynatrace"), ("PSTG", "Pure Storage"), ("NTAP", "NetApp"), ("CVLT", "Commvault Systems"), ("BOX", "Box"), ("DBX", "Dropbox"), ("FROG", "JFrog"),
    ],
    "robotics-automation": [
        ("RR", "Richtech Robotics"), ("PDYN", "Palladyne AI"), ("ZBRA", "Zebra Technologies"), ("TSLA", "Tesla"),
    ],
    "space-technology": [
        ("SPIR", "Spire Global"), ("BKSY", "BlackSky Technology"), ("SIDU", "Sidus Space"), ("MNTS", "Momentus"), ("VOYG", "Voyager Technologies"), ("FLY", "Firefly Aerospace"), ("LHX", "L3Harris"), ("KTOS", "Kratos Defense & Security Solut"),
    ],
    "autonomy-evtol": [
        ("AUR", "Aurora Innovation"), ("PONY", "Pony AI"), ("WRD", "WERIDE INC."), ("EH", "EHang"), ("EVTL", "Vertical Aerospace"), ("HSAI", "Hesai"), ("ARBE", "Arbe Robotics"), ("INVZ", "Innoviz Technologies"), ("EVEX", "Eve Holding"),
    ],
    "nuclear-nextgen-power": [
        ("UEC", "Uranium Energy"), ("UUUU", "Energy Fuels"), ("DNN", "Denison Mines"), ("NXE", "Nexgen Energy"), ("URG", "Ur Energy"), ("FLR", "Fluor"), ("ASPI", "ASP Isotopes"),
    ],
    "crypto-digital-assets": [
        ("BTBT", "Bit Digital"), ("HUT", "Hut 8"), ("CIFR", "Cipher Digital"), ("WULF", "TeraWulf"), ("BTDR", "Bitdeer Technologies"), ("CORZ", "Core Scientific"), ("CRCL", "Circle Internet Group"), ("BLSH", "Bullish"), ("GEMI", "Gemini Space Station"), ("BMNR", "BitMine Immersion Technologies"), ("SBET", "SharpLink"), ("BKKT", "Bakkt"), ("CAN", "Canaan"),
    ],
}

_NEW_0010: list[dict] = [
    {"sector": "technology", "slug": "photonics-optical", "name": "Photonics & Optical Networking", "group": "Emerging technologies", "since": "0010", "symbols": [
        ("COHR", "Coherent"), ("LITE", "Lumentum"), ("AAOI", "Applied Optoelectronics"), ("FN", "Fabrinet"), ("CIEN", "Ciena"), ("VIAV", "Viavi Solutions"), ("LWLG", "Lightwave Logic"), ("POET", "POET Technologies"), ("IPGP", "IPG Photonics"), ("LASR", "nLIGHT"),
    ]},
    {"sector": "technology", "slug": "drones-defense-tech", "name": "Drones & Defense Tech", "group": "Emerging technologies", "since": "0010", "symbols": [
        ("AVAV", "AeroVironment"), ("KTOS", "Kratos Defense & Security Solut"), ("RCAT", "Red Cat Holdings"), ("ONDS", "Ondas"), ("AXON", "Axon Enterprise"), ("PLTR", "Palantir"), ("DPRO", "Draganfly"), ("UMAC", "Unusual Machines"),
    ]},
    {"sector": "technology", "slug": "advanced-manufacturing", "name": "Advanced Manufacturing & 3D Printing", "group": "Emerging technologies", "since": "0010", "symbols": [
        ("SSYS", "Stratasys"), ("DDD", "3D Systems"), ("XMTR", "Xometry"), ("PRLB", "Proto Labs"), ("MTLS", "Materialise"), ("NNDM", "Nano Dimension"),
    ]},
    {"sector": "technology", "slug": "ai-chips-custom-silicon", "name": "AI Chips & Custom Silicon", "group": "Semiconductors & Semiconductor Equipment", "since": "0010", "symbols": [
        ("NVDA", "NVIDIA"), ("AVGO", "Broadcom"), ("AMD", "AMD"), ("MRVL", "Marvell"), ("ARM", "Arm"), ("ALAB", "Astera Labs"), ("CRDO", "Credo Technology"), ("INTC", "Intel"), ("QCOM", "Qualcomm"), ("CEVA", "CEVA"),
    ]},
    {"sector": "technology", "slug": "memory-storage-semis", "name": "Memory & Storage Semiconductors", "group": "Semiconductors & Semiconductor Equipment", "since": "0010", "symbols": [
        ("MU", "Micron"), ("WDC", "Western Digital"), ("STX", "Seagate"), ("SNDK", "Sandisk"), ("SIMO", "Silicon Motion Technology Corpo"), ("RMBS", "Rambus"), ("MRAM", "Everspin Technologies"),
    ]},
    {"sector": "technology", "slug": "analog-power-semis", "name": "Analog & Power Semiconductors", "group": "Semiconductors & Semiconductor Equipment", "since": "0010", "symbols": [
        ("TXN", "Texas Instruments"), ("ADI", "Analog Devices"), ("MCHP", "Microchip"), ("NXPI", "NXP Semiconductors"), ("ON", "onsemi"), ("MPWR", "Monolithic Power Systems"), ("POWI", "Power Integrations"), ("WOLF", "Wolfspeed"), ("NVTS", "Navitas Semiconductor Corporati"), ("VSH", "Vishay Intertechnology"), ("DIOD", "Diodes"), ("AOSL", "Alpha and Omega Semiconductor L"), ("SLAB", "Silicon Laboratories"), ("SITM", "SiTime"), ("ALGM", "Allegro MicroSystems"), ("STM", "STMicroelectronics"),
    ]},
    {"sector": "technology", "slug": "adtech", "name": "Advertising Technology", "group": "Tech-adjacent", "since": "0010", "adjacent": True, "gics_sector": "Communication Services", "symbols": [
        ("APP", "Applovin"), ("TTD", "The Trade Desk"), ("MGNI", "Magnite"), ("PUBM", "PubMatic"), ("CRTO", "Criteo"), ("DV", "DoubleVerify Holdings"), ("IAS", "Integral Ad Science"), ("ZETA", "Zeta Global"), ("TBLA", "Taboola.com"),
    ]},
    {"sector": "technology", "slug": "edtech", "name": "Education Technology", "group": "Tech-adjacent", "since": "0010", "adjacent": True, "gics_sector": "Consumer Discretionary", "symbols": [
        ("DUOL", "Duolingo"), ("CHGG", "Chegg"), ("COUR", "Coursera"), ("LRN", "Stride"),
    ]},
    {"sector": "healthcare", "slug": "genomics-gene-editing", "name": "Genomics & Gene Editing", "group": "Emerging themes", "since": "0010", "symbols": [
        ("CRSP", "CRISPR Therapeutics"), ("NTLA", "Intellia Therapeutics"), ("BEAM", "Beam Therapeutics"), ("EDIT", "Editas Medicine"), ("TWST", "Twist Bioscience"), ("PACB", "Pacific Biosciences of Californ"), ("ILMN", "Illumina"), ("TXG", "10x Genomics"), ("RXRX", "Recursion Pharmaceuticals"), ("SANA", "Sana Biotechnology"),
    ]},
    {"sector": "healthcare", "slug": "digital-health", "name": "Digital Health & Health Tech", "group": "Emerging themes", "since": "0010", "symbols": [
        ("TDOC", "Teladoc Health"), ("HIMS", "Hims & Hers Health"), ("TEM", "Tempus AI"), ("DOCS", "Doximity"), ("VEEV", "Veeva Systems"), ("DXCM", "Dexcom"), ("PODD", "Insulet"), ("HQY", "HealthEquity"), ("LFST", "LifeStance Health Group"), ("PHR", "Phreesia"),
    ]},
    {"sector": "healthcare", "slug": "obesity-metabolic", "name": "Obesity & Metabolic Health", "group": "Emerging themes", "since": "0010", "symbols": [
        ("LLY", "Eli Lilly"), ("NVO", "Novo Nordisk"), ("VKTX", "Viking Therapeutics"), ("AMGN", "Amgen"), ("GPCR", "Structure Therapeutics"), ("MDGL", "Madrigal Pharmaceuticals"),
    ]},
    {"sector": "consumer-discretionary", "slug": "homebuilders-building-products", "name": "Homebuilders & Building Products", "group": None, "since": "0010", "symbols": [
        ("DHI", "D.R. Horton"), ("LEN", "Lennar"), ("PHM", "PulteGroup"), ("NVR", "NVR"), ("TOL", "Toll Brothers"), ("KBH", "KB Home"), ("MTH", "Meritage Homes"), ("CCS", "Century Communities"), ("MHO", "M/I Homes"), ("BLDR", "Builders FirstSource"), ("MAS", "Masco"), ("FBIN", "Fortune Brands Innovations"), ("OC", "Owens Corning"),
    ]},
    {"sector": "consumer-discretionary", "slug": "online-travel", "name": "Online Travel & Booking", "group": None, "since": "0010", "symbols": [
        ("BKNG", "Booking Holdings"), ("EXPE", "Expedia Group"), ("TRIP", "TripAdvisor"), ("ABNB", "Airbnb"), ("MMYT", "MakeMyTrip"), ("SABR", "Sabre"),
    ]},
    {"sector": "consumer-discretionary", "slug": "sports-betting-igaming", "name": "Sports Betting & iGaming", "group": "Emerging themes", "since": "0010", "symbols": [
        ("DKNG", "DraftKings"), ("FLUT", "Flutter Entertainment"), ("RSI", "Rush Street Interactive"), ("PENN", "PENN Entertainment"), ("CZR", "Caesars Entertainment"), ("GENI", "Genius Sports"), ("SGHC", "Super"),
    ]},
    {"sector": "consumer-staples", "slug": "alcohol-spirits", "name": "Alcoholic Beverages & Spirits", "group": None, "since": "0010", "symbols": [
        ("STZ", "Constellation Brands"), ("TAP", "Molson Coors Beverage"), ("SAM", "Boston Beer Company"), ("BUD", "Anheuser-Busch Inbev"), ("DEO", "Diageo"), ("MGPI", "MGP Ingredients"),
    ]},
    {"sector": "energy", "slug": "clean-energy", "name": "Solar & Clean Energy", "group": "Emerging themes", "since": "0010", "symbols": [
        ("FSLR", "First Solar"), ("ENPH", "Enphase Energy"), ("SEDG", "SolarEdge Technologies"), ("RUN", "Sunrun"), ("ARRY", "Array Technologies"), ("SHLS", "Shoals Technologies Group"), ("CSIQ", "Canadian Solar"), ("JKS", "Jinko"), ("PLUG", "Plug Power"), ("BE", "Bloom Energy"), ("FCEL", "FuelCell Energy"), ("BLDP", "Ballard Power Systems"),
    ]},
    {"sector": "energy", "slug": "uranium-nuclear-fuel", "name": "Uranium & Nuclear Fuel", "group": "Emerging themes", "since": "0010", "symbols": [
        ("CCJ", "Cameco"), ("UEC", "Uranium Energy"), ("UUUU", "Energy Fuels"), ("DNN", "Denison Mines"), ("NXE", "Nexgen Energy"), ("LEU", "Centrus Energy"), ("URG", "Ur Energy"), ("UROY", "Uranium Royalty"),
    ]},
    {"sector": "energy", "slug": "natural-gas-lng", "name": "Natural Gas & LNG", "group": None, "since": "0010", "symbols": [
        ("LNG", "Cheniere Energy"), ("NFE", "New Fortress Energy"), ("NEXT", "NextDecade"), ("CQP", "Cheniere Energy Partners, LP"), ("EQT", "EQT"), ("AR", "Antero Resources"), ("RRC", "Range Resources"), ("EXE", "Expand Energy"), ("CNX", "CNX Resources"),
    ]},
    {"sector": "energy", "slug": "coal", "name": "Coal & Fuels", "group": None, "since": "0010", "symbols": [
        ("BTU", "Peabody Energy"), ("AMR", "Alpha Metallurgical Resources"), ("HCC", "Warrior Met Coal"), ("METC", "Ramaco Resources"),
    ]},
    {"sector": "industrials", "slug": "airlines", "name": "Airlines & Aviation Services", "group": None, "since": "0010", "symbols": [
        ("DAL", "Delta Air Lines"), ("UAL", "United Airlines Holdings"), ("LUV", "Southwest Airlines"), ("AAL", "American Airlines Group"), ("ALK", "Alaska Air Group"), ("JBLU", "JetBlue Airways"), ("SKYW", "SkyWest"), ("ULCC", "Frontier"), ("ALGT", "Allegiant Travel"),
    ]},
    {"sector": "industrials", "slug": "electrical-power-infrastructure", "name": "Electrical & Power Infrastructure", "group": "Emerging themes", "since": "0010", "symbols": [
        ("ETN", "Eaton"), ("VRT", "Vertiv Holdings, LLC"), ("GEV", "GE Vernova"), ("HUBB", "Hubbell"), ("NVT", "nVent Electric"), ("POWL", "Powell Industries"), ("PRIM", "Primoris Services"), ("PWR", "Quanta Services"), ("EMR", "Emerson"), ("AYI", "Acuity"), ("AAON", "AAON"), ("FIX", "Comfort Systems USA"), ("MTZ", "MasTec"),
    ]},
    {"sector": "industrials", "slug": "engineering-construction", "name": "Engineering & Construction", "group": None, "since": "0010", "symbols": [
        ("PWR", "Quanta Services"), ("EME", "EMCOR Group"), ("FIX", "Comfort Systems USA"), ("MTZ", "MasTec"), ("J", "Jacobs Solutions"), ("ACM", "AECOM"), ("STRL", "Sterling Infrastructure"), ("PRIM", "Primoris Services"), ("KBR", "KBR"), ("TTEK", "Tetra Tech"), ("DY", "Dycom Industries"), ("APG", "APi"),
    ]},
    {"sector": "industrials", "slug": "waste-environmental", "name": "Waste & Environmental Services", "group": None, "since": "0010", "symbols": [
        ("WM", "Waste Management"), ("RSG", "Republic Services"), ("WCN", "Waste Connections"), ("CLH", "Clean Harbors"), ("CWST", "Casella Waste Systems"), ("PCT", "PureCycle Technologies"),
    ]},
    {"sector": "industrials", "slug": "professional-hr-services", "name": "Professional & HR Services", "group": None, "since": "0010", "symbols": [
        ("ADP", "Automatic Data Processing"), ("PAYX", "Paychex"), ("RHI", "Robert Half"), ("MAN", "ManpowerGroup"), ("KFRC", "Kforce"), ("TNET", "TriNet Group"),
    ]},
    {"sector": "materials", "slug": "critical-minerals", "name": "Critical Minerals & Rare Earths", "group": "Emerging themes", "since": "0010", "symbols": [
        ("MP", "MP Materials"), ("USAR", "USA Rare Earth"), ("UUUU", "Energy Fuels"), ("LAC", "Lithium Americas"), ("ALB", "Albemarle"), ("SQM", "Sociedad Quimica y Minera"), ("TMC", "TMC the metals company"), ("NB", "NioCorp Developments"),
    ]},
    {"sector": "materials", "slug": "agriculture-fertilizers", "name": "Agriculture & Fertilizers", "group": None, "since": "0010", "symbols": [
        ("CF", "CF Industries Holdings"), ("MOS", "Mosaic"), ("NTR", "Nutrien"), ("CTVA", "Corteva"), ("FMC", "FMC"), ("ADM", "Archer-Daniels-Midland"), ("BG", "Bunge"), ("LNN", "Lindsay"),
    ]},
    {"sector": "materials", "slug": "gold-silver-miners", "name": "Gold & Silver Miners", "group": None, "since": "0010", "symbols": [
        ("NEM", "Newmont"), ("AEM", "Agnico Eagle Mines"), ("GOLD", "Gold.com"), ("B", "Barrick Mining"), ("WPM", "Wheaton Precious Metals"), ("FNV", "Franco-Nevada"), ("KGC", "Kinross Gold"), ("AU", "AngloGold Ashanti"), ("HMY", "Harmony Gold Mining"), ("GFI", "Gold Fields"), ("PAAS", "Pan American Silver"), ("AG", "First Majestic Silver"), ("HL", "Hecla Mining"), ("CDE", "Coeur Mining"), ("EGO", "Eldorado Gold"), ("OR", "OR Royalties"), ("BTG", "B2Gold"), ("RGLD", "Royal Gold"), ("SSRM", "SSR Mining"),
    ]},
    {"sector": "financials", "slug": "exchanges-financial-data", "name": "Exchanges & Financial Data", "group": None, "since": "0010", "symbols": [
        ("ICE", "Intercontinental Exchange"), ("CME", "CME"), ("NDAQ", "Nasdaq"), ("CBOE", "Cboe Global Markets"), ("SPGI", "S&P Global"), ("MCO", "Moody's"), ("MSCI", "MSCI"), ("FDS", "FactSet Research Systems"), ("VRSK", "Verisk Analytics"), ("MKTX", "MarketAxess Holdings"), ("TRU", "TransUnion"), ("EFX", "Equifax"),
    ]},
    {"sector": "financials", "slug": "consumer-finance", "name": "Consumer Finance & Lenders", "group": None, "since": "0010", "symbols": [
        ("COF", "Capital One"), ("SYF", "Synchrony Financial"), ("AXP", "American Express"), ("ALLY", "Ally Financial"), ("SOFI", "SoFi Technologies"), ("UPST", "Upstart Holdings"), ("AFRM", "Affirm"), ("OMF", "OneMain Holdings"), ("ENVA", "Enova International"), ("WRLD", "World Acceptance"),
    ]},
    {"sector": "financials", "slug": "insurance-brokers", "name": "Insurance Brokers", "group": None, "since": "0010", "symbols": [
        ("AJG", "Arthur J. Gallagher &"), ("AON", "Aon"), ("BRO", "Brown & Brown"), ("WTW", "Willis Towers Watson Public Lim"), ("MRSH", "Marsh"),
    ]},
    {"sector": "financials", "slug": "mortgage-title", "name": "Mortgage & Title Finance", "group": None, "since": "0010", "symbols": [
        ("RKT", "Rocket Companies"), ("UWMC", "UWM"), ("PFSI", "PennyMac Financial Services, In"), ("FNF", "Fidelity National Financial, In"), ("FAF", "First American"), ("ESNT", "Essent"), ("NMIH", "NMI"), ("ACT", "Enact Holdings"),
    ]},
    {"sector": "real-estate", "slug": "office-hospitality-reits", "name": "Office & Hospitality REITs", "group": None, "since": "0010", "symbols": [
        ("BXP", "BXP"), ("VNO", "Vornado Realty Trust"), ("KRC", "Kilroy Realty"), ("SLG", "SL Green Realty"), ("HIW", "Highwoods Properties"), ("CUZ", "Cousins Properties"), ("PK", "Park Hotels & Resorts"), ("HST", "Host Hotels & Resorts"), ("RHP", "Ryman Hospitality Properties, I"), ("SHO", "Sunstone Hotel Investors"), ("APLE", "Apple Hospitality REIT"), ("DRH", "Diamondrock Hospitality"),
    ]},
    {"sector": "real-estate", "slug": "self-storage-single-family", "name": "Self-Storage & Single-Family Rental", "group": None, "since": "0010", "symbols": [
        ("PSA", "Public Storage"), ("EXR", "Extra Space Storage"), ("CUBE", "CubeSmart"), ("INVH", "Invitation Homes"), ("AMH", "American Homes 4 Rent"),
    ]},
    {"sector": "real-estate", "slug": "real-estate-services", "name": "Real Estate Services & PropTech", "group": None, "since": "0010", "symbols": [
        ("CBRE", "CBRE"), ("JLL", "Jones Lang LaSalle"), ("CWK", "Cushman & Wakefield"), ("CSGP", "CoStar Group"), ("Z", "Zillow Group"), ("OPEN", "Opendoor Technologies"), ("COMP", "Compass"), ("RMAX", "RE/MAX Holdings"), ("FSV", "FirstService"), ("NMRK", "Newmark Group"),
    ]},
]


_ADDS_0011: dict[str, list[tuple[str, str]]] = {
    "entertainment-gaming": [
        ("SPHR", "Sphere Entertainment"), ("PLTK", "Playtika"), ("NCMI", "National CineMedia"), ("DLB", "Dolby Laboratories"),
    ],
    "telecom-services": [
        ("RCI", "Rogers Communication"), ("TIGO", "Millicom International Cellular"), ("LILA", "Liberty Latin America"), ("LILAK", "Liberty Latin America"), ("GOGO", "Gogo"), ("ATNI", "ATN International"),
    ],
    "cable-media-advertising": [
        ("NWS", "News"), ("FOX", "Fox"), ("LLYVA", "Liberty Live Holdings"), ("LLYVK", "Liberty Live Holdings"), ("CCO", "Clear Channel Outdoor Holdings"), ("OUT", "OUTFRONT Media"),
    ],
    "banks": [
        ("FNB", "F.N.B."), ("HWC", "Hancock Whitney"), ("GBCI", "Glacier Bancorp"), ("BPOP", "Popular"), ("FFIN", "First Financial Bankshares"), ("COLB", "Columbia Banking System"), ("UBSI", "United Bankshares"), ("ASB", "Associated Banc-Corp"), ("TCBI", "Texas Capital Bancshares"), ("WTFC", "Wintrust Financial"), ("IBOC", "International Bancshares Corpor"), ("SFNC", "Simmons First National Corporat"), ("CATY", "Cathay General Bancorp"), ("BANF", "BancFirst"), ("FULT", "Fulton Financial"), ("INDB", "Independent Bank"), ("PB", "Prosperity Bancshares"), ("OZK", "Bank OZK"), ("VLY", "Valley National Bancorp"), ("FLG", "Flagstar Bank, N.A."), ("BKU", "BankUnited"), ("FBP", "First BanCorp. New"), ("OFG", "OFG Bancorp"), ("FIBK", "First Interstate BancSystem, In"), ("CVBF", "CVB Financial"), ("WSFS", "WSFS Financial"), ("HOMB", "Home BancShares"), ("SBCF", "Seacoast Banking"), ("TOWN", "Towne Bank"), ("CBU", "Community Financial System"),
    ],
    "capital-markets": [
        ("SEIC", "SEI Investments"), ("AMG", "Affiliated Managers Group"), ("VCTR", "Victory Capital Holdings"), ("STEP", "StepStone"), ("HLNE", "Hamilton Lane"), ("FHI", "Federated Hermes"), ("VIRT", "Virtu Financial"), ("FUTU", "Futu"),
    ],
    "insurance": [
        ("SIGI", "Selective Insurance Group"), ("AXS", "Axis Capital"), ("HG", "Hamilton Insurance Group"), ("PRI", "Primerica"), ("LNC", "Lincoln National"), ("SLF", "Sun Life Financial"), ("MFC", "Manulife Financial"), ("GNW", "Genworth Financial"), ("AGO", "Assured Guaranty"), ("RYAN", "Ryan Specialty Holdings"), ("TRUP", "Trupanion"), ("SKWD", "Skyward Specialty Insurance Gro"),
    ],
    "pharmaceuticals": [
        ("SUPN", "Supernus"), ("PAHC", "Phibro Animal Health Corporatio"), ("COLL", "Collegium Pharmaceutical"), ("AMPH", "Amphastar Pharmaceuticals"), ("NVAX", "Novavax"),
    ],
    "biotechnology": [
        ("ONC", "BeOne Medicines"), ("ARWR", "Arrowhead Pharmaceuticals"), ("DNLI", "Denali Therapeutics"), ("XENE", "Xenon Pharmaceuticals"), ("CRNX", "Crinetics Pharmaceuticals"), ("VERA", "Vera Therapeutics"), ("MIRM", "Mirum Pharmaceuticals"), ("PTCT", "PTC Therapeutics"), ("SRRK", "Scholar Rock"), ("RYTM", "Rhythm Pharmaceuticals"), ("AGIO", "Agios Pharmaceuticals"), ("KYMR", "Kymera Therapeutics"),
    ],
    "medical-devices-tools": [
        ("GKOS", "Glaukos"), ("TMDX", "TransMedics Group"), ("ATEC", "Alphatec Holdings"), ("LMAT", "LeMaitre Vascular"), ("OMCL", "Omnicell"), ("IRTC", "iRhythm Holdings"), ("ITGR", "Integer"), ("CNMD", "CONMED"), ("MMSI", "Merit Medical Systems"), ("RXST", "RxSight"), ("PHG", "Koninklijke Philips"), ("SNN", "Smith & Nephew SNATS"), ("ALC", "Alcon"),
    ],
    "managed-care-services": [
        ("ENSG", "The Ensign Group"), ("ADUS", "Addus HomeCare"), ("USPH", "U.S. Physical Therapy"), ("ASTH", "Astrana Health"), ("OPCH", "Option Care Health"), ("NHC", "National HealthCare"), ("PNTG", "The Pennant Group"), ("BKD", "Brookdale Senior Living"),
    ],
    "autos": [
        ("LKQ", "LKQ"), ("DORM", "Dorman Products"), ("MOD", "Modexus Solutions"), ("VC", "Visteon"), ("LCII", "LCI Industries"), ("PATK", "Patrick Industries"), ("CWH", "Camping World Holdings"), ("FOXF", "Fox Factory"), ("XPEL", "XPEL"), ("MBUU", "Malibu Boats"),
    ],
    "specialty-retail": [
        ("GME", "GameStop"), ("BOOT", "Boot Barn Holdings"), ("LOVE", "The Lovesac"), ("ZUMZ", "Zumiez"), ("ARHS", "Arhaus"), ("FND", "Floor & Decor Holdings"), ("SBH", "Sally Beauty Holdings"),
    ],
    "hotels-restaurants-leisure": [
        ("QSR", "Restaurant Brands International"), ("WEN", "Wendy's"), ("JACK", "Jack In The Box"), ("PZZA", "Papa John's International"), ("CAKE", "The Cheesecake Factory Incorpor"), ("EAT", "Brinker International"), ("BLMN", "Bloomin' Brands"), ("ARCO", "Arcos Dorados"), ("SG", "Sweetgreen"), ("VIK", "Viking"), ("PLAY", "Dave & Buster's Entertainment"), ("CHDN", "Churchill Downs"),
    ],
    "apparel-luxury": [
        ("AS", "Amer Sports"), ("GIII", "G-III Apparel Group, LTD."), ("UA", "Under Armour"), ("FIGS", "FIGS"), ("VRA", "Vera Bradley"),
    ],
    "food-beverage": [
        ("HAIN", "The Hain Celestial Group"), ("CALM", "Cal-Maine Foods"), ("VITL", "Vital Farms"), ("BGS", "B&G Foods"), ("PPC", "Pilgrim's Pride"), ("LWAY", "Lifeway Foods"), ("DAR", "Darling Ingredients"),
    ],
    "household-personal": [
        ("WDFC", "WD-40"), ("USNA", "USANA Health Sciences"), ("NUS", "Nu Skin Enterprises"), ("HNST", "The Honest Company"), ("ODC", "Oil-Dri"), ("OLPX", "Olaplex Holdings"),
    ],
    "staples-retail": [
        ("ARKO", "ARKO"), ("VLGEA", "Village Super Market"),
    ],
    "integrated-exploration": [
        ("TALO", "Talos Energy"), ("REPX", "Riley Exploration Permian"), ("SD", "SandRidge Energy"), ("VNOM", "Viper Energy"), ("KRP", "Kimbell Royalty Partners"), ("DMLP", "Dorchester Minerals, L.P."),
    ],
    "oilfield-services": [
        ("OIS", "Oil States International"), ("NGS", "Natural Gas Services Group"), ("CLB", "Core Laboratories"), ("FET", "Forum Energy Technologies"), ("RNGR", "Ranger Energy Services"), ("PUMP", "ProPetro"), ("SND", "Smart Sand"),
    ],
    "midstream-refining": [
        ("GLNG", "Golar LNG"), ("EE", "Excelerate Energy"), ("USAC", "USA Compression Partners, LP"), ("DKL", "Delek Logistics Partners, L.P."),
    ],
    "aerospace-defense": [
        ("VVX", "V2X"), ("DRS", "Leonardo DRS"), ("AIRO", "AIRO"),
    ],
    "machinery-electrical": [
        ("ITT", "ITT"), ("MWA", "MUELLER WATER PRODUCTS"), ("ESAB", "ESAB"), ("LNN", "Lindsay"), ("HLIO", "Helios Technologies"), ("AMSC", "American Superconductor Corpora"), ("AZZ", "AZZ"), ("BMI", "Badger Meter"), ("NPO", "Enpro"),
    ],
    "transportation-logistics": [
        ("SNDR", "Schneider National"), ("HTLD", "Heartland Express"), ("MRTN", "Marten Transport"), ("CVLG", "Covenant Logistics Group"), ("TFII", "TFI International"), ("FWRD", "Forward Air"), ("PAMT", "PAMT CORP"),
    ],
    "chemicals": [
        ("KWR", "Quaker Houghton"), ("ECVT", "Ecovyst"), ("ASIX", "AdvanSix"), ("MTX", "Minerals Technologies"), ("CBT", "Cabot"), ("OEC", "Orion"),
    ],
    "metals-mining": [
        ("SXC", "SunCoke Energy"), ("MTRN", "Materion"), ("WOR", "Worthington Enterprises"),
    ],
    "construction-packaging": [
        ("CX", "Cemex, S.A.B. de C.V. Sponsored"), ("TGLS", "Tecnoglass"), ("GVA", "Granite Construction Incorporat"),
    ],
    "regulated-electric": [
        ("HE", "Hawaiian Electric Industries, I"), ("OTTR", "Otter Tail"), ("UTL", "UNITIL"),
    ],
}

_NEW_0011: list[dict] = [
    {"sector": "communication-services", "slug": "video-games", "name": "Video Games & Interactive Entertainment", "group": None, "since": "0011", "symbols": [
        ("EA", "Electronic Arts"), ("TTWO", "Take-Two"), ("RBLX", "Roblox"), ("U", "Unity Software"), ("PLTK", "Playtika"), ("NTES", "NetEase"), ("SONY", "Sony"), ("SE", "Sea Limited"), ("GRVY", "GRAVITY Co."), ("GDEV", "GDEV"), ("SNAL", "Snail"),
    ]},
    {"sector": "communication-services", "slug": "sports-live-entertainment", "name": "Sports & Live Entertainment", "group": None, "since": "0011", "symbols": [
        ("LYV", "Live Nation"), ("TKO", "TKO"), ("MSGS", "Madison Square Garden Sports"), ("MSGE", "Madison Square Garden Entertain"), ("FWONK", "Liberty Media"), ("MANU", "Manchester"), ("SPHR", "Sphere Entertainment"),
    ]},
    {"sector": "communication-services", "slug": "streaming-media", "name": "Streaming & Media Conglomerates", "group": None, "since": "0011", "symbols": [
        ("NFLX", "Netflix"), ("DIS", "Disney"), ("WBD", "Warner Bros. Discovery"), ("PSKY", "Paramount Skydance"), ("ROKU", "Roku"), ("FUBO", "fuboTV"), ("CMCSA", "Comcast"), ("SPOT", "Spotify"), ("SIRI", "SiriusXM"),
    ]},
    {"sector": "communication-services", "slug": "publishing-radio", "name": "Publishing, Radio & News", "group": None, "since": "0011", "symbols": [
        ("NYT", "New York Times"), ("NWSA", "News Corp"), ("NXST", "Nexstar Media Group"), ("IHRT", "iHeartMedia"), ("SSP", "E.W. Scripps"), ("SALM", "Salem Media Group"),
    ]},
    {"sector": "financials", "slug": "regional-banks", "name": "Regional & Community Banks", "group": None, "since": "0011", "symbols": [
        ("ZION", "Zions Bancorporation N.A."), ("WAL", "Western Alliance Bancorporation"), ("EWBC", "East West Bancorp"), ("FHN", "First Horizon"), ("WBS", "Webster Financial"), ("ONB", "Old National Bancorp"), ("PNFP", "Pinnacle Financial Partners, In"), ("CFR", "Cullen/Frost Bankers"), ("FCNCA", "First Citizens BancShares"), ("BOKF", "BOK Financial"), ("FNB", "F.N.B."), ("HWC", "Hancock Whitney"), ("GBCI", "Glacier Bancorp"), ("BPOP", "Popular"), ("FFIN", "First Financial Bankshares"), ("COLB", "Columbia Banking System"), ("UBSI", "United Bankshares"), ("ASB", "Associated Banc-Corp"), ("TCBI", "Texas Capital Bancshares"), ("WTFC", "Wintrust Financial"), ("IBOC", "International Bancshares Corpor"), ("CATY", "Cathay General Bancorp"), ("BANF", "BancFirst"), ("FULT", "Fulton Financial"), ("PB", "Prosperity Bancshares"), ("OZK", "Bank OZK"), ("VLY", "Valley National Bancorp"), ("KEY", "KeyCorp"), ("RF", "Regions Financial"), ("HBAN", "Huntington Bancshares Incorpora"), ("CFG", "Citizens Financial Group"), ("MTB", "M&T Bank"), ("FITB", "Fifth Third Bancorp"),
    ]},
    {"sector": "financials", "slug": "asset-managers-alternatives", "name": "Asset Managers & Alternatives", "group": None, "since": "0011", "symbols": [
        ("BX", "Blackstone"), ("KKR", "KKR"), ("APO", "Apollo Global Management"), ("ARES", "Ares Management"), ("OWL", "Blue Owl Capital"), ("CG", "The Carlyle"), ("TPG", "TPG"), ("BAM", "Brookfield Asset Management"), ("BN", "Brookfield"), ("BEN", "Franklin Templeton"), ("TROW", "T. Rowe Price Group"), ("IVZ", "Invesco"), ("AMG", "Affiliated Managers Group"), ("STEP", "StepStone"), ("HLNE", "Hamilton Lane"), ("BLK", "BlackRock"),
    ]},
    {"sector": "financials", "slug": "brokerage-wealth", "name": "Brokerage & Wealth Management", "group": None, "since": "0011", "symbols": [
        ("SCHW", "Charles Schwab"), ("IBKR", "Interactive Brokers Group"), ("LPLA", "LPL Financial"), ("RJF", "Raymond James Financial"), ("AMP", "Ameriprise Financial"), ("HOOD", "Robinhood Markets"), ("SF", "Stifel Financial"), ("EVR", "Evercore"), ("MS", "Morgan Stanley"), ("GS", "Goldman Sachs"), ("LAZ", "Lazard"), ("PJT", "PJT Partners"),
    ]},
    {"sector": "financials", "slug": "property-casualty-insurance", "name": "Property & Casualty Insurance", "group": None, "since": "0011", "symbols": [
        ("PGR", "Progressive"), ("CB", "Chubb"), ("TRV", "Travelers"), ("ALL", "Allstate"), ("HIG", "The Hartford Insurance Group, I"), ("CINF", "Cincinnati Financial Corporatio"), ("WRB", "W.R. Berkley"), ("AIG", "AIG"), ("ERIE", "Erie Indemnity"), ("MKL", "Markel"), ("KNSL", "Kinsale Capital Group"), ("RLI", "RLI"), ("THG", "Hanover Insurance"), ("AFG", "American Financial Group"), ("SIGI", "Selective Insurance Group"), ("AXS", "Axis Capital"), ("ORI", "Old Republic International"),
    ]},
    {"sector": "financials", "slug": "life-health-insurance", "name": "Life & Annuity Insurance", "group": None, "since": "0011", "symbols": [
        ("MET", "MetLife"), ("PRU", "Prudential Financial"), ("AFL", "Aflac"), ("PFG", "Principal Financial"), ("UNM", "Unum"), ("GL", "Globe Life"), ("CNO", "CNO Financial Group"), ("LNC", "Lincoln National"), ("SLF", "Sun Life Financial"), ("MFC", "Manulife Financial"), ("GNW", "Genworth Financial"),
    ]},
    {"sector": "financials", "slug": "reinsurance-specialty", "name": "Reinsurance & Specialty Insurance", "group": None, "since": "0011", "symbols": [
        ("RNR", "RenaissanceRe"), ("EG", "Everest Group"), ("ACGL", "Arch Capital"), ("AXS", "Axis Capital"), ("HG", "Hamilton Insurance Group"), ("AGO", "Assured Guaranty"), ("PRI", "Primerica"), ("RGA", "Reinsurance"),
    ]},
    {"sector": "financials", "slug": "bdcs-specialty-lenders", "name": "BDCs & Specialty Lenders", "group": None, "since": "0011", "symbols": [
        ("ARCC", "Ares Capital"), ("MAIN", "Main Street Capital"), ("FSK", "FS KKR Capital"), ("OBDC", "Blue Owl Capital"), ("HTGC", "Hercules Capital"), ("BXSL", "Blackstone Secured Lending Fund"), ("GBDC", "Golub Capital BDC"), ("TSLX", "Sixth Street Specialty Lending"), ("CSWC", "Capital Southwest"), ("OCSL", "Oaktree Specialty Lending Corpo"),
    ]},
    {"sector": "healthcare", "slug": "hospitals-care-facilities", "name": "Hospitals & Care Facilities", "group": None, "since": "0011", "symbols": [
        ("HCA", "HCA Healthcare"), ("THC", "Tenet Healthcare"), ("UHS", "Universal Health Services"), ("CYH", "Community Health Systems"), ("ACHC", "Acadia Healthcare Company"), ("SGRY", "Surgery Partners"), ("EHC", "Encompass Health"), ("ENSG", "The Ensign Group"), ("USPH", "U.S. Physical Therapy"), ("ADUS", "Addus HomeCare"),
    ]},
    {"sector": "healthcare", "slug": "diagnostics-labs", "name": "Diagnostics & Lab Services", "group": None, "since": "0011", "symbols": [
        ("LH", "Labcorp"), ("DGX", "Quest Diagnostics"), ("GH", "Guardant Health"), ("NTRA", "Natera"), ("MYGN", "Myriad Genetics"), ("QDEL", "QuidelOrtho"), ("NEOG", "Neogen"),
    ]},
    {"sector": "healthcare", "slug": "life-science-tools-cros", "name": "Life Science Tools & CROs", "group": None, "since": "0011", "symbols": [
        ("TMO", "Thermo Fisher"), ("DHR", "Danaher"), ("A", "Agilent Technologies"), ("MTD", "Mettler-Toledo International, I"), ("WAT", "Waters"), ("ILMN", "Illumina"), ("IQV", "IQVIA Holdings"), ("RVTY", "Revvity"), ("CRL", "Charles River Laboratories Inte"), ("BIO", "Bio-Rad Laboratories"), ("TECH", "Bio-Techne"), ("AZTA", "Azenta"), ("BRKR", "Bruker"), ("MEDP", "Medpace Holdings"), ("ICLR", "ICON"), ("WST", "West Pharmaceutical Services, I"),
    ]},
    {"sector": "healthcare", "slug": "animal-health", "name": "Animal Health & Pet Care", "group": None, "since": "0011", "symbols": [
        ("ZTS", "Zoetis"), ("ELAN", "Elanco Animal Health Incorporat"), ("IDXX", "IDEXX Laboratories"), ("PETS", "PetMed Express"), ("CHWY", "Chewy"), ("WOOF", "Petco Health and Wellness Compa"), ("FRPT", "Freshpet"),
    ]},
    {"sector": "healthcare", "slug": "healthcare-distribution", "name": "Healthcare Distribution & Pharmacy", "group": None, "since": "0011", "symbols": [
        ("MCK", "McKesson"), ("COR", "Cencora"), ("CAH", "Cardinal Health"), ("CVS", "CVS Health"), ("HSIC", "Henry Schein"),
    ]},
    {"sector": "consumer-discretionary", "slug": "restaurants", "name": "Restaurants & Fast Food", "group": None, "since": "0011", "symbols": [
        ("MCD", "McDonald's"), ("SBUX", "Starbucks"), ("CMG", "Chipotle"), ("YUM", "Yum! Brands"), ("DPZ", "Domino's Pizza"), ("DRI", "Darden Restaurants"), ("WING", "Wingstop"), ("TXRH", "Texas Roadhouse"), ("CAVA", "CAVA Group"), ("SHAK", "Shake Shack"), ("BROS", "Dutch Bros"), ("QSR", "Restaurant Brands International"), ("WEN", "Wendy's"), ("JACK", "Jack In The Box"), ("PZZA", "Papa John's International"), ("CAKE", "The Cheesecake Factory Incorpor"), ("EAT", "Brinker International"), ("BLMN", "Bloomin' Brands"),
    ]},
    {"sector": "consumer-discretionary", "slug": "hotels-lodging", "name": "Hotels & Lodging", "group": None, "since": "0011", "symbols": [
        ("MAR", "Marriott"), ("HLT", "Hilton"), ("H", "Hyatt Hotels"), ("WH", "Wyndham Hotels & Resorts"), ("CHH", "Choice Hotels International, In"), ("HGV", "Hilton Grand Vacations"), ("VAC", "Marriott Vacations Worldwide"), ("TNL", "Travel Leisure"), ("ABNB", "Airbnb"),
    ]},
    {"sector": "consumer-discretionary", "slug": "cruise-leisure-travel", "name": "Cruise Lines & Leisure Travel", "group": None, "since": "0011", "symbols": [
        ("CCL", "Carnival"), ("RCL", "Royal Caribbean Cruises"), ("NCLH", "Norwegian Cruise Line"), ("VIK", "Viking"), ("LIND", "Lindblad Expeditions"),
    ]},
    {"sector": "consumer-discretionary", "slug": "casinos-gaming", "name": "Casinos & Gaming Resorts", "group": None, "since": "0011", "symbols": [
        ("LVS", "Las Vegas Sands"), ("WYNN", "Wynn Resorts"), ("MGM", "MGM Resorts International"), ("CZR", "Caesars Entertainment"), ("BYD", "Boyd Gaming"), ("RRR", "Red Rock Resorts"), ("PENN", "PENN Entertainment"), ("CHDN", "Churchill Downs"), ("MCRI", "Monarch Casino & Resort"),
    ]},
    {"sector": "consumer-discretionary", "slug": "auto-retail-parts", "name": "Auto Retail & Parts", "group": None, "since": "0011", "symbols": [
        ("GPC", "Genuine Parts"), ("AZO", "AutoZone"), ("ORLY", "O'Reilly Automotive"), ("AAP", "Advance Auto Parts"), ("LAD", "Lithia Motors"), ("AN", "AutoNation"), ("PAG", "Penske Automotive Group"), ("KMX", "CarMax"), ("CVNA", "Carvana"), ("LKQ", "LKQ"), ("DORM", "Dorman Products"), ("MOD", "Modexus Solutions"),
    ]},
    {"sector": "consumer-discretionary", "slug": "furniture-leisure-products", "name": "Furniture, Housewares & Leisure Products", "group": None, "since": "0011", "symbols": [
        ("RH", "RH"), ("WSM", "Williams-Sonoma"), ("MHK", "Mohawk Industries"), ("WHR", "Whirlpool"), ("LEG", "Leggett & Platt"), ("LOVE", "The Lovesac"), ("MAT", "Mattel"), ("HAS", "Hasbro"), ("YETI", "YETI Holdings"), ("BC", "Brunswick"), ("PII", "Polaris"), ("HOG", "Harley-Davidson"), ("THO", "Thor Industries"), ("WGO", "Winnebago Industries"),
    ]},
    {"sector": "consumer-discretionary", "slug": "education-services", "name": "Education & Training Services", "group": None, "since": "0011", "symbols": [
        ("LOPE", "Grand Canyon Education"), ("STRA", "Strategic Education"), ("PRDO", "Perdoceo Education"), ("LAUR", "Laureate Education"), ("BFAM", "Bright Horizons Family Solution"), ("LRN", "Stride"),
    ]},
    {"sector": "consumer-staples", "slug": "packaged-foods", "name": "Packaged Foods", "group": None, "since": "0011", "symbols": [
        ("KHC", "Kraft Heinz"), ("GIS", "General Mills"), ("CAG", "ConAgra Brands"), ("CPB", "The Campbell's"), ("SJM", "The J.M. Smucker"), ("HRL", "Hormel Foods"), ("MKC", "McCormick & Company, Incorporat"), ("HSY", "The Hershey"), ("POST", "Post Holdings"), ("BRBR", "BellRing Brands"), ("SMPL", "The Simply Good Foods"), ("UTZ", "Utz Brands"), ("LW", "Lamb Weston Holdings"), ("HAIN", "The Hain Celestial Group"),
    ]},
    {"sector": "consumer-staples", "slug": "non-alcoholic-beverages", "name": "Non-Alcoholic Beverages", "group": None, "since": "0011", "symbols": [
        ("KO", "Coca-Cola"), ("PEP", "PepsiCo"), ("MNST", "Monster Beverage"), ("KDP", "Keurig Dr Pepper"), ("CELH", "Celsius Holdings"), ("COKE", "Coca-Cola Consolidated"), ("FIZZ", "National Beverage"),
    ]},
    {"sector": "consumer-staples", "slug": "tobacco", "name": "Tobacco & Nicotine", "group": None, "since": "0011", "symbols": [
        ("PM", "Philip Morris"), ("MO", "Altria"), ("BTI", "British American Tobacco Indus"), ("UVV", "Universal"), ("TPB", "Turning Point Brands"),
    ]},
    {"sector": "consumer-staples", "slug": "personal-care-beauty", "name": "Personal Care & Beauty", "group": None, "since": "0011", "symbols": [
        ("EL", "Estée Lauder"), ("COTY", "Coty"), ("ELF", "e.l.f. Beauty"), ("IPAR", "Interparfums"), ("OLPX", "Olaplex Holdings"), ("ULTA", "Ulta Beauty"), ("NUS", "Nu Skin Enterprises"), ("USNA", "USANA Health Sciences"),
    ]},
    {"sector": "consumer-staples", "slug": "discount-warehouse-retail", "name": "Discount & Warehouse Retail", "group": None, "since": "0011", "symbols": [
        ("WMT", "Walmart"), ("COST", "Costco"), ("TGT", "Target"), ("DG", "Dollar General"), ("DLTR", "Dollar Tree"), ("BJ", "BJ's Wholesale Club Holdings, I"), ("OLLI", "Ollie's Bargain Outlet"), ("FIVE", "Five Below"), ("PSMT", "PriceSmart"),
    ]},
    {"sector": "consumer-staples", "slug": "grocery-convenience", "name": "Grocery & Convenience Retail", "group": None, "since": "0011", "symbols": [
        ("KR", "Kroger"), ("ACI", "Albertsons Companies"), ("SFM", "Sprouts Farmers Market"), ("CASY", "Caseys General Stores"), ("GO", "Grocery Outlet"), ("IMKTA", "Ingles Markets"), ("ARKO", "ARKO"), ("VLGEA", "Village Super Market"),
    ]},
    {"sector": "energy", "slug": "tankers-energy-shipping", "name": "Oil Tankers & Energy Shipping", "group": None, "since": "0011", "symbols": [
        ("FRO", "Frontline Plc"), ("STNG", "Scorpio Tankers"), ("INSW", "International Seaways"), ("DHT", "DHT Holdings"), ("NAT", "Nordic American Tankers"), ("TNK", "Teekay Tankers"), ("TRMD", "TORM"), ("ASC", "Ardmore Shipping"),
    ]},
    {"sector": "energy", "slug": "offshore-drilling", "name": "Offshore & Contract Drilling", "group": None, "since": "0011", "symbols": [
        ("RIG", "Transocean"), ("VAL", "Valaris"), ("NE", "Noble"), ("TDW", "Tidewater"), ("HP", "Helmerich & Payne"), ("PTEN", "Patterson-UTI Energy"),
    ]},
    {"sector": "energy", "slug": "renewable-fuels", "name": "Renewable Fuels & Biofuels", "group": 'Emerging themes', "since": "0011", "symbols": [
        ("DAR", "Darling Ingredients"), ("GPRE", "Green Plains"), ("REX", "REX American Resources Corporat"), ("GEVO", "Gevo"), ("CLNE", "Clean Energy Fuels"), ("OPAL", "OPAL Fuels"), ("AMTX", "Aemetis"),
    ]},
    {"sector": "industrials", "slug": "rail-trucking", "name": "Rail & Trucking", "group": None, "since": "0011", "symbols": [
        ("UNP", "Union Pacific"), ("CSX", "CSX"), ("NSC", "Norfolk Southern"), ("CP", "Canadian Pacific Kansas City Li"), ("CNI", "Canadian National Railway Compa"), ("KNX", "Knight-Swift Transportation Hol"), ("ODFL", "Old Dominion Freight Line"), ("SAIA", "Saia"), ("XPO", "XPO"), ("WERN", "Werner Enterprises"), ("JBHT", "J.B. Hunt Transport Services, I"), ("ARCB", "ArcBest"), ("HTLD", "Heartland Express"), ("TFII", "TFI International"),
    ]},
    {"sector": "industrials", "slug": "building-products-hvac", "name": "Building Products & HVAC", "group": None, "since": "0011", "symbols": [
        ("CARR", "Carrier Global"), ("TT", "Trane Technologies"), ("JCI", "Johnson Controls International"), ("LII", "Lennox International"), ("AOS", "A.O. Smith"), ("WMS", "Advanced Drainage Systems"), ("MAS", "Masco"), ("CSL", "Carlisle Companies"), ("OC", "Owens Corning"), ("TREX", "Trex Company"), ("AWI", "Armstrong World Industries"), ("AAON", "AAON"),
    ]},
    {"sector": "industrials", "slug": "industrial-distribution", "name": "Industrial Distribution & Supplies", "group": None, "since": "0011", "symbols": [
        ("GWW", "W.W. Grainger"), ("FAST", "Fastenal"), ("MSM", "MSC Industrial Direct Company"), ("WCC", "WESCO International"), ("AIT", "Applied Industrial Technologies"), ("DNOW", "DNOW"), ("CNM", "Core & Main"), ("POOL", "Pool"), ("WSO", "Watsco"),
    ]},
    {"sector": "industrials", "slug": "marine-shipping", "name": "Marine Shipping & Ports", "group": None, "since": "0011", "symbols": [
        ("MATX", "Matson"), ("KEX", "Kirby"), ("ZIM", "ZIM Integrated Shipping Service"), ("GSL", "Global Ship Lease"), ("DAC", "Danaos"), ("CMRE", "Costamare"), ("SBLK", "Star Bulk Carriers"),
    ]},
    {"sector": "industrials", "slug": "commercial-facility-services", "name": "Commercial & Facility Services", "group": None, "since": "0011", "symbols": [
        ("CTAS", "Cintas"), ("UNF", "Unifirst"), ("ROL", "Rollins"), ("ABM", "ABM Industries"), ("CPRT", "Copart"), ("RTO", "Rentokil Initial"), ("BCO", "Brinks"),
    ]},
    {"sector": "industrials", "slug": "aerospace-suppliers-mro", "name": "Aerospace Suppliers & MRO", "group": None, "since": "0011", "symbols": [
        ("HWM", "Howmet Aerospace"), ("TDG", "TransDigm"), ("HEI", "Heico"), ("ATRO", "Astronics"), ("FTAI", "FTAI Aviation"), ("AIR", "AAR"), ("VSEC", "VSE"), ("DCO", "Ducommun"),
    ]},
    {"sector": "materials", "slug": "steel", "name": "Steel", "group": None, "since": "0011", "symbols": [
        ("NUE", "Nucor"), ("STLD", "Steel Dynamics"), ("CLF", "Cleveland-Cliffs"), ("MT", "Arcelor Mittal NY Registry Shar"), ("PKX", "POSCO"), ("CMC", "Commercial Metals"), ("RS", "Reliance"), ("ATI", "ATI"), ("CRS", "Carpenter Technology Corporatio"), ("SID", "Companhia Siderurgica Nacional"), ("GGB", "Gerdau"), ("SXC", "SunCoke Energy"),
    ]},
    {"sector": "materials", "slug": "containers-packaging", "name": "Containers & Packaging", "group": None, "since": "0011", "symbols": [
        ("BALL", "Ball Corp"), ("AMCR", "Amcor"), ("AVY", "Avery Dennison"), ("IP", "International Paper"), ("PKG", "Packaging Corp. of America"), ("SW", "Smurfit WestRock"), ("GPK", "Graphic Packaging"), ("CCK", "Crown Holdings"), ("SLGN", "Silgan"), ("SON", "Sonoco Products"), ("ATR", "AptarGroup"),
    ]},
    {"sector": "materials", "slug": "aggregates-cement", "name": "Aggregates & Cement", "group": None, "since": "0011", "symbols": [
        ("VMC", "Vulcan Materials"), ("MLM", "Martin Marietta"), ("CRH", "CRH"), ("EXP", "Eagle Materials"), ("USLM", "United States Lime & Minerals"), ("JHX", "James Hardie Industries plc."), ("KNF", "Knife Riv"), ("CX", "Cemex, S.A.B. de C.V. Sponsored"),
    ]},
    {"sector": "materials", "slug": "specialty-chemicals", "name": "Specialty Chemicals", "group": None, "since": "0011", "symbols": [
        ("SHW", "Sherwin-Williams"), ("PPG", "PPG Industries"), ("RPM", "RPM International"), ("ECL", "Ecolab"), ("IFF", "International Flavors & Fragran"), ("ASH", "Ashland"), ("AXTA", "Axalta Coating Systems"), ("FUL", "H. B. Fuller"), ("HWKN", "Hawkins"), ("NEU", "NewMarket"), ("KWR", "Quaker Houghton"), ("ECVT", "Ecovyst"),
    ]},
    {"sector": "materials", "slug": "paper-forest-products", "name": "Paper & Forest Products", "group": None, "since": "0011", "symbols": [
        ("IP", "International Paper"), ("PKG", "Packaging Corp. of America"), ("WY", "Weyerhaeuser"), ("LPX", "Louisiana-Pacific"), ("UFPI", "UFP Industries"), ("SLVM", "Sylvamo"), ("SUZ", "Suzano"), ("RYN", "Rayonier"),
    ]},
    {"sector": "utilities", "slug": "water-utilities", "name": "Water Utilities", "group": None, "since": "0011", "symbols": [
        ("AWK", "American Water Works"), ("WTRG", "Essential Utilities"), ("AWR", "American States Water"), ("CWT", "Watermark Utilities"), ("MSEX", "Middlesex Water"), ("YORW", "The York Water"),
    ]},
    {"sector": "utilities", "slug": "gas-utilities", "name": "Gas Utilities", "group": None, "since": "0011", "symbols": [
        ("ATO", "Atmos Energy"), ("NI", "NiSource"), ("SWX", "Southwest Gas Holdings"), ("OGS", "ONE Gas"), ("NJR", "NewJersey Resources"), ("SR", "Spire"), ("CPK", "Chesapeake Utilities Corporatio"), ("UGI", "UGI"), ("NFG", "National Fuel Gas"),
    ]},
    {"sector": "utilities", "slug": "merchant-nuclear-power", "name": "Merchant & Nuclear Power", "group": None, "since": "0011", "symbols": [
        ("VST", "Vistra"), ("CEG", "Constellation Energy"), ("TLN", "Talen Energy"), ("NRG", "NRG Energy"),
    ]},
    {"sector": "utilities", "slug": "yieldcos-renewable-power", "name": "Renewable Power Producers", "group": None, "since": "0011", "symbols": [
        ("BEP", "Brookfield Renewable Partners I"), ("BEPC", "Brookfield Renewable Corporatio"), ("CWEN", "Clearway Energy"), ("HASI", "HA Sustainable Infrastructure C"), ("RNW", "ReNew Energy Global"), ("ORA", "Ormat Technologies"),
    ]},
    {"sector": "real-estate", "slug": "mortgage-reits", "name": "Mortgage REITs", "group": None, "since": "0011", "symbols": [
        ("NLY", "Annaly Capital Management"), ("AGNC", "AGNC Investment"), ("STWD", "STARWOOD PROPERTY TRUST, INC. S"), ("BXMT", "Blackstone Mortgage Trust"), ("RITM", "Rithm Capital"), ("ABR", "Arbor Realty Trust"), ("ARI", "Apollo Commercial Real Estate F"), ("TWO", "Two Harbors Investment"), ("CIM", "Chimera Investment"), ("MFA", "MFA Financial"), ("ARR", "ARMOUR Residential REIT"), ("BRSP", "BrightSpire Capital"),
    ]},
    {"sector": "real-estate", "slug": "healthcare-reits", "name": "Healthcare REITs", "group": None, "since": "0011", "symbols": [
        ("WELL", "Welltower"), ("VTR", "Ventas"), ("OHI", "Omega Healthcare Investors"), ("SBRA", "Sabra Health Care REIT"), ("NHI", "National Health Investors"), ("LTC", "LTC Properties"), ("CTRE", "CareTrust REIT"), ("HR", "Healthcare Realty Trust Incorpo"), ("DOC", "Healthpeak Properties"),
    ]},
    {"sector": "real-estate", "slug": "apartment-residential-reits", "name": "Apartment & Residential REITs", "group": None, "since": "0011", "symbols": [
        ("AVB", "AvalonBay"), ("EQR", "Equity Residential"), ("UDR", "UDR"), ("CPT", "Camden Property Trust"), ("ESS", "Essex Property Trust"), ("MAA", "Mid-America Apartment Communiti"), ("IRT", "Independence Realty Trust"), ("NXRT", "NexPoint Residential Trust"), ("INVH", "Invitation Homes"), ("AMH", "American Homes 4 Rent"), ("ELS", "Equity Lifestyle Properties, In"), ("SUI", "Sun Communities"),
    ]},
    {"sector": "real-estate", "slug": "retail-reits", "name": "Retail REITs", "group": None, "since": "0011", "symbols": [
        ("SPG", "Simon Property"), ("O", "Realty Income"), ("KIM", "Kimco Realty"), ("REG", "Regency Centers"), ("FRT", "Federal Realty Investment Trust"), ("NNN", "NNN REIT"), ("ADC", "Agree Realty"), ("BRX", "Brixmor Property"), ("MAC", "Macerich"), ("SKT", "Tanger"), ("SITC", "SITE Centers"), ("AKR", "Acadia Realty Trust"), ("UE", "Urban Edge Properties"),
    ]},
    {"sector": "real-estate", "slug": "industrial-reits", "name": "Industrial REITs", "group": None, "since": "0011", "symbols": [
        ("PLD", "Prologis"), ("FR", "First Industrial Realty Trust"), ("EGP", "EastGroup Properties"), ("STAG", "Stag Industrial"), ("REXR", "Rexford Industrial Realty"), ("TRNO", "Terreno Realty"), ("COLD", "Americold Realty Trust"), ("LXP", "LXP Industrial Trust"),
    ]},
]

VERSIONS = ("0007", "0008", "0010", "0011")      # taxonomy versions, oldest first (= migration numbers)
LATEST = VERSIONS[-1]

# New subsectors join their sector, then every subsector gets its per-version additions.
_by_sector = {_s["slug"]: _s for _s in TAXONOMY}
_by_sector["technology"]["subsectors"].extend(_NEW_SUBSECTORS)
for _n in (*_NEW_0010, *_NEW_0011):
    _by_sector[_n["sector"]]["subsectors"].append({k: v for k, v in _n.items() if k != "sector"})
for _sec in TAXONOMY:
    for _sub in _sec["subsectors"]:
        _sub.setdefault("since", "0007")
        _sub["adds"] = {"0007": [], "0008": _MORE.get(_sub["slug"], []), "0010": _ADDS_0010.get(_sub["slug"], []),
                       "0011": _ADDS_0011.get(_sub["slug"], [])}


def all_subsectors() -> list[tuple[dict, dict]]:
    """Flat list of (sector, subsector) pairs in display order."""
    return [(sec, sub) for sec in TAXONOMY for sub in sec["subsectors"]]


def seed_symbols(sub: dict, upto: str = LATEST) -> list[tuple[str, str]]:
    """Default (ticker, name) pairs of a subsector as of taxonomy version ``upto``
    (the subsector's own ``symbols`` count from the version it was created in)."""
    if sub["since"] > upto:
        return []
    out = list(sub["symbols"])
    for v in VERSIONS:
        if v <= upto:
            out += sub["adds"][v]
    return out


def default_symbols(subsector_slug: str) -> list[str]:
    for _sec, sub in all_subsectors():
        if sub["slug"] == subsector_slug:
            return [t for t, _ in seed_symbols(sub)]
    return []


# Ticker → company name for every default constituent (user-added tickers fall
# back to the quote provider's name).
SYMBOL_NAMES: dict[str, str] = {
    t: n for _sec, sub in all_subsectors() for t, n in seed_symbols(sub)
}

# Default constituents that file their financials in a non-USD currency (checked
# against Yahoo's financialCurrency). Quote currency is USD for these ADRs, but
# providers can mix currencies (a TWD market cap, or USD market cap / TWD revenue),
# so currency-dependent figures are not trusted for them (see subsectors._reduce_profile).
NON_USD_REPORTERS: dict[str, str] = {
    "AMX": "MXN",
    "ASML": "EUR",
    "ASX": "TWD",
    "BABA": "CNY",
    "BCE": "CAD",
    "BIDU": "CNY",
    "BIRK": "EUR",
    "BMO": "CAD",
    "BNS": "CAD",
    "BNTX": "EUR",
    "BTI": "GBP",
    "BZ": "CNY",
    "CAE": "CAD",
    "CCJ": "CAD",
    "CHT": "TWD",
    "CM": "CAD",
    "CNI": "CAD",
    "CNQ": "CAD",
    "CP": "CAD",
    "DNN": "CAD",
    "DPRO": "CAD",
    "EH": "CNY",
    "ENB": "CAD",
    "ERIC": "SEK",
    "EVTL": "GBP",
    "FMX": "MXN",
    "GGB": "BRL",
    "GIB": "CAD",
    "GOOS": "CAD",
    "GSK": "GBP",
    "HLN": "GBP",
    "HMC": "JPY",
    "HMY": "ZAR",
    "HSAI": "CNY",
    "ING": "EUR",
    "JD": "CNY",
    "JKS": "CNY",
    "KT": "KRW",
    "LI": "CNY",
    "MANU": "GBP",
    "MTLS": "EUR",
    "MUFG": "JPY",
    "NIO": "CNY",
    "NOK": "EUR",
    "NTES": "CNY",
    "NVO": "DKK",
    "NXE": "CAD",
    "ONON": "CHF",
    "PAGS": "BRL",
    "PBA": "CAD",
    "PDD": "CNY",
    "PKX": "KRW",
    "RACE": "EUR",
    "RDY": "INR",
    "RY": "CAD",
    "SAN": "EUR",
    "SID": "BRL",
    "SKM": "KRW",
    "SNY": "EUR",
    "SONY": "JPY",
    "SPOT": "EUR",
    "STLA": "EUR",
    "STNE": "BRL",
    "TAK": "JPY",
    "TD": "CAD",
    "TLK": "IDR",
    "TM": "JPY",
    "TME": "CNY",
    "TRP": "CAD",
    "TSM": "TWD",
    "TU": "CAD",
    "UL": "EUR",
    "UMC": "TWD",
    "VALE": "BRL",
    "VFS": "VND",
    "VIPS": "CNY",
    "VOD": "EUR",
    "WIT": "INR",
    "WRD": "CNY",
    "XPEV": "CNY",
    "FUTU": "HKD",
    "GRVY": "KRW",
    "MFC": "CAD",
    "PHG": "EUR",
    "RCI": "CAD",
    "RNW": "INR",
    "SLF": "CAD",
    "SUZ": "BRL",
}
