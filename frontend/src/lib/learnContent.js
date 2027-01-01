// ─────────────────────────────────────────────────────────────────────────
// Learn — content for the beginner graduation ladder.
//
// Every rung is a list of steps run by the same player in pages/Learn.jsx.
// Step types: quiz | chart | decision | character | breakit | builder | recap.
// Copy is deliberately jargon-light and callback-rich (each rung references
// ideas from earlier rungs). Charts in rung 2 hide all numbers on purpose —
// you read the *story*, not the digits.
// ─────────────────────────────────────────────────────────────────────────
import {
  Compass, Map, HeartPulse, Swords, FlaskConical, Wand2, Rocket,
  Smartphone, Ticket, Dices, PiggyBank, Boxes, ShieldAlert,
  TrendingUp, TrendingDown, LineChart as LineIcon, Layers, Gauge,
  Zap, Anchor, Shield, Sparkles, Target, Scale,
} from 'lucide-react'
import { SOURCES } from './learnTopics.js'

// ── The ladder metadata (order = the climb) ──────────────────────────────
export const RUNGS = [
  { id: 'ground', n: 1, icon: Compass,     title: 'Owning a share', blurb: 'What ownership means and where the risks come from.' },
  { id: 'map',    n: 2, icon: Map,         title: 'Reading a price chart', blurb: 'Distinguish price moves from the stories told about them.' },
  { id: 'calls',  n: 3, icon: HeartPulse,  title: 'Choices under uncertainty', blurb: 'Compare fictional scenarios with equal starting balances.' },
  { id: 'rules',  n: 4, icon: Swords,      title: 'Rules and trade-offs', blurb: 'Where momentum, reversals and trend filters can fail.' },
  { id: 'test',   n: 5, icon: FlaskConical, title: 'Would it have worked?', blurb: 'Challenge a fictional backtest by changing the stocks in it.' },
  { id: 'build',  n: 6, icon: Wand2,      title: 'Design a research question', blurb: 'Combine a stock selection idea with a risk rule. Decide what evidence would change your mind.' },
  { id: 'fly',    n: 7, icon: Rocket,     title: 'Your research checklist', blurb: 'Connect the ideas before evaluating a strategy.' },
  { id: 'case',   n: 8, icon: Target,     title: 'Case study: the winning backtest', blurb: 'Investigate an impressive result before accepting the claim. No account or orders needed.' },
]

// ── Rung 1 · Ground Floor — no numbers, no charts ────────────────────────
const GROUND = [
  {
    type: 'quiz', icon: Smartphone, concept: 'A share = part-ownership', source: SOURCES.stocks,
    scene: 'Imagine a company behind one of your apps has issued common shares.',
    q: 'If you “bought a share” of the company that makes your favourite app, what did you actually get?',
    choices: [
      { v: 'a', label: 'A tiny piece of the company itself', gut: true },
      { v: 'b', label: 'A coupon for free stuff from them' },
      { v: 'c', label: 'A loan they have to pay back' },
    ],
    reveal: 'A common share represents part ownership. It may carry voting rights and receive dividends, but it does not give direct ownership of company property. Liking a product tells you little about the price of its stock.',
  },
  {
    type: 'quiz', icon: Ticket, concept: 'Price = supply & demand',
    scene: 'Think of a sold-out concert ticket or a hyped pair of sneakers. The maker prints one price — but what people actually pay can be wildly different.',
    q: 'Why does a resale ticket cost more than its printed price?',
    choices: [
      { v: 'a', label: 'More people want it than there are tickets', gut: true },
      { v: 'b', label: 'The venue secretly raised the price' },
      { v: 'c', label: 'It costs more to print a popular ticket' },
    ],
    reveal: 'When demand exceeds the supply available at a price, buyers may offer more. A stock trade still has both a buyer and a seller. Prices depend on what they will accept, not simply how many people are on each side.',
  },
  {
    type: 'quiz', icon: ShieldAlert, concept: 'Risk — told honestly',
    scene: "Here's the part most apps whisper. Prices don't move in a straight line — they wobble, sometimes a lot, sometimes for no reason you can see.",
    q: 'Can the value of a share you own go down?',
    choices: [
      { v: 'a', label: 'Yes — and sometimes a long way', gut: true },
      { v: 'b', label: 'No, shares only go up over time' },
      { v: 'c', label: 'Only if the company breaks the law' },
    ],
    reveal: 'A share can lose all its value. Even a profitable business can disappoint investors who paid too high a price. Recovery can take years or never happen.',
  },
  {
    type: 'quiz', icon: Dices, concept: 'Investing vs. gambling',
    scene: "So if prices wobble and you can lose money… isn't this just a casino with extra steps? It's the most important question you can ask, so let's answer it straight.",
    q: 'What makes owning part of a company different from a roulette bet?',
    choices: [
      { v: 'a', label: 'You own a stake in a business that may earn profits or make losses', gut: true },
      { v: 'b', label: 'Nothing — both are pure luck' },
      { v: 'c', label: "It's different because experts can't lose" },
    ],
    reveal: 'A business can generate cash, reinvest it or distribute it. Neither profits nor a positive return on a share are guaranteed. The price paid matters even when the business grows.',
  },
  {
    type: 'quiz', icon: PiggyBank, concept: 'Why bother at all',
    source: SOURCES.performance, scene: 'Prices rise each year while a cash balance earns no interest.',
    q: 'What happens to the purchasing power of that cash?',
    choices: [
      { v: 'a', label: 'It slowly buys less than it used to', gut: true },
      { v: 'b', label: 'It stays worth exactly the same' },
      { v: 'c', label: 'The bank doubles it for you' },
    ],
    reveal: 'With positive inflation, the same money buys fewer goods. Interest may offset some or all of this effect. Easy access to cash can still matter for near-term expenses.',
  },
  {
    type: 'quiz', icon: HeartPulse, concept: 'The real game is emotional',
    scene: "Picture this: a week after you buy, the price drops and your slice is worth noticeably less. Your stomach knots. Everyone online sounds panicked.",
    q: 'Which response uses information available now?',
    choices: [
      { v: 'a', label: 'Check what changed, when the money is needed and the plan’s risk limits', gut: true },
      { v: 'b', label: 'Doing complicated maths quickly' },
      { v: 'c', label: 'Predicting the exact bottom' },
    ],
    reveal: 'A price drop alone cannot identify the bottom. A change in business prospects, risk limits or when you need the money can matter more than market sentiment.',
  },
  {
    type: 'quiz', icon: Boxes, concept: "Don't put all your eggs…",
    scene: "You already know the proverb your grandparents used. It turns out to be the single most useful idea in investing.",
    source: SOURCES.diversification, q: 'Which allocation limits the direct impact of one company failing?',
    choices: [
      { v: 'a', label: 'Own a tiny bit of hundreds of them at once', gut: true },
      { v: 'b', label: 'Put everything into the one you like most' },
      { v: 'c', label: 'Wait until you can pick the perfect single stock' },
    ],
    reveal: 'Spreading an allocation across companies reduces exposure to one failure, but cannot eliminate losses across the whole market. An index measures a selected group; a fund may track it. Check actual holdings and weights.',
  },
]

// helpers to make readable price-story curves (no real data, just shapes)
const RISE_CRASH = [10, 12, 15, 19, 24, 30, 33, 28, 19, 13, 11, 12]
const CALM_UP    = [10, 10.4, 10.9, 11.3, 11.9, 12.4, 13, 13.5, 14.1, 14.7, 15.3, 16]
const JAGGED_UP  = [10, 13, 9, 14, 8, 15, 11, 17, 12, 18, 13, 16]
const DIP_RECOVER= [20, 21, 19, 14, 9, 11, 13, 17, 22, 26, 29, 33]

// ── Rung 2 · Reading the map — charts as stories (numbers hidden) ────────
const MAP = [
  {
    type: 'chart', icon: LineIcon, concept: 'A chart is a story',
    scene: 'This line plots fictional prices at equal time intervals, from left to right.',
    chart: { series: [{ data: RISE_CRASH, color: 'accent' }] },
    q: 'Which description matches the plotted prices?',
    choices: [
      { v: 'a', label: 'Prices rose, then fell close to their starting point', gut: true },
      { v: 'b', label: 'The company re-printed its prices halfway through' },
      { v: 'c', label: 'Nothing — these lines are totally random' },
    ],
    reveal: 'The price rose from 10 to 33 and ended at 12. The line alone cannot tell you whether earnings, interest rates or sentiment caused the move.',
  },
  {
    type: 'chart', icon: Gauge, concept: 'Volatility = the size of the wiggle',
    scene: 'Here are two fictional price series. Both end above their starting value, but fluctuate differently along the way.',
    chart: { series: [{ data: CALM_UP, color: 'up' }, { data: JAGGED_UP, color: 'warn' }] },
    q: 'Which series shows smaller swings between observations?',
    choices: [
      { v: 'a', label: 'The smoother first series', gut: true },
      { v: 'b', label: 'The jagged one — more excitement means more money' },
      { v: 'c', label: "It doesn't matter, they end up the same" },
    ],
    reveal: 'Volatility measures return variation over a specified period. The smoother series fluctuated less here, but that does not rule out future losses.',
  },
  {
    type: 'quiz', icon: Layers, concept: 'Index versus fund', source: SOURCES.stocks,
    scene: 'A report compares a US stock portfolio with a market index.',
    q: 'What does the index represent?',
    choices: [
      { v: 'a', label: 'A selected group of large US companies measured by index rules', gut: true },
      { v: 'b', label: 'One enormous company called S&P' },
      { v: 'c', label: 'The building where trading happens' },
    ],
    reveal: 'An index measures a selected group using a weighting rule. You cannot own the index itself. A fund can track it, with costs and possible differences in performance.',
  },
  {
    type: 'chart', icon: TrendingUp, concept: 'Zoom out',
    scene: 'This fictional price series falls from 21 to 9 before its final observations.',
    chart: { series: [{ data: DIP_RECOVER, color: 'accent' }] },
    q: 'What happened after the fictional price reached 9?',
    choices: [
      { v: 'a', label: 'It later rose above its previous peak', gut: true },
      { v: 'b', label: 'The permanent end of the market' },
      { v: 'c', label: 'Proof that charts are meaningless' },
    ],
    reveal: 'In this example the price eventually exceeded its prior peak. Ending the chart at 9 would tell a different story. The recovery was not knowable at that point.',
  },
]

// ── Rung 3 · Your first calls — decisions with consequences ──────────────
const CALLS = [
  {
    type: 'decision', icon: PiggyBank,
    scene: 'A bill of 100 is due in a year. Start with 100. Compare cash earning no interest and a stock fund ending this fictional year down 8%. Ignore costs and taxes.',
    q: 'Which outcome would you like to inspect?',
    options: [
      { v: 'a', label: 'Stock fund', you: -8, baseline: 0, tone: 'down',
        verdict: 'The fund ends at 92, leaving an 8-unit shortfall against the bill.',
        lesson: 'A later recovery would not pay a bill due today. Time horizon matters.' },
      { v: 'b', label: 'Cash', you: 0, baseline: -8, tone: 'up',
        verdict: 'Cash covers this fixed bill. Both returns are nominal.',
        lesson: 'Cash can lose purchasing power as prices rise. A different fund outcome could change the comparison.' },
    ],
  },
  {
    type: 'decision', icon: TrendingDown,
    scene: 'A holding falls from 100 to 88. In this example its next price is 77. Cash earns nothing. Ignore costs and taxes.',
    q: 'Compare both paths from the original 100. Which will you inspect?',
    options: [
      { v: 'a', label: 'Exit at 88', you: -12, baseline: -23, tone: 'down',
        verdict: 'A sale at 88 realizes a loss of 12. The decline in market value had already happened.',
        lesson: 'This exit avoids a further decline in the example, but would also miss a rebound. The next price was unknown at 88.' },
      { v: 'b', label: 'Keep the holding', you: -23, baseline: -12, tone: 'down',
        verdict: 'The unrealized loss grows from 12 to 23. The holding is worth 77.',
        lesson: 'An unrealized loss changes current wealth. Holding leaves exposure to further losses and possible recovery.' },
    ],
  },
  {
    type: 'decision', icon: Scale,
    scene: 'Compare two portfolios of 100. One company falls 40% while every other holding stays flat. Ignore costs and taxes.',
    q: 'Which starting weight would you like to inspect?',
    options: [
      { v: 'a', label: '20% in the company', you: -8, baseline: -20, tone: 'down',
        verdict: 'The holding falls from 20 to 12. The remaining 80 leaves a total of 92.',
        lesson: 'A smaller weight limits this decline’s impact, but would also reduce participation in a rise.' },
      { v: 'b', label: '50% in the company', you: -20, baseline: -8, tone: 'down',
        verdict: 'The holding falls from 50 to 30. The remaining 50 leaves a total of 80.',
        lesson: 'Multiply portfolio weight by the holding’s return. Look inside funds for additional exposure.' },
    ],
  },
]

// ── Rung 4 · Rules beat guessing — strategies as characters ──────────────
const RULES = [
  {
    type: 'quiz', icon: Sparkles, concept: 'A rule replaces guessing',
    scene: 'Making every call by gut (like you just did) is exhausting and emotional. So investors do something clever: they write down a rule and follow it, every time, no matter how they feel.',
    q: 'What\'s the main advantage of following a written rule instead of your gut?',
    choices: [
      { v: 'a', label: 'It takes the panic and second-guessing out of the moment', gut: true },
      { v: 'b', label: 'Rules are guaranteed to make money' },
      { v: 'c', label: 'It means you never have to think again' },
    ],
    reveal: 'A written rule makes a process repeatable and testable, but it does not ensure a good result. The following characters represent different selection and risk rules, each with possible failure modes.',
  },
  {
    type: 'character', icon: Zap, name: 'The Sprinter', alias: 'buys whatever is speeding up',
    color: 'up', spark: [10, 11, 13, 16, 20, 25, 31, 30, 24],
    superpower: 'A momentum rule can benefit if recent winners keep outperforming.',
    flaw: 'Hates choppy, directionless markets — gets faked out, buying just before things reverse (a "whipsaw").',
    bestWhen: 'Recent winners continue outperforming in the period being studied.',
  },
  {
    type: 'character', icon: Anchor, name: 'The Bargain Hunter', alias: 'buys whatever looks beaten-down',
    color: 'info', spark: [22, 17, 12, 9, 11, 15, 19, 23, 26],
    superpower: 'A reversal rule can benefit if recent losers subsequently recover.',
    flaw: 'Sometimes "cheap" is cheap for a real reason — it catches a falling knife that keeps falling.',
    bestWhen: 'Recent losers recover; a price decline alone does not establish that they will.',
  },
  {
    type: 'character', icon: Shield, name: 'The Bodyguard', alias: 'reduces exposure after a market trend signal',
    color: 'warn', spark: [20, 22, 21, 18, 18, 18, 18, 20, 23],
    superpower: 'A trend filter can reduce exposure during a prolonged decline. It cannot prevent a sudden drop.',
    flaw: 'A little slow. It reacts after the turn has started, and occasionally ducks out during a false alarm and misses some upside.',
    bestWhen: 'The entire market — not just one stock — rolls over into a downtrend.',
  },
  {
    type: 'quiz', icon: Target, concept: 'Match the moment to the character',
    scene: 'A simulated rule reduces stock exposure when a broad index closes below its 200-day moving average.',
    q: 'Which role does this rule play?',
    choices: [
      { v: 'a', label: 'The Bodyguard: filter market exposure', gut: true },
      { v: 'b', label: 'The Sprinter: rank recent winners' },
      { v: 'c', label: 'The Bargain Hunter: look for reversals' },
    ],
    reveal: 'This filter changes exposure rather than ranking stocks. It reacts after prices change, can miss a rebound and can incur repeated costs if the index crosses the average often.',
  },
]

// ── Rung 5 · Would it have worked? — backtest + break it ─────────────────
const TEST = [
  {
    type: 'quiz', icon: FlaskConical, concept: 'Backtesting',
    scene: 'You\'ve got a rule (a Sprinter + Bodyguard combo). Before risking a penny, there\'s one honest question to ask.',
    q: 'What should you ask before trusting any trading rule?',
    choices: [
      { v: 'a', label: '"Would this rule have actually worked in the past?"', gut: true },
      { v: 'b', label: '"Does it sound clever when I explain it?"' },
      { v: 'c', label: '"Did someone famous use it?"' },
    ],
    reveal: 'A backtest applies rules to historical data. Its result depends on what was knowable at the time, which investments were included and how costs were modeled. Next is a fictional example.',
  },
  {
    type: 'breakit', icon: TrendingUp,
    intro: 'Illustration only, not a historical replay. Imagine a trend rule over four years. All figures are invented cumulative returns before costs. What happens if the author only shows the best basket?',
    base: { label: 'Trend rule on technology stocks', pct: 45 },
    bench: { label: 'Broad stock index', pct: 28 },
    variants: [
      { label: 'Same rule on utility stocks', pct: -12 },
      { label: 'Same rule on value stocks', pct: -8 },
    ],
    lesson: 'The basket changes the conclusion. To isolate the rule, compare it with holding the same basket over the same dates. Include costs and test other periods before drawing a conclusion.',
  },
  {
    type: 'quiz', icon: ShieldAlert, concept: 'Healthy skepticism',
    scene: 'You find a strategy online boasting a +900% backtest. The chart is gorgeous.',
    q: 'What\'s the right first reaction?',
    choices: [
      { v: 'a', label: '"Where might this break? What stage was it tested on?"', gut: true },
      { v: 'b', label: '"Put my whole savings in immediately"' },
      { v: 'c', label: '"A high number means it\'s guaranteed"' },
    ],
    reveal: 'A backtest is a question, not a promise. The skill that separates beginners from pros isn\'t finding big numbers — it\'s being suspicious of them and hunting for where they break. You now have that instinct.',
  },
]

// ── Rung 6 · Build your own — plain-English strategy builder ──────────────
const BUILD = [
  {
    type: 'quiz', icon: Wand2, concept: 'A testable rule',
    scene: 'Two researchers want to test whether recent winners keep outperforming. They need a rule they can both repeat.',
    q: 'Which instruction can they reproduce from the same price history?',
    choices: [
      { v: 'a', label: 'Choose stocks that look strong.' },
      { v: 'b', label: 'At month end, rank the same list by trailing six-month return and select the top five.', gut: true },
      { v: 'c', label: 'Choose the stocks that will do best next month.' },
    ],
    reveal: 'The month-end ranking defines when to measure, what to measure and how many to select. Picking future winners would require hindsight. A simulation still needs weights, costs and a time for the next possible fill.',
  },
  {
    type: 'builder', icon: Wand2,
    intro: 'Finish the sentence: "Buy ___, and ___." Pick one option for each blank, then see what you just created.',
    slots: [
      { key: 'what', label: 'Buy…', options: [
        { v: 'sprint',  text: 'stocks that are speeding up' },
        { v: 'bargain', text: 'stocks that look cheap' },
        { v: 'index',   text: 'a little of everything' },
      ]},
      { key: 'safe', label: 'and…', options: [
        { v: 'guard',    text: 'reduce exposure below a market trend threshold' },
        { v: 'allin',    text: 'always stay fully invested' },
        { v: 'diversify',text: 'never let one name get too big' },
      ]},
    ],
    combos: {
      'sprint|guard': { name: 'Momentum with a trend filter', note: 'Compare the same winners with and without the filter. Does it reduce drawdown enough to offset missed rebounds and extra trades?' },
      'sprint|allin': { name: 'Fully invested momentum', note: 'How much does a sudden reversal cost? Compare worst declines with holding the full basket.' },
      'sprint|diversify': { name: 'Capped momentum', note: 'Try a fixed maximum weight. Does sector concentration remain even when no single stock dominates?' },
      'bargain|guard': { name: 'Value with a trend filter', note: 'Use financial reports only after publication. Does waiting for a recovery improve results or miss the rebound?' },
      'bargain|allin': { name: 'Fully invested value', note: 'Low prices can reflect a deteriorating business. Include failed companies and test the impact of prolonged declines.' },
      'bargain|diversify': { name: 'Capped value', note: 'Compare capped and uncapped weights. Are all the low valuations concentrated in one industry?' },
      'index|guard': { name: 'Index with a trend filter', note: 'Compare with uninterrupted index exposure. Account for time in cash and repeated exits in sideways markets.' },
      'index|allin': { name: 'Index baseline', note: 'Which index matches the investment universe? Include dividends consistently and measure the largest decline.' },
      'index|diversify': { name: 'Capped index', note: 'Compare the capped basket to the original index. How much extra turnover and cost does rebalancing introduce?' },
    },
    outro: 'This is a hypothesis, not a backtest. Specify the universe, dates, exact thresholds, benchmark and costs before testing. No strategy has been created.',
  },
]

// ── Rung 7 · Fly solo — graduation + handoff ─────────────────────────────
const FLY = [
  {
    type: 'recap', icon: Rocket, title: 'Before you trust a result',
    learned: [
      'A share is owning a real slice of a company — and the crowd sets its price.',
      'Risk and the wobble are real; the hardest skill is not panicking.',
      'An index measures a selected group. Look at its holdings and weights before assuming diversification.',
      'A longer chart gives context, not a guarantee of recovery.',
      'Strategies are characters — The Sprinter, Bargain Hunter, Bodyguard — each with a flaw.',
      'A backtest is a question, not a promise. Always ask where it breaks.',
      'A repeatable rule specifies inputs, timing, weights and costs.',
    ],
    links: [
      { label: 'Explore charts', to: '/stocks' },
      { label: 'Backtests', to: '/backtests' },
    ],
    closing: 'Next, review a fictional study. Decide whether its evidence supports the headline.',
  },
]

export const RUNG_STEPS = {
  ground: GROUND,
  map: MAP,
  calls: CALLS,
  rules: RULES,
  test: TEST,
  build: BUILD,
  fly: FLY,
  case: [
    { type: 'quiz', icon: Target, concept: 'Survivorship bias',
      scene: 'A fictional study reports 18% growth last year. It starts with the ten companies that are largest today and looks back five years.',
      q: 'Which change would make this a fairer test?',
      choices: [
        { v: 'a', label: 'Extend the same list back another five years.' },
        { v: 'b', label: 'Rebuild the eligible list at each test date, including companies that later disappeared.', gut: true },
        { v: 'c', label: 'Exclude any company with a losing year.' },
      ],
      reveal: 'Today’s largest companies are already known survivors. A historical test needs the information available at each decision, including the outcomes of later delistings.' },
    { type: 'quiz', icon: Target, concept: 'After-cost comparison',
      scene: 'In the revised one-year simulation, the strategy gained 12% before costs. Trading costs totaled 3% of starting capital. The comparable index fund gained 10% after costs. Both include dividends.',
      q: 'What happened after costs?',
      choices: [
        { v: 'a', label: 'The strategy led by two percentage points.' },
        { v: 'b', label: 'The two results were equal.' },
        { v: 'c', label: 'The strategy trailed by one percentage point.', gut: true },
      ],
      reveal: 'On 100 units of starting capital, the strategy earned 12 and spent 3. That leaves 109 versus 110. Neither result tells us how deep the losses were along the way.' },
    { type: 'quiz', icon: Target, concept: 'Untouched holdout',
      scene: 'The researcher adjusts the rule after seeing that result. One later period has never been examined.',
      q: 'How should that last period be used?',
      choices: [
        { v: 'a', label: 'Freeze the rule and costs, then evaluate them once on the later period.', gut: true },
        { v: 'b', label: 'Keep tuning on the later period until the rule wins.' },
        { v: 'c', label: 'Report only the best year from the original study.' },
      ],
      reveal: 'Once a result influences a decision it is no longer independent evidence. Keep a record of failed trials too. A single holdout can still be lucky.' },
  ],
}
