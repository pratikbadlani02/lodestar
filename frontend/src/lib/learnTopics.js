// ─────────────────────────────────────────────────────────────────────────
// Topic tracks — short (2–3 min) interactive deep-dives that complement the
// Field Guide reference. Same step engine as the journey ladder (quiz/chart),
// so they render through the shared RungPlayer. Each track turns a Field Guide
// category from passive reference into active practice.
// ─────────────────────────────────────────────────────────────────────────
import {
  Layers, MessageSquare, Building2, LineChart as LineIcon, Newspaper,
  TrendingUp, PieChart, Percent, TrendingDown,
} from 'lucide-react'

export const SOURCES = {
  stocks: { label: 'Investopedia: Stocks', url: 'https://www.investopedia.com/stocks-4427785' },
  performance: { label: 'FINRA: Evaluating Performance', url: 'https://www.finra.org/investors/investing/investing-basics/evaluating-performance' },
  concentration: { label: 'FINRA: Concentration Risk', url: 'https://www.finra.org/investors/insights/concentration-risk' },
  diversification: { label: 'SEC Investor.gov: Diversification', url: 'https://www.investor.gov/introduction-investing/investing-basics/glossary/diversification' },
}

export const TOPICS = [
  { id: 'stocks', icon: Building2, title: 'What a share represents', blurb: 'Share classes, fractional ownership, dilution and unrealized losses.' },
  { id: 'returns', icon: Percent, title: 'What you actually earn', blurb: 'Separate income, fees and inflation from a headline return.' },
  { id: 'loss', icon: TrendingDown, title: 'Losses & recovery', blurb: 'Calculate the return needed to regain a previous peak.' },
  { id: 'overlap', icon: PieChart, title: 'Hidden concentration', blurb: 'Find a single company inside multiple holdings.' },
  { id: 'indices',      icon: Layers,        title: 'Indices & the market', blurb: 'What “the market” actually is, ETFs, and what makes a company “big”.' },
  { id: 'lingo',        icon: MessageSquare, title: 'The trading lingo',     blurb: 'Bid/ask, volume, order types and bull-vs-bear, in plain practice.' },
  { id: 'fundamentals', icon: Building2,     title: 'Reading a company',     blurb: 'Revenue vs profit, P/E, margins and why guidance moves stocks.' },
  { id: 'technical',    icon: LineIcon,      title: 'Reading a chart',       blurb: 'Trend, moving averages, RSI and support — the chart’s vocabulary.' },
  { id: 'news',         icon: Newspaper,     title: 'News & events',         blurb: 'Earnings, beats & misses, and telling signal from noise.' },
]

const UPTREND = [10, 11, 10.5, 12, 13, 12.5, 14, 15, 16, 17]
const FLOOR_BOUNCE = [16, 12, 10, 13, 12, 10, 14, 11, 10, 15]

export const TOPIC_STEPS = {
  stocks: [
    { type: 'quiz', icon: Building2, concept: 'Common and preferred shares', source: SOURCES.stocks,
      scene: 'A company has common shares and a preferred class with dividend priority. It cannot pay both classes in full.',
      q: 'What does the preference usually mean?',
      choices: [
        { v: 'a', label: 'Preferred holders always get paid, even in bankruptcy.' },
        { v: 'b', label: 'Preferred dividends take priority over common dividends.', gut: true },
        { v: 'c', label: 'Preferred holders control every shareholder vote.' },
      ],
      reveal: 'Common shares often carry votes. Preferred shares often trade voting rights for priority over common shares. Check the actual terms: priority does not guarantee payment, and creditors generally rank ahead of either class.' },
    { type: 'quiz', icon: Percent, concept: 'Fractional ownership', source: SOURCES.stocks,
      scene: 'A fictional share falls from 200 to 160. You hold one quarter of a share. Ignore fees and dividends.',
      q: 'What changed for your holding?',
      choices: [
        { v: 'a', label: 'It lost 10, or 20%.', gut: true },
        { v: 'b', label: 'It lost 40, or 20%.' },
        { v: 'c', label: 'It lost 10, or 5%.' },
      ],
      reveal: 'A quarter share went from 50 to 40. A smaller position reduces the amount at risk but not the percentage change in the underlying share.' },
    { type: 'quiz', icon: PieChart, concept: 'Ownership dilution', source: SOURCES.stocks,
      scene: 'You own 10 of 100 identical shares. The company issues 25 new shares to other investors. You still own 10.',
      q: 'What percentage of the company do you now own?',
      choices: [{ v: 'a', label: '10%' }, { v: 'b', label: '7.5%' }, { v: 'c', label: '8%', gut: true }],
      reveal: '10 divided by 125 is 8%. A resale of 25 existing shares would leave your percentage unchanged. Dilution alone does not tell you the value of your stake: the company may receive new capital.' },
    { type: 'quiz', icon: TrendingDown, concept: 'Unrealized loss', source: SOURCES.stocks,
      scene: 'A share bought for 80 is now quoted at 60. You still hold it. Assume no dividends or costs.',
      q: 'What belongs in a research notebook today?',
      choices: [{ v: 'a', label: 'No loss until sale.' }, { v: 'b', label: 'An unrealized loss of 20, or 25%.', gut: true }, { v: 'c', label: 'A realized loss of 20.' }],
      reveal: 'The current market value has already fallen. A sale at 60 would realize the loss. Holding leaves the outcome open to further declines or a recovery.' },
    { type: 'quiz', icon: LineIcon, concept: 'Cyclical businesses', source: SOURCES.stocks,
      scene: 'Households postpone new cars during a slowdown but still buy essential groceries.',
      q: 'What would be a sensible research hypothesis?',
      choices: [{ v: 'a', label: 'The car maker may have more cyclical sales.', gut: true }, { v: 'b', label: 'The grocer cannot lose money.' }, { v: 'c', label: 'Both share prices must move in opposite directions.' }],
      reveal: 'Compare sales and margins across several economic cycles. Defensive describes relative sensitivity, not immunity. Debt, competition and valuation can change the investment outcome.' },
  ],
  returns: [
    { type: 'quiz', icon: Percent, concept: 'Total return', source: SOURCES.performance,
      scene: 'A share starts at 100, ends at 105 and pays 3 in cash dividends. You keep the cash. Ignore fees and taxes.', q: 'What is the total return?',
      choices: [{ v: 'a', label: '5%' }, { v: 'b', label: '8%', gut: true }, { v: 'c', label: '3%' }],
      reveal: 'The price gain of 5 plus 3 in income is 8 on a starting value of 100. If a return already includes dividends, adding them again counts them twice.' },
    { type: 'quiz', icon: Percent, concept: 'Compounding fees', source: SOURCES.performance,
      scene: 'Two funds earn the same positive return before costs each year. One charges a larger annual fee.', q: 'Why can a small fee difference matter over decades?',
      choices: [{ v: 'a', label: 'Annual fees apply only at sale.' }, { v: 'b', label: 'Higher fees guarantee higher returns.' }, { v: 'c', label: 'Money paid out in fees no longer earns future returns.', gut: true }],
      reveal: 'A fee reduces the balance that can grow next year. Check which charges are already included in reported returns.' },
    { type: 'quiz', icon: Percent, concept: 'Real return', source: SOURCES.performance,
      scene: 'Your balance rises 5% after fees. The same shopping basket costs 5% more.', q: 'How has purchasing power changed?',
      choices: [{ v: 'a', label: 'It is unchanged.', gut: true }, { v: 'b', label: 'It rose 5%.' }, { v: 'c', label: 'It fell 5%.' }],
      reveal: 'Divide the investment growth factor by the price growth factor: 1.05 divided by 1.05 is 1. The larger balance buys the same basket.' },
  ],
  loss: [
    { type: 'quiz', icon: TrendingDown, concept: 'Peak-to-trough loss', source: SOURCES.performance,
      scene: 'A portfolio starts at 100, climbs to 120, falls to 90 and recovers to 110. No cash moves in or out.', q: 'What was its largest drawdown?',
      choices: [{ v: 'a', label: '10%' }, { v: 'b', label: '25%', gut: true }, { v: 'c', label: '30%' }],
      reveal: 'The decline from the prior peak was 30 of 120, or 25%, even though the final return from the start was positive.' },
    { type: 'quiz', icon: TrendingDown, concept: 'Recovery arithmetic', source: SOURCES.performance,
      scene: 'A portfolio falls from 200 to 100. No additional money goes in.', q: 'Which return gets it back to 200?',
      choices: [{ v: 'a', label: '50%' }, { v: 'b', label: '100%', gut: true }, { v: 'c', label: '25%' }],
      reveal: 'The missing 100 equals the whole remaining balance. A 50% gain would only reach 150. Recovery is not guaranteed.' },
  ],
  overlap: [
    { type: 'quiz', icon: PieChart, concept: 'Fund overlap', source: SOURCES.concentration,
      scene: 'A portfolio holds 10% directly in Company A. The other 90% is in a fund that holds 20% in A.', q: 'How much of the portfolio is exposed to A?',
      choices: [{ v: 'a', label: '10%' }, { v: 'b', label: '30%' }, { v: 'c', label: '28%', gut: true }],
      reveal: 'The fund adds 90% times 20%, or 18 percentage points. Add the 10% direct holding to get 28%.' },
    { type: 'quiz', icon: PieChart, concept: 'Correlated holdings', source: SOURCES.diversification,
      scene: 'Five funds have different names, but most holdings depend on one industry.', q: 'What risk remains?',
      choices: [{ v: 'a', label: 'An industry downturn could affect all five together.', gut: true }, { v: 'b', label: 'Different fund names eliminate overlap.' }, { v: 'c', label: 'Only the highest-fee fund can fall.' }],
      reveal: 'Diversification depends on underlying exposures, not the number of funds. Even a broadly diversified portfolio can lose value.' },
  ],
  // ── Indices ─────────────────────────────────────────────────────────────
  indices: [
    { type: 'quiz', icon: Layers, concept: 'The S&P 500',
      source: SOURCES.stocks, scene: 'A report says large US stocks rose today.',
      q: 'Which benchmark could the report be using?',
      choices: [
        { v: 'a', label: 'The S&P 500 — about 500 big companies bundled into one number', gut: true },
        { v: 'b', label: 'One company literally named “The Market”' },
        { v: 'c', label: 'The building where trading happens' },
      ],
      reveal: 'The S&P 500 tracks large US companies. A report on India might instead use the Nifty 50 or Sensex. Check the market and benchmark before comparing returns.' },
    { type: 'quiz', icon: Layers, concept: 'Index funds / ETFs',
      scene: 'You like the idea of owning lots of companies but don’t want to pick them one by one.',
      q: 'What lets you own a whole basket in a single purchase?',
      choices: [
        { v: 'a', label: 'A fund holding a broad portfolio of stocks', gut: true },
        { v: 'b', label: 'You have to buy each company separately' },
        { v: 'c', label: 'A savings account' },
      ],
      source: SOURCES.concentration,
      reveal: 'An index fund follows a benchmark. An ETF trades on an exchange and may be actively managed or track an index. Some ETFs focus on one sector or even one stock. Check holdings and weights.' },
    { type: 'quiz', icon: Layers, concept: 'Market cap = real size',
      scene: 'Company A and Company B both trade at $50 a share. But A is worth $2 trillion and B is worth $2 billion.',
      q: 'Which company is actually “bigger”?',
      choices: [
        { v: 'a', label: 'Company A — share price isn’t size, total market cap is', gut: true },
        { v: 'b', label: 'They’re the same — both are $50' },
        { v: 'c', label: 'Impossible to tell' },
      ],
      source: SOURCES.stocks,
      reveal: 'Market capitalization measures equity value: share price times shares outstanding for a single class. At the same price, A has 1,000 times as many shares as B. This does not tell us which is a better investment.' },
  ],

  // ── Lingo ─────────────────────────────────────────────────────────────
  lingo: [
    { type: 'quiz', icon: MessageSquare, concept: 'Bid, ask & spread',
      scene: 'You want to buy a stock this very second.',
      q: 'Which quote shows the lowest displayed offer?',
      choices: [
        { v: 'a', label: 'The ask — the lowest price a seller will accept right now', gut: true },
        { v: 'b', label: 'The bid — what buyers are offering' },
        { v: 'c', label: 'Whatever price you type in' },
      ],
      reveal: 'The ask minus the bid is the spread. The displayed price is for a limited quantity. Quotes can change, and an order may fill at several prices.' },
    { type: 'quiz', icon: MessageSquare, concept: 'Trading volume',
      scene: 'Two stocks both jump 5% today. One did it on huge trading volume, the other on a trickle.',
      q: 'What can the higher volume establish?',
      choices: [
        { v: 'a', label: 'More shares changed hands.', gut: true },
        { v: 'b', label: 'The low-volume move — it’s a secret' },
        { v: 'c', label: 'Volume doesn’t matter' },
      ],
      reveal: 'Volume counts shares traded, not distinct people or their motives. Compare it with normal activity in that stock. Neither move is guaranteed to continue.' },
    { type: 'quiz', icon: MessageSquare, concept: 'Market vs limit order',
      scene: 'You’d buy this stock, but only if you can get it for $100 or less — never more.',
      q: 'Which order type can cap the purchase price per share?',
      choices: [
        { v: 'a', label: 'A limit order — only fills at your price or better', gut: true },
        { v: 'b', label: 'A market order — buys instantly at any price' },
        { v: 'c', label: 'Neither can control price' },
      ],
      reveal: 'A buy limit sets a maximum price, but it may fill only partially or not at all. A market order prioritizes execution without guaranteeing a price.' },
    { type: 'quiz', icon: MessageSquare, concept: 'Bull vs bear',
      scene: 'Someone says “we’re in a bear market.”',
      q: 'What does that mean?',
      choices: [
        { v: 'a', label: 'Prices are falling and the mood is fearful', gut: true },
        { v: 'b', label: 'Prices are rising and everyone’s optimistic' },
        { v: 'c', label: 'Trading is closed' },
      ],
      reveal: 'Bull = rising and optimistic, Bear = falling and fearful. The mood matters: a strategy that wins in a bull market can get mauled in a bear.' },
  ],

  // ── Fundamentals ──────────────────────────────────────────────────────
  fundamentals: [
    { type: 'quiz', icon: Building2, concept: 'Revenue vs earnings',
      scene: 'A company reports $1 billion of revenue and $1.1 billion in operating costs for the same period.',
      q: 'Did those sales cover those costs?',
      choices: [
        { v: 'a', label: 'No — big sales, but it’s losing money; profit is what’s kept', gut: true },
        { v: 'b', label: 'Yes — the revenue figure is larger than zero' },
        { v: 'c', label: 'Can’t tell from this' },
      ],
      reveal: 'Costs exceeded sales by $100 million. Net income also includes other income and expenses. Compare several periods and cash flows: reported revenue need not mean cash collected.' },
    { type: 'quiz', icon: Building2, concept: 'P/E ratio',
      scene: 'Stock A trades at 50× its earnings; Stock B at 10×.',
      q: 'What does Stock A’s high P/E tell you?',
      choices: [
        { v: 'a', label: 'A trades at a higher price per unit of earnings.', gut: true },
        { v: 'b', label: 'Stock A is definitely a better buy' },
        { v: 'c', label: 'Stock A is cheaper' },
      ],
      reveal: 'Compare positive earnings on the same basis and period. Growth expectations, temporary charges and business risks can all affect P/E. The ratio cannot explain the difference on its own.' },
    { type: 'quiz', icon: Building2, concept: 'Profit margin',
      scene: 'Two companies each bring in $1 billion of revenue. One keeps $300M as profit; the other keeps $30M.',
      q: 'Which reports the higher profit margin?',
      choices: [
        { v: 'a', label: 'The one keeping $300M — a far higher profit margin', gut: true },
        { v: 'b', label: 'They’re equal — same revenue' },
        { v: 'c', label: 'The one keeping $30M' },
      ],
      reveal: 'Profit divided by revenue gives 30% versus 3%. Compare peers and check one-time items before drawing conclusions about efficiency.' },
    { type: 'quiz', icon: Building2, concept: 'Guidance moves stocks',
      scene: 'A company reported strong results, but also lowered its forecast for the next quarter. No other new information is available.',
      q: 'What is one plausible explanation for the price reaction?',
      choices: [
        { v: 'a', label: 'Its guidance — the forecast for next quarter — was weak', gut: true },
        { v: 'b', label: 'Good reported results always guarantee a price rise' },
        { v: 'c', label: 'The market makes no sense' },
      ],
      reveal: 'The lower forecast is one possible explanation in this fictional scenario. Price moves can have several causes; a single quarter cannot establish a lasting trend.' },
  ],

  // ── Technical ─────────────────────────────────────────────────────────
  technical: [
    { type: 'chart', icon: TrendingUp, concept: 'Trend',
      scene: 'Forget the daily wiggles for a second and look at the overall direction of this line.',
      chart: { series: [{ data: UPTREND, color: 'up' }] },
      q: 'Which description fits these fictional observations?',
      choices: [
        { v: 'a', label: 'Generally upward over the displayed window', gut: true },
        { v: 'b', label: 'Down' },
        { v: 'c', label: 'There’s no trend at all' },
      ],
      reveal: 'A trend describes the direction over a chosen window. A different window can show another trend. Neither predicts the next price.' },
    { type: 'quiz', icon: LineIcon, concept: 'Moving average',
      scene: 'A price chart is jagged and noisy day to day.',
      q: 'What does drawing a “moving average” line do?',
      choices: [
        { v: 'a', label: 'Smooths the noise to reveal the underlying direction', gut: true },
        { v: 'b', label: 'Predicts tomorrow’s exact price' },
        { v: 'c', label: 'Makes the stock go up' },
      ],
      reveal: 'A moving average summarizes recent observations. It uses past prices, lags turning points and does not indicate what will happen next.' },
    { type: 'quiz', icon: LineIcon, concept: 'RSI (overbought)',
      scene: 'A stock has risen over a selected period and its RSI reads 78.',
      q: 'What is RSI hinting?',
      choices: [
        { v: 'a', label: 'The run may be overdone — “overbought”. A hint, not a guarantee', gut: true },
        { v: 'b', label: 'It will definitely keep going up' },
        { v: 'c', label: 'The company is bankrupt' },
      ],
      reveal: 'RSI summarizes recent gains and losses on a bounded scale. Thresholds such as 70 are conventions; a high reading is not a forecast of reversal.' },
    { type: 'chart', icon: LineIcon, concept: 'Support',
      scene: 'In these fictional observations, price repeatedly reaches a similar low before moving higher.',
      chart: { series: [{ data: FLOOR_BOUNCE, color: 'accent' }] },
      q: 'That repeated “floor” the price bounces off is called…',
      choices: [
        { v: 'a', label: 'A level commonly described as support', gut: true },
        { v: 'b', label: 'Resistance — a ceiling' },
        { v: 'c', label: 'A coincidence with no name' },
      ],
      reveal: 'Support and resistance are charting labels for areas where price previously paused or reversed. They do not prove why it happened or guarantee another reversal.' },
  ],

  // ── News ──────────────────────────────────────────────────────────────
  news: [
    { type: 'quiz', icon: Newspaper, concept: 'Earnings report',
      scene: 'A public company reports on its financial results for a completed period.',
      q: 'What is it?',
      choices: [
        { v: 'a', label: 'Its quarterly earnings report', gut: true },
        { v: 'b', label: 'The CEO’s birthday' },
        { v: 'c', label: 'A random Tuesday' },
      ],
      reveal: 'Reports can include revenue, profit, cash flows and forecasts. A release may affect a price, but the reaction and size are uncertain and can reflect prior expectations.' },
    { type: 'quiz', icon: Newspaper, concept: 'Beat vs miss',
      scene: 'A company “beat” expectations — yet the stock fell anyway.',
      q: 'How can a beat send a stock down?',
      choices: [
        { v: 'a', label: 'The reaction is about expectations, and hopes were even higher', gut: true },
        { v: 'b', label: 'Beating is always bad' },
        { v: 'c', label: 'The report was fake' },
      ],
      reveal: 'A reported result can beat one estimate while other details disappoint. Compare the same metric and period, and consider guidance and expectations without assuming a single cause.' },
    { type: 'quiz', icon: Newspaper, concept: 'Signal vs noise',
      scene: 'You open your app and there are 40 headlines about a stock you own today.',
      q: 'What’s the actual skill here?',
      choices: [
        { v: 'a', label: 'Ignoring the noise and reacting only to what truly changes the story', gut: true },
        { v: 'b', label: 'Trading once for every headline' },
        { v: 'c', label: 'Reading all 40 and panicking' },
      ],
      reveal: 'Compare a headline with the original filing or announcement, identify what changed and check its date. A headline alone does not establish a forecast or investment conclusion.' },
  ],
}
