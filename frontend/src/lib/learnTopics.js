// ─────────────────────────────────────────────────────────────────────────
// Topic tracks — short (2–3 min) interactive deep-dives that complement the
// Field Guide reference. Same step engine as the journey ladder (quiz/chart),
// so they render through the shared RungPlayer. Each track turns a Field Guide
// category from passive reference into active practice.
// ─────────────────────────────────────────────────────────────────────────
import {
  Layers, MessageSquare, Building2, LineChart as LineIcon, Newspaper,
  TrendingUp, Gauge, Target, Zap, Coins, Activity,
} from 'lucide-react'

export const TOPICS = [
  { id: 'indices',      icon: Layers,        title: 'Indices & the market', blurb: 'What “the market” actually is, ETFs, and what makes a company “big”.' },
  { id: 'lingo',        icon: MessageSquare, title: 'The trading lingo',     blurb: 'Bid/ask, volume, order types and bull-vs-bear, in plain practice.' },
  { id: 'fundamentals', icon: Building2,     title: 'Reading a company',     blurb: 'Revenue vs profit, P/E, margins and why guidance moves stocks.' },
  { id: 'technical',    icon: LineIcon,      title: 'Reading a chart',       blurb: 'Trend, moving averages, RSI and support — the chart’s vocabulary.' },
  { id: 'news',         icon: Newspaper,     title: 'News & events',         blurb: 'Earnings, beats & misses, and telling signal from noise.' },
  { id: 'etfs',         icon: Coins,         title: 'ETFs & crypto products', blurb: 'Baskets, Bitcoin ETPs and why a “fund” isn’t always a safe fund.' },
  { id: 'options',      icon: Gauge,         title: 'Options & Delta',       blurb: 'Delta, leverage, index vs ETF options and diagonal spreads.' },
  { id: 'leverage',     icon: Zap,           title: 'Leverage & perpetuals', blurb: 'Perps, funding payments and liquidation — how borrowed exposure bites.' },
  { id: 'orderflow',    icon: Activity,      title: 'Order flow & footprint', blurb: 'What’s inside a candle: buyers vs sellers at each price.' },
  { id: 'strategy',     icon: Target,        title: 'Designing a strategy',  blurb: 'Turn an RSI idea into a rule, then stress-test it before trusting it.' },
]

const UPTREND = [10, 11, 10.5, 12, 13, 12.5, 14, 15, 16, 17]
const FLOOR_BOUNCE = [16, 12, 10, 13, 12, 10, 14, 11, 10, 15]

export const TOPIC_STEPS = {
  // ── Indices ─────────────────────────────────────────────────────────────
  indices: [
    { type: 'quiz', icon: Layers, concept: 'The S&P 500',
      scene: 'The news anchor says “the market climbed today.”',
      q: 'What are they almost always talking about?',
      choices: [
        { v: 'a', label: 'The S&P 500 — about 500 big companies bundled into one number', gut: true },
        { v: 'b', label: 'One company literally named “The Market”' },
        { v: 'c', label: 'The building where trading happens' },
      ],
      reveal: '“The market” is shorthand for a big bundle like the S&P 500 — the eggs-in-many-baskets idea, drawn as a single line.' },
    { type: 'quiz', icon: Layers, concept: 'Index funds / ETFs',
      scene: 'You like the idea of owning lots of companies but don’t want to pick them one by one.',
      q: 'What lets you own a whole basket in a single purchase?',
      choices: [
        { v: 'a', label: 'An index fund or ETF — one buy, hundreds of companies', gut: true },
        { v: 'b', label: 'You have to buy each company separately' },
        { v: 'c', label: 'A savings account' },
      ],
      reveal: 'An ETF is the simplest, most beginner-friendly way to “own the market” — instant diversification in one click.' },
    { type: 'quiz', icon: Layers, concept: 'Market cap = real size',
      scene: 'Company A and Company B both trade at $50 a share. But A is worth $2 trillion and B is worth $2 billion.',
      q: 'Which company is actually “bigger”?',
      choices: [
        { v: 'a', label: 'Company A — share price isn’t size, total market cap is', gut: true },
        { v: 'b', label: 'They’re the same — both are $50' },
        { v: 'c', label: 'Impossible to tell' },
      ],
      reveal: 'Share price alone tells you nothing about size. Market cap (price × all shares) is the real price tag — that’s why a $50 stock can be a giant or a minnow.' },
  ],

  // ── Lingo ─────────────────────────────────────────────────────────────
  lingo: [
    { type: 'quiz', icon: MessageSquare, concept: 'Bid, ask & spread',
      scene: 'You want to buy a stock this very second.',
      q: 'Which price do you generally pay?',
      choices: [
        { v: 'a', label: 'The ask — the lowest price a seller will accept right now', gut: true },
        { v: 'b', label: 'The bid — what buyers are offering' },
        { v: 'c', label: 'Whatever price you type in' },
      ],
      reveal: 'You buy at the ask and sell at the bid. The little gap between them — the spread — is a hidden cost you pay on every round trip.' },
    { type: 'quiz', icon: MessageSquare, concept: 'Volume = conviction',
      scene: 'Two stocks both jump 5% today. One did it on huge trading volume, the other on a trickle.',
      q: 'Which move should you trust more?',
      choices: [
        { v: 'a', label: 'The high-volume move — lots of people backed it', gut: true },
        { v: 'b', label: 'The low-volume move — it’s a secret' },
        { v: 'c', label: 'Volume doesn’t matter' },
      ],
      reveal: 'Volume is how many shares changed hands. A big move on big volume has conviction behind it; the same move on light volume can vanish just as fast.' },
    { type: 'quiz', icon: MessageSquare, concept: 'Market vs limit order',
      scene: 'You’d buy this stock, but only if you can get it for $100 or less — never more.',
      q: 'Which order type protects you?',
      choices: [
        { v: 'a', label: 'A limit order — only fills at your price or better', gut: true },
        { v: 'b', label: 'A market order — buys instantly at any price' },
        { v: 'c', label: 'Neither can control price' },
      ],
      reveal: 'A market order is fast but takes whatever price is going; a limit order gives you price control but might never fill. Beginners often prefer limits for exactly this reason.' },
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
      scene: 'A company sells $1 billion of product — but it cost them $1.1 billion to make and sell it.',
      q: 'Is this a healthy business?',
      choices: [
        { v: 'a', label: 'No — big sales, but it’s losing money; profit is what’s kept', gut: true },
        { v: 'b', label: 'Yes — a billion in sales is always great' },
        { v: 'c', label: 'Can’t tell from this' },
      ],
      reveal: 'Revenue is money in (“top line”); earnings is money kept after costs (“bottom line”). A company can sell a fortune and still lose money — earnings is the truth.' },
    { type: 'quiz', icon: Building2, concept: 'P/E ratio',
      scene: 'Stock A trades at 50× its earnings; Stock B at 10×.',
      q: 'What does Stock A’s high P/E tell you?',
      choices: [
        { v: 'a', label: 'The crowd is paying up because it expects much faster growth', gut: true },
        { v: 'b', label: 'Stock A is definitely a better buy' },
        { v: 'c', label: 'Stock A is cheaper' },
      ],
      reveal: 'A high P/E means “expensive / high hopes”; a low P/E means “cheap / modest expectations (or trouble)”. It’s the go-to gauge for “how much am I paying for each dollar of profit?”' },
    { type: 'quiz', icon: Building2, concept: 'Profit margin',
      scene: 'Two companies each bring in $1 billion of revenue. One keeps $300M as profit; the other keeps $30M.',
      q: 'Which business is more efficient?',
      choices: [
        { v: 'a', label: 'The one keeping $300M — a far higher profit margin', gut: true },
        { v: 'b', label: 'They’re equal — same revenue' },
        { v: 'c', label: 'The one keeping $30M' },
      ],
      reveal: 'Margin is the slice of every revenue dollar that becomes profit. High margins signal pricing power and efficiency — a hallmark of a strong business.' },
    { type: 'quiz', icon: Building2, concept: 'Guidance moves stocks',
      scene: 'A company just reported a great quarter — yet its stock dropped sharply.',
      q: 'What’s the most likely reason?',
      choices: [
        { v: 'a', label: 'Its guidance — the forecast for next quarter — was weak', gut: true },
        { v: 'b', label: 'Good results always make a stock fall' },
        { v: 'c', label: 'The market makes no sense' },
      ],
      reveal: 'Markets look forward, not back. Weak guidance can sink a stock that just posted great results — the future story matters more than the past quarter.' },
  ],

  // ── Technical ─────────────────────────────────────────────────────────
  technical: [
    { type: 'chart', icon: TrendingUp, concept: 'Trend',
      scene: 'Forget the daily wiggles for a second and look at the overall direction of this line.',
      chart: { series: [{ data: UPTREND, color: 'up' }] },
      q: 'What’s the trend here?',
      choices: [
        { v: 'a', label: 'Up — and “the trend is your friend”', gut: true },
        { v: 'b', label: 'Down' },
        { v: 'c', label: 'There’s no trend at all' },
      ],
      reveal: 'The trend is the general direction once you ignore the noise. Most strategies do far better going with it than fighting it.' },
    { type: 'quiz', icon: LineIcon, concept: 'Moving average',
      scene: 'A price chart is jagged and noisy day to day.',
      q: 'What does drawing a “moving average” line do?',
      choices: [
        { v: 'a', label: 'Smooths the noise to reveal the underlying direction', gut: true },
        { v: 'b', label: 'Predicts tomorrow’s exact price' },
        { v: 'c', label: 'Makes the stock go up' },
      ],
      reveal: 'A moving average is a smoothed line of recent prices. “Are we above or below the line?” is exactly how The Bodyguard from your journey decides when to play it safe.' },
    { type: 'quiz', icon: LineIcon, concept: 'RSI (overbought)',
      scene: 'A stock has rocketed up for two weeks and its RSI now reads 78 (anything above ~70 is “stretched”).',
      q: 'What is RSI hinting?',
      choices: [
        { v: 'a', label: 'The run may be overdone — “overbought”. A hint, not a guarantee', gut: true },
        { v: 'b', label: 'It will definitely keep going up' },
        { v: 'c', label: 'The company is bankrupt' },
      ],
      reveal: 'RSI is a 0–100 “how stretched is this move?” gauge. High (~70+) = possibly overbought, low (~30−) = possibly oversold. Always a hint, never a promise.' },
    { type: 'chart', icon: LineIcon, concept: 'Support',
      scene: 'Watch how this price keeps falling to roughly the same low point and then bounces back up.',
      chart: { series: [{ data: FLOOR_BOUNCE, color: 'accent' }] },
      q: 'That repeated “floor” the price bounces off is called…',
      choices: [
        { v: 'a', label: 'Support — a price level buyers keep defending', gut: true },
        { v: 'b', label: 'Resistance — a ceiling' },
        { v: 'c', label: 'A coincidence with no name' },
      ],
      reveal: 'A floor where buyers keep stepping in is “support”; a ceiling where sellers keep appearing is “resistance”. They’re where the buyer-vs-seller tug-of-war shows up on the chart.' },
  ],

  // ── News ──────────────────────────────────────────────────────────────
  news: [
    { type: 'quiz', icon: Newspaper, concept: 'Earnings report',
      scene: 'Every company has one scheduled event that reliably moves its stock the most.',
      q: 'What is it?',
      choices: [
        { v: 'a', label: 'Its quarterly earnings report', gut: true },
        { v: 'b', label: 'The CEO’s birthday' },
        { v: 'c', label: 'A random Tuesday' },
      ],
      reveal: 'The earnings report is the quarterly scorecard — revenue, profit, and guidance. Prices often gap up or down right after, so it’s worth knowing when it’s due.' },
    { type: 'quiz', icon: Newspaper, concept: 'Beat vs miss',
      scene: 'A company “beat” expectations — yet the stock fell anyway.',
      q: 'How can a beat send a stock down?',
      choices: [
        { v: 'a', label: 'The reaction is about expectations, and hopes were even higher', gut: true },
        { v: 'b', label: 'Beating is always bad' },
        { v: 'c', label: 'The report was fake' },
      ],
      reveal: 'It’s expectations vs reality, not the raw number. A great quarter can still disappoint if the crowd expected even more — “buy the rumour, sell the news.”' },
    { type: 'quiz', icon: Newspaper, concept: 'Signal vs noise',
      scene: 'You open your app and there are 40 headlines about a stock you own today.',
      q: 'What’s the actual skill here?',
      choices: [
        { v: 'a', label: 'Ignoring the noise and reacting only to what truly changes the story', gut: true },
        { v: 'b', label: 'Trading once for every headline' },
        { v: 'c', label: 'Reading all 40 and panicking' },
      ],
      reveal: 'A few headlines matter; most are background chatter. Reacting to every one is how beginners overtrade and lose. The skill is filtering — and it ties straight back to “the hard part is not flinching.”' },
  ],

  // ── ETFs & crypto products ─────────────────────────────────────────────
  // Source: Webull Learn (ETF webinar series incl. iShares Bitcoin ETP intro).
  etfs: [
    { type: 'quiz', icon: Coins, concept: 'ETP vs ETF',
      scene: 'A product tracks the price of Bitcoin and trades on a stock exchange like any share.',
      q: 'Is it automatically regulated like a classic stock-holding ETF or mutual fund?',
      choices: [
        { v: 'a', label: 'Not necessarily — some trusts sit outside the rules that govern mutual funds and registered ETFs', gut: true },
        { v: 'b', label: 'Yes — anything traded on an exchange has identical protections' },
        { v: 'c', label: 'Yes — it is the same as an S&P 500 fund' },
      ],
      reveal: 'Exchange-traded products (ETPs) are a wider family than ETFs. A Bitcoin trust may not be a registered investment company, so read the prospectus before assuming the same protections.' },
    { type: 'quiz', icon: Coins, concept: 'Benefit vs risk',
      scene: 'A Bitcoin ETP lets you get exposure from your normal brokerage account — no wallet or private keys.',
      q: 'What risk does that convenience NOT remove?',
      choices: [
        { v: 'a', label: 'Price volatility — you can still lose a large part (or all) of what you put in', gut: true },
        { v: 'b', label: 'There is no risk once it is in a brokerage account' },
        { v: 'c', label: 'The price can only move with the stock market' },
      ],
      reveal: 'Wrapping an asset in a ticker changes how you hold it, not how violently it can move. Size it as something you could afford to see fall hard.' },
    { type: 'quiz', icon: Coins, concept: 'Is it a whole plan?',
      scene: 'A friend puts their whole retirement into one speculative ETP.',
      q: 'What is the standard caution about this type of product?',
      choices: [
        { v: 'a', label: 'It is not meant as a complete investment program — it suits only money you can afford to risk', gut: true },
        { v: 'b', label: 'It is the safest place for retirement money' },
        { v: 'c', label: 'Diversification does not matter for ETPs' },
      ],
      reveal: 'Broad index ETFs are a core building block; narrow or speculative ETPs are usually a small side-position. Building a diversified “DIY portfolio” of ETFs is the common starting point.' },
  ],

  // ── Options & Delta ────────────────────────────────────────────────────
  // Source: Webull Learn — Delta, Index options, Options tax, Diagonal spreads.
  options: [
    { type: 'quiz', icon: Gauge, concept: 'Delta',
      scene: 'You hold a call option with a Delta of 0.20. The stock rises $1.',
      q: 'Roughly how much does the option price rise (per share)?',
      choices: [
        { v: 'a', label: 'About $0.20 — Delta is the option’s sensitivity to a $1 move', gut: true },
        { v: 'b', label: 'Exactly $1' },
        { v: 'c', label: 'Nothing — options ignore the stock' },
      ],
      reveal: 'Delta estimates how many dollars the option price moves per $1 in the underlying. Greeks measure sensitivity to price, time and volatility.' },
    { type: 'quiz', icon: Gauge, concept: 'Delta as odds',
      scene: 'A put has a Delta of −0.40 (traders say “a 40 Delta put”).',
      q: 'What rough rule of thumb does that give?',
      choices: [
        { v: 'a', label: 'About a 40% chance of finishing in the money at expiration — a rough proxy, not exact math', gut: true },
        { v: 'b', label: 'A guaranteed 40% profit' },
        { v: 'c', label: 'It loses 40% every day' },
      ],
      reveal: 'At-the-money options sit near 0.50 (the most uncertain). Deep in-the-money drifts toward 1.00; far out-of-the-money toward 0.' },
    { type: 'quiz', icon: Gauge, concept: 'Delta = share equivalent',
      scene: 'One call contract (100 shares) has a Delta of 0.40.',
      q: 'How much stock exposure is that, roughly?',
      choices: [
        { v: 'a', label: 'About 40 shares’ worth (0.40 × 100) for a fraction of the cost — that is the leverage', gut: true },
        { v: 'b', label: 'All 100 shares, fully' },
        { v: 'c', label: 'Zero shares' },
      ],
      reveal: 'The same dollar move in the stock earns ~$40 on the option as on 40 shares. Leverage cuts both ways — options can lose 100% fast.' },
    { type: 'quiz', icon: Gauge, concept: 'Index vs ETF options',
      scene: 'You want S&P 500 exposure with options. You can use an ETF’s options or an index’s options (e.g. a Mini-SPX).',
      q: 'Which statement describes a real difference?',
      choices: [
        { v: 'a', label: 'Index options are cash-settled and mostly European-style (exercised at expiry); some US index options may get 60/40 tax treatment — ask a tax professional', gut: true },
        { v: 'b', label: 'They are identical in every way' },
        { v: 'c', label: 'Index options deliver shares to your account' },
      ],
      reveal: 'Settlement style, early-assignment risk and tax treatment can all differ. Never assume — check the contract specs and talk to an accountant.' },
    { type: 'quiz', icon: Gauge, concept: 'Diagonal spread',
      scene: 'A trader buys a longer-dated call and sells a nearer-dated call at a different strike.',
      q: 'Why is it called a “diagonal”?',
      choices: [
        { v: 'a', label: 'The legs differ in both strike (vertical) and expiry (horizontal) — drawn on a chain they form a diagonal', gut: true },
        { v: 'b', label: 'It only works on diagonal charts' },
        { v: 'c', label: 'Both legs expire the same day' },
      ],
      reveal: 'Time decay hits the near leg faster, so the short leg can offset the cost of the long one. It is a multi-leg strategy that still carries real risk — practise in paper trading first.' },
  ],

  // ── Leverage & perpetuals ──────────────────────────────────────────────
  // Source: Webull Learn — What Are Perpetual Futures?
  leverage: [
    { type: 'quiz', icon: Zap, concept: 'Perpetual future',
      scene: 'A contract tracks Bitcoin’s price but has no expiry date.',
      q: 'What is it called, and what is the catch?',
      choices: [
        { v: 'a', label: 'A perpetual future (“perp”) — you can hold it open as long as your collateral covers it', gut: true },
        { v: 'b', label: 'A bond — it pays interest forever' },
        { v: 'c', label: 'A stock — you own part of a company' },
      ],
      reveal: 'Perps give price exposure without owning the asset or managing expiries. They are complex products and not for everyone.' },
    { type: 'quiz', icon: Zap, concept: 'Leverage',
      scene: '$100 of buying power at 5x leverage opens a $500 position.',
      q: 'The price moves 10% against you. What happens to your $100?',
      choices: [
        { v: 'a', label: 'A $50 loss — half your collateral — because losses follow the full $500', gut: true },
        { v: 'b', label: 'A $10 loss' },
        { v: 'c', label: 'No loss — it is protected' },
      ],
      reveal: 'Gains and losses track the whole position, not just the cash you put up. At 5x, a 20% adverse move wipes out the collateral.' },
    { type: 'quiz', icon: Zap, concept: 'Funding payments',
      scene: 'The funding rate is positive and you hold a long perp.',
      q: 'Who pays whom?',
      choices: [
        { v: 'a', label: 'Longs pay shorts — traders pay each other to keep the perp price near spot; it is not a broker fee', gut: true },
        { v: 'b', label: 'Shorts pay longs' },
        { v: 'c', label: 'The broker pays you' },
      ],
      reveal: 'Funding is recalculated periodically (every eight hours on the product described). Position value × rate = payment, e.g. $10,000 × 0.01% = $1. It adds a holding cost over time.' },
    { type: 'quiz', icon: Zap, concept: 'Liquidation',
      scene: 'Your leveraged position moves toward its liquidation price in a fast market.',
      q: 'What can happen?',
      choices: [
        { v: 'a', label: 'Part or all of the position is closed automatically — and gaps can make it happen faster than you can react', gut: true },
        { v: 'b', label: 'Nothing, the platform waits for you' },
        { v: 'c', label: 'You are refunded' },
      ],
      reveal: 'Because perps never expire they need ongoing monitoring: liquidation price, size, funding. This is exactly what Lodestar’s risk gate exists to limit.' },
  ],

  // ── Order flow & footprint ─────────────────────────────────────────────
  // Source: Webull Learn — Footprint Chart Tutorial.
  orderflow: [
    { type: 'quiz', icon: Activity, concept: 'Footprint chart',
      scene: 'A normal candle shows open, high, low and close.',
      q: 'What extra does a footprint chart add?',
      choices: [
        { v: 'a', label: 'The volume traded at every price level inside the candle, split between buyers and sellers', gut: true },
        { v: 'b', label: 'Next week’s forecast' },
        { v: 'c', label: 'Company earnings' },
      ],
      reveal: 'It is an advanced candlestick that shows how buyers and sellers interacted at each price.' },
    { type: 'quiz', icon: Activity, concept: 'Bid vs ask volume',
      scene: 'A price row reads “70 | 30” — 70 traded at the bid, 30 at the ask.',
      q: 'Who was more aggressive at that price?',
      choices: [
        { v: 'a', label: 'Sellers — volume at the bid means sellers hit the bid', gut: true },
        { v: 'b', label: 'Buyers lifting the ask' },
        { v: 'c', label: 'Neither' },
      ],
      reveal: 'Volume at the ask = aggressive buyers; at the bid = aggressive sellers. Ask minus bid is “delta”: 30 − 70 = −40, net selling pressure.' },
    { type: 'quiz', icon: Activity, concept: 'Exhaustion at a high',
      scene: 'Price prints a new high, but heavy selling shows up in the bar and the next bar has negative delta.',
      q: 'What might this hint?',
      choices: [
        { v: 'a', label: 'The rally may be running out of steam as sellers step in — a warning, not a certainty', gut: true },
        { v: 'b', label: 'Guaranteed further gains' },
        { v: 'c', label: 'Nothing can ever be inferred' },
      ],
      reveal: 'Confirm with other tools: avoid relying on one signal, and remember behaviour differs across market conditions.' },
  ],

  // ── Designing a strategy ───────────────────────────────────────────────
  // Source: Webull Learn — RSI lesson, plus Lodestar's own backtester.
  strategy: [
    { type: 'quiz', icon: Target, concept: 'RSI as a rule',
      scene: 'You want to turn “buy when it looks beaten down” into a rule a computer can follow.',
      q: 'Which is a testable rule using RSI?',
      choices: [
        { v: 'a', label: '“Buy when RSI(14) climbs back above 30; sell when it falls back under 70.”', gut: true },
        { v: 'b', label: '“Buy when it feels cheap.”' },
        { v: 'c', label: '“Buy whatever went up yesterday.”' },
      ],
      reveal: 'RSI compares average gains with average losses on a 0–100 scale (14 periods is typical). A clear entry and exit is something the backtester can replay.' },
    { type: 'quiz', icon: Target, concept: 'Tune the thresholds',
      scene: 'On one stock, RSI rarely drops below 30 but often bounces at 40.',
      q: 'What does that imply for a rule?',
      choices: [
        { v: 'a', label: 'The 70/30 levels are not magic — test other levels and lengths per asset, without overfitting', gut: true },
        { v: 'b', label: 'Always use exactly 70/30' },
        { v: 'c', label: 'RSI cannot be used' },
      ],
      reveal: 'Overbought/oversold levels are not fixed for every asset. Adjusting them is fine — tuning until the past looks perfect is how backtests lie.' },
    { type: 'quiz', icon: Target, concept: 'Momentum vs reversal',
      scene: 'RSI stays above 70 through a powerful rally.',
      q: 'How else can that be read?',
      choices: [
        { v: 'a', label: 'As strong upside momentum — the sell signal may be when RSI falls back below 70', gut: true },
        { v: 'b', label: 'It is a bug' },
        { v: 'c', label: 'The company must be bankrupt' },
      ],
      reveal: 'Staying overbought can mean strength. Many rules act on RSI leaving the zone, not entering it.' },
    { type: 'quiz', icon: Target, concept: 'Divergence',
      scene: 'Price makes a lower low, but RSI makes a higher low.',
      q: 'What is this called and what does it suggest?',
      choices: [
        { v: 'a', label: 'Bullish divergence — downside momentum is fading, so a reversal may be near', gut: true },
        { v: 'b', label: 'Bearish divergence — it will crash' },
        { v: 'c', label: 'Noise with no name' },
      ],
      reveal: 'The mirror image (higher high in price, lower high in RSI) is bearish divergence. Both are clues to combine with other evidence.' },
    { type: 'quiz', icon: Target, concept: 'Validate before trusting',
      scene: 'Your RSI rule looks great on one stock over one calm year.',
      q: 'What is the right next step?',
      choices: [
        { v: 'a', label: 'Backtest across many symbols and market regimes, add other indicators, then paper trade — technical analysis is never 100% accurate', gut: true },
        { v: 'b', label: 'Go live with maximum size' },
        { v: 'c', label: 'Assume it will always work' },
      ],
      reveal: 'That is the Lodestar loop: build in Strategies, replay in Backtests, then practise in Paper before real money. The risk gate applies in both modes.' },
  ],
}
